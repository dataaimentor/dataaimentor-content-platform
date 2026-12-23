import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from content_platform.office import (MeetHost, allowed, call_tool, ceo_intake,
    healthcheck, org_chart, report, route_owner, self_heal, standup_turns, task_board)
from content_platform.office.voice import InterruptionQueue, standup_voice_dry_run

def test_org_and_permissions(tmp_path):
    chart = org_chart()
    assert chart["ceo"] == "ceo" and len(chart["departments"]) == 8
    assert allowed("publisher_agent", "publish_reel")
    assert not allowed("hook_agent", "publish_reel")  # least privilege
    assert allowed("ceo", "publish_reel")
    try:
        call_tool("hook_agent", "publish_reel", lambda: 1, audit_path=tmp_path/"a.jsonl")
        raise AssertionError("should deny")
    except PermissionError:
        pass
    assert json.loads((tmp_path/"a.jsonl").read_text().splitlines()[0])["allowed"] is False

def test_ceo_intake_routing_board_report(tmp_path):
    ch = tmp_path/"channel.jsonl"
    task = ceo_intake(ch, "Fix the poster thumbnail hook urgently", source="meet")
    assert task["owner"] == "visual_director" and task["meta"]["override"]
    assert route_owner("@qa_critic check copyright") == "qa_critic"
    board = task_board(ch); assert board["counts"]["open"] == 1
    assert "Office daily report" in report(ch)

def test_standup_every_agent_and_voice_dry_run(tmp_path):
    turns = standup_turns(tmp_path/"empty.jsonl")
    agents = {t["agent"] for t in turns}
    assert len(agents) >= 20  # 16 dept seats + managers (overlap deduped in set)
    q = InterruptionQueue(); q.push("hook_agent", "a"); q.push("ceo", "stop", "ceo")
    assert q.pop()["agent"] == "ceo"  # CEO interrupts first
    out = standup_voice_dry_run(turns[:3], tmp_path/"voice")
    assert out["turns"] == 3 and Path(out["script"]).exists()
    assert all(Path(m["wav"]).exists() for m in out["manifest"])

def test_meet_host_dry_run_chat_and_health(tmp_path):
    host = MeetHost(dry_run=True, out_dir=tmp_path)
    assert host.join()["dry_run"]
    host.speak("hook_agent", "Hook target: skip under 80 percent.")
    res = host.run_turns()
    assert res[0]["chat_ok"] and host.chat_log[0].startswith("[hook_agent]")
    h = healthcheck(); assert "live_voice_ready" in h and h["meet_link"].startswith("https://meet.google.com/")

def test_self_heal_rectify_then_escalate(tmp_path):
    ch = tmp_path/"c.jsonl"
    ok = self_heal(ch, "render overlap QA fail", attempt=lambda r, m: {"r": r},
                   verify=lambda r: r["r"] == 2)
    assert ok["ok"] and ok["rounds"] == 2
    bad = self_heal(ch, "publish broken", attempt=lambda r, m: 0, verify=lambda r: False)
    assert not bad["ok"] and bad["escalated"] == "ceo"
