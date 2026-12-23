import json, pathlib
from content_platform.office.channel_standup import seed_standup
from content_platform.office.org import AGENTS, MANAGERS

ROOT = pathlib.Path(__file__).resolve().parents[1]

def test_seed_all_agents_managers_idempotent(tmp_path):
    ch = tmp_path / "channel.jsonl"
    r1 = seed_standup(ch, "2026-12-24")
    r2 = seed_standup(ch, "2026-12-24")
    msgs = [json.loads(l) for l in ch.read_text().splitlines()]
    authors = {m["author"] for m in msgs}
    assert r1["added"] == 25 and r2["added"] == 0
    assert authors == set(AGENTS) - {"ceo"}  # 20 agents incl 4 managers
    assert set(MANAGERS) <= authors
    assert {m["type"] for m in msgs} >= {"standup", "task", "strategy", "decision"}
    for m in msgs:
        if m["type"] == "standup" and m["author"] != "analytics_feedback":
            assert "Blocker:" in m["body"] and "Need:" in m["body"]

def test_channel_html_roster_latest_counts():
    html = (ROOT / "dashboard/channel.html").read_text()
    for agent in AGENTS:
        assert f'"{agent}"' in html
    assert "latest first" in html and "msgs · dept" in html
    assert 'id="dept"' in html and "agents:ROSTER" in html

def test_committed_channel_has_all_authors():
    msgs = [json.loads(l) for l in
            (ROOT / "data/agent_channel/channel.jsonl").read_text().splitlines() if l.strip()]
    assert {m["author"] for m in msgs} == set(AGENTS)  # 20 agents + CEO
