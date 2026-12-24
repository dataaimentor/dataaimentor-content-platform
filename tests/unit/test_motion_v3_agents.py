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
    good = "Hook line\n📘 Comment SPARKOOM for the PDF\n\n#a #b #c #d #e"
    assert agent.review(good, "SPARKOOM").blockers == []
    bad = "📘 Comment SPARKOOM for the PDF\nHook\n#a #b #c #d #e #f"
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


def test_no_progress_bar_or_slide_numbers_and_palette():
    """User feedback 18 Dec 2026: no progress bar / slide numbers,
    attractive palettes instead of green-on-black."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    reel = (root / "remotion/src/Reel.tsx").read_text()
    assert "globalProgress" not in reel
    assert "scene.unlocked}/" not in reel
    assert "UNLOCKED 0/3" not in reel
    for name in ("sunset", "ocean", "berry", "royal"):
        assert name in reel
    v2 = (root / "templates/reels/reel_motion_v2.html").read_text()
    assert 'class="progress"' not in v2 and "{{UNLOCKED}}/3" not in v2
    neon = (root / "templates/reels/reel_motion_neon.html").read_text()
    assert "progress-track\"><div" not in neon and "STEP_LABEL" not in neon


def test_system_vs_archetype():
    from content_platform.agents.motion_studio import ARCHETYPES, MOTION_PLAN
    from content_platform.generators.reel_generator import ReelGenerator
    assert any(a["id"] == "system_vs" for a in ARCHETYPES)
    assert "split" in MOTION_PLAN
    brief = {"topic": "ChatGPT + MCP", "learning_objective": "Wire MCP tools.",
             "technical_explanation": "Tools beat prompting alone.",
             "practical_example": {"explanation": "Real run.",
                                   "expected_output": "query answered in 4s"},
             "official_references": [{"url": "https://modelcontextprotocol.io"}]}
    import tempfile
    from pathlib import Path
    from content_platform.core.state_manager import StateManager
    root = Path(__file__).resolve().parents[2]
    with tempfile.TemporaryDirectory() as tmp:
        state = StateManager(data_dir=Path(tmp) / "data", schemas_dir=root / "schemas")
        spec = ReelGenerator(state).generate(
            "cnt-vs", brief,
            {"archetype": "system_vs", "hook": "ChatGPT alone vs with MCP.",
             "vs_left": "ChatGPT alone", "vs_right": "ChatGPT + MCP"},
            keyword="SYSTEM", motion_mode=True)
    assert spec["archetype"] == "system_vs"
    assert spec["scenes"][0]["scene_type"] == "split"
    assert spec["scenes"][-1]["scene_type"] == "cta"
    assert "SYSTEM" in spec["scenes"][-1]["headline"]
    # receipts only from brief, never invented
    mech = [s for s in spec["scenes"] if s["scene_type"] == "mechanism"][0]
    assert any("4s" in ln for ln in mech["terminal_lines"])


def test_skills_architecture():
    from content_platform.agents.skills import load_registry, load_skills, select_skills
    registry = load_registry()
    assert len(registry["skills"]) >= 10  # 9 core + shotcraft + optional
    for archetype in ("motion_tutorial", "system_vs", "opportunity_alert"):
        ids = select_skills(archetype)
        assert "motion-animation" in ids and "qa-critique" in ids
    assert "opportunity-verification" in select_skills("opportunity_alert")
    loaded = load_skills("system_vs")
    assert all(sk["instructions"].startswith("---") for sk in loaded)
    motion = [sk for sk in loaded if sk["id"] == "motion-animation"][0]
    assert "NO progress bar" in motion["instructions"]


def test_minimalist_format_per_archetype():
    from content_platform.agents.motion_studio import format_for_archetype
    assert format_for_archetype("interview_trap") == "trap"
    assert format_for_archetype("oss_tool_showcase") == "list"
    assert format_for_archetype("system_vs") == "split"
    assert format_for_archetype("opportunity_alert") == "kinetic"
    assert format_for_archetype("day_series") == "screen"
    assert format_for_archetype("unknown") == "cinematic"
    tsx = (ROOT / "remotion/src/Reel.tsx").read_text()
    for fmt in ("trap", "list", "split", "kinetic", "screen", "cinematic"):
        assert f'"{fmt}"' in tsx
    # Clutter removed: no chrome checklist / waveform / particles / LIVE badge
    for scrap in ("Waveform", "Chrome", "LIVE ", "particles"):
        assert scrap not in tsx


def test_clutter_critic_blocks_wordy_scene():
    from content_platform.agents.motion_studio import ClutterCritic
    spec = {"scenes": [{"scene_type": "mechanism", "headline": "Big claim",
                        "body": " ".join(["word"] * 30)}]}
    assert ClutterCritic().review(spec).blockers
    clean = {"scenes": [{"scene_type": "mechanism", "headline": "Big claim",
                         "body": "One proof line."}]}
    assert not ClutterCritic().review(clean).blockers
