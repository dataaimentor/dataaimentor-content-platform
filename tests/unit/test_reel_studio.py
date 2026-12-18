"""Tests for the reel studio's editing agents."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from content_platform.agents.research_agent import ResearchAgent
from content_platform.core.state_manager import StateManager
from content_platform.generators.reel_generator import ReelGenerator
from content_platform.intelligence.growth_playbook import apply_curated_hook
from content_platform.models.inference_gateway import InferenceGateway
from content_platform.models.model_router import ModelRouter
from content_platform.reel_studio import ReelStudio
from content_platform.reel_studio.agents import is_placeholder, speak_seconds
from content_platform.reel_studio.studio import studio_enabled
from content_platform.utils.config_loader import load_platform_config


def _reel(tmp_path: Path, topic: str, category: str, deep: bool = False):
    cfg = load_platform_config()
    sm = StateManager(data_dir=tmp_path, schemas_dir=cfg.resolve_path("schemas_dir"))
    gw = InferenceGateway(ModelRouter(cfg.models))
    brief = ResearchAgent(gw, sm, cfg.agents).run({"topic": topic, "category": category}).data
    strategy = apply_curated_hook(topic, {"archetype": "concept_explanation"})
    spec = ReelGenerator(sm).generate("cnt-studio-1", brief, strategy, deep_mode=deep)
    return sm, brief, strategy, spec


@pytest.mark.parametrize("deep", [False, True])
def test_studio_opens_on_hook_and_removes_placeholder_text(tmp_path: Path, deep: bool) -> None:
    sm, brief, strategy, spec = _reel(tmp_path, "SQL Execution Order Explained", "SQL", deep)
    studio = ReelStudio(data_dir=tmp_path)
    edited, report = studio.run(spec, brief, strategy)
    sm.validate(edited, "reel.schema.json")

    scenes = edited["scenes"]
    assert scenes[0]["scene_type"] == "hook"
    assert scenes[0]["headline"] == "SQL doesn't run in the order you write it."
    assert scenes[0]["narration"] == scenes[0]["headline"]  # hook scene stays about 3 s
    assert scenes[0]["duration_sec"] <= 4.5
    for sc in scenes:
        for text in (sc["body"], sc["narration"], *sc.get("pillars", [])):
            assert not is_placeholder(text), text
        assert sc["duration_sec"] + 0.05 >= speak_seconds(sc["narration"])  # voice never cut off
    assert scenes[-1]["scene_type"] == "cta" and "SQL" in scenes[-1]["headline"]
    assert edited["lead_magnet"]["keyword"] == "SQLORDER"  # per-Reel, not generic SQL
    assert 12.0 <= sum(s["duration_sec"] for s in scenes) <= 60.0
    assert edited["voiceover_script"] == " ".join(s["narration"] for s in scenes)
    assert report.passed, report.as_dict()
    assert len(report.agents) == 12
    assert spec["scenes"][0]["headline"] == "SQL Execution Order Explained"  # input untouched


def test_hook_critic_avoids_an_opening_used_recently(tmp_path: Path) -> None:
    sm, brief, strategy, spec = _reel(tmp_path, "SQL Execution Order Explained", "SQL")
    studio = ReelStudio(data_dir=tmp_path)
    studio.remember_hook("cnt-old", "SQL Execution Order Explained", "SQL doesn't run in the order you write it.", "contrarian")
    edited, report = studio.run(spec, brief, strategy)
    assert edited["hook"] != "SQL doesn't run in the order you write it."
    assert edited["scenes"][0]["headline"] == edited["hook"]
    history = json.loads((tmp_path / "registry" / "hook_history.json").read_text())
    assert history["hooks"][-1]["hook_pattern"] == "contrarian"


def test_brand_guard_removes_forbidden_claims(tmp_path: Path) -> None:
    sm, brief, strategy, spec = _reel(tmp_path, "Polars vs Pandas for ETL Jobs", "Python")
    spec["scenes"][1]["body"] = "Polars is 10x faster. Use lazy frames for big joins."
    spec["scenes"][1]["narration"] = "Polars is 10x faster. Use lazy frames for big joins."
    edited, report = ReelStudio(data_dir=tmp_path, forbidden_phrases=["10x faster"]).run(spec, brief, strategy)
    text = json.dumps(edited["scenes"])
    assert "10x faster" not in text
    assert report.checklist["no_forbidden_claims"]


def test_studio_can_be_switched_off(monkeypatch: pytest.MonkeyPatch) -> None:
    assert studio_enabled({}) is True
    assert studio_enabled({"reel_studio": {"enabled": False}}) is False
    monkeypatch.setenv("REEL_STUDIO", "off")
    assert studio_enabled({}) is False


def test_pipeline_keeps_generator_reel_if_studio_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    from content_platform.core.pipeline import ContentPipeline

    pipe = ContentPipeline.__new__(ContentPipeline)
    pipe.config = load_platform_config()

    class Broken:
        def run(self, *a, **k):
            raise RuntimeError("boom")

    pipe.reel_studio = Broken()
    spec = {"topic": "x"}
    assert pipe._edit_reel(spec, {}, {}) is spec


def test_real_model_text_is_kept_even_if_worded_differently(tmp_path: Path) -> None:
    sm, brief, strategy, spec = _reel(tmp_path, "Kafka Consumer Lag Explained", "Data Engineering")
    brief = {
        **brief,
        "technical_explanation": "Lag is the gap between the newest offset and the committed offset.",
        "learning_objective": "Measure lag and scale consumers before dashboards go stale.",
        "key_concepts": ["Offsets", "Partitions", "Consumer groups"],
    }
    spec["scenes"][1]["body"] = "Offsets pile up when readers fall behind writers."
    spec["scenes"][1]["narration"] = "Offsets pile up when readers fall behind writers."
    spec["scenes"][1].pop("pillars", None)
    edited, _ = ReelStudio(data_dir=tmp_path).run(spec, brief, strategy)
    bodies = [s["body"] for s in edited["scenes"]]
    assert "Offsets pile up when readers fall behind writers." in bodies
