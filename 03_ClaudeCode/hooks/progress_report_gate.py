"""中間報告が途切れたら、進捗行を自分で作って利用者の画面へ出す。担当が本文に報告するまで、次のツールも始めさせない（hold）。

経緯: 2026-11-24〜12-26 は「報告が無ければ次のツールを deny」だった。止めても報告は画面に出ず
  （作業途中の本文は Claude Code が要約に変え、【進捗:】行が消える）、例外を足して無報告のまま通っていた。
  2026-12-26 利用者「作業を止めさせなくても良いが自浄作用が働かないことが許せない。一番許せないのは報告がないこと。例外なんて認めない」
  → 仕組みが自分で補う。
  2026-12-27 利用者「中間報告をするというのが私の与えた指示だろ」「私は絶対を求める」→ 自動の行に加えて、本文の報告が無ければ止める。
    要約に変わった行は報告に数えない。1 行書けば再開する。例外の回数・時間は設けない（11〜12 月は例外を足して素通りした）。

呼ばれる所:
  - mod「progress-report」のタイマー（作業中 10 秒ごと。引数 band）→ 入力欄のすぐ上の帯に常に最新の行。間隔ごとに会話欄へも 1 行。
    これが利用者に見える経路。
  - tool-timer.py pre（全ツールの PreToolUse）→ systemMessage。ツール実行の行ごと折りたたまれて見えないことがある
    （2026-12-27: 記録には 9 回出ていたのに、利用者の画面には 1 回も見えていなかった）。タイマーが無い会話のための控え。
判定:
  - 進行中の見積 = 最後の「見積もり：N分」「【見積：N分」。終了行（「実測:」を含む【…】）で終わる。
  - 間隔 = 見積 N 分 × 60 ÷ 5 秒（下限 30 秒）。進行中の見積が無いときは 300 秒。
  - 基準時刻 = 利用者の最後の発言と、その経路が自分で最後に出した時刻の遅い方。経路ごとに別に持つ。
    本文・ツールの出力・hook が出した記録は、画面に見えた証拠にならないので報告に数えない
    （2026-12-20〜27 の事故は 3 回とも「記録にあるから報告済み」と数えたことが原因）。
  - 報告に書いた時刻が実際とずれていたら、間隔を待たずに正しい行を出す。
見張り自身の点検（watch_error）: 導入時の控えと違う・配線が外れているときは、発言のたびと自動の行で画面に知らせる。
  2026-12-20 に導入先のファイルだけが書き換えられ、6 日間気づけなかったため。控えは install.sh が pin で作る。
行は metering.py mid の出力。計測が始まっていない・metering が動かないときも、経過時間だけの行を必ず出す。
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

TAIL_KB = 4096
DEFAULT_INTERVAL = 300.0
MIN_INTERVAL = 30.0
HOLD_AT = 2 / 3   # 本文の報告から上限のこの割合を過ぎたら、次のツールを始めさせない
SAID_FOR = 20.0   # 画面に流れた行（said の印）を、記録に載るまでの間だけ報告とみなす秒数
LEAD = 10.0   # タイマーは 10 秒ごと。間隔「以内」に出すため、その分だけ早めに出す
EST_RE = re.compile(r"(?:【\s*)?見積(?:もり)?[：:]\s*(\d+(?:\.\d+)?)\s*分")
END_MARK = "実測:"
PROGRESS_MARK = "【進捗:"
PROGRESS_LINE = re.compile(r"【進捗:[^】\n]*】")


def tail_lines(path: Path) -> list[str]:
    size = path.stat().st_size
    with path.open("rb") as f:
        if size > TAIL_KB * 1024:
            f.seek(size - TAIL_KB * 1024)
            f.readline()
        data = f.read()
    return data.decode("utf-8", errors="replace").splitlines()


def _ts(e: dict) -> float | None:
    try:
        return datetime.fromisoformat(str(e.get("timestamp")).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _is_prompt(e: dict) -> bool:
    """利用者の発言（ツールの結果・hook の注入・要約ではない）。"""
    if e.get("type") != "user" or e.get("isMeta") or e.get("isCompactSummary"):
        return False
    c = (e.get("message") or {}).get("content")
    if isinstance(c, str):
        # /goal などのコマンド入力（<command-name>…）も利用者の発言。他の < で始まるもの（出力・注入）は除く
        return bool(c.strip()) and (not c.lstrip().startswith("<") or c.lstrip().startswith("<command-name>"))
    if isinstance(c, list):
        kinds = {b.get("type") for b in c if isinstance(b, dict)}
        return "text" in kinds and "tool_result" not in kinds
    return False


METERING_OUT = re.compile(r"^【(?:進捗:[^|\n]+\| 経過時間：|見積[：:]\d+(?:\.\d+)?分 \| (?:開始|実測):)", re.M)   # metering.py の書式だけ


# 見積・再見積（begin/reest）と終了（end）も metering の出力から読む。本文の再見積は記録に残らないことがある（2026-12-20 実測）
METERING_EST = re.compile(r"^【見積[：:](\d+(?:\.\d+)?)分 \| (開始|実測):", re.M)


def _metering_report(e: dict) -> str:
    """metering.py mid/begin の出力（行頭が【進捗: か【見積：）を返したツール結果。
    記録には思考を含むメッセージの途中の本文が残らないことがある（2026-12-20 実測: 12:35:21 の
    「【進捗:…】」本文が記録に無く、思考とツール呼び出しだけが残った）。見積はここから読む。報告には数えない。"""
    if e.get("type") != "user":
        return ""
    for b in (e.get("message") or {}).get("content") or []:
        if not isinstance(b, dict) or b.get("type") != "tool_result" or b.get("is_error"):
            continue
        c = b.get("content")
        text = c if isinstance(c, str) else "\n".join(x.get("text", "") for x in c or [] if isinstance(x, dict))
        if METERING_OUT.search(text) and "hook error" not in text:
            return text
    return ""


def screen_line(data: dict) -> str:
    """PostToolUse で利用者の画面に出す報告の行（metering の出力）。無ければ空。
    2026-12-26: 作業途中の本文は Claude Code の記録で要約（narration）に変わり、【進捗:】行が消える
    （実測: 進捗に触れた 31 件中、原形で残ったのは 1 件）。モデルが本文に書いても届かないため、
    hook が systemMessage で直接出す。折りたたまれて見えないことがあるので、報告には数えない。"""
    r = data.get("tool_response")
    text = str(r.get("stdout") or "") if isinstance(r, dict) else r if isinstance(r, str) else ""
    return "\n".join(ln for ln in text.splitlines() if METERING_OUT.match(ln))


JST = timezone(timedelta(hours=9))
CLOCK_TOL_MIN = 1
PAREN_TIME = re.compile(r"[（(](\d{1,2}):(\d{2})[）)]")
START_TIME = re.compile(r"開始:(\d{1,2}):(\d{2})")
END_TIME = re.compile(r"終了:(\d{1,2}):(\d{2})")


def clock_error(line: str, ts: float) -> str | None:
    """報告の行に書いた「いまの時刻」が、記録された時刻と CLOCK_TOL_MIN 分を超えてずれていれば理由を返す。
    見るのは: 進捗行の（HH:MM）・開始行の 開始:・終了行の（HH:MM）と 終了:。見積の行の（HH:MM）は予定なので見ない。"""
    if "【" not in line:
        return None
    found = []
    if PROGRESS_MARK in line or END_MARK in line:
        found += PAREN_TIME.findall(line)
    if END_MARK in line:
        found += END_TIME.findall(line)
    if re.search(r"【\s*見積[：:]", line) and END_MARK not in line:
        found += START_TIME.findall(line)
    now = datetime.fromtimestamp(ts, JST)
    for h, m in found:
        diff = abs((now.hour * 60 + now.minute) - (int(h) * 60 + int(m)))
        diff = min(diff, 1440 - diff)
        if diff > CLOCK_TOL_MIN:
            return f"報告の時刻 {int(h):02d}:{m} が実際の {now:%H:%M} と {diff} 分ずれている"
    return None


def scan(lines: list[str]) -> dict:
    """{est: 進行中の見積分 or None, last: 利用者の最後の発言（無ければ読めた最初の時刻）, clock: 最後の報告の時刻の誤り or None, clock_at: その時刻,
    prompt: 利用者の最後の発言 or None, ended: 読んだ範囲の最後の見積が終了行で閉じたか, own: 担当が本文に進捗行を最後に書いた時刻,
    start: 最後に見積を始めたか閉じた時刻 or None}
    own に数えるのは、計測か hook が出した行の写しで、時刻も合うものだけ（2026-12-27: 推測で書いた行が 3 本とも報告に数えられた）。"""
    prompt: float | None = None
    est: float | None = None
    last: float | None = None
    clock: str | None = None
    clock_at = 0.0
    ended = False
    own = 0.0
    start: float | None = None
    issued: set[str] = set()
    for line in lines:
        if not any(k in line for k in ('"assistant"', '"user"', PROGRESS_MARK)):
            continue
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if not isinstance(e, dict) or e.get("isSidechain"):
            continue
        if e.get("type") != "assistant":
            issued.update(PROGRESS_LINE.findall(line))
        ts = _ts(e)
        if ts is None:
            continue
        last = last or ts   # 末尾だけ読んで発言も報告も無いときは、読めた最初の時刻から数える
        if _is_prompt(e):
            last = prompt = max(last, ts)
            continue
        out = _metering_report(e)
        if out:
            for m in METERING_EST.finditer(out):
                ended = m.group(2) == "実測"
                start = ts if ended or est is None else start
                est = None if ended else float(m.group(1))
            continue
        if e.get("type") != "assistant":
            continue
        texts = [b.get("text", "") for b in (e.get("message") or {}).get("content") or []
                 if isinstance(b, dict) and b.get("type") == "text"]
        for t in texts:
            if any(ln in issued and not clock_error(ln, ts) for ln in PROGRESS_LINE.findall(t)):
                own = ts
            for ln in t.splitlines():
                if PROGRESS_MARK in ln or (END_MARK in ln and "【" in ln) or re.search(r"【\s*見積[：:]", ln):
                    clock, clock_at = clock_error(ln, ts), ts
                if END_MARK in ln and "【" in ln:
                    est, ended, start = None, True, ts
                    continue
                m = EST_RE.search(ln)
                if m:
                    start = ts if est is None else start
                    est, ended = float(m.group(1)), False
    return {"est": est, "last": last, "clock": clock, "clock_at": clock_at, "prompt": prompt, "ended": ended, "own": own, "start": start}


def saved_est(tp: Path) -> float | None:
    """metering.py begin が会話ごとに保存した最初の見積。end で消える。
    2026-12-26 実測: 記録の末尾 4 MB は約 18 分ぶんで、見積の行が外へ流れて間隔が既定の 300 秒に戻っていた。"""
    try:
        return float(json.loads((Path.home() / ".claude" / f"metering-state-{tp.stem}.json").read_text(encoding="utf-8"))["est"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def kept_est(tp: Path, s: dict) -> float | None:
    """進行中の見積。読めた見積は会話ごとに控え、行が読む範囲の外へ流れても間隔を保つ。終了行で控えを消す。
    metering.py に登録せず本文だけに書いた見積も対象（2026-12-27）。"""
    kept = _state(tp, "est")
    if s["est"] is not None:
        kept.write_text(str(s["est"]), encoding="utf-8")
        return s["est"]
    if s["ended"]:
        kept.unlink(missing_ok=True)
    try:
        return float(kept.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return saved_est(tp)


def interval_of(est: float | None) -> float:
    return DEFAULT_INTERVAL if est is None else max(est * 60 / 5, MIN_INTERVAL)


def overdue(s: dict, now: float, shown: float = 0.0, lead: float = 0.0) -> bool:
    """いま報告を出すべきか。s は scan の結果、shown は自動の行を最後に出した時刻。"""
    if s["last"] is None:
        return False
    if s["clock"] and shown < s["clock_at"]:
        return True
    return now - max(s["last"], shown) > interval_of(s["est"]) - lead


def progress_line(tp: Path, s: dict, now: float) -> str:
    """metering.py mid の行。取れなければ経過時間だけの行。どちらかを必ず返す。"""
    home = Path.home()
    for m in (home / ".agents/skills/work-metering/scripts/metering.py", home / ".claude/skills/work-metering/scripts/metering.py"):
        try:
            r = subprocess.run([sys.executable, str(m), "mid"], capture_output=True, text=True, timeout=5,
                               env={**os.environ, "CLAUDE_CODE_SESSION_ID": tp.stem})
        except (OSError, subprocess.SubprocessError):
            continue
        if r.returncode == 0 and r.stdout.startswith(PROGRESS_MARK):
            return r.stdout.strip()
    since = max(s["prompt"] or 0.0, s["start"] or 0.0) or s["last"] or now   # 前の作業の時間を足さない
    est = "未計測" if s["est"] is None else f"{s['est']:g}分"
    return (f"【進捗:作業中 | 経過時間：{(now - since) / 60:.0f}分（{datetime.fromtimestamp(now, JST):%H:%M}） | "
            f"見積時間：{est} | 終了:未計測 | タスク数:未計測】")


WATCHED = ("hooks/progress_report_gate.py", "hooks/tool-timer.py",
           "skills/progress-report/hooks/hooks.json", "skills/progress-report/hooks/register.ts")
WIRED = ("tool-timer.py pre", "tool-timer.py post", "tool-timer.py reset")


def _sums(base: Path) -> dict[str, str]:
    return {r: hashlib.sha256((base / r).read_bytes()).hexdigest() if (base / r).is_file() else "" for r in WATCHED}


def watch_error() -> str:
    """見張りが配布元を通さずに変わっていれば、画面に出す 1 行を返す。導入先（~/.claude）の本体だけが調べる。"""
    base = Path.home() / ".claude"
    if Path(__file__).resolve().parent != (base / "hooks").resolve():
        return ""
    try:
        pinned = json.loads((base / "progress-report.pin").read_text(encoding="utf-8"))
        bad = [r for r, h in _sums(base).items() if not h or pinned.get(r) != h]
    except (OSError, ValueError, AttributeError):
        bad = ["導入時の控えが読めない"]
    try:
        settings = (base / "settings.json").read_text(encoding="utf-8")
    except OSError:
        settings = ""
    bad += [f"配線なし {w}" for w in WIRED if w not in settings]
    return (f"[progress-report] 中間報告の見張りが配布元と違う: {'、'.join(bad)}。"
            "配布元（yuki-aidd-kit）を直し、install.sh で入れ直す") if bad else ""


def _state(tp: Path, kind: str) -> Path:
    """会話ごとの印。auto=見える経路で最後に出した時刻 / pre=hook で最後に出した時刻 / timer=タイマーが最後に来た時刻 / est=進行中の見積の控え / said=担当の本文に進捗行が流れた時刻。"""
    return Path.home() / ".claude" / f"progress-{kind}-{tp.stem}"


def timer_error(tp: Path, at: float | None = None) -> str:
    """作業中（at）にタイマーが来ていなければ、画面に出す 1 行を返す。at が無ければ、前回の作業で最後に hook が動いた時刻。"""
    try:
        at = at or _state(tp, "pre").stat().st_mtime
    except OSError:
        return ""
    beat = _state(tp, "timer")
    if beat.exists() and at - beat.stat().st_mtime < 60:
        return ""
    return "[progress-report] 中間報告のタイマーがこの会話で動いていない。まだ開き直していなければ、会話を開き直すと動く"


def report(data: dict, timer: bool) -> tuple[str, bool]:
    """(いまの進捗行, 間隔を超えたので会話欄に残すべきか)。timer は mod のタイマーからの呼び出し。"""
    tp = Path(str(data.get("transcript_path") or ""))
    if not tp.is_file():
        return "", False
    state = _state(tp, "auto" if timer else "pre")
    state.parent.mkdir(parents=True, exist_ok=True)
    if timer:
        _state(tp, "timer").touch()
    with state.open("a+", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)   # 並列に来ても、間隔ごとに 1 行だけ
        f.seek(0)
        try:
            shown = float(f.read() or 0)
        except ValueError:
            shown = 0.0
        now, s = time.time(), scan(tail_lines(tp))
        s["est"] = kept_est(tp, s)
        due = overdue(s, now, shown, LEAD)
        if due:
            f.seek(0)
            f.truncate()
            f.write(str(now))
    if not due and not timer:
        return "", False
    notes = [progress_line(tp, s, now), watch_error(), "" if timer else timer_error(tp, now)]
    return "\n".join(n for n in notes if n), due


def nudge(data: dict) -> str:
    """担当（モデル）へ渡す督促。本文の報告から間隔の半分を過ぎたら、書く行ごと渡す。まだなら空。
    2026-12-27 実測: 自動の行は画面にだけ出て担当に届かず、本文の報告が 4 件中 3 件で間隔を超えた。"""
    tp = Path(str(data.get("transcript_path") or ""))
    if data.get("agent_id") or not tp.is_file():   # 委譲先の本文は利用者に見えない。報告するのは本線
        return ""
    got = _own_gap(tp)
    if got is None or got[0] < got[1] / 2:
        return ""
    gap, limit, s = got
    return (f"[progress-report] 本文の中間報告から {gap:.0f} 秒（上限 {limit:.0f} 秒）。次のツールより先に、この行だけを本文に書く（文を足すと画面で要約に変わり、行が消えることがある）:\n"
            f"{progress_line(tp, s, time.time())}\n1 回の処理は {limit / 2:.0f} 秒以内に区切る")


def _own_gap(tp: Path) -> tuple[float, float, dict] | None:
    """(本文の報告からの秒数, 上限の秒数, scan の結果)。まだ何も読めなければ None。"""
    s = scan(tail_lines(tp))
    if s["last"] is None:
        return None
    now = time.time()
    try:   # 記録は数秒遅れる（2026-12-27 実測: 書いた 5 秒後も未記録で、書いたのに止めた）。要約に変わった行は、この猶予の後で数えなくなる
        said = _state(tp, "said").stat().st_mtime
    except OSError:
        said = 0.0
    own = max(s["last"], s["own"], said if now - said < SAID_FOR else 0.0)
    return now - own, interval_of(kept_est(tp, s)), s


def hold(data: dict, wait: float = 4.0) -> str:
    """本文の報告が上限の 2/3 まで無ければ、ツールを始めさせない理由を返す。残り 1/3 は cap_ms がツールの待ち時間に使う。
    ツールと同じ応答に書いた行は記録に遅れて載ることがあるので、wait 秒まで読み直す。"""
    tp = Path(str(data.get("transcript_path") or ""))
    if data.get("agent_id") or not tp.is_file():
        return ""
    end = time.time() + wait
    while True:
        got = _own_gap(tp)
        if got is None or got[0] < got[1] * HOLD_AT:
            return ""
        if time.time() >= end:
            break
        time.sleep(0.2)
    gap, limit, s = got
    return (f"[progress-report] 本文の中間報告が {gap:.0f} 秒出ていない（上限 {limit:.0f} 秒）ので、このツールを始めなかった。"
            f"次の行だけを本文に書き、同じツールをもう一度呼ぶ（文を足すと要約に変わり、報告に数えない。数字を書き換えた行も数えない）:\n{progress_line(tp, s, time.time())}")


def cap_ms(data: dict) -> int | None:
    """コマンドを待ってよい時間（ミリ秒）。上限までの残りから 25 秒（裏に回してから担当が書くまでの実測 18 秒＋余り）を引く。超えた分は Claude Code が裏で続け、担当は先に報告できる。"""
    tp = Path(str(data.get("transcript_path") or ""))
    got = _own_gap(tp) if tp.is_file() else None
    return None if got is None else max(int((got[1] - got[0] - 25) * 1000), 5000)


def auto_line(data: dict, timer: bool = False) -> str:
    """報告が途切れていれば、画面に出す行を返す。まだなら空。"""
    line, due = report(data, timer)
    return line if due else ""


if __name__ == "__main__":   # band = mod のタイマー（標準入力に {"transcript_path": …}）。引数なし = 開き直す前の会話の古い mod。pin = install.sh
    if sys.argv[1:] == ["pin"]:
        root = Path.home() / ".claude"
        (root / "progress-report.pin").write_text(json.dumps(_sums(root), indent=1), encoding="utf-8")
        sys.exit(0)
    payload = json.load(sys.stdin)
    if sys.argv[1:] == ["band"]:
        text, is_due = report(payload, timer=True)
        print(json.dumps({"line": text, "log": is_due}, ensure_ascii=False))
    elif sys.argv[1:] == ["cap"]:
        print(json.dumps({"ms": cap_ms(payload)}))
    elif sys.argv[1:] == ["said"]:
        _state(Path(payload["transcript_path"]), "said").touch()
    else:
        out = auto_line(payload, timer=True)
        if out:
            print(out)
