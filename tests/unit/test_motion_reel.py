"""Motion tutorial archetype: generator spec, schema, audio cues, template."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from content_platform.core.state_manager import StateManager
from content_platform.generators.reel_generator import ReelGenerator
from content_platform.renderers.audio_mixer import SfxCue, build_mix_command
from content_platform.renderers.reel_renderer import ReelRenderer

ROOT = Path(__file__).resolve().parents[2]

BRIEF = {
    "topic": "Spark Out of Memory Errors and Disk Spill",
    "difficulty": "intermediate",
    "learning_objective": "Diagnose Spark OOM by spill and skew, not by adding memory.",
    "technical_explanation": "OOM usually means one partition is too big: skew or a wide shuffle.",
    "key_concepts": ["Partition skew", "Disk spill", "AQE skew join"],
    "common_mistakes": ["Just doubling executor memory and hoping."],
    "practical_example": {
        "explanation": "Enable AQE and salting for the hot key.",
        "code": "spark.conf.set('spark.sql.adaptive.enabled','true')\ndf.repartition(200)",
        "language": "python",
        "expected_output": "spill drops to zero",
    },
    "official_references": [{"url": "https://spark.apache.org/docs/latest/"}],
}


@pytest.fixture()
def generator(tmp_path):
    state = StateManager(data_dir=tmp_path / "data", schemas_dir=ROOT / "schemas")
    return ReelGenerator(state)


def test_motion_spec_structure(generator):
    spec = generator.generate(
        "cnt-motion", BRIEF, {"hook": "Spark OOM? More memory won't fix it."},
        keyword="SPARKOOM", motion_mode=True,
    )
    assert spec["archetype"] == "motion_tutorial"
    types = [s["scene_type"] for s in spec["scenes"]]
    assert types == ["hook", "promise", "unlock", "mechanism", "unlock", "mechanism",
                     "unlock", "mechanism", "payoff", "cta"]
    assert [s["card_index"] for s in spec["scenes"] if s["scene_type"] == "mechanism"] == [1, 2, 3]
    total = sum(s["duration_sec"] for s in spec["scenes"])
    assert 28 <= total <= 42
    assert "SPARKOOM" in spec["scenes"][-1]["headline"]
    assert spec["scenes"][1]["unlocked"] == 0
    assert spec["scenes"][-2]["counter"]["to"] == 3
    assert all(len(s.get("checklist", [])) == 3 for s in spec["scenes"])
    from content_platform.quality.deterministic_checks import validate_motion_consistency
    assert validate_motion_consistency(spec) == []


def test_motion_llm_cards_used_and_validated(generator):
    strategy = {
        "hook": "Your Spark job is lying to you.",
        "motion_cards": [
            {"title": "Check skew first", "body": "One hot key ruins everything.",
             "terminal_lines": ["$ spark.sql('SELECT key, count(*) c')"]},
            {"title": "Salt the hot key", "body": "Spread it across partitions.",
             "terminal_lines": ["df.withColumn('salt', rand())"]},
            {"title": "Turn on AQE", "body": "Let Spark fix joins at runtime.",
             "terminal_lines": ["spark.sql.adaptive.enabled=true"]},
        ],
    }
    spec = generator.generate("cnt-motion2", BRIEF, strategy, keyword="SKEW", motion_mode=True)
    titles = [s["headline"] for s in spec["scenes"] if s["scene_type"] == "mechanism"]
    assert titles == ["Check skew first", "Salt the hot key", "Turn on AQE"]


def test_motion_bad_llm_cards_fall_back(generator):
    spec = generator.generate(
        "cnt-motion3", BRIEF,
        {"hook": "Stop guessing.", "motion_cards": [{"nope": 1}]},
        keyword="OOM", motion_mode=True,
    )
    assert len([s for s in spec["scenes"] if s["scene_type"] == "mechanism"]) == 3


def test_schema_backward_compatible():
    schema = json.loads((ROOT / "schemas" / "reel.schema.json").read_text())
    enum = schema["properties"]["scenes"]["items"]["properties"]["scene_type"]["enum"]
    for t in ("hook", "concept", "code", "comparison", "takeaway", "cta",
              "before_after", "tool_card", "counter"):
        assert t in enum


def test_mix_command_cues_and_loudnorm(tmp_path):
    sfx = tmp_path / "sfx"
    sfx.mkdir()
    (sfx / "whoosh.mp3").write_bytes(b"x")
    cmd = build_mix_command(
        "ffmpeg", tmp_path / "voice.mp3",
        [SfxCue(3.05, "whoosh"), SfxCue(9.0, "missing")],
        sfx, tmp_path / "out.m4a", 40.0,
    )
    joined = " ".join(cmd)
    assert "adelay=3050" in joined
    assert "loudnorm" in joined
    assert "missing" not in joined


def test_motion_template_placeholders_covered(generator):
    spec = generator.generate(
        "cnt-motion4", BRIEF, {"hook": "Spark OOM? More memory won't fix it."},
        keyword="SPARKOOM", motion_mode=True,
    )
    renderer = ReelRenderer(ROOT / "templates" / "reels" / "reel_template.html")
    assert renderer._is_motion(spec)
    for i, scene in enumerate(spec["scenes"], start=1):
        html = renderer._render_motion_html(scene, spec["topic"], i, len(spec["scenes"]), 5.0)
        assert "{{" not in html, f"unreplaced placeholder in scene {i}"
        assert "@font-face" in html
        assert "__setTime" in html


def test_motion_qa_guards_run86(generator):
    """Promise-count mismatch / numbering / truncation must block."""
    from content_platform.quality.deterministic_checks import validate_motion_consistency
    spec = generator.generate("cnt-q", BRIEF, {"hook": "3 fixes."},
                              keyword="OOM", motion_mode=True)
    bad = {**spec, "scenes": [dict(s) for s in spec["scenes"]]}
    bad["scenes"] = [s for s in bad["scenes"] if not (
        s["scene_type"] == "mechanism" and s["card_index"] == 3)]
    assert any("promises 3" in b for b in validate_motion_consistency(bad))
    bad2 = {**spec, "scenes": [dict(s) for s in spec["scenes"]]}
    for s in bad2["scenes"]:
        if s["scene_type"] == "mechanism":
            s["terminal_lines"] = ["SELECT very_long_column_name…"]
    assert any("Truncated" in b for b in validate_motion_consistency(bad2))


def test_candidate_agents_pick_hook():
    from content_platform.agents.candidate_agents import pick_best_hook
    hook, scored = pick_best_hook(BRIEF["topic"], BRIEF, "Why Spark matters.")
    assert hook and scored and scored[0]["score"] >= scored[-1]["score"]
