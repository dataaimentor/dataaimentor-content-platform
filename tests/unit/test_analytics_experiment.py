"""Tests for the Dec 2026 analytics-driven conversion fixes."""

from __future__ import annotations

import json
from pathlib import Path

from content_platform.core.state_manager import StateManager
from content_platform.generators.caption_generator import CaptionGenerator
from content_platform.intelligence.analytics_analyzer import AnalyticsAnalyzer
from content_platform.quality.deterministic_checks import (
    run_deterministic_checks,
    validate_reference_relevance,
)
from content_platform.utils.config_loader import load_platform_config

ROOT = Path(__file__).resolve().parents[2]


def test_fallback_python_reference_blocked_on_sql_topic() -> None:
    spec = {
        "topic": "COUNT Star vs COUNT Column in SQL",
        "category": "SQL",
        "learning_objective": "Know that COUNT(*) counts rows while COUNT(column) skips NULLs.",
        "references": ["https://docs.python.org/3/glossary.html#term-generator"],
        "scenes": [{"narration": "a"}, {"narration": "b"}, {"narration": "c"}],
    }
    blockers = run_deterministic_checks("reel", spec)
    assert any("Reference does not match the topic" in b for b in blockers)


def test_python_reference_allowed_on_python_topic() -> None:
    spec = {
        "topic": "Python Generators vs Lists for Streaming ETL",
        "category": "Python",
        "references": ["https://docs.python.org/3/glossary.html#term-generator"],
    }
    assert validate_reference_relevance(spec) == []


def test_caption_has_one_comment_ask_and_no_reference_url() -> None:
    cap = CaptionGenerator().generate(
        {
            "topic": "COUNT Star vs COUNT Column in SQL",
            "learning_objective": "Know that COUNT(*) counts rows while COUNT(column) skips NULLs.",
            "references": ["https://docs.python.org/3/glossary.html#term-generator"],
        },
        category="SQL",
    )
    assert cap["caption"].count("Comment ") == 1
    assert cap["caption"].splitlines()[0].startswith("📘 Comment SQL ")  # 27 Dec: keyword line 1, hook line 2, save/follow line 3
    assert "Reference:" not in cap["caption"]
    assert "docs.python.org" not in cap["caption"]
    assert "share it with one engineer" in cap["caption"]


def test_analytics_report_tracks_conversion_per_1000_views(tmp_path: Path) -> None:
    cfg = load_platform_config()
    sm = StateManager(data_dir=tmp_path, schemas_dir=cfg.resolve_path("schemas_dir"))
    analyzer = AnalyticsAnalyzer(sm)
    record = analyzer.record_metrics(
        {
            "content_id": "cnt-baseline",
            "topic": "Batch vs Streaming Ingestion",
            "format": "reel",
            "views": 8717,
            "saves": 125,
            "shares": 47,
            "comments": 18,
            "profile_visits": 132,
            "bio_link_taps": 3,
            "hook": "Batch is cheaper? Think again.",
            "archetype": "mistake_vs_correct",
        }
    )
    assert record["profile_visits_per_1000_views"] == 15.14
    assert record["saves_plus_shares_per_1000_views"] == 19.73

    report = analyzer.generate_report()
    assert report["totals"]["views"] == 8717
    assert report["conversion_per_1000_views"]["profile_visits_per_1000_views"] == 15.14
    assert any("Profile conversion is below 25" in r for r in report["recommendations"])


def test_strategy_config_matches_one_reel_per_day_experiment() -> None:
    strategy = json.loads((ROOT / "config" / "content_strategy.json").read_text(encoding="utf-8"))
    settings = json.loads((ROOT / "config" / "settings.json").read_text(encoding="utf-8"))
    # 21 Dec review: two live slots/day (08:00 standard + 17:00 song);
    # motion_tutorial raised to 6/12, lesson-title archetypes removed.
    assert strategy["daily_reels_target"] == 2
    assert strategy["total_planned_reels"] == 60
    assert strategy["reel_archetypes"][:6] == ["motion_tutorial"] * 6
    assert strategy["reel_archetypes"][6:9] == [
        "mistake_vs_correct",
        "myth_vs_fact",
        "real_world_scenario",
    ]
    assert "concept_explanation" not in strategy["reel_archetypes"]
    assert "architecture_explanation" not in strategy["reel_archetypes"]
    assert strategy["growth_sprint"]["motion_share"] == 0.75
    assert strategy["analytics_experiment"]["baseline"]["profile_visits"] == 132
    assert settings["publishing"]["schedule"]["slots_ist"] == ["08:00"]
    assert settings["publishing"]["schedule"]["daily_posts_target"] == 1
