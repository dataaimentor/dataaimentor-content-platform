"""Viral hook formulas (27 Dec 2026): start-over / stopped-habit-30-days /
worst-advice / result-without-extra-work, adapted structure only.
Caption line1 keyword CTA, line2 hook, line3 save/follow. Patterns judged
on skip/comments/follows."""
from __future__ import annotations

import datetime as dt

from content_platform.generators.caption_generator import CaptionGenerator
from content_platform.guides_lesson import hook_bank as hb
from content_platform.guides_lesson.adapter import _hook
from content_platform.guides_lesson.analytics import caption_hook, normalize, pattern_weights
from content_platform.guides_lesson.contract import CONCRETE, GENERIC_HOOK, LIMITS

TOPICS = ("LEFT JOIN row duplication", "Delta Lake Liquid Clustering vs Partitioning",
          "SQL Trap #4: COUNT(column) skips NULLs", "dbt snapshots")


def test_viral_templates_pass_contract_and_score():
    for p in hb.VIRAL_PATTERNS:
        for seed in range(3):
            for t in TOPICS:
                h = hb.hook_for(p, t, seed=seed, keyword="GRAIN")
                assert len(h) <= LIMITS["cover"] and CONCRETE.search(h), h
                assert not GENERIC_HOOK.search(h) and "GRAIN" not in h.upper(), h
                assert hb.score_hook(h, p, "GRAIN")["score"] >= 70, h


def test_score_hook_rejects_generic_and_keyword_opener():
    assert hb.score_hook("Learn SQL joins explained", "worst_advice")["score"] < 70
    assert hb.score_hook("Comment GRAIN for the free PDF", "start_over", "GRAIN")["score"] < 70
    assert hb.score_hook("Worst join advice, and it was wrong", "worst_advice")["score"] >= 70


def test_adapter_replaces_model_hook_ignoring_formula():
    h = _hook("LEFT JOIN row duplication", "1 WHERE clause breaks your LEFT JOIN",
              "worst_advice", "LEFTJOIN")
    assert "advice" in h.lower(), h
    keep = _hook("LEFT JOIN row duplication", "Worst join advice, and it was wrong",
                 "worst_advice", "LEFTJOIN")
    assert keep.startswith("Worst join advice")


def test_exploration_slot_for_untested_viral(tmp_path):
    day = dt.date(2026, 12, 27)
    while day.toordinal() % 3 != 0:
        day += dt.timedelta(days=1)
    pick = hb.choose_pattern({"mistake": 2.0}, [], tmp_path, today=day,
                             tested_counts={"mistake": 9})
    assert pick["pattern"] in hb.VIRAL_PATTERNS
    assert pick["source"] == "viral formula exploration"
    # Once every viral pattern has 2 measured reels, own numbers win again.
    tested = {p: 2 for p in hb.VIRAL_PATTERNS}
    pick = hb.choose_pattern({"mistake": 2.0}, [], tmp_path, today=day,
                             tested_counts=tested)
    assert pick["pattern"] == "mistake" and pick["source"] == "own analytics"
    # Killed viral pattern never explores.
    pick = hb.choose_pattern({}, list(hb.VIRAL_PATTERNS), tmp_path, today=day,
                             tested_counts={})
    assert pick["pattern"] not in hb.VIRAL_PATTERNS


def test_analytics_tags_viral_patterns_from_caption_line2():
    cases = {
        "Starting dbt from zero? Avoid this trap": "start_over",
        "I stopped this join habit for 30 days": "stopped_habit",
        "Worst partition advice, and it was wrong": "worst_advice",
        "Same result, 0 extra queries": "result_no_extra",
    }
    for hook, want in cases.items():
        cap = f"📘 Comment GRAIN and I'll DM you the free 20-page Grain PDF.\n{hook}\n🔖 Save"
        assert caption_hook(cap) == hook
        rec = normalize({"id": "1", "caption": cap}, {"views": 100})
        assert rec["hook_pattern"] == want, (hook, rec["hook_pattern"])


def test_weights_judge_skip_comments_follows_not_views():
    base = {"views": 100, "avg_watch_ms": 5000, "saves": 0, "shares": 0}
    good = [dict(base, hook_pattern="worst_advice", skip_rate=45,
                 comments=3, follows=2)] * 2
    bad = [dict(base, hook_pattern="mistake", skip_rate=95,
                comments=0, follows=0, views=5000)] * 2
    w = pattern_weights(good + bad)
    assert w["worst_advice"] > w.get("mistake", 0)


def test_caption_order_keyword_hook_save_follow():
    out = CaptionGenerator().generate(
        {"topic": "LEFT JOIN row duplication",
         "hook": "Worst join advice, and it was wrong",
         "learning_objective": "Spot fan-out before it doubles revenue rows."},
        per_reel={"keyword": "LEFTJOIN", "title": "Left Join Traps",
                  "pages": 24, "url": "https://example.invalid/x.pdf"})
    lines = out["caption"].splitlines()
    assert lines[0].startswith("📘 Comment LEFTJOIN"), lines[:3]
    assert lines[1] == "Worst join advice, and it was wrong"
    assert "Save this" in lines[2] and "Follow @dataaimentor" in lines[2]
    assert out["caption"].count("Follow @dataaimentor on Instagram") == 1
    assert lines[-1].startswith("#") and len(lines[-1].split()) <= 5
