import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from content_platform.guides_lesson.analytics import (  # noqa: E402
    archetype_scores, is_underperformer, killed, normalize, pattern_weights)
from content_platform.guides_lesson.contract import (  # noqa: E402
    COVER_STYLES, LessonSpec, Scene, contrast, validate)
from content_platform.guides_lesson.renderer import draw_scene, fit_font  # noqa: E402
from PIL import ImageDraw, Image  # noqa: E402


def spec(**kw):
    scenes = [
        Scene("hook", "Your JOIN duplicated 4x rows",
              "Your join duplicated every row four times, and the dashboard still looked completely normal to everyone watching it.",
              items=["✗ Before: 10k rows", "✓ After fix: 2.5k rows"]),
        Scene("compare", "Fan-out hides in plain sight",
              "One customer matches four orders, so revenue gets counted four separate times in every single report you ship.",
              items=["✗ Sum after join", "✓ Aggregate first"]),
        Scene("code", "Aggregate before you join",
              "Aggregate orders first, then join once. The grain stays one row per customer.",
              code=["WITH o AS (", " SELECT cust, SUM(amt) s", " FROM orders GROUP BY 1)", "SELECT * FROM cust JOIN o USING(cust)"]),
        Scene("stat", "One grain check saves hours",
              "Check row counts before and after every join. A jump means fan-out, not growth, and it will mislead every decision after that.",
              stat="4x", stat_label="inflated revenue from one fan-out join"),
        Scene("points", "Run these 3 checks",
              "Count rows, check grain, compare totals. Thirty seconds catches the silent bug.",
              items=["Count before / after", "Name the grain", "Compare source total"]),
        Scene("recap", "Grain first, join second",
              "Grain first, join second. Comment JOINGRAIN and I will DM the free PDF checklist.",
              items=["✓ Aggregate first", "✓ Verify row count"]),
    ]
    d = dict(topic="SQL join fan-out", keyword="JOINGRAIN",
             hook="Your JOIN duplicated 4x rows", cover_style="negative", scenes=scenes)
    d.update(kw)
    return LessonSpec(**d)


def test_valid_spec_passes():
    assert validate(spec()) == []
    assert 85 <= spec().narration_words <= 140


def test_cover_styles_and_generic_hook_banned():
    assert COVER_STYLES == ("question", "negative", "warning", "number", "versus")
    assert any("generic" in b for b in validate(spec(hook="Why SQL joins matter")))
    assert any("cover_style" in b for b in validate(spec(cover_style="logo")))


def test_keyword_not_in_opening_but_in_recap():
    s = spec(); s.scenes[0].narration += " Comment JOINGRAIN now please today."
    assert any("opening" in b for b in validate(s))


def test_no_locked_scaffolding():
    s = spec(); s.scenes[1].headline = "3 FIXES LOCKED"
    assert any("scaffolding" in b for b in validate(s))


def test_char_limits_fail_closed():
    s = spec(); s.scenes[1].headline = "x" * 60
    assert any("headline" in b for b in validate(s))


def test_contrast_and_font_floor():
    assert contrast((245, 247, 255), (13, 18, 38)) >= 4.5
    d = ImageDraw.Draw(Image.new("RGB", (1080, 400)))
    assert fit_font(d, "Short", 900, 92).size == 92
    try:
        fit_font(d, "x" * 80, 300, 92)
        raise AssertionError("should raise at floor")
    except ValueError:
        pass


def test_draw_scene_safe_canvas():
    img = draw_scene(spec(), spec().scenes[0], 0.5, 0)
    assert img.size == (1080, 1920)


def _rec(i, **kw):
    r = {"media_id": str(i), "timestamp": f"2026-12-{10+i:02d}",
         "views": 120, "comments": 0, "follows": 0, "skip_rate": 95,
         "hook_pattern": "song", "archetype": "song_reel", "format": "song_reel"}
    r.update(kw); return r


def test_analytics_kill_after_3():
    recs = [_rec(i) for i in range(3)]
    assert is_underperformer(recs[0])
    assert killed(recs, "format") == {"song_reel"}
    assert killed(recs, "hook_pattern") == {"song"}
    assert pattern_weights(recs) == {}
    assert archetype_scores(recs) == {}


def test_analytics_weights_real_schema():
    recs = [_rec(i, skip_rate=60, comments=6, follows=3, hook_pattern="mistake",
                 archetype="guides_lesson", format="guides_lesson") for i in range(3)]
    assert pattern_weights(recs)["mistake"] > 0
    assert archetype_scores(recs)["guides_lesson"] > 0


def test_normalize_skip_fraction():
    r = normalize({"id": "1"}, {"views": 100, "reels_skip_rate": 0.92, "comments": 2})
    assert r["skip_rate"] == 92.0 and r["views"] == 100


def test_song_disabled_config():
    cfg = json.loads((Path(__file__).resolve().parents[2] /
                      "config/guides_lesson.json").read_text())
    assert cfg["song_format_enabled"] is False
    assert cfg["primary_renderer"].startswith("guides-lesson")


def test_adapter_drops_song_locked_and_keyword_opening():
    from content_platform.guides_lesson.adapter import build_lesson
    spec_in = {"topic": "Spark partitioning", "hook": "Why Spark matters",
               "scenes": [
                   {"scene_type": "hook", "headline": "x", "narration": "Comment SPARK for the free PDF"},
                   {"scene_type": "promise", "headline": "3 fixes. Locked.", "body": "We unlock them", "narration": "Here are fixes"},
                   {"scene_type": "mechanism", "headline": "Shuffle explodes cost",
                    "body": "Tiny partitions create thousands of tasks and slow every stage down badly",
                    "narration": "Tiny partitions create thousands of tasks. Each task adds scheduling overhead and shuffle files everywhere."},
                   {"scene_type": "comparison", "headline": "Before versus after",
                    "body": "Repartition by key before the join to balance the heavy hitters",
                    "narration": "Repartition by the join key first. Balanced partitions finish together instead of one straggler running alone."},
                   {"scene_type": "cta", "headline": "Comment SPARK", "narration": "Comment SPARK"}]}
    brief = {"topic": "Spark partitioning",
             "technical_explanation": "Partition count controls parallelism and shuffle size. Skewed keys overload single executors while others idle. Salting or repartitioning spreads the hot key across many tasks.",
             "learning_objective": "Partition by grain, then verify skew"}
    lesson = build_lesson(spec_in, brief, "SPARK")
    assert validate(lesson) == []
    assert "LOCKED" not in " ".join(s.headline for s in lesson.scenes).upper()
    assert "SPARK" not in lesson.scenes[0].narration
