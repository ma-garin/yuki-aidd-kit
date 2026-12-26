"""中間報告の強制（progress_report_gate）。拒否する場合と通す場合の両方を確かめる。"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import progress_report_gate as g  # noqa: E402

T0 = 1_800_000_000.0


def _iso(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat().replace("+00:00", "Z")


def asst(t, text):
    return json.dumps({"type": "assistant", "timestamp": _iso(t),
                       "message": {"content": [{"type": "text", "text": text}]}}, ensure_ascii=False)


def user(t, text):
    return json.dumps({"type": "user", "timestamp": _iso(t), "message": {"content": text}}, ensure_ascii=False)


EDIT = {"tool_name": "Edit", "tool_input": {}}


def test_denies_after_interval_from_estimate():
    lines = [user(T0, "直して"), asst(T0 + 5, "見積もり：10分（12:00）\n目的: …")]
    assert g.check(EDIT, lines, now=T0 + 5 + 119) is None          # 間隔 120 秒以内は通す
    assert "progress-report" in g.check(EDIT, lines, now=T0 + 5 + 121)


def test_progress_line_resets_the_clock():
    lines = [user(T0, "直して"), asst(T0 + 5, "見積もり：10分（12:00）"),
             asst(T0 + 100, f"【進捗:順調 | 経過時間：2分（{_jst(T0 + 100)}） | 終了:12:00 | タスク数:1/3】")]
    assert g.check(EDIT, lines, now=T0 + 215) is None
    assert g.check(EDIT, lines, now=T0 + 225) is not None


def test_plain_text_without_report_line_does_not_reset():
    lines = [user(T0, "直して"), asst(T0 + 5, "見積もり：10分（12:00）"), asst(T0 + 100, "読みます。")]
    assert g.check(EDIT, lines, now=T0 + 130) is not None


def test_end_line_closes_estimate_and_falls_back_to_default():
    lines = [user(T0, "直して"), asst(T0 + 5, "見積もり：10分（12:00）"),
             asst(T0 + 60, f"【見積:10分 | 実測:1分 | 開始:11:00 | 終了:{_jst(T0 + 60)} | 作業時間記録:成功】")]
    assert g.check(EDIT, lines, now=T0 + 60 + 299) is None         # 見積なしの既定 300 秒
    assert g.check(EDIT, lines, now=T0 + 60 + 301) is not None


def test_no_estimate_uses_default_from_user_prompt():
    lines = [user(T0, "調べて")]
    assert g.check(EDIT, lines, now=T0 + 299) is None
    assert g.check(EDIT, lines, now=T0 + 301) is not None


def test_new_user_prompt_resets_clock():
    lines = [asst(T0, "見積もり：10分（12:00）"), user(T0 + 500, "中間報告！")]
    assert g.check(EDIT, lines, now=T0 + 560) is None


def test_metering_only_bash_passes_even_when_overdue():
    lines = [user(T0, "直して"), asst(T0 + 5, "見積もり：10分（12:00）")]
    for cmd in ("python3 ~/.agents/skills/work-metering/scripts/metering.py mid 2",
                "AIDD_METERING_STATE=/x/m.json python3 ~/.agents/skills/work-metering/scripts/metering.py mid 2"):
        assert g.check({"tool_name": "Bash", "tool_input": {"command": cmd}}, lines, now=T0 + 999) is None
    chained = {"tool_name": "Bash", "tool_input": {"command": "python3 metering.py mid 2; pytest"}}
    assert g.check(chained, lines, now=T0 + 999) is not None


def test_long_bash_is_denied_before_it_starts():
    lines = [user(T0, "直して"), asst(T0 + 5, "見積もり：5分（12:00）")]   # 間隔 60 秒
    long_cmd = {"tool_name": "Bash", "tool_input": {"command": "pytest", "timeout": 580000}}
    assert "最大 580 秒" in g.check(long_cmd, lines, now=T0 + 10)
    short = {"tool_name": "Bash", "tool_input": {"command": "pytest", "timeout": 50000}}
    assert g.check(short, lines, now=T0 + 10) is None
    default = {"tool_name": "Bash", "tool_input": {"command": "ls"}}   # timeout 未指定は先に止めない
    assert g.check(default, lines, now=T0 + 10) is None
    assert g.check(default, lines, now=T0 + 5 + 61) is not None   # 間隔を過ぎれば未指定でも止まる


def test_sidechain_and_tool_results_are_ignored():
    side = json.dumps({"type": "assistant", "isSidechain": True, "timestamp": _iso(T0 + 200),
                       "message": {"content": [{"type": "text", "text": "【進捗:順調】"}]}}, ensure_ascii=False)
    tr = json.dumps({"type": "user", "timestamp": _iso(T0 + 200),
                     "message": {"content": [{"type": "tool_result", "content": "【進捗:順調】"}]}})
    lines = [user(T0, "直して"), asst(T0 + 5, "見積もり：10分（12:00）"), side, tr]
    assert g.check(EDIT, lines, now=T0 + 210) is not None


def test_hook_entry_emits_deny_json(tmp_path):
    import subprocess
    import time
    tp = tmp_path / "t.jsonl"
    now = time.time()
    tp.write_text("\n".join([user(now - 900, "直して"), asst(now - 890, "見積もり：10分（12:00）")]) + "\n")
    payload = json.dumps({"tool_name": "Edit", "tool_input": {}, "transcript_path": str(tp)})
    hook = Path(__file__).resolve().parents[1] / "tool-timer.py"
    out = subprocess.run([sys.executable, str(hook), "pre"], input=payload, capture_output=True, text=True,
                         env={"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"}, timeout=20)
    d = json.loads(out.stdout)
    assert d["hookSpecificOutput"]["permissionDecision"] == "deny"


def _jst(t):
    return datetime.fromtimestamp(t, timezone.utc).astimezone(g.JST).strftime("%H:%M")


def test_fabricated_clock_in_progress_line_is_denied_until_corrected():
    wrong = _jst(T0 + 100 + 180)                       # 実際より 3 分先の時刻を書いた
    lines = [user(T0, "直して"), asst(T0 + 5, "見積もり：10分（12:00）"),
             asst(T0 + 100, f"【進捗:順調 | 経過時間：2分（{wrong}） | 終了:12:00 | タスク数:1/3】")]
    assert "ずれている" in g.check(EDIT, lines, now=T0 + 110)
    right = _jst(T0 + 120)
    lines.append(asst(T0 + 120, f"【進捗:順調 | 経過時間：2分（{right}） | 終了:12:00 | タスク数:1/3】"))
    assert g.check(EDIT, lines, now=T0 + 125) is None


def test_projected_times_are_not_checked():
    lines = [user(T0, "直して"), asst(T0 + 5, "見積もり：30分（23:59）"),
             asst(T0 + 6, f"【見積：30分 | 開始:{_jst(T0 + 6)} | 終了:23:59 | タスク数：3】")]
    assert g.check(EDIT, lines, now=T0 + 10) is None


def test_wrong_end_time_is_denied():
    lines = [user(T0, "直して"), asst(T0 + 5, "見積もり：10分（12:00）"),
             asst(T0 + 60, f"【見積:10分 | 実測:1分（{_jst(T0 + 60 + 300)}） | 開始:11:00 | 終了:{_jst(T0 + 60 + 300)} | 作業時間記録:成功】")]
    assert "ずれている" in g.check(EDIT, lines, now=T0 + 70)


def test_overdue_message_tells_to_call_metering_alone():
    # 本文と同じメッセージのツールからは本文が読めない（記録への書き込みが判定の後）。手順を拒否文で示す
    lines = [user(T0, "続けて")]
    why = g.check(EDIT, lines, now=T0 + 999)
    assert "metering.py だけを" in why and "次のメッセージ" in why


def tool_result(t, text):
    return json.dumps({"type": "user", "timestamp": _iso(t),
                       "message": {"content": [{"type": "tool_result", "content": text}]}}, ensure_ascii=False)


def test_metering_output_resets_clock_when_text_is_missing_from_transcript():
    # 記録に本文が残らなくても、metering の【進捗】を取った時刻から間隔を数える
    lines = [asst(T0, "見積もり：10分（00:10）"), tool_result(T0 + 100, "【進捗:順調 | 経過時間：2分（00:02） | 終了:00:10 | タスク数:1/3】")]
    assert g.check(EDIT, lines, now=T0 + 100 + 119) is None
    assert g.check(EDIT, lines, now=T0 + 100 + 121) is not None


def test_ordinary_tool_result_does_not_reset_clock():
    lines = [asst(T0, "見積もり：10分（00:10）"), tool_result(T0 + 100, "PASS=10 / FAIL=0 【進捗:順調】は行頭ではない")]
    assert g.check(EDIT, lines, now=T0 + 121) is not None


def test_slash_command_counts_as_user_prompt():
    lines = [asst(T0, "見積もり：10分（00:10）"), user(T0 + 500, "<command-name>/goal</command-name>")]
    assert g.check(EDIT, lines, now=T0 + 500 + 119) is None


def test_reestimate_and_end_are_read_from_metering_output():
    # 本文の再見積が記録に残らなくても、metering reest の出力で間隔が広がり、end の出力で見積が終わる
    lines = [asst(T0, "見積もり：5分（00:05）"), tool_result(T0 + 50, "【見積：20分 | 開始:00:00 | 終了:00:20 | タスク数：3】")]
    assert g.check(EDIT, lines, now=T0 + 50 + 239) is None
    assert g.check(EDIT, lines, now=T0 + 50 + 241) is not None
    ended = lines + [tool_result(T0 + 60, "【見積:5分 | 実測:1分（00:01） | 開始:00:00 | 終了:00:01 | 作業時間記録:成功】")]
    assert g.check(EDIT, ended, now=T0 + 60 + 299) is None
    assert g.check(EDIT, ended, now=T0 + 60 + 301) is not None
    reest = {"tool_name": "Bash", "tool_input": {"command": "python3 ~/.agents/skills/work-metering/scripts/metering.py reest 20"}}
    assert g.check(reest, lines, now=T0 + 9999) is None


def test_clock_error_is_cleared_by_metering_output():
    # 訂正の本文が記録に残らなくても、metering を実行すれば解除される（止まり続けない）
    wrong = _jst(T0 + 100 + 420)
    lines = [user(T0, "直して"), asst(T0 + 5, "見積もり：10分（12:00）"),
             asst(T0 + 100, f"【進捗:順調 | 経過時間：2分（{wrong}） | 終了:12:00 | タスク数:1/3】")]
    assert "ずれている" in g.check(EDIT, lines, now=T0 + 110)
    lines.append(user(T0 + 115, "続けて"))   # 次の発言だけでは解除しない
    assert "ずれている" in g.check(EDIT, lines, now=T0 + 118)
    lines.append(tool_result(T0 + 120, "【進捗:順調 | 経過時間：2分（00:02） | 終了:00:10 | タスク数:1/3】"))
    assert g.check(EDIT, lines, now=T0 + 125) is None


def _post(tmp_path, response):
    import subprocess
    hook = Path(__file__).resolve().parents[1] / "tool-timer.py"
    out = subprocess.run([sys.executable, str(hook), "post"], capture_output=True, text=True, timeout=20,
                         input=json.dumps({"tool_name": "Bash", "tool_use_id": "x", "tool_response": response}),
                         env={"HOME": str(tmp_path), "PATH": "/usr/bin:/bin", "AIDD_TOOL_TIME": str(tmp_path / "t.json")})
    return out.stdout


def test_hook_shows_metering_line_on_users_screen(tmp_path):
    # 作業途中の本文は要約されて届かないので、hook が画面へ直接出す
    mid = "【進捗:順調 | 経過時間：2分（00:02） | 終了:00:10 | タスク数:1/3】"
    assert json.loads(_post(tmp_path, {"stdout": "ok\n" + mid}))["systemMessage"] == mid
    assert _post(tmp_path, {"stdout": "PASS=10 / FAIL=0"}) == ""


def test_failed_tool_result_is_not_counted_as_report():
    # 失敗したツールの出力は画面に出ないので、報告に数えない
    e = json.loads(tool_result(T0 + 100, "【進捗:順調 | 経過時間：2分（00:02） | 終了:00:10 | タスク数:1/3】"))
    e["message"]["content"][0]["is_error"] = True
    lines = [asst(T0, "見積もり：10分（00:10）"), json.dumps(e, ensure_ascii=False)]
    assert g.check(EDIT, lines, now=T0 + 121) is not None
