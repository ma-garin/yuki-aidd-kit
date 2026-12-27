#!/usr/bin/env python3
"""ツール実行時間を積算する PreToolUse / PostToolUse フック。

見積の「実測」を体感でなく計測で出すための計測器（2026-09-22 の指摘: 実測値に定義が無く、
入力待ちと思考時間が混ざった差し引きを実測と称していた）。

**測るもの**: ツールが走っていた時間の合計だけ。保守者の入力待ち・モデルの思考時間は含まない。
見積（`rules/absolute-rules.md` A-2）はこの定義の時間に対して出す。

使い方:
  python3 .claude/hooks/tool-timer.py pre     # PreToolUse に配線（stdin に hook の JSON）
  python3 .claude/hooks/tool-timer.py post    # PostToolUse に配線
  python3 .claude/hooks/tool-timer.py report          # `実測: N分` の1行（報告に貼る）
  python3 .claude/hooks/tool-timer.py report --full   # ツール実行時間・回数・通算も出す
  python3 .claude/hooks/tool-timer.py elapsed # このターンの経過分（見積との突合用。数値のみ）
  python3 .claude/hooks/tool-timer.py record <見積分> <実測分>   # 予実を履歴に積む（Stop フックが呼ぶ）
  python3 .claude/hooks/tool-timer.py factor  # 校正係数（実測/見積 の中央値）と件数。3 件未満は空
  python3 .claude/hooks/tool-timer.py reset          # ターンの計測を 0 に戻す（UserPromptSubmit に配線済み）
  python3 .claude/hooks/tool-timer.py close          # ターンを閉じる（reply-language が Stop を通したとき呼ぶ）
  python3 .claude/hooks/tool-timer.py reset-session  # 通算も 0 に戻す（新しい作業を始めるとき）

記録先は `.claude/tool-time.json`。hook は失敗しても作業を止めない（常に exit 0）。
"""
import json
import os
import pathlib
import select
import sys
import time

MACHINE_MARKERS = ("[Subagent hand-back]", "<task-notification>", "<agent-message", "Stop hook feedback:",
                   "[SYSTEM NOTIFICATION - NOT USER INPUT]", "[instruction-guard]", "[reply-language]")

# 記録先。AIDD_TOOL_TIME で差し替えられる（回帰テストが稼働中セッションの計測を壊さないため。
# テストは $HOOKS を直接叩くので、既定のままだと reset-session や rm で実データが消える）
_SHARED = pathlib.Path(os.environ.get("AIDD_TOOL_TIME")
                       or pathlib.Path(__file__).resolve().parent.parent / "tool-time.json")
# 経過の起点は会話ごとに分ける。1 ファイルを共用すると、別の会話の発言で起点が動き、偽の過大見積が履歴に積まれる
# （2026-12-27 18:21:36 に実際に起きた）。予実の履歴だけは会話をまたいで学ぶので _SHARED に残す
_SID = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
_FILE = (_SHARED if os.environ.get("AIDD_TOOL_TIME") or not _SID
         else _SHARED.parent / "state" / f"tool-time-{pathlib.Path(_SID).name}.json")
# total_* はターン単位（UserPromptSubmit の reset で 0 に戻る）。session_* は通算で、
# reset では消えない（複数ターンにまたがる作業の実測を出すため。2026-09-22 の残課題）
_EMPTY = {"total_sec": 0.0, "count": 0, "inflight": {}, "since": None, "window_start": None, "open": False,
          "session_sec": 0.0, "session_count": 0, "history": []}
HISTORY_MAX = 20   # 直近 20 ターン分の予実。これより古いものは捨てる（傾向が変わるため）


def load(path: pathlib.Path = _FILE) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return dict(_EMPTY, inflight={})
    if not isinstance(data, dict):
        return dict(_EMPTY, inflight={})
    for k, v in _EMPTY.items():
        data.setdefault(k, {} if isinstance(v, dict) else v)
    if not isinstance(data.get("inflight"), dict):
        data["inflight"] = {}
    return data


def save(data: dict, path: pathlib.Path = _FILE) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def key_of(payload: dict) -> str:
    """並列実行を取り違えないための鍵。tool_use_id が無ければツール名で代用する。"""
    for k in ("tool_use_id", "toolUseId", "tool_use_ID"):
        v = payload.get(k)
        if isinstance(v, str) and v:
            return v
    name = payload.get("tool_name") or payload.get("toolName") or "?"
    return f"name:{name}"


def read_payload() -> dict:
    try:
        data = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def span_of(total: float) -> str:
    m, s = divmod(int(round(total)), 60)
    return f"{m}分{s}秒" if m else f"{s}秒"


def span_min(total: float) -> str:
    """報告用。分だけ（見積と同じ粒度）。1 分未満はそう書く。"""
    m = int(round(total / 60.0))
    return f"{m}分" if m else "1分未満"


def fmt(data: dict, full: bool = False) -> str:
    """実測の1行。既定は分だけ（見積と同じ粒度。報告に貼る用）。

    full=True でツール実行時間と回数・通算も出す（内訳を見たいときだけ）。
    報告が長いと読まれないので既定は最短にする（2026-09-22 の指摘）。
    """
    since = data.get("since")
    raw = max(0.0, time.time() - since) if isinstance(since, (int, float)) else None
    elapsed = span_min(raw) if raw is not None else "-"
    if not full:
        return f"実測: {elapsed}"
    out = f"実測: {span_of(raw) if raw is not None else '-'}（ツール {span_of(float(data['total_sec']))} / {int(data['count'])}回）"
    sc = int(data["session_count"])
    if sc > int(data["count"]):
        out += f" 通算 {span_of(float(data['session_sec']))} / {sc}回"
    return out


def elapsed_min(data: dict) -> float | None:
    """このターンの経過分。見積（分）と突き合わせる用。"""
    since = data.get("since")
    if not isinstance(since, (int, float)) or int(data["count"]) == 0:
        return None
    return max(0.0, time.time() - since) / 60.0


def main() -> int:
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    # 並列実行を二重に数えないため、積算するのは「1本以上が走っている区間」の実時間。
    # 各ツールの所要時間を足すと、H-4 の並列委譲で実際の 30 倍が出る
    if cmd == "pre":
        payload = read_payload()
        # 中間報告が途切れていたら進捗行を利用者の画面へ出し、本文の報告が無ければツールを始めさせない（2026-12-27 利用者指示）
        held = ""
        try:
            sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
            import progress_report_gate
            line = progress_report_gate.auto_line(payload)
            held = progress_report_gate.hold(payload)
        except Exception as e:  # noqa: BLE001  報告の不具合で作業は止めないが、黙って消さない
            line = f"[progress-report] 自動の中間報告が動いていない: {e}"
        out = {"systemMessage": line} if line else {}
        if held:
            out["hookSpecificOutput"] = {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": held}
        if out:
            print(json.dumps(out, ensure_ascii=False))
        if held:   # 始まらないツールは計測に数えない
            return 0
        data = load()
        if data["since"] is None:
            data["since"] = time.time()
        if not data["inflight"]:
            data["window_start"] = time.time()
        data["inflight"][key_of(payload)] = time.time()
        save(data)
    elif cmd == "post":
        payload = read_payload()
        # 報告の行を利用者の画面へ直接出す（2026-12-26。作業途中の本文は要約されて【進捗:】行が画面に届かない）
        try:
            sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
            import progress_report_gate
            line = progress_report_gate.screen_line(payload)
            nudge = progress_report_gate.nudge(payload)
        except Exception as e:  # noqa: BLE001  表示の不具合で作業は止めないが、黙って消さない
            line, nudge = f"[progress-report] 中間報告を画面に出せなかった: {e}", ""
        out = {"systemMessage": line} if line else {}
        if nudge:   # 担当に届くのは additionalContext だけ（systemMessage は画面用）
            out["hookSpecificOutput"] = {"hookEventName": "PostToolUse", "additionalContext": nudge}
        if out:
            print(json.dumps(out, ensure_ascii=False))
        data = load()
        if data["inflight"].pop(key_of(payload), None) is not None:
            data["count"] = int(data["count"]) + 1
            data["session_count"] = int(data["session_count"]) + 1
        if not data["inflight"]:
            start = data.get("window_start")
            if isinstance(start, (int, float)):
                span = max(0.0, time.time() - start)
                data["total_sec"] = float(data["total_sec"]) + span
                data["session_sec"] = float(data["session_sec"]) + span
            data["window_start"] = None
        save(data)
    elif cmd == "report":
        print(fmt(load(), full="--full" in sys.argv))
    elif cmd == "record":
        # 予実の組を履歴に積む（reply-language が Stop で 1 ターン 1 回呼ぶ）
        try:
            est, act = float(sys.argv[2]), float(sys.argv[3])
        except (IndexError, ValueError):
            return 0
        if est <= 0:
            return 0
        data = load(_SHARED)
        h = [x for x in data.get("history", []) if isinstance(x, list) and len(x) == 2]
        h.append([est, act])
        data["history"] = h[-HISTORY_MAX:]
        save(data, _SHARED)
    elif cmd == "factor":
        # 見積の校正係数＝実測 / 見積 の中央値。3 件未満は出さない（当てにならない）
        h = [x for x in load(_SHARED).get("history", []) if isinstance(x, list) and len(x) == 2 and x[0] > 0]
        if len(h) < 3:
            print("")
            return 0
        rs = sorted(a / e for e, a in h)
        mid = rs[len(rs) // 2] if len(rs) % 2 else (rs[len(rs) // 2 - 1] + rs[len(rs) // 2]) / 2
        print(f"{mid:.2f} {len(h)}")
    elif cmd == "elapsed":
        m = elapsed_min(load())
        print("" if m is None else f"{m:.2f}")
    elif cmd == "reset":
        # ターンの計測だけ 0 に戻す。通算（session_*）と予実の履歴は引き継ぐ
        # 機械が書いた発言（サブエージェントの報告・ワークフローの完了通知・hook の差し戻し）ではターンを区切らない。
        # 区切ると委譲待ちの途中で経過が 0 に戻り、reply-language が見積との乖離を誤判定して偽の予実を履歴に積む
        # （2026-09-23 に 3 回。instruction-guard.py の MACHINE_MARKERS と同じ印で見分ける）
        prompt, payload = "", {}
        try:
            # 手で叩いたとき（TTY・閉じない stdin）に入力待ちで固まらないよう、読めるときだけ読む
            if not sys.stdin.isatty() and select.select([sys.stdin], [], [], 0.5)[0]:
                payload = json.load(sys.stdin)
                prompt = payload.get("prompt") or ""
        except (json.JSONDecodeError, ValueError, AttributeError, OSError):
            prompt = ""
        try:
            sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
            import progress_report_gate as gate
            err = "\n".join(filter(None, (gate.watch_error(), gate.timer_error(pathlib.Path(str(payload.get("transcript_path") or ""))))))
        except Exception as e:  # noqa: BLE001  点検の不具合で発言は止めないが、黙って消さない
            err = f"[progress-report] 見張りの点検が動いていない: {e}"
        if err:
            print(json.dumps({"systemMessage": err}, ensure_ascii=False))
        if isinstance(prompt, str) and any(m in prompt for m in MACHINE_MARKERS):
            return 0
        old = load()
        # ターンの途中で届いた保守者の発言では起点を動かさない。起点はそのターンの最初の発言
        # （途中の発言から測ると経過が 0 分になり、過大見積の誤判定が出る。2026-10-11 の指摘）
        if old.get("open") and isinstance(old.get("since"), (int, float)):
            return 0
        save(dict(_EMPTY, inflight={}, since=time.time(), open=True, history=old.get("history", []),
                  session_sec=float(old["session_sec"]), session_count=int(old["session_count"])))
    elif cmd == "close":
        # ターンの終わり（Stop を通した時点）。次の発言で起点を取り直す
        data = load()
        data["open"] = False
        save(data)
    elif cmd == "reset-session":
        # 通算も 0 に。**履歴は消さない**（見積の腕前はセッションを跨いで学ぶもの）
        save(dict(_EMPTY, inflight={}, since=time.time(), history=load().get("history", [])))
    else:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
