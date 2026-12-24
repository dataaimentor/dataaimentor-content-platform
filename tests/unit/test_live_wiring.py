"""Live wiring: poster/research/copyright/analytics consumed by pipeline."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
os.environ["COPYRIGHT_PHRASE_SEARCH"] = "0"

from content_platform.guides_lesson import live_wiring as lw
from content_platform.guides_lesson.adapter import build_lesson
from content_platform.guides_lesson.contract import contrast, validate

SPEC = {"topic": "Apache Spark partitioning", "hook": "Stop breaking Spark partitions",
        "scenes": [
            {"scene_type": "mechanism", "headline": "Skew kills one executor",
             "body": "One hot key sends most rows to one task.",
             "narration": "One hot key sends most rows to a single task while others idle.",
             "items": ["Hot key", "Idle executors"]},
            {"scene_type": "code", "headline": "Salt the hot key",
             "body": "Spread hot keys before the shuffle.",
             "narration": "Salt the hot key, aggregate twice, then remove the salt safely.",
             "code": ["df.withColumn('salt', rand())", "# aggregate, then unsalt"]},
            {"scene_type": "comparison", "headline": "Before versus after",
             "body": "Balanced partitions finish together.",
             "narration": "Before, one task runs for hours. After, every task finishes together.",
             "items": ["Before: skew", "After: balanced"]},
            {"scene_type": "points", "headline": "Verify partition sizes",
             "body": "Check max versus median partition size.",
             "narration": "Verify the largest partition against the median before you ship it.",
             "items": ["Check max size", "Compare median"]}]}
BRIEF = {"topic": "Apache Spark partitioning",
         "learning_objective": "Fix Spark partition skew",
         "technical_explanation": "Partition skew concentrates work. Salting spreads hot keys. Verification prevents regressions.",
         "official_references": []}


def _rec(i, **kw):
    return {"media_id": str(i), "timestamp": f"2026-12-{10+i:02d}",
            "views": 500, "skip_rate": 60, "comments": 6, "saves": 4,
            "shares": 2, **kw}


def test_analytics_weights_consumed_and_killed_excluded():
    recs = ([_rec(i, hook_pattern="mistake", cover_style="warning") for i in range(3)]
            + [_rec(i + 10, hook_pattern="question", cover_style="question",
                    skip_rate=95, comments=0) for i in range(3)])
    choice = lw.analytics_choice(recs)
    assert choice["hook_pattern"] == "mistake"
    assert choice["cover_style"] == "warning"
    assert "question" in choice["killed_hook_patterns"]


def test_analytics_empty_is_loud_default_not_fake():
    choice = lw.analytics_choice([])
    # 25 Dec 2026: with no own numbers the opener comes from competitor
    # outliers or a rotation, and says so; it is never a fake own weight.
    assert "no measured" in choice["note"] and not choice["pattern_weights"]
    assert choice["hook_source"] in ("competitor outliers", "daily rotation")


def test_research_brief_matched_and_enriches_brief():
    brief = dict(BRIEF)
    research = {"topic": "Apache Spark partitioning performance",
                "findings": [{"claim": "Skewed partitions stall stages [cited].",
                              "url": "https://example.org/spark"}],
                "citations": [{"url": "https://example.org/spark"}],
                "angles": ["Receipt hook"]}
    matched = lw.research_match([research], brief["topic"])
    info = lw.enrich_brief(brief, matched)
    assert info["matched"] and info["findings_used"] == 1
    assert "Skewed partitions" in brief["technical_explanation"]
    assert "https://example.org/spark" in brief["official_references"]
    assert lw.research_match([research], "Kafka exactly once") is None


def test_poster_maker_critic_chosen_and_palette_drives_lesson(tmp_path):
    lesson = build_lesson(SPEC, dict(BRIEF), "SPARKFIX",
                          hook_pattern="mistake", cover_style="warning")
    poster = lw.choose_poster(lesson, tmp_path / "poster.png")
    assert Path(poster["path"]).exists() and poster["score"] > 0
    lesson.palette = poster["palette"]
    assert validate(lesson) == []
    pal = poster["palette"]
    def rgb(h):
        h = h.lstrip("#"); return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))
    assert contrast(rgb(pal["foreground"]), rgb(pal["background"])) >= 4.5
    assert lesson.tags()["palette_bg"] == pal["background"]
    assert lesson.tags()["hook_pattern"] == "mistake"


def test_copyright_preflight_rectifies_before_publish():
    lesson = build_lesson(SPEC, dict(BRIEF), "SPARKFIX")
    clean = lw.copyright_preflight(lesson, "Original script about Spark skew.",
                                   "Comment SPARKFIX for the free PDF")
    assert clean["status"] in ("pass", "rectified")
    bad = lw.copyright_preflight(
        lesson, "Watch the disney logo animation now please today.",
        "Comment SPARKFIX")
    assert bad["status"] in ("rectified", "escalated")
    if bad["rectified_script"]:
        assert "disney" not in bad["rectified_script"].lower()


def test_pipeline_source_wires_all_four():
    src = (Path(__file__).resolve().parents[2]
           / "src/content_platform/core/pipeline.py").read_text()
    for needle in ("analytics_choice", "research_match", "enrich_brief",
                   "choose_poster", "copyright_preflight",
                   "poster_path=_poster", "guides_qa"):
        assert needle in src, needle
