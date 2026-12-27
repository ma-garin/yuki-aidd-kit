"""中間報告の自動補完（progress_report_gate）。出す場合と出さない場合の両方を確かめる。"""
import json
import os
import subprocess
import sys
import time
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



def test_overdue_after_interval_from_estimate():
    lines = [user(T0, "直して"), asst(T0 + 5, "見積もり：10分（12:00）\n目的: …")]
    assert not g.overdue(g.scan(lines), T0 + 119)              # 発言から間隔 120 秒以内は出さない
    assert g.overdue(g.scan(lines), T0 + 121)


def test_line_in_text_or_hook_record_is_not_a_report():
    # 2026-12-27 の事故の再発防止: 本文・ツール出力・hook の記録のどれに行があっても、画面に見えた証拠にならない
    mid = f"【進捗:順調 | 経過時間：2分（{_jst(T0 + 100)}） | 終了:12:00 | タスク数:1/3】"
    lines = [user(T0, "直して"), asst(T0 + 5, "見積もり：10分（12:00）"), asst(T0 + 100, mid), *metering(T0 + 100, mid)]
    assert not g.overdue(g.scan(lines), T0 + 119)
    assert g.overdue(g.scan(lines), T0 + 121)
    assert not g.overdue(g.scan(lines), T0 + 121, shown=T0 + 110)   # 自分で出した行だけを数える


def test_plain_text_without_report_line_does_not_reset():
    lines = [user(T0, "直して"), asst(T0 + 5, "見積もり：10分（12:00）"), asst(T0 + 100, "読みます。")]
    assert g.overdue(g.scan(lines), T0 + 130)


def test_end_line_closes_estimate_and_falls_back_to_default():
    lines = [user(T0, "直して"), asst(T0 + 5, "見積もり：10分（12:00）"),
             asst(T0 + 60, f"【見積:10分 | 実測:1分 | 開始:11:00 | 終了:{_jst(T0 + 60)} | 作業時間記録:成功】")]
    assert not g.overdue(g.scan(lines), T0 + 299)         # 見積なしの既定 300 秒
    assert g.overdue(g.scan(lines), T0 + 301)


def test_no_estimate_uses_default_from_user_prompt():
    lines = [user(T0, "調べて")]
    assert not g.overdue(g.scan(lines), T0 + 299)
    assert g.overdue(g.scan(lines), T0 + 301)


def test_new_user_prompt_resets_clock():
    lines = [asst(T0, "見積もり：10分（12:00）"), user(T0 + 500, "中間報告！")]
    assert not g.overdue(g.scan(lines), T0 + 560)


def test_sidechain_and_tool_results_are_ignored():
    side = json.dumps({"type": "assistant", "isSidechain": True, "timestamp": _iso(T0 + 200),
                       "message": {"content": [{"type": "text", "text": "【進捗:順調】"}]}}, ensure_ascii=False)
    tr = json.dumps({"type": "user", "timestamp": _iso(T0 + 200),
                     "message": {"content": [{"type": "tool_result", "content": "【進捗:順調】"}]}})
    lines = [user(T0, "直して"), asst(T0 + 5, "見積もり：10分（12:00）"), side, tr]
    assert g.overdue(g.scan(lines), T0 + 210)


def _jst(t):
    return datetime.fromtimestamp(t, timezone.utc).astimezone(g.JST).strftime("%H:%M")


def test_fabricated_clock_in_progress_line_is_denied_until_corrected():
    wrong = _jst(T0 + 100 + 180)                       # 実際より 3 分先の時刻を書いた
    lines = [user(T0, "直して"), asst(T0 + 5, "見積もり：10分（12:00）"),
             asst(T0 + 100, f"【進捗:順調 | 経過時間：2分（{wrong}） | 終了:12:00 | タスク数:1/3】")]
    assert g.overdue(g.scan(lines), T0 + 105)
    right = _jst(T0 + 110)
    lines.append(asst(T0 + 110, f"【進捗:順調 | 経過時間：2分（{right}） | 終了:12:00 | タスク数:1/3】"))
    assert not g.overdue(g.scan(lines), T0 + 115)


def test_projected_times_are_not_checked():
    lines = [user(T0, "直して"), asst(T0 + 5, "見積もり：30分（23:59）"),
             asst(T0 + 6, f"【見積：30分 | 開始:{_jst(T0 + 6)} | 終了:23:59 | タスク数：3】")]
    assert not g.overdue(g.scan(lines), T0 + 10)


def test_wrong_end_time_is_denied():
    lines = [user(T0, "直して"), asst(T0 + 5, "見積もり：10分（12:00）"),
             asst(T0 + 60, f"【見積:10分 | 実測:1分（{_jst(T0 + 60 + 300)}） | 開始:11:00 | 終了:{_jst(T0 + 60 + 300)} | 作業時間記録:成功】")]
    assert g.overdue(g.scan(lines), T0 + 70)


def tool_result(t, text):
    return json.dumps({"type": "user", "timestamp": _iso(t),
                       "message": {"content": [{"type": "tool_result", "content": text}]}}, ensure_ascii=False)


def shown(t, text):
    return json.dumps({"type": "attachment", "timestamp": _iso(t),
                       "attachment": {"type": "hook_system_message", "hookName": "PostToolUse:Bash", "content": text}}, ensure_ascii=False)


def metering(t, text):
    """実際の記録と同じ 2 行: ツールの出力と、hook が画面に出した記録。"""
    return [tool_result(t, text), shown(t, text)]


def test_ordinary_tool_result_does_not_reset_clock():
    lines = [asst(T0, "見積もり：10分（00:10）"), tool_result(T0 + 100, "PASS=10 / FAIL=0 【進捗:順調】は行頭ではない")]
    assert g.overdue(g.scan(lines), T0 + 121)


def test_slash_command_counts_as_user_prompt():
    lines = [asst(T0, "見積もり：10分（00:10）"), user(T0 + 500, "<command-name>/goal</command-name>")]
    assert not g.overdue(g.scan(lines), T0 + 500 + 119)


def test_reestimate_and_end_are_read_from_metering_output():
    # 本文の再見積が記録に残らなくても、metering reest の出力で間隔が広がり、end の出力で見積が終わる
    lines = [asst(T0, "見積もり：5分（00:05）"), *metering(T0 + 50, "【見積：20分 | 開始:00:00 | 終了:00:20 | タスク数：3】")]
    assert not g.overdue(g.scan(lines), T0 + 239)
    assert g.overdue(g.scan(lines), T0 + 241)
    ended = lines + [*metering(T0 + 60, "【見積:5分 | 実測:1分（00:01） | 開始:00:00 | 終了:00:01 | 作業時間記録:成功】")]
    assert not g.overdue(g.scan(ended), T0 + 299)
    assert g.overdue(g.scan(ended), T0 + 301)


def test_clock_error_is_cleared_by_shown_line():
    # 時刻を間違えた報告は、正しい行を画面に出すまで直し続ける。次の発言だけでは解除しない
    wrong = _jst(T0 + 100 + 420)
    lines = [user(T0, "直して"), asst(T0 + 5, "見積もり：10分（12:00）"),
             asst(T0 + 100, f"【進捗:順調 | 経過時間：2分（{wrong}） | 終了:12:00 | タスク数:1/3】"), user(T0 + 115, "続けて")]
    assert g.overdue(g.scan(lines), T0 + 118)
    assert not g.overdue(g.scan(lines), T0 + 125, shown=T0 + 120)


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
    assert g.overdue(g.scan(lines), T0 + 121)


def _pre(tmp_path, tp, tool="Edit", **tool_input):
    import subprocess
    hook = Path(__file__).resolve().parents[1] / "tool-timer.py"
    out = subprocess.run([sys.executable, str(hook), "pre"], capture_output=True, text=True, timeout=20,
                         input=json.dumps({"tool_name": tool, "tool_input": tool_input, "tool_use_id": "x", "transcript_path": str(tp)}),
                         env={"HOME": str(tmp_path), "PATH": "/usr/bin:/bin", "AIDD_TOOL_TIME": str(tmp_path / "t.json")})
    return out.stdout


def _overdue_transcript(tmp_path):
    import time
    tp, now = tmp_path / "s1.jsonl", time.time()
    tp.write_text("\n".join([user(now - 900, "直して"), asst(now - 890, "見積もり：10分（12:00）")]) + "\n")
    return tp


def test_overdue_tool_reports_by_itself_and_is_held(tmp_path):
    # 計測が無い会話でも経過時間の行を出し、本文の報告までツールを始めさせない。出した直後は行を重ねて出さない
    tp = _overdue_transcript(tmp_path)
    d = json.loads(_pre(tmp_path, tp))
    assert d["systemMessage"].startswith("【進捗:作業中 | 経過時間：15分（") and d["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert " | 見積時間：10分 | 終了:" in d["systemMessage"]   # 2026-12-27 利用者「１行常に出すなら見積もり時間もだせ」
    again = json.loads(_pre(tmp_path, tp))
    assert "systemMessage" not in again and again["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_long_command_runs_after_report(tmp_path):
    tp = _overdue_transcript(tmp_path)
    with open(tp, "a", encoding="utf-8") as f:
        f.write("\n" + tool_result(time.time(), "【進捗:順調 | 経過時間：15分】"))
        f.write("\n" + asst(time.time(), "【進捗:順調 | 経過時間：15分】"))
    assert "deny" not in _pre(tmp_path, tp, tool="Bash", command="pytest", timeout=580000)
    assert json.loads((tmp_path / "t.json").read_text())["inflight"]   # 所要時間の記録まで進む


def test_timer_and_parallel_tools_report_once(tmp_path):
    import subprocess
    tp, gate = _overdue_transcript(tmp_path), Path(__file__).resolve().parents[1] / "progress_report_gate.py"
    ps = [subprocess.Popen([sys.executable, str(gate)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                           env={"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"}) for _ in range(5)]
    outs = [p.communicate(json.dumps({"transcript_path": str(tp)}), timeout=20)[0] for p in ps]
    assert len([o for o in outs if o.startswith("【進捗:")]) == 1


def test_transcript_without_prompt_or_report_still_reports():
    # 長い会話で末尾に発言も報告も無いときも、読めた最初の時刻から数える
    lines = [asst(T0, "調べます"), asst(T0 + 200, "続けます")]
    assert g.overdue(g.scan(lines), T0 + 301)


def test_wrong_clock_is_corrected_once():
    s = {"est": 10.0, "last": T0, "clock": "ずれている", "clock_at": T0, "prompt": None}
    assert g.overdue(s, T0 + 1) and not g.overdue(s, T0 + 3, shown=T0 + 2)


def _installed(tmp_path):
    """導入先と同じ並びを仮のホームに作り、控えを取る。"""
    import shutil
    import subprocess
    src, base = Path(__file__).resolve().parents[1], tmp_path / ".claude"
    (base / "hooks").mkdir(parents=True)
    for n in ("progress_report_gate.py", "tool-timer.py"):
        shutil.copy(src / n, base / "hooks" / n)
    mod = base / "skills/progress-report/hooks"
    mod.mkdir(parents=True)
    (mod / "hooks.json").write_text("{}")
    (mod / "register.ts").write_text("x")
    (base / "settings.json").write_text(" ".join(g.WIRED))
    home = {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"}
    subprocess.run([sys.executable, str(base / "hooks/progress_report_gate.py"), "pin"], env=home, check=True, timeout=20)

    def prompt():
        return subprocess.run([sys.executable, str(base / "hooks/tool-timer.py"), "reset"], input='{"prompt": "直して"}',
                              capture_output=True, text=True, env=home, timeout=20).stdout
    return base, prompt


def test_local_only_change_is_shown_on_every_prompt(tmp_path):
    base, prompt = _installed(tmp_path)
    assert prompt() == ""
    gate = base / "hooks/progress_report_gate.py"
    gate.write_text(gate.read_text() + "# 導入先だけの変更\n")
    for _ in range(2):
        assert "hooks/progress_report_gate.py" in json.loads(prompt())["systemMessage"]


def test_missing_wiring_mod_or_pin_is_shown(tmp_path):
    base, prompt = _installed(tmp_path)
    (base / "settings.json").write_text("tool-timer.py pre tool-timer.py reset")
    assert "配線なし tool-timer.py post" in json.loads(prompt())["systemMessage"]
    (base / "settings.json").write_text(" ".join(g.WIRED))
    (base / "skills/progress-report/hooks/register.ts").unlink()
    assert "register.ts" in json.loads(prompt())["systemMessage"]
    (base / "progress-report.pin").unlink()
    assert "控え" in json.loads(prompt())["systemMessage"]


def test_dead_timer_is_shown_and_live_timer_is_not(tmp_path):
    tp = _overdue_transcript(tmp_path)
    assert "タイマーがこの会話で動いていない" in json.loads(_pre(tmp_path, tp))["systemMessage"]
    (tmp_path / ".claude" / "progress-pre-s1").write_text("")
    (tmp_path / ".claude" / "progress-timer-s1").touch()
    assert "タイマー" not in json.loads(_pre(tmp_path, tp))["systemMessage"]


def _band(tmp_path, tp):
    import subprocess
    gate = Path(__file__).resolve().parents[1] / "progress_report_gate.py"
    out = subprocess.run([sys.executable, str(gate), "band"], input=json.dumps({"transcript_path": str(tp)}), check=True,
                         capture_output=True, text=True, timeout=20, env={"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"})
    return json.loads(out.stdout)


def test_band_always_has_a_line_and_hook_does_not_silence_it(tmp_path):
    # 2026-12-27 の事故の再発防止: 見えない経路（hook）が先に出しても、見える経路は自分の間隔で出す
    tp = _overdue_transcript(tmp_path)
    assert _pre(tmp_path, tp)
    first, second = _band(tmp_path, tp), _band(tmp_path, tp)
    assert first["log"] and not second["log"]
    assert first["line"].startswith("【進捗:") and second["line"].startswith("【進捗:")


def test_dead_timer_is_shown_on_next_prompt(tmp_path):
    import subprocess
    tp = _overdue_transcript(tmp_path)
    _pre(tmp_path, tp)   # hook は動いたがタイマーは一度も来ていない
    hook = Path(__file__).resolve().parents[1] / "tool-timer.py"
    out = subprocess.run([sys.executable, str(hook), "reset"], capture_output=True, text=True, timeout=20,
                         input=json.dumps({"prompt": "続けて", "transcript_path": str(tp)}),
                         env={"HOME": str(tmp_path), "PATH": "/usr/bin:/bin", "AIDD_TOOL_TIME": str(tmp_path / "t.json")}).stdout
    assert "タイマーがこの会話で動いていない" in json.loads(out)["systemMessage"]


def test_estimate_written_only_in_text_survives_scrolling_out_until_end_line(tmp_path):
    # 本文だけの見積（10 分 → 120 秒）が読む範囲の外へ流れても 300 秒に戻らない。終了行で戻る
    import time
    tp, now = tmp_path / "s1.jsonl", time.time()
    auto = tmp_path / ".claude" / "progress-auto-s1"
    head = user(now - 900, "直して")

    def due(*rows, ago=200):
        tp.write_text("\n".join([head, *rows]) + "\n")
        auto.parent.mkdir(exist_ok=True)
        auto.write_text(str(now - ago))
        return _band(tmp_path, tp)["log"]

    assert due(asst(now - 890, "見積もり：10分（12:00）"))
    assert due()   # 見積の行が流れた後
    assert not due(asst(now - 100, "【見積:10分 | 実測:9分 | 開始:12:00 | 終了:12:09 | 作業時間記録:成功】"), ago=50)
    assert not due()   # 終了行も流れた後は既定の 300 秒


def test_author_is_told_to_report_before_interval_runs_out(tmp_path, monkeypatch):
    # 2026-12-27: 自動の行が出ていても、本文の報告が途切れれば担当に書く行を渡す。委譲先には渡さない
    monkeypatch.setattr(g.Path, "home", lambda: tmp_path)
    (tmp_path / ".claude").mkdir()
    tp, now = tmp_path / "s.jsonl", time.time()
    lines = [user(now - 200, "直して"), asst(now - 199, "見積もり：10分（12:00）"), tool_result(now - 198, "【進捗:順調 | 経過時間：2分】")]
    tp.write_text("\n".join([*lines, asst(now - 70, "【進捗:順調 | 経過時間：2分】")]), encoding="utf-8")
    told = g.nudge({"transcript_path": str(tp)})
    assert "上限 120 秒" in told and "\n【進捗:" in told
    assert g.nudge({"transcript_path": str(tp), "agent_id": "a1"}) == ""
    tp.write_text("\n".join([*lines, asst(now - 50, "【進捗:順調 | 経過時間：2分】")]), encoding="utf-8")
    assert g.nudge({"transcript_path": str(tp)}) == ""


def _log(tmp_path, monkeypatch, *lines):
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / ".claude").mkdir(exist_ok=True)
    tp = tmp_path / "hold.jsonl"
    issued = tool_result(time.time() - 89, "【進捗:順調 | 経過時間：2分】")   # 計測が出した行
    tp.write_text("\n".join([lines[0], issued, *lines[1:]]), encoding="utf-8")
    return {"transcript_path": str(tp)}


def test_hold_until_line_is_written_in_text(tmp_path, monkeypatch):
    # 2026-12-27 利用者「私は絶対を求める」: 本文に報告が無いまま次のツールへ進ませない
    now = time.time()
    lines = [user(now - 90, "直して"), asst(now - 89, "見積もり：10分（12:00）")]
    said = g.hold(_log(tmp_path, monkeypatch, *lines), wait=0)
    assert "上限 120 秒" in said and "\n【進捗:" in said
    assert g.hold(_log(tmp_path, monkeypatch, *lines, asst(now - 1, "【進捗:順調 | 経過時間：2分】")), wait=0) == ""


def test_hold_starts_at_two_thirds_and_skips_subagents(tmp_path, monkeypatch):
    now = time.time()
    early = _log(tmp_path, monkeypatch, user(now - 70, "直して"), asst(now - 69, "見積もり：10分（12:00）"))
    assert g.hold(early, wait=0) == ""
    late = _log(tmp_path, monkeypatch, user(now - 90, "直して"), asst(now - 89, "見積もり：10分（12:00）"))
    assert g.hold({**late, "agent_id": "a1"}, wait=0) == ""


def test_hold_does_not_count_summarized_or_plain_text(tmp_path, monkeypatch):
    now = time.time()
    thought = json.dumps({"type": "assistant", "timestamp": _iso(now - 2), "message": {
        "content": [{"type": "thinking", "thinking": "【進捗:順調 | 経過時間：2分】"}]}}, ensure_ascii=False)
    lines = [user(now - 90, "直して"), asst(now - 89, "見積もり：10分（12:00）"), thought, asst(now - 1, "読みます。")]
    assert g.hold(_log(tmp_path, monkeypatch, *lines), wait=0)


def test_hold_waits_for_line_recorded_late(tmp_path, monkeypatch):
    now = time.time()
    data = _log(tmp_path, monkeypatch, user(now - 90, "直して"), asst(now - 89, "見積もり：10分（12:00）"))

    def late(_):
        with open(data["transcript_path"], "a", encoding="utf-8") as f:
            f.write("\n" + asst(time.time(), "【進捗:順調 | 経過時間：2分】"))
    monkeypatch.setattr(g.time, "sleep", late)
    assert g.hold(data) == ""


def test_said_mark_counts_only_until_recorded(tmp_path, monkeypatch):
    # 記録が遅れている間は画面に流れた印で通し、猶予を過ぎても記録に無ければ（要約に変わった）止める
    now = time.time()
    data = _log(tmp_path, monkeypatch, user(now - 90, "直して"), asst(now - 89, "見積もり：10分（12:00）"))
    r = subprocess.run([sys.executable, g.__file__, "said"], input=json.dumps(data), capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert g.hold(data, wait=0) == ""
    old = now - g.SAID_FOR - 1
    os.utime(tmp_path / ".claude" / "progress-said-hold", (old, old))
    assert g.hold(data, wait=0)


def test_guessed_line_is_not_counted_as_report(tmp_path, monkeypatch):
    # 2026-12-27: 担当が時刻を推測して書いた 3 本が、どれも報告に数えられた。計測が出した行の写しだけを数える
    now = time.time()
    head = [user(now - 90, "直して"), asst(now - 89, "見積もり：10分（12:00）")]
    line = "【進捗:順調 | 経過時間：{}分（{}） | 見積時間：10分 | 終了:12:00 | タスク数:1/3】"
    guessed, ahead, real = line.format(3, _jst(now)), line.format(4, _jst(now + 180)), line.format(1, _jst(now))
    assert g.hold(_log(tmp_path, monkeypatch, *head, asst(now - 1, guessed)), wait=0)
    assert g.hold(_log(tmp_path, monkeypatch, *head, tool_result(now - 2, ahead), asst(now - 1, ahead)), wait=0)
    assert g.hold(_log(tmp_path, monkeypatch, *head, shown(now - 2, real), asst(now - 1, real)), wait=0) == ""


def test_auto_line_does_not_add_time_of_previous_work(tmp_path, monkeypatch):
    # 2026-12-27: 終えたばかりの作業の 21 分が、次の作業の経過時間として画面に出た
    monkeypatch.setattr(g.Path, "home", lambda: tmp_path)
    lines = [user(T0, "直して"), asst(T0 + 1, "見積もり：40分（12:00）"),
             asst(T0 + 1246, "【見積:40分 | 実測:21分 | 開始:12:00 | 終了:12:21 | 作業時間記録:成功】")]
    assert "経過時間：0分" in g.progress_line(tmp_path / "s.jsonl", g.scan(lines), T0 + 1260)
    lines.append(asst(T0 + 1300, "見積もり：30分（12:51）"))
    assert "経過時間：2分" in g.progress_line(tmp_path / "s.jsonl", g.scan(lines), T0 + 1420)


def test_cap_ends_before_limit(tmp_path, monkeypatch):
    now = time.time()
    data = _log(tmp_path, monkeypatch, user(now - 70, "直して"), asst(now - 69, "見積もり：10分（12:00）"))
    assert 23_000 <= g.cap_ms(data) <= 25_000   # 120 − 70 − 25 秒


def test_pre_hook_denies_the_tool(tmp_path):
    now = time.time()
    tp = tmp_path / "s.jsonl"
    tp.write_text("\n".join([user(now - 90, "直して"), asst(now - 89, "見積もり：10分（12:00）")]), encoding="utf-8")
    timer = Path(__file__).resolve().parents[1] / "tool-timer.py"
    env = {**os.environ, "HOME": str(tmp_path), "AIDD_TOOL_TIME": str(tmp_path / "t.json")}
    r = subprocess.run([sys.executable, str(timer), "pre"], input=json.dumps({"transcript_path": str(tp), "tool_name": "Bash"}),
                       capture_output=True, text=True, env=env)
    out = json.loads(r.stdout)["hookSpecificOutput"]
    assert out["permissionDecision"] == "deny" and "【進捗:" in out["permissionDecisionReason"]
