from content_platform.intelligence.growth_playbook import (
    GROWTH_TOPICS, HOOK_FORMULA_TYPES, hook_formula, playbook_entry)
from content_platform.agents.motion_studio import ARCHETYPES, HOOK_FORMULAS
from content_platform.agents.content_strategy_agent import ContentStrategyAgent

def test_seven_hook_types_with_templates():
    assert len(HOOK_FORMULA_TYPES) == 7
    ids = [h["id"] for h in HOOK_FORMULA_TYPES]
    assert len(set(ids)) == 7
    for h in HOOK_FORMULA_TYPES:
        assert "{" in h["template"] and h["example"]
        assert hook_formula(h["id"]) == h
    assert hook_formula("nope") is None

def test_hook_topic_in_bank_with_keyword_angle():
    entry = playbook_entry("7 Hook Formulas for Data and AI Reels")
    assert entry and "first 3 seconds" in entry["hook"]
    assert GROWTH_TOPICS[0]["topic"].startswith("7 Hook Formulas")

def test_archetype_and_strategy_prompt():
    assert any(a["id"] == "hook_formula_list" for a in ARCHETYPES)
    assert "story open" in HOOK_FORMULAS
    _, user = ContentStrategyAgent.__new__(ContentStrategyAgent).build_prompts(
        {"brief": {"topic": "x"}})
    assert "hook_type" in user and "unpopular_opinion" in user
