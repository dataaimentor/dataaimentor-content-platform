"""Unit tests for Phase 3 content intelligence, deduplication, registry, and 30-day planner."""

from __future__ import annotations

from pathlib import Path

from content_platform.core.state_manager import StateManager
from content_platform.intelligence.content_planner import ContentPlanner
from content_platform.intelligence.content_registry import ContentRegistry
from content_platform.intelligence.topic_deduplication import TopicDeduplicator
from content_platform.utils.config_loader import load_platform_config


def test_topic_deduplication_modes() -> None:
    dedup = TopicDeduplicator(similarity_threshold=0.72)
    existing = [
        {
            "topic": "SQL QUALIFY Clause for Clean Window Filtering",
            "learning_objective": "Filter window function results directly using QUALIFY without nested CTEs.",
        }
    ]
    assert dedup.check("SQL QUALIFY Clause for Clean Window Filtering", "other", existing).is_duplicate
    assert dedup.check("SQL QUALIFY Clause Window Filtering", "other", existing).is_duplicate
    assert dedup.check(
        "Completely Different Title",
        "Filter window function results directly using QUALIFY without nested CTEs.",
        existing,
    ).is_duplicate
    assert not dedup.check(
        "PySpark Broadcast Joins",
        "Broadcast small lookup tables in PySpark to avoid shuffle.",
        existing,
    ).is_duplicate


def test_content_registry_register_and_update(tmp_path: Path) -> None:
    cfg = load_platform_config()
    sm = StateManager(data_dir=tmp_path, schemas_dir=cfg.resolve_path("schemas_dir"))
    reg = ContentRegistry(sm)

    item = reg.register_item(
        topic="PySpark Broadcast Joins",
        category="PySpark",
        pillar="Data Engineering",
        content_format="reel",
        difficulty="intermediate",
        learning_objective="Eliminate expensive shuffles by broadcasting small lookup tables.",
    )
    assert item["status"] == "planned"
    assert len(reg.list_items()) == 1

    updated = reg.update_item(item["content_id"], status="qa_passed", qa_score=8.9)
    assert updated["status"] == "qa_passed"
    assert updated["qa_score"] == 8.9


def test_30_day_30_reel_plan_generation() -> None:
    cfg = load_platform_config()
    planner = ContentPlanner(cfg.strategy)
    # 2 reels/day since 21 Dec review: 15 days x 2 = 30-reel plan.
    plan = planner.generate_plan(days=15)

    assert len(plan) == 30
    topics = [p["topic"] for p in plan]
    assert len(set(topics)) == 30

    de_count = sum(1 for p in plan if p["pillar"] == "Data Engineering")
    ai_count = sum(1 for p in plan if p["pillar"] == "AI Engineering")
    assert de_count == 15
    assert ai_count == 15
    assert len({p["archetype"] for p in plan}) >= 5
