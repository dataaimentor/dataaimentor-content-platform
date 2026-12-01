"""Tests for Quality Gate, Storage, Publishing Safety, and Analytics."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from content_platform.agents.base_agent import AgentResult
from content_platform.agents.technical_qa_agent import TechnicalQAAgent
from content_platform.core.state_manager import StateManager
from content_platform.intelligence.analytics_analyzer import AnalyticsAnalyzer
from content_platform.models.inference_gateway import InferenceGateway
from content_platform.models.model_router import ModelRouter
from content_platform.publishing.instagram_adapter import InstagramAdapter
from content_platform.publishing.publishing_queue import PublishingQueue
from content_platform.publishing.publishing_safety import PublishingBlockedError, assert_publishing_allowed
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
    assert any("Technical QA did not complete an independent model review" in blocker for blocker in res.blockers)



def test_quality_gate_requires_overall_score_strictly_above_75_percent() -> None:
    cfg = load_platform_config()
    scores = {
        "overall_score": 7.5,
        "technical_correctness_score": 8.5,
        "educational_clarity_score": 8.0,
        "evidence_quality_score": 8.0,
        "critical_blockers": [],
        "suggested_corrections": [],
        "approval_recommendation": "approve",
    }

    class FakeQAAgent:
        model_alias = "qa"
        gateway = SimpleNamespace(
            router=SimpleNamespace(resolve=lambda _alias: SimpleNamespace(provider="ollama"))
        )

        def run(self, _payload):
            return AgentResult(
                agent_name="technical_qa_agent",
                success=True,
                status="COMPLETED",
                data=dict(scores),
                used_fallback=False,
            )

    spec = {
        "learning_objective": "Explain a valid data engineering concept.",
        "references": ["https://docs.python.org/3/"],
        "scenes": [
            {"narration": "Hook"},
            {"narration": "Explanation"},
            {"narration": "Takeaway"},
        ],
    }
    gate = QualityGate(FakeQAAgent(), cfg.quality_rules)

    exactly_75 = gate.evaluate("reel", spec)
    assert exactly_75.approved is False
    assert any("strictly greater than 7.5" in item for item in exactly_75.blockers)

    scores["overall_score"] = 7.6
    above_75 = gate.evaluate("reel", spec)
    assert above_75.approved is True


def test_storage_and_publishing_safety(tmp_path: Path) -> None:
    cfg = load_platform_config()
    sm = StateManager(data_dir=tmp_path, schemas_dir=cfg.resolve_path("schemas_dir"))
    storage = LocalStorage(tmp_path / "storage", sm)

    sample_file = tmp_path / "sample.txt"
    sample_file.write_text("asset payload", encoding="utf-8")
    rec = storage.store_asset("cnt-1", "cover", sample_file)
    assert Path(rec["path"]).exists()

    queue = PublishingQueue(sm)
    entry = queue.enqueue("cnt-1", "reel", "Caption", ["#DataAIMentor"], [rec["path"]])
    assert entry["approval_status"] == "approved"

    adapter = InstagramAdapter()
    with pytest.raises(PublishingBlockedError):
        adapter.publish(entry, auto_publish=False)

    approved = queue.approve("cnt-1", reviewer="founder")
    assert approved["approval_status"] == "approved"
    # Still blocked when auto_publish=False
    with pytest.raises(PublishingBlockedError):
        adapter.publish(approved, auto_publish=False)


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


def test_explicit_auto_publish_false_is_unconditional_kill_switch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AUTO_PUBLISH", "false")
    with pytest.raises(PublishingBlockedError, match="AUTO_PUBLISH=false"):
        assert_publishing_allowed(
            {"content_id": "cnt-kill-switch", "approval_status": "approved", "provider": "meta"},
            auto_publish_setting=True,
            expected_provider="meta",
        )


def test_legacy_awaiting_approval_items_are_quarantined_not_auto_approved(tmp_path: Path) -> None:
    cfg = load_platform_config()
    sm = StateManager(data_dir=tmp_path, schemas_dir=cfg.resolve_path("schemas_dir"))
    sm.write_json_atomic(
        PublishingQueue.QUEUE_FILE,
        {
            "version": "1.0",
            "queue": [
                {
                    "content_id": "cnt-legacy",
                    "approval_status": "awaiting_approval",
                    "publishing_status": "pending",
                    "media_urls": ["https://cdn.example.com/legacy.mp4"],
                    "approved_by": None,
                }
            ],
        },
    )

    item = PublishingQueue(sm).get_item("cnt-legacy")
    assert item is not None
    assert item["approval_status"] == "blocked_legacy_qa"
    assert item["qa_status"] == "not_revalidated"
    assert item["publishing_status"] == "blocked_legacy_qa"
    assert item["approval_mode"] == "legacy_quarantined_requires_regeneration"
    assert "approved_by" not in item
