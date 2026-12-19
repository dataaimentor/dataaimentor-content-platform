"""Loop-until-publish: failures loop to owners, publish is the only exit."""
from __future__ import annotations

import pytest

from content_platform.core.autonomous_loop import (
    LoopExhausted, LoopPolicy, classify_failure, route_failure,
    run_until_published, strict_visual_blockers,
)

FAST = LoopPolicy(max_attempts=4, max_per_class=2, deadline_seconds=60,
                  publish_retries=3, backoff_base_seconds=0.0,
                  backoff_cap_seconds=0.0, alternate_topic_after=2)


def _ok(topic="Spark Joins"):
    return {"brief": {"topic": topic},
            "items": [{"approved": True, "format": "reel",
                       "content_id": "c1"}]}


def test_classify_and_route():
    assert classify_failure("OpenRouter 402 credits") == "model_credits"
    assert classify_failure("429 rate limit") == "model_rate_limit"
    assert classify_failure("layout overlap: hero clipped") == "visual_qa"
    route = route_failure("qa", "layout overlap hero empty panel")
    assert "design" in route["department"]
    assert route["repair_ladder"][0] == "design_rework"
    route = route_failure("publish", "Meta graph api publish failed")
    assert route["department"] == "ops"
    assert route["agent"] == "publisher_agent"


def test_generate_failure_loops_with_repair_then_publishes():
    calls = []

    def generate(ctx):
        calls.append(ctx)
        if ctx["attempt"] == 1:
            raise RuntimeError("OpenRouter 402 credits exhausted")
        return _ok()

    out = run_until_published(generate, lambda r, c: {"results": [
        {"status": "ok", "permalink": "https://instagram.com/reel/x"}]},
        policy=FAST, sleep=lambda s: None)
    assert out["published"] and out["attempt"] == 2
    assert calls[1]["repair"] == "alternate_free_model"
    assert calls[1]["route"]["failure_class"] == "model_credits"


def test_qa_blocked_loops_never_empty_slot():
    def generate(ctx):
        if ctx["attempt"] < 3:
            return {"brief": {"topic": "T"}, "items": [
                {"approved": False, "format": "reel",
                 "blockers": ["layout overlap: hero empty"]}]}
        return _ok("Alternate Topic")

    out = run_until_published(generate, lambda r, c: {"status": "ok"},
                              policy=FAST, sleep=lambda s: None)
    assert out["published"] and out["attempt"] == 3
    assert out["loop_ledger"]["attempts"] >= 2


def test_publish_retries_same_media_before_regenerating():
    gens, pubs = [], []

    def generate(ctx):
        gens.append(ctx)
        return _ok()

    def publish(result, ctx):
        pubs.append(ctx)
        if len(pubs) < 3:
            raise RuntimeError("Meta container error, try again")
        return {"results": [{"status": "ok"}]}

    out = run_until_published(generate, publish, policy=FAST,
                              sleep=lambda s: None)
    assert out["published"] and len(gens) == 1 and len(pubs) == 3


def test_publish_failure_regenerates_with_alternate_topic():
    topics = []

    def generate(ctx):
        topic = "B" if ctx["alternate_topic"] else "A"
        topics.append(topic)
        return _ok(topic)

    def publish(result, ctx):
        if result["brief"]["topic"] == "A":
            return {"results": [{"status": "error", "error": "meta fail"}]}
        return {"results": [{"status": "ok"}]}

    policy = LoopPolicy(max_attempts=5, publish_retries=1,
                        backoff_base_seconds=0, backoff_cap_seconds=0,
                        alternate_topic_after=1, deadline_seconds=60)
    out = run_until_published(generate, publish, policy=policy,
                              sleep=lambda s: None)
    assert out["published"] and topics[-1] == "B"


def test_caps_raise_loudly_not_silent_success():
    def generate(ctx):
        raise RuntimeError("render timeout remotion")

    with pytest.raises(LoopExhausted) as exc:
        run_until_published(generate, lambda r, c: {"status": "ok"},
                            policy=FAST, sleep=lambda s: None)
    assert exc.value.ledger  # loud ledger, ops rerun signal
    assert "without a confirmed Instagram publish" in str(exc.value)


def test_final_attempt_guaranteed_fallback_flag():
    seen = []

    def generate(ctx):
        seen.append(ctx["guaranteed_fallback"])
        if not ctx["guaranteed_fallback"]:
            return {"items": [{"approved": False, "format": "reel",
                               "blockers": ["qa_blocked"]}]}
        return _ok()

    out = run_until_published(generate, lambda r, c: {"status": "ok"},
                              policy=FAST, sleep=lambda s: None)
    assert out["published"] and seen[-1] is True and seen[0] is False


def _good_spec():
    return {
        "keyword": "JOINS", "hook": "Your join is lying to you",
        "poster": {"headline": "Your join is lying", "keyword": "JOINS"},
        "outro": {"text": "Follow @dataaimentor Comment JOINS for PDF"},
        "scenes": [
            {"scene_type": "hook", "headline": "Your join is lying",
             "body": "Comment JOINS", "narration": "comment joins now"},
            {"scene_type": "mechanism", "headline": "Rows multiply",
             "body": "Duplicate keys fan out", "checklist": ["a", "b"]},
            {"scene_type": "cta", "headline": "Follow for more",
             "narration": "Follow and comment JOINS for the free PDF"},
        ],
    }


def test_strict_visual_good_spec_passes():
    assert strict_visual_blockers(_good_spec()) == []


def test_strict_visual_catches_fill_hook_outro_safe():
    spec = _good_spec()
    spec["hook"] = "Spark Joins Explained Overview For Beginners Today"
    spec["scenes"][0]["body"] = ""
    spec["scenes"][0]["narration"] = "hello"
    spec["poster"] = {"headline": "x", "keyword": ""}
    spec["scenes"][1] = {"scene_type": "mechanism", "headline": "",
                         "body": "", "hero": {"x": 10, "y": 100, "w": 1200}}
    spec["outro"] = {"text": "Thanks for watching"}
    spec["scenes"] = spec["scenes"][:2]
    blockers = " | ".join(strict_visual_blockers(spec))
    assert "generic" in blockers
    assert "keyword JOINS not" in blockers
    assert "empty" in blockers
    assert "safe" in blockers
    assert "follow" in blockers and "comment" in blockers
