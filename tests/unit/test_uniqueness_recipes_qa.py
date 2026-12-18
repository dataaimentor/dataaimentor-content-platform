"""Uniqueness/combinatorial engine, per-recipe branching, warn-only QA."""
from __future__ import annotations

import json
from pathlib import Path

from content_platform.agents.shotcraft import load_recipes, storyboard
from content_platform.agents.uniqueness import (
    SPACE_SIZE, apply_uniqueness, combo_at, generate_palette,
    pick_combination, similarity, uniqueness_blockers,
)
from content_platform.lead_magnet.per_reel import create_fallback_lead_magnet
from content_platform.quality.quality_gate import QualityGate
from content_platform.renderers.remotion_renderer import build_props

ROOT = Path(__file__).resolve().parents[2]


def test_combination_space_is_huge_and_never_repeats():
    assert SPACE_SIZE > 10_000_000
    seen = {combo_at(i)["index"] for i in range(2000)}
    assert len(seen) == 2000  # shuffled walk: no repeat until exhausted


def test_pick_combination_unique_vs_history():
    history = []
    combos = []
    for i in range(12):
        u = pick_combination(f"Topic {i}", "motion_tutorial", history)
        assert not uniqueness_blockers(u, history)
        combos.append(u)
        history.append({**u, "combo_id": u["combo_id"], "position": u["position"]})
    assert len({c["combo_id"] for c in combos}) == 12
    # Anti-repeat: consecutive reels differ in most dimensions.
    for a, b in zip(combos, combos[1:]):
        assert similarity(a, b) <= 0.45


def test_generated_palettes_are_harmonious_and_varied():
    palettes = {json.dumps(generate_palette(h, s), sort_keys=True)
                for h in range(24) for s in
                ("analogous", "triadic", "complementary",
                 "split-complementary", "tetradic")}
    assert len(palettes) == 120
    p = generate_palette(3, "triadic")
    assert p["base"].startswith("#") and p["primary"] != p["secondary"]


def test_apply_uniqueness_sets_all_dimensions():
    spec = {"topic": "Kafka lag", "archetype": "interview_trap", "scenes": []}
    apply_uniqueness(spec, history=[])
    u = spec["uniqueness"]
    for key in ("combo_id", "palette", "format", "font_pair", "layout",
                "mascot", "cta", "pace", "anim"):
        assert u[key]
    assert spec["format"] == u["format"]


def test_every_recipe_has_remotion_branch():
    reel = (ROOT / "remotion" / "src" / "Reel.tsx").read_text(encoding="utf-8")
    for recipe in load_recipes():
        assert f'"{recipe["id"]}"' in reel, recipe["id"]


def test_storyboard_recipe_sequence_varies_with_anim_seed():
    def board(anim):
        spec = {"uniqueness": {"anim": anim}, "scenes": [
            {"scene_type": t, "headline": "H", "duration_sec": 3}
            for t in ("hook", "promise", "unlock", "mechanism", "payoff", "cta")]}
        return [b["recipe"] for b in storyboard(spec)]
    sequences = {tuple(board(a)) for a in range(6)}
    assert len(sequences) > 1
    for seq in sequences:
        assert len(set(seq)) == len(seq)  # no repeat inside one reel


def test_build_props_carries_recipe_and_uniqueness():
    spec = {"topic": "T", "archetype": "motion_tutorial", "format": "list",
            "uniqueness": {"palette": {"base": "#000"}, "font_pair": {"id": "x"},
                           "layout": "center-stage", "mascot": "ring",
                           "cta": "keyword-stamp", "combo_id": "u1"},
            "scenes": [{"scene_type": "hook", "headline": "H", "narration": "n",
                        "shot_recipe": "crash-zoom-hook",
                        "shot_category": "opening"}]}
    props = build_props(spec, [3.0])
    assert props["scenes"][0]["recipe"] == "crash-zoom-hook"
    assert props["format"] == "list" and props["mascot"] == "ring"
    assert props["ctaVariant"] == "keyword-stamp"


class _FakeQa:
    def run(self, payload):
        class R:  # noqa: D401
            data = {"overall_score": 3.2, "approval_recommendation": "reject",
                    "critical_blockers": ["promise mismatch"]}
        return R()


def test_qa_warns_but_publishes_unless_catastrophic():
    gate = QualityGate(_FakeQa(), {"qa_thresholds": {"min_overall_score": 7.5},
                                   "factual_integrity": {}})
    spec = {"topic": "SQL", "references": [{"url": "https://example.com"}],
            "learning_objective": "x", "scenes": [
                {"scene_type": "hook", "headline": "H", "narration": "n"}] * 3}
    result = gate.evaluate("reel", spec)
    assert result.approved and result.warnings  # low score != empty slot


def test_qa_blocks_false_claim():
    gate = QualityGate(_FakeQa(), {
        "qa_thresholds": {},
        "factual_integrity": {"require_sources": False,
                              "forbidden_unverified_phrases": ["never fails"]}})
    spec = {"topic": "SQL", "hook": "This never fails",
            "references": [], "learning_objective": "x", "scenes": []}
    assert not gate.evaluate("reel", spec).approved


def test_fallback_pdf_always_generated(tmp_path):
    spec = {"topic": "Kafka Consumer Lag", "hook": "Lag is lying",
            "scenes": [{"headline": "Check offsets"}]}
    offer = create_fallback_lead_magnet(
        spec, content_id="cnt-test", keyword="KAFKALAG", root=tmp_path)
    assert offer["keyword"] == "KAFKALAG" and offer["pages"] >= 1
    assert Path(offer["path"]).exists()
    registry = json.loads(
        (tmp_path / "data/lead_magnet/registry.json").read_text())
    assert registry["entries"][0]["keyword"] == "KAFKALAG"
