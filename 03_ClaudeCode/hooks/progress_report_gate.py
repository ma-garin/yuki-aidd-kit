"""中間報告が途切れたら、進捗行を自分で作って利用者の画面へ出す。作業は止めない。

経緯: 2026-11-24〜12-26 は「報告が無ければ次のツールを deny」だった。止めても報告は画面に出ず
  （作業途中の本文は Claude Code が要約に変え、【進捗:】行が消える）、例外を足して無報告のまま通っていた。
  2026-12-26 利用者「作業を止めさせなくても良いが自浄作用が働かないことが許せない。一番許せないのは報告がないこと。例外なんて認めない」
  → 仕組みが自分で補う。

呼ばれる所（どちらも auto_line を呼ぶ。二重に出さないよう、最後に出した時刻をロック付きで共有する）:
  - tool-timer.py pre（全ツールの PreToolUse）→ systemMessage
  - mod「progress-report」のタイマー（長いコマンド・委譲待ち・長い思考の最中）→ 会話欄の 1 行
判定（会話の記録だけを見る）:
  - 進行中の見積 = 最後の「見積もり：N分」「【見積：N分」。終了行（「実測:」を含む【…】）で終わる。
  - 間隔 = 見積 N 分 × 60 ÷ 5 秒（下限 30 秒）。進行中の見積が無いときは 300 秒。
  - 基準時刻 = 最後の報告（本文・metering の出力・自動の行）と利用者の最後の発言の遅い方。
  - 報告に書いた時刻が実際とずれていたら、間隔を待たずに正しい行を出す。
行は metering.py mid の出力。計測が始まっていない・metering が動かないときも、経過時間だけの行を必ず出す。
"""
from __future__ import annotations

import fcntl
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
LEAD = 10.0   # タイマーは 10 秒ごと。間隔「以内」に出すため、その分だけ早めに出す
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
    「【進捗:…】」本文が記録に無く、思考とツール呼び出しだけが残った）。報告に貼る行を metering で取った時刻も報告として数える。"""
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
    """{est: 進行中の見積分 or None, last: 基準時刻 or None, clock: 最後の報告の時刻の誤り or None,
    prompt: 利用者の最後の発言 or None}"""
    prompt: float | None = None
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
        last = last or ts   # 末尾だけ読んで発言も報告も無いときは、読めた最初の時刻から数える
        if _is_prompt(e):
            last = prompt = max(last, ts)
            continue
        out = _metering_report(e)
        if out:
            last = max(last or 0.0, ts)
            clock = None   # 正しい時刻の行が画面に出たので、誤りは解消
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
    return {"est": est, "last": last, "clock": clock, "prompt": prompt}


def interval_of(est: float | None) -> float:
    return DEFAULT_INTERVAL if est is None else max(est * 60 / 5, MIN_INTERVAL)


def overdue(s: dict, now: float, shown: float = 0.0, lead: float = 0.0) -> bool:
    """いま報告を出すべきか。s は scan の結果、shown は自動の行を最後に出した時刻。"""
    if s["last"] is None:
        return False
    if s["clock"] and shown < s["last"]:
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
    since = s["prompt"] or s["last"] or now
    return (f"【進捗:作業中 | 経過時間：{(now - since) / 60:.0f}分（{datetime.fromtimestamp(now, JST):%H:%M}） | "
            "終了:未計測 | タスク数:未計測】")


def auto_line(data: dict) -> str:
    """報告が途切れていれば、画面に出す行を返す。まだなら空。"""
    cmd = str((data.get("tool_input") or {}).get("command", "")).strip()
    if data.get("tool_name") == "Bash" and METERING_ONLY.fullmatch(cmd):
        return ""   # この直後に metering 自身の行が画面に出る
    tp = Path(str(data.get("transcript_path") or ""))
    if not tp.is_file():
        return ""
    state = Path.home() / ".claude" / f"progress-auto-{tp.stem}"
    state.parent.mkdir(parents=True, exist_ok=True)
    with state.open("a+", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)   # 並列のツールとタイマーが同時に来ても 1 行だけ出す
        f.seek(0)
        try:
            shown = float(f.read() or 0)
        except ValueError:
            shown = 0.0
        now, s = time.time(), scan(tail_lines(tp))
        if not overdue(s, now, shown, LEAD):
            return ""
        line = progress_line(tp, s, now)
        f.seek(0)
        f.truncate()
        f.write(str(now))
    return line


if __name__ == "__main__":   # mod のタイマーから: 標準入力に {"transcript_path": …}
    out = auto_line(json.load(sys.stdin))
    if out:
        print(out)
