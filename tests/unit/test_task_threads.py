import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from content_platform.agent_channel.channel import AgentChannel
from content_platform.agent_channel.threads import (
    create_task_thread, list_threads, raise_thread_blocker, resolve_thread,
    seed_pending_threads, standup_thread_summary, thread_participants)
from content_platform.autonomy.ceo import assign_directives, parse_ceo_directives

def ch(tmp_path): return AgentChannel(tmp_path / "c.jsonl")

def test_participants_dependency_graph(tmp_path):
    p = thread_participants("hook_agent", "Fix hook skip rate")
    assert p[0] == "hook_agent" and "scriptwriter" in p
    assert "analytics_feedback" in p  # manager + keyword

def test_thread_lifecycle(tmp_path):
    c = ch(tmp_path)
    t = create_task_thread(c, "visual_director", "Fix poster palette contrast")
    assert "palette_agent" in t["participants"]
    msgs = c.read_channel(thread_id=t["thread_id"])
    assert len(msgs) >= 2 and "auto-joined" in msgs[1]["body"]
    out = raise_thread_blocker(c, t["thread_id"], "visual_director",
                               "palette contrast 3.1 < 4.5", severity="critical")
    assert out["routed"]["escalated_ceo"]  # critical -> CEO
    r = resolve_thread(c, t["id"], "visual_director", "contrast 8.87 verified")
    assert r["verified_by"] != "visual_director"
    threads = list_threads(c)
    assert threads[0]["status"] == "done" and threads[0]["blockers"] == 1
    assert "open task thread" in standup_thread_summary(c)["markdown"]

def test_ceo_directive_creates_thread(tmp_path):
    c = ch(tmp_path)
    assigned = assign_directives(c, parse_ceo_directives(
        "@hook_agent fix opening hook by tomorrow"))
    assert assigned[0]["thread_id"] and len(assigned[0]["participants"]) >= 3

def test_seed_idempotent(tmp_path):
    c = ch(tmp_path)
    assert len(seed_pending_threads(c)) == 6
    assert seed_pending_threads(c) == []
    assert len(list_threads(c)) == 6
