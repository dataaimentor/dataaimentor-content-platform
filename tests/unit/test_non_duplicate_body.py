"""Mechanism body must never duplicate headline (semantic restatement)."""
from content_platform.core.autonomous_loop import (
    body_duplicates_headline, guarantee_non_duplicate_bodies,
    shrink_repair_spec, strict_visual_blockers)


def _spec(headline, body):
    return {"topic": "Spark Skew", "keyword": "CHECKS",
            "hook": "Stop skew now",
            "poster": {"hook": "Stop skew now", "keyword": "CHECKS"},
            "scenes": [
                {"scene_type": "hook", "headline": "Stop skew now",
                 "body": "3 fixes. Comment CHECKS",
                 "narration": "Stop skew. Comment CHECKS", "checklist": ["a"]},
                {"scene_type": "mechanism", "headline": headline,
                 "body": body, "narration": "narrate this mechanism now",
                 "checklist": ["x"]},
                {"scene_type": "cta", "headline": "Comment CHECKS",
                 "body": "Free PDF. Follow @dataaimentor.",
                 "narration": "Comment CHECKS and follow"}]}


def test_semantic_restatement_is_duplicate():
    assert body_duplicates_headline(
        "Use repartition for skew",
        "Repartition for skew spreads hot keys evenly.")


def test_shrink_guarantees_non_duplicate_body():
    for headline, body in [
            ("Use repartition for skew",
             "Repartition for skew spreads hot keys evenly."),
            ("Receipts, not promises",
             "Receipts, not promises — real run numbers."),
            ("Fix 1 unlocked", ""),
            ("Comment CHECKS", "Comment CHECKS")]:
        spec = shrink_repair_spec(_spec(headline, body), 1)
        mech = spec["scenes"][1]
        assert len(mech["body"]) >= 5
        assert not body_duplicates_headline(mech["headline"], mech["body"])
        assert not [b for b in strict_visual_blockers(spec)
                    if "duplicates headline" in b]


def test_distinct_body_preserved():
    spec = {"scenes": [{"scene_type": "mechanism",
                        "headline": "Use repartition for skew",
                        "body": "Salting hot keys spreads load across "
                                "executors evenly.", "narration": "x y z"}]}
    guarantee_non_duplicate_bodies(spec)
    assert "Salting" in spec["scenes"][0]["body"]
