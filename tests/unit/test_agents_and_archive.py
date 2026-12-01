"""Comprehensive tests for AI Agent Health Audit and Centralized Content Archive."""

from __future__ import annotations

import json
import copy
from dataclasses import replace
from pathlib import Path

import pytest

from content_platform.agents.content_strategy_agent import ContentStrategyAgent
from content_platform.agents.reliability_agent import ReliabilityAgent
from content_platform.agents.research_agent import ResearchAgent
from content_platform.agents.technical_qa_agent import TechnicalQAAgent
from content_platform.core.pipeline import ContentPipeline
from content_platform.core.state_manager import StateManager
from content_platform.models.inference_gateway import InferenceError, InferenceGateway
from content_platform.models.model_router import ModelPolicyError, ModelRouter
from content_platform.models.provider_adapters import MockProviderAdapter, ProviderError
from content_platform.storage.archive_manager import ArchiveManager, DuplicateArchiveError
from content_platform.utils.config_loader import load_platform_config



def _test_config():
    base_cfg = _test_config()
    models = copy.deepcopy(base_cfg.models)
    models["providers"]["mock"]["enabled"] = True
    models["cost_control"]["require_open_source_license"] = False
    models["models"]["test-mock"] = {
        "provider": "mock", "model_id": "test-mock-v1",
        "license_category": "test_fixture", "license_name": "test-only",
        "is_paid": False, "supports_json": True, "fallback": None,
    }
    models["aliases"] = {
        "research_agent_model": "test-mock",
        "content_strategy_agent_model": "test-mock",
        "technical_qa_agent_model": "test-mock",
        "reliability_agent_model": "test-mock",
    }
    return replace(base_cfg, models=models)


def _isolated_pipeline(tmp_path: Path) -> ContentPipeline:
    base_cfg = _test_config()
    settings = {
        **base_cfg.settings,
        "storage": {**base_cfg.settings.get("storage", {}), "r2_enabled": False},
        "paths": {
            **base_cfg.settings["paths"],
            "data_dir": str(tmp_path / "data"),
            "output_dir": str(tmp_path / "output"),
            "storage_dir": str(tmp_path / "output" / "storage"),
            "archive_dir": str(tmp_path / "archive"),
        },
    }
    return ContentPipeline(replace(base_cfg, settings=settings))


def test_1_each_agent_executes_independently(tmp_path: Path) -> None:
    cfg = load_platform_config()
    sm = StateManager(tmp_path, cfg.resolve_path("schemas_dir"))
    gw = InferenceGateway(ModelRouter(cfg.models))

    r_res = ResearchAgent(gw, sm, cfg.agents).run({"topic": "Delta Lake Liquid Clustering", "category": "Databricks"})
    assert r_res.success and r_res.data["topic"] == "Delta Lake Liquid Clustering"

    s_res = ContentStrategyAgent(gw, sm, cfg.agents).run({"brief": r_res.data})
    assert s_res.success and s_res.data["recommended_format"] == "reel"

    qa_res = TechnicalQAAgent(gw, sm, cfg.agents).run(
        {
            "format": "reel",
            "content_spec": {
                "topic": "Delta Lake",
                "learning_objective": "Explain Liquid Clustering.",
                "references": ["https://docs.delta.io"],
                "scenes": [{"narration": "a"}, {"narration": "b"}, {"narration": "c"}],
            },
        }
    )
    assert qa_res.success and qa_res.data["approval_recommendation"] == "approve"

    rel_res = ReliabilityAgent(gw, sm, cfg.agents).run({"health_summary": {"mock-reasoning": {"calls": 2, "success_rate": 1.0}}})
    assert rel_res.success and rel_res.data["status"] == "healthy"


def test_2_3_7_8_9_10_11_12_orchestrated_4_agent_workflow_and_archive(tmp_path: Path) -> None:
    pipeline = _isolated_pipeline(tmp_path)
    res = pipeline.run_for_topic(
        topic="Advanced PySpark Performance Optimization",
        category="PySpark",
        pillar="Data Engineering",
        formats=["reel", "carousel", "guide"],
    )

    # All 4 agents participated and downstream consumed outputs
    assert res["brief"]["topic"] == "Advanced PySpark Performance Optimization"
    assert "hook" in res["strategy"]
    assert res["reliability"]["status"] == "healthy"
    assert len(res["items"]) == 3

    idx = pipeline.archive.get_index()
    assert len(idx["reels"]) == 1
    assert len(idx["carousels"]) == 1
    assert len(idx["guides"]) == 1
    assert len(idx["research"]) == 1
    assert len(idx["content_plans"]) == 1

    reel_entry = idx["reels"][0]
    guide_entry = idx["guides"][0]
    car_entry = idx["carousels"][0]
    assert reel_entry["quality_status"] == "blocked"
    assert car_entry["quality_status"] == "blocked"
    assert guide_entry["quality_status"] == "blocked"

    # Verify Reel archive files + metadata.json. Mock QA must not create a lead-magnet link.
    reel_dir = Path(reel_entry["archive_dir"])
    assert (reel_dir / "script.md").exists()
    assert (reel_dir / "caption.md").exists()
    assert (reel_dir / "video.mp4").exists()
    assert (reel_dir / "cover.jpg").exists()
    assert (reel_dir / "metadata.json").exists()
    reel_meta = json.loads((reel_dir / "metadata.json").read_text(encoding="utf-8"))
    assert reel_meta["approval_status"] == "qa_blocked"
    assert reel_meta["associated_guide_id"] is None
    assert reel_meta["associated_pdf_url"] is None
    assert len(reel_meta["agent_execution_ids"]) == 2

    # Verify Carousel archive files
    car_dir = Path(car_entry["archive_dir"])
    assert (car_dir / "content.md").exists()
    assert (car_dir / "slide_01.png").exists()
    assert (car_dir / "metadata.json").exists()

    # Verify Guide archive files remain available as an unapproved draft.
    guide_dir = Path(guide_entry["archive_dir"])
    assert (guide_dir / "guide.md").exists()
    assert (guide_dir / "guide.pdf").exists()
    guide_meta = json.loads((guide_dir / "metadata.json").read_text(encoding="utf-8"))
    assert guide_meta["approval_status"] == "qa_blocked"
    assert guide_meta["associated_reel_id"] is None


def test_4_technical_qa_agent_rejects_broken_code_and_false_claims(tmp_path: Path) -> None:
    cfg = load_platform_config()
    sm = StateManager(tmp_path, cfg.resolve_path("schemas_dir"))
    gw = InferenceGateway(ModelRouter(cfg.models))
    qa = TechnicalQAAgent(gw, sm, cfg.agents)

    bad_py = qa.run(
        {
            "format": "reel",
            "content_spec": {
                "topic": "Bad Python",
                "learning_objective": "Broken syntax",
                "references": ["https://docs.python.org"],
                "scenes": [
                    {"narration": "a"},
                    {"narration": "b", "language": "python", "code": "def bad(:\n  pass"},
                    {"narration": "c"},
                ],
            },
        }
    )
    assert bad_py.status == "BLOCKED"
    assert bad_py.data["approval_recommendation"] == "reject"

    bad_sql = qa.run(
        {
            "format": "carousel",
            "content_spec": {
                "topic": "Bad SQL",
                "learning_objective": "Unbalanced SQL",
                "references": ["https://postgresql.org"],
                "slides": [
                    {"title": "1"},
                    {"title": "2"},
                    {"title": "3", "language": "sql", "code": "SELECT * FROM (users"},
                    {"title": "4"},
                ],
            },
        }
    )
    assert bad_sql.status == "BLOCKED"
    assert bad_sql.data["approval_recommendation"] == "reject"

    bad_claim = qa.run(
        {
            "format": "reel",
            "content_spec": {
                "topic": "Hype Claim",
                "learning_objective": "Runs 10x faster and 90% faster.",
                "references": ["https://spark.apache.org"],
                "scenes": [{"narration": "a"}, {"narration": "b"}, {"narration": "c"}],
            },
        }
    )
    assert bad_claim.status == "BLOCKED"
    assert bad_claim.data["approval_recommendation"] == "reject"


def test_5_and_6_model_failures_and_mock_vs_real_distinction(tmp_path: Path) -> None:
    cfg = load_platform_config()
    router = ModelRouter(cfg.models)
    resolved = router.resolve("research_agent_model")
    assert resolved.provider == "mock"  # Clearly distinguished as mock

    # Malformed response triggers fallback in agent
    sm = StateManager(tmp_path, cfg.resolve_path("schemas_dir"))
    bad_gw = InferenceGateway(router, adapters={"mock": MockProviderAdapter(custom_handler=lambda _m, _s, _u: "{bad json")})
    res = ResearchAgent(bad_gw, sm, cfg.agents).run({"topic": "Timeout Test", "category": "Python"})
    assert res.used_fallback is True
    assert res.status == "NEEDS_REVIEW"

    # Timeout / unavailable provider raises InferenceError without paid fallback
    def timeout_handler(_m: str, _s: str, _u: str) -> str:
        raise ProviderError("Request timed out")

    to_gw = InferenceGateway(router, adapters={"mock": MockProviderAdapter(custom_handler=timeout_handler)})
    with pytest.raises(InferenceError):
        to_gw.generate_json("research_agent_model", "sys", "usr", max_retries=1)



def test_model_router_fallback_cannot_be_marked_as_primary_success(tmp_path: Path) -> None:
    cfg = load_platform_config()
    registry = {
        **cfg.models,
        "aliases": {**cfg.models.get("aliases", {}), "research_agent_model": "test-primary"},
        "providers": {
            **cfg.models.get("providers", {}),
            "test-primary": {"enabled": True},
        },
        "models": {
            **cfg.models.get("models", {}),
            "test-primary": {
                "provider": "test-primary",
                "model_id": "primary-model",
                "fallback": "test-mock",
            },
        },
    }
    router = ModelRouter(registry)

    class FailingPrimary:
        def generate(self, *args, **kwargs):
            raise ProviderError("primary provider unavailable")

    gateway = InferenceGateway(
        router,
        adapters={"test-primary": FailingPrimary(), "mock": MockProviderAdapter()},
    )
    sm = StateManager(tmp_path, cfg.resolve_path("schemas_dir"))
    result = ResearchAgent(gateway, sm, cfg.agents).run(
        {"topic": "Fallback Review Test", "category": "Python"}
    )
    assert result.success is True
    assert result.used_fallback is True
    assert result.status == "NEEDS_REVIEW"


def test_13_14_15_duplicate_archive_id_and_existing_content_and_publishing_unaffected(tmp_path: Path) -> None:
    pipeline = _isolated_pipeline(tmp_path)
    brief = {"brief_id": "brief-dup-1", "topic": "Duplicate Guard", "category": "Python", "difficulty": "beginner", "learning_objective": "Guard"}
    pipeline.archive.archive_research(brief)
    with pytest.raises(DuplicateArchiveError):
        pipeline.archive.archive_research(brief)

    # Publishing safety remains AUTO_PUBLISH=false
    assert pipeline.config.auto_publish is False
