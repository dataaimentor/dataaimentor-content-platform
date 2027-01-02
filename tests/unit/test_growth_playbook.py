"""Tests for the growth playbook: hooks, captions and topic supply."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from content_platform.generators.caption_generator import CaptionGenerator
from content_platform.intelligence.growth_playbook import (
    BANK_HOOKS,
    GROWTH_TOPICS,
    apply_curated_hook,
    hashtags_for,
    playbook_entry,
)
from content_platform.intelligence.topic_deduplication import TopicDeduplicator
from content_platform.intelligence.topic_discovery import CURATED_TOPIC_BANK, TOPIC_BANK, TopicDiscovery
from content_platform.quality.factual_checks import run_factual_checks
from content_platform.utils.config_loader import load_platform_config


def test_every_hook_is_short_and_passes_factual_checks() -> None:
    rules = load_platform_config().quality_rules
    entries = [*GROWTH_TOPICS, *BANK_HOOKS.values()]
    for entry in entries:
        hook = entry["hook"]
        assert 5 <= len(hook) <= 55, hook
        assert entry["question"].endswith(("?", ".")), entry["question"]
        spec = {"hook": hook, "references": ["https://example.org"]}
        assert run_factual_checks(spec, rules) == [], hook


def test_bank_hooks_point_at_real_bank_topics() -> None:
    bank = {t["topic"] for t in CURATED_TOPIC_BANK}
    assert set(BANK_HOOKS) <= bank


def test_growth_topics_are_not_duplicates_of_the_bank_or_each_other() -> None:
    dedup = TopicDeduplicator()
    seen: list[dict[str, str]] = list(CURATED_TOPIC_BANK)
    for topic in GROWTH_TOPICS:
        result = dedup.check(topic["topic"], topic["learning_objective"], seen)
        assert not result.is_duplicate, (topic["topic"], result)
        seen.append(topic)


def test_growth_topics_come_first_in_the_bank() -> None:
    assert TOPIC_BANK[0]["topic"] == GROWTH_TOPICS[0]["topic"]
    assert len(TOPIC_BANK) == len(GROWTH_TOPICS) + len(CURATED_TOPIC_BANK)
    assert "hook" not in TOPIC_BANK[0]


def test_apply_curated_hook_overrides_only_known_topics() -> None:
    topic = GROWTH_TOPICS[0]["topic"]
    out = apply_curated_hook(topic, {"hook": "generic", "archetype": "x"})
    assert out["hook"] == GROWTH_TOPICS[0]["hook"]
    assert out["archetype"] == "x"
    assert apply_curated_hook("Unknown topic", {"hook": "keep"})["hook"] == "keep"


def test_caption_opens_with_pdf_cta_then_hook_and_has_one_comment_ask() -> None:
    topic = GROWTH_TOPICS[1]
    spec = {"topic": topic["topic"], "learning_objective": topic["learning_objective"], "references": ["https://x.org"]}
    cap = CaptionGenerator().generate(spec, category=topic["category"], pillar=topic["pillar"])
    lines = cap["caption"].splitlines()
    # The keyword CTA is line 1 (the carousel and reel checks require it there),
    # and the hook follows on line 2.
    assert lines[0].startswith("📘 Comment ")
    assert "DM you the free" in lines[0] and lines[0].endswith("PDF.")
    assert lines[1] == topic["hook"]
    # One comment ask only: the PDF keyword. The playbook question is returned for
    # on-screen use and must not compete with the keyword in the caption.
    assert cap["question"] == topic["question"]
    assert topic["question"] not in cap["caption"]
    assert cap["caption"].count("Comment ") == 1
    assert "Reference:" not in cap["caption"]
    assert "Learning objective:" not in cap["caption"]
    assert cap["hashtags"] == hashtags_for(topic["category"], topic["pillar"])
    assert 3 <= len(cap["hashtags"]) <= 6


def test_caption_for_topic_without_playbook_entry_uses_spec_hook() -> None:
    spec = {"topic": "Some Other Topic", "hook": "A model hook.", "learning_objective": "Learn it."}
    cap = CaptionGenerator().generate(spec, category="RAG", pillar="AI Engineering")
    lines = cap["caption"].splitlines()
    assert lines[0].startswith("📘 Comment ")
    assert lines[1] == "A model hook."
    assert "#aiengineering" in cap["hashtags"]


def _item(topic: str, days_ago: int) -> dict[str, str]:
    stamp = datetime.now(timezone.utc) - timedelta(days=days_ago)
    return {"topic": topic, "learning_objective": "", "created_at": stamp.isoformat()}


def test_next_topic_prefers_fresh_topics() -> None:
    picked = TopicDiscovery().next_topic([])
    assert picked is not None
    assert picked["topic"] == TOPIC_BANK[0]["topic"]


def test_next_topic_reuses_least_recent_topic_when_none_has_rested() -> None:
    items = [_item(t["topic"], days_ago=5) for t in TOPIC_BANK]
    least_recent = TOPIC_BANK[10]["topic"]
    items = [i for i in items if i["topic"] != least_recent] + [_item(least_recent, days_ago=20)]
    picked = TopicDiscovery().next_topic(items, cooldown_days=30)
    assert picked is not None
    assert picked["topic"] == least_recent


def test_next_topic_picks_topic_past_cooldown() -> None:
    items = [_item(t["topic"], days_ago=5) for t in TOPIC_BANK]
    rested = TOPIC_BANK[7]["topic"]
    items = [i for i in items if i["topic"] != rested] + [_item(rested, days_ago=45)]
    picked = TopicDiscovery().next_topic(items, cooldown_days=30)
    assert picked is not None
    assert picked["topic"] == rested


def test_playbook_entry_is_case_insensitive() -> None:
    assert playbook_entry(GROWTH_TOPICS[2]["topic"].upper()) is not None
    assert playbook_entry("") is None
    json.dumps(GROWTH_TOPICS)  # serialisable for archives
