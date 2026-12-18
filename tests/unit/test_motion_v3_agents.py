"""Motion v3: Remotion props, MotionStudio agents, MCP registry, topic bank."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from content_platform.agents.motion_studio import (
    ARCHETYPES,
    CaptionCtaAgent,
    ClaimQaAgent,
    ExpiryAgent,
    MotionStudio,
    OpportunityVerificationAgent,
)
from content_platform.core.state_manager import StateManager
from content_platform.generators.reel_generator import ReelGenerator
from content_platform.integrations.mcp_client import McpError, McpRegistry
from content_platform.renderers.remotion_renderer import build_props
from tests.unit.test_motion_reel import BRIEF

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture()
def spec(tmp_path):
    state = StateManager(data_dir=tmp_path / "data", schemas_dir=ROOT / "schemas")
    return ReelGenerator(state).generate(
        "cnt-v3", BRIEF, {"hook": "Spark OOM? More memory won't fix it."},
        keyword="SPARKOOM", motion_mode=True)


def test_remotion_props_shape(spec):
    durations = [s["duration_sec"] for s in spec["scenes"]]
    props = build_props(spec, durations)
    assert props["handle"] == "@dataaimentor"
    assert len(props["scenes"]) == 10
    assert props["scenes"][0]["type"] == "hook"
    assert props["scenes"][-1]["keyword"] == "SPARKOOM"
    assert all(s["durationSec"] > 0 for s in props["scenes"])
    assert sum(s["durationSec"] for s in props["scenes"]) == pytest.approx(sum(durations))


def test_motion_studio_agents_attach_report(spec):
    out = MotionStudio().run(spec, BRIEF)
    report = out["motion_studio"]
    assert report["blockers"] == []
    for agent in ("topic_scout", "visual_director", "voice_agent", "pdf_agent",
                  "analytics_feedback", "render_agent(remotion)"):
        assert agent in report["agents"]
    assert report["voice"]["translation_safe"] is True
    assert all(len(s["motion_plan"]) >= 3 for s in out["scenes"])


def test_caption_cta_agent_rules():
    agent = CaptionCtaAgent()
    good = "📘 Comment SPARKOOM for the PDF\nHook line\n\n#a #b #c #d #e"
    assert agent.review(good, "SPARKOOM").blockers == []
    bad = "Hook first\nComment SPARKOOM\n#a #b #c #d #e #f"
    assert len(agent.review(bad, "SPARKOOM").blockers) == 2


def test_opportunity_agents_guardrails(spec):
    verify = OpportunityVerificationAgent()
    assert verify.review({"official_url": "https://example.com/jobs",
                          "stipend": "₹50k", "stipend_source": "listing"}).blockers == []
    assert verify.review({"stipend": "₹50k"}).blockers
    assert ExpiryAgent().review({"deadline": "2026-12-01"}, "2026-12-18").blockers
    assert ExpiryAgent().review({"deadline": "2027-01-01"}, "2026-12-18").blockers == []
    assert ClaimQaAgent().review(spec, "Comment SPARKOOM").blockers == []
    assert ClaimQaAgent().review(spec, "Comment OTHER").blockers


def test_archetypes_and_topic_bank():
    ids = {a["id"] for a in ARCHETYPES}
    assert {"handbook_carousel", "oss_tool_showcase", "opportunity_alert",
            "opportunity_card", "day_series", "motion_tutorial"} <= ids
    bank = json.loads((ROOT / "config" / "topic_bank.json").read_text())
    assert any("MCP" in t["topic"] for t in bank["topics"])
    assert all(t.get("asset") for t in bank["topics"])


def test_mcp_registry_disabled_by_default():
    registry = McpRegistry.load(ROOT / "config" / "mcp_servers.json")
    assert registry.available() == []
    with pytest.raises(McpError):
        registry.connect("github")
    # No credential values in config: only env key names.
    raw = (ROOT / "config" / "mcp_servers.json").read_text()
    assert "env_keys" in raw and "ghp_" not in raw


def test_remotion_project_present():
    pkg = json.loads((ROOT / "remotion" / "package.json").read_text())
    assert "remotion" in pkg["dependencies"]
    assert (ROOT / "remotion" / "src" / "Reel.tsx").exists()
    assert "@remotion/google-fonts" not in pkg["dependencies"]  # bundled fonts, no network
