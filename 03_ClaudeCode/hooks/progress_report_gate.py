"""中間報告を本文に出さずに作業を続けることを止める（tool-timer.py pre から呼ぶ。全ツールの PreToolUse）。

経緯:
  2026-11-24 作成。instruction-guard.py から呼ぶ形だったが、instruction-guard.py が settings.json に未配線で
  一度も動かなかった。さらに見積を metering の状態ファイルから読んでいたため、AIDD_METERING_STATE で
  別の場所に置くと見えなかった。2026-11-25 に 66 分中 28 分おきの報告しか出ず、利用者に止められた。
  → 2026-11-25 作り直し: 配線済みの tool-timer.py pre から呼ぶ／見積は会話の記録だけから読む。

判定（会話の記録 transcript だけを見る。状態ファイルに頼らない）:
  - 進行中の見積 = 本文に書いた最後の「見積もり：N分」「【見積もり：N分」「【見積：N分」。
    その後に終了行（「実測:」を含む【…】）を書いていれば見積は終わっている。
  - 間隔 = 見積 N 分 × 60 ÷ 5 秒（下限 30 秒）。進行中の見積が無いときは既定 300 秒。
  - 基準時刻 = 本文で最後に報告した時刻（【進捗:…】・見積の行・終了行）と、利用者の最後の発言の時刻の遅い方。
  - いま − 基準時刻 が間隔を超えたら deny。
  - metering.py だけを実行する Bash は通す（報告に貼る行を取るため）。その出力（【進捗:・【見積：）を返した時刻も基準時刻に数える。
  - /goal などのコマンド入力も利用者の発言として基準時刻に数える。
  - timeout を間隔より長く明示した Bash は先に止める（未指定は止めない）（実行中は報告できない）。
本文はツール呼び出しの直前に書かれるため、超過と判定したときだけ短く待って読み直す。
ただし本文とツール呼び出しが同じメッセージのときは、本文は判定の後に記録へ書かれ、待っても読めない
（2026-12-20 実測: 本文 08:31:06.9・ツール 08:31:08.2、7.5 秒読み直しても本文が無く拒否）。
そのため報告は「本文＋ metering.py だけの Bash」のメッセージで書き、次のツールはその次のメッセージで呼ぶ。
判定できない（記録が読めない等）ときは通す。
"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

TAIL_KB = 4096
DEFAULT_INTERVAL = 300.0
MIN_INTERVAL = 30.0
EST_RE = re.compile(r"(?:【\s*)?見積(?:もり)?[：:]\s*(\d+(?:\.\d+)?)\s*分")
END_MARK = "実測:"
PROGRESS_MARK = "【進捗:"
METERING_ONLY = re.compile(r"(?:AIDD_METERING_STATE=\S+ +)?python3 +\S*metering\.py +(begin|reest|mid|end|factor|now)\b[^;&|`$()<>\n]*")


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
    「【進捗:…】」本文が記録に無く、思考とツール呼び出しだけが残った）。本文だけを数えると書いた報告が
    見えずに止まり続けるため、報告に貼る行を metering で取った時刻も報告として数える。"""
    if e.get("type") != "user":
        return ""
    for b in (e.get("message") or {}).get("content") or []:
        if not isinstance(b, dict) or b.get("type") != "tool_result" or b.get("is_error"):
            continue   # 失敗したツールは PostToolUse が動かず、画面に出ていないので数えない
        c = b.get("content")
        text = c if isinstance(c, str) else "\n".join(x.get("text", "") for x in c or [] if isinstance(x, dict))
        if METERING_OUT.search(text) and "hook error" not in text:
            return text
    return ""


def screen_line(data: dict) -> str:
    """PostToolUse で利用者の画面に出す報告の行（metering の出力）。無ければ空。
    2026-12-26: 作業途中の本文は Claude Code の記録で要約（narration）に変わり、【進捗:】行が消える
    （実測: 進捗に触れた 31 件中、原形で残ったのは 1 件）。モデルが本文に書いても届かないため、
    hook が systemMessage で直接出す。_metering_report と同じ書式で拾い「数えた報告＝画面に出た報告」にする。"""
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
    """{est: 進行中の見積分 or None, last: 基準時刻 or None, clock: 最後の報告の時刻の誤り or None}"""
    est: float | None = None
    last: float | None = None
    clock: str | None = None
    for line in lines:
        if '"assistant"' not in line and '"user"' not in line:
            continue
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if not isinstance(e, dict) or e.get("isSidechain"):
            continue
        ts = _ts(e)
        if ts is None:
            continue
        if _is_prompt(e):
            last = max(last or 0.0, ts)
            continue
        out = _metering_report(e)
        if out:
            last = max(last or 0.0, ts)
            clock = None   # 訂正の本文は記録に残らないことがあり、解除できず全ツールが止まり続けた（2026-12-20）。metering で正しい時刻を取った時点で解除する
            for m in METERING_EST.finditer(out):
                est = None if m.group(2) == "実測" else float(m.group(1))
            continue
        if e.get("type") != "assistant":
            continue
        texts = [b.get("text", "") for b in (e.get("message") or {}).get("content") or []
                 if isinstance(b, dict) and b.get("type") == "text"]
        for t in texts:
            reported = False
            for ln in t.splitlines():
                if PROGRESS_MARK in ln or (END_MARK in ln and "【" in ln) or re.search(r"【\s*見積[：:]", ln):
                    clock = clock_error(ln, ts)
                if END_MARK in ln and "【" in ln:
                    est, reported = None, True
                    continue
                m = EST_RE.search(ln)
                if m:
                    est, reported = float(m.group(1)), True
                if PROGRESS_MARK in ln:
                    reported = True
            if reported:
                last = max(last or 0.0, ts)
    return {"est": est, "last": last, "clock": clock}


def interval_of(est: float | None) -> float:
    return DEFAULT_INTERVAL if est is None else max(est * 60 / 5, MIN_INTERVAL)


def check(data: dict, lines: list[str], now: float | None = None) -> str | None:
    """deny の理由を返す。通すときは None。"""
    cmd = str((data.get("tool_input") or {}).get("command", "")).strip()
    if data.get("tool_name") == "Bash" and METERING_ONLY.fullmatch(cmd):
        return None
    s = scan(lines)
    if s["clock"]:
        return (f"[progress-report] {s['clock']}。時刻を自分で書かない。`python3 ~/.agents/skills/work-metering/scripts/metering.py mid <k>`"
                "（開始行が無ければ begin）を単独で実行すると解除される。以後はその出力の行をそのまま本文に書く")
    interval = interval_of(s["est"])
    if data.get("tool_name") == "Bash":
        try:
            # timeout 未指定は「長く走る」の宣言ではないので先には止めない（2026-12-20: 120 秒扱いで ls も拒否していた）。走り過ぎは次のツールで間隔の判定が止める
            limit = float((data.get("tool_input") or {}).get("timeout") or 0) / 1000
        except (TypeError, ValueError):
            limit = 0.0
        if limit > interval:
            return (f"[progress-report] このコマンドは最大 {limit:.0f} 秒走り、中間報告の間隔 {interval:.0f} 秒を超える。"
                    f"timeout を {interval * 1000:.0f} 以下にして分割するか、`python3 ~/.agents/skills/work-metering/scripts/metering.py reest <分>` を単独で実行して再見積する（本文の再見積は記録に残らないことがある）")
    if s["last"] is None:
        return None
    gap = (now or time.time()) - s["last"]
    if gap <= interval:
        return None
    basis = f"見積 {s['est']:g} 分 × 60 ÷ 5" if s["est"] is not None else "見積なしの既定"
    return (f"[progress-report] 本文で最後に報告してから {gap:.0f} 秒（間隔 {interval:.0f} 秒 = {basis}）。"
            "`python3 ~/.agents/skills/work-metering/scripts/metering.py mid <k>` を実行し、"
            "その出力の【進捗:…】行を本文にそのまま書いてから次のツールを使う（ツール出力に出しただけでは報告ではない）。"
            "本文と同じメッセージのツールからは本文が読めないため、報告を書いたメッセージでは metering.py だけを"
            "単独で（cd や && を付けずに）呼び、作業のツールは次のメッセージで呼ぶ")


def gate(data: dict) -> str | None:
    """hook から呼ぶ入口。超過のときだけ本文の書き込み遅れを待って読み直す。"""
    tp = data.get("transcript_path")
    if not tp or not Path(tp).is_file():
        return None
    why = None
    # 本文は記録にまとめて後から書き込まれ、ツールの判定より 1〜2 秒遅れることがある（2026-11-25 実測:
    # 本文の 4 秒後の Edit が 1.2 秒の読み直しで本文を読めず誤って拒否）。拒否しそうなときだけ最大 7.5 秒読み直す。
    for wait in (0.0, 0.5, 1.0, 1.5, 2.0, 2.5):
        time.sleep(wait)
        try:
            why = check(data, tail_lines(Path(tp)))
        except OSError:
            return None
        if why is None:
            return None
    return why
