"""Tests for Quality Gate, Storage, Publishing Safety, and Analytics."""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from content_platform.agents.technical_qa_agent import TechnicalQAAgent
from content_platform.core.state_manager import StateManager
from content_platform.intelligence.analytics_analyzer import AnalyticsAnalyzer
from content_platform.models.inference_gateway import InferenceGateway
from content_platform.models.model_router import ModelRouter
from content_platform.publishing.instagram_adapter import InstagramAdapter
from content_platform.publishing.publishing_queue import PublishingQueue
from content_platform.publishing.publishing_safety import PublishingBlockedError
from content_platform.quality.deterministic_checks import run_deterministic_checks
from content_platform.quality.factual_checks import run_factual_checks
from content_platform.quality.media_checks import check_carousel_media
from content_platform.quality.quality_gate import QualityGate
from content_platform.storage.local_storage import LocalStorage
from content_platform.utils.config_loader import load_platform_config


def test_deterministic_checks_catch_invalid_python_and_sql() -> None:
    bad_reel = {
        "learning_objective": "Test",
        "references": ["https://docs.python.org"],
        "scenes": [
            {"scene_type": "hook", "narration": "hi"},
            {"scene_type": "code", "narration": "code", "language": "python", "code": "def broken(:\n  pass"},
            {"scene_type": "cta", "narration": "bye"},
        ],
    }
    errors = run_deterministic_checks("reel", bad_reel)
    assert any("Python syntax error" in e for e in errors)

    bad_sql_carousel = {
        "learning_objective": "Test SQL",
        "references": ["https://postgresql.org"],
        "slides": [
            {"title": "1"},
            {"title": "2"},
            {"title": "3", "language": "sql", "code": "SELECT * FROM (users"},
            {"title": "4"},
        ],
    }
    sql_errors = run_deterministic_checks("carousel", bad_sql_carousel)
    assert any("Unbalanced parentheses" in e for e in sql_errors)


def test_factual_checks_block_unsupported_claims() -> None:
    cfg = load_platform_config()
    bad_spec = {
        "topic": "PySpark Speedup",
        "learning_objective": "Make jobs 10x faster with 85% faster execution.",
        "references": ["https://spark.apache.org"],
    }
    blockers = run_factual_checks(bad_spec, cfg.quality_rules)
    assert len(blockers) >= 2


def test_empty_slide_detection(tmp_path: Path) -> None:
    cfg = load_platform_config()
    slides: list[Path] = []
    for i in range(4):
        p = tmp_path / f"slide-{i+1}.png"
        Image.new("RGB", (1080, 1350), (15, 23, 42)).save(p)
        slides.append(p)
    blockers = check_carousel_media(slides, cfg.quality_rules)
    assert any("overly empty" in b for b in blockers)


def test_quality_gate_blocks_bad_content(tmp_path: Path) -> None:
    cfg = load_platform_config()
    sm = StateManager(data_dir=tmp_path, schemas_dir=cfg.resolve_path("schemas_dir"))
    qa_agent = TechnicalQAAgent(InferenceGateway(ModelRouter(cfg.models)), sm, cfg.agents)
    gate = QualityGate(qa_agent, cfg.quality_rules)

    res = gate.evaluate(
        "reel",
        {
            "topic": "Bad Reel",
            "learning_objective": "Claim 10x faster without sources.",
            "scenes": [{"narration": "a"}, {"narration": "b"}, {"narration": "c"}],
            "references": [],
        },
    )
    assert res.approved is False
    assert len(res.blockers) > 0


def test_storage_and_publishing_safety(tmp_path: Path) -> None:
    cfg = load_platform_config()
    sm = StateManager(data_dir=tmp_path, schemas_dir=cfg.resolve_path("schemas_dir"))
    storage = LocalStorage(tmp_path / "storage", sm)

    sample_file = tmp_path / "sample.txt"
    sample_file.write_text("asset payload", encoding="utf-8")
    rec = storage.store_asset("cnt-1", "cover", sample_file)
    assert Path(rec["path"]).exists()

    queue = PublishingQueue(sm)
    entry = queue.enqueue("cnt-1", "reel", "Caption", ["#DataAIMentor"], [rec["path"]], qa_score=8.0)
    assert entry["approval_status"] == "approved"

    adapter = InstagramAdapter()
    with pytest.raises(PublishingBlockedError):
        adapter.publish(entry, auto_publish=False)

    approved = queue.approve("cnt-1", reviewer="founder")
    assert approved["approval_status"] == "approved"
    # Still blocked when auto_publish=False
    with pytest.raises(PublishingBlockedError):
        adapter.publish(approved, auto_publish=False)



def test_queue_auto_approves_only_strictly_passing_qa(tmp_path: Path) -> None:
    # QA publish-by-default (18 Dec 2026, run #88 regression): low scores
    # warn, never block — gate approval is the decision.
    cfg = load_platform_config()
    sm = StateManager(data_dir=tmp_path, schemas_dir=cfg.resolve_path("schemas_dir"))
    queue = PublishingQueue(sm)
    borderline = queue.enqueue("cnt-borderline", "reel", "Caption", [], [], qa_score=7.5)
    assert borderline["approval_status"] == "approved"
    item = queue.enqueue("cnt-passed", "reel", "Caption", [], [], qa_score=7.6)
    assert item["approval_status"] == "approved"
    assert item["approval_mode"] == "automatic_qa"
    assert item["approved_by"] == "technical_qa_agent"


def test_analytics_analyzer(tmp_path: Path) -> None:
    cfg = load_platform_config()
    sm = StateManager(data_dir=tmp_path, schemas_dir=cfg.resolve_path("schemas_dir"))
    analyzer = AnalyticsAnalyzer(sm)
    analyzer.record_metrics(
        {
            "content_id": "cnt-1",
            "topic": "SQL QUALIFY Clause",
            "format": "reel",
            "views": 1000,
            "reach": 800,
            "likes": 60,
            "comments": 8,
            "shares": 12,
            "saves": 40,
            "completion_rate": 0.72,
        }
    )
    report = analyzer.generate_report()
    assert report["total_records"] == 1
    assert "reel" in report["format_summary"]
    assert any("SQL QUALIFY Clause" in r for r in report["recommendations"])
