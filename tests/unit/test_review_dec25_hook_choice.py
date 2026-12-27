"""Hook opener chosen from numbers (25 Dec 2026): own reels, then competitor
outliers, then rotation; no more 'Stop breaking X in production' fallback."""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from content_platform.guides_lesson import hook_bank as hb
from content_platform.guides_lesson.adapter import _hook
from content_platform.guides_lesson.analytics import pattern_weights
from content_platform.guides_lesson.contract import CONCRETE, GENERIC_HOOK, LIMITS


def test_every_template_passes_the_contract():
    for p in hb.PATTERNS:
        for seed in range(3):
            for t in ("Star Schema Grain Mistakes", "Delta Lake Liquid Clustering vs Partitioning",
                      "SQL Trap #4: COUNT(column) skips NULLs", "dbt"):
                h = hb.hook_for(p, t, seed=seed, keyword="GRAIN")
                assert len(h) <= LIMITS["cover"] and CONCRETE.search(h), h
                assert not GENERIC_HOOK.search(h) and "GRAIN" not in h.upper(), h
                assert not h.rstrip(" ?.").split(":")[0].endswith((" vs", " for")), h


def test_own_numbers_win(tmp_path):
    pick = hb.choose_pattern({"question": 1.4, "mistake": 0.9}, [], tmp_path)
    assert pick == {"pattern": "question", "source": "own analytics",
                    "weights": {"question": 1.4, "mistake": 0.9}}


def test_competitors_when_we_have_no_numbers(tmp_path):
    (tmp_path / "data" / "competitor_intel").mkdir(parents=True)
    (tmp_path / "data" / "competitor_intel" / "latest.json").write_text(json.dumps({"analyses": [
        {"views_per_follower": 2.0, "efficiency_outlier": True,
         "hook_patterns": {"statement": 20, "number": 5}},
        {"views_per_follower": 0.01, "hook_patterns": {"negative": 9}}]}))
    pick = hb.choose_pattern({}, [], tmp_path)
    assert pick["pattern"] == "number" and pick["source"] == "competitor outliers"


def test_rotation_skips_killed_patterns(tmp_path):
    seen = {hb.choose_pattern({}, ["mistake"], tmp_path,
                              today=dt.date(2026, 12, 25) + dt.timedelta(d))["pattern"]
            for d in range(10)}
    assert "mistake" not in seen and len(seen) == len(hb.PATTERNS) - 1


def test_old_fallback_is_gone():
    h = _hook("Star Schema Grain Mistakes", "Why star schemas matter", "number", "GRAIN")
    assert not h.lower().startswith("stop breaking") and h[0].isdigit()
    assert _hook("x", "Stop breaking Spark in production", "receipt").startswith(("I ran", "Same"))


def test_watch_time_counts():
    base = {"hook_pattern": "a", "skip_rate": 90, "views": 100}
    long = [dict(base, hook_pattern="long", avg_watch_ms=15000)] * 2
    short = [dict(base, hook_pattern="short", avg_watch_ms=2000)] * 2
    w = pattern_weights(long + short)
    assert w["long"] > w["short"]
