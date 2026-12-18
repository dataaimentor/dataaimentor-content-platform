"""Departments: 2 agents/department (maker+critic) + monitors = 20 core,
MCP blackboard collaboration, pair consensus, skills on every agent."""
from __future__ import annotations

import json
from pathlib import Path

from content_platform.agents.departments import (
    DEPARTMENTS, MONITORS, Blackboard, consensus_for, seat_of,
)
from content_platform.agents.motion_studio import MotionStudio
from content_platform.agents.registry import AGENTS
from content_platform.integrations.mcp_skill_server import call_tool

ROOT = Path(__file__).resolve().parents[2]


def test_eight_departments_two_agents_each_plus_monitors_is_20():
    assert list(DEPARTMENTS) == ["research", "script", "design", "editing",
                                 "voice", "caption_pdf", "qa", "ops"]
    pair_ids = [s[r] for s in DEPARTMENTS.values() for r in ("maker", "critic")]
    assert len(pair_ids) == len(set(pair_ids)) == 16
    assert len(MONITORS) == 4
    assert set(pair_ids) | set(MONITORS) == {a.id for a in AGENTS}
    assert not set(pair_ids) & set(MONITORS)
    for dept, seats in DEPARTMENTS.items():
        assert seats["monitor"] in MONITORS
        assert dept in MONITORS[seats["monitor"]]["oversees"]
    for agent in AGENTS:
        seat = seat_of(agent.id)
        assert agent.department == seat["department"]
        assert agent.pair_role in ("maker", "critic", "monitor")


def test_every_agent_carries_registered_skills():
    registry = json.loads((ROOT / "skills/registry.json").read_text())
    known = {s["id"] for s in registry["skills"]}
    assert {"sticker-packs", "department-collaboration"} <= known
    for agent in AGENTS:
        assert agent.skill in agent.skills
        assert "department-collaboration" in agent.skills
        assert set(agent.skills) <= known, (agent.id, agent.skills)
    design = next(a for a in AGENTS if a.id == "uniqueness_agent")
    assert "sticker-packs" in design.skills
    for lst in registry["archetype_skills"].values():
        assert "sticker-packs" in lst
        assert "department-collaboration" in lst


def test_pair_consensus_and_monitor_arbitration():
    board = Blackboard()
    assert consensus_for("design", board.messages)["status"] == "awaiting_pair"
    board.post("visual_director", "report", "manual format")
    board.post("uniqueness_agent", "report", "combo ok", warnings=1)
    status = board.department_status()["design"]
    assert status["status"] == "agreed_with_warnings"
    board2 = Blackboard()
    board2.post("storyboard_agent", "report", "recipes")
    board2.post("motion_agent", "report", "hold too long", blockers=1)
    status = board2.department_status()["editing"]
    assert status["status"] == "monitor_override_publish"
    assert status["monitor"] == "palette_agent"


def test_mcp_blackboard_tools():
    out = call_tool("list_departments", {})
    assert len(out["departments"]) == 8 and len(out["agents"]) == 20
    assert all(a["skills"] for a in out["agents"])
    skills = call_tool("list_skills", {})["skills"]
    assert "sticker-packs" in {s["id"] for s in skills}
    call_tool("blackboard_post", {"agent": "hook_agent", "summary": "hook v1"})
    call_tool("blackboard_post", {"agent": "scriptwriter", "summary": "ok"})
    msgs = call_tool("blackboard_read", {"department": "script"})["messages"]
    assert {m["agent"] for m in msgs} >= {"hook_agent", "scriptwriter"}
    consensus = call_tool("pair_consensus", {"department": "script"})
    assert consensus["status"] in ("agreed", "agreed_with_warnings")
    assert call_tool("pair_consensus", {"department": "nope"})["error"]


def test_motion_studio_audit_has_departments_and_blackboard():
    spec = {"topic": "Kafka lag", "archetype": "motion_tutorial",
            "scenes": [{"scene_type": t, "headline": "H", "narration": "n",
                        "duration_sec": 3, "keyword": "KAFKA"}
                       for t in ("hook", "promise", "mechanism", "cta")]}
    out = MotionStudio().run(spec, {})
    ms = out["motion_studio"]
    assert len(ms["agent_audit"]) == 20
    assert len(ms["departments"]) == 8 and len(ms["monitors"]) == 4
    assert set(ms["department_consensus"]) == set(DEPARTMENTS)
    assert len(ms["blackboard"]["messages"]) == 20
    for entry in ms["agent_audit"]:
        assert entry["department"] and entry["pair_role"] and entry["skills"]
    assert out["uniqueness"]["sticker_pack"]
