"""SAMPLING-reel layout regression: zones, ransom, captions, outro."""
from pathlib import Path

from content_platform.agents.shotcraft import layout_overlap_blockers

ROOT = Path(__file__).resolve().parents[2]
REEL = (ROOT / "remotion/src/Reel.tsx").read_text()
STICKERS = (ROOT / "remotion/src/stickers.tsx").read_text()
SAFE = (ROOT / "remotion/src/safe.ts").read_text()


def test_zone_contract_constants():
    assert "contentBottom: 1152" in SAFE
    assert "captionTop: 1208" in SAFE and "captionHeight: 164" in SAFE
    assert "headerHeight: 76" in SAFE
    # caption band starts below content band with a gap
    assert 1208 > 1152


def test_ransom_single_row_skips_long_kicker():
    assert "clean.length > 12" in STICKERS
    assert 'flexWrap: "nowrap"' in STICKERS
    assert "SuppressEyebrowCtx" in REEL  # no duplicate eyebrow+tiles


def test_captions_outside_recipe_transform():
    assert REEL.index("<Captions") > REEL.index("recipeTransform(scene.recipe")
    assert "top: SAFE.captionTop" in REEL


def test_colliding_overlays_disabled():
    for name in ("chart-live-grow", "gauge-readout", "cursor-click-proof",
                 "chip-select-blackout", "timeline-travel"):
        assert f'case "{name}":' not in REEL


def test_outro_logo_follow_comment_keyword():
    outro = REEL[REEL.index("const Outro:"):REEL.index("const SceneView:")]
    assert "width: 320" in outro and "logo" in outro
    assert "Follow" in outro and "{handle}" in outro
    assert "Comment {keyword} for the free PDF" in outro
    assert "totalFrames - FPS * 2" in REEL  # last 2s


def test_spoken_cta_comment_and_follow_all_modes():
    gen = (ROOT / "src/content_platform/generators/reel_generator.py").read_text()
    assert gen.count("Follow @dataaimentor for Data and AI learning") >= 4
    assert "Comment {kw}" in gen


def test_overlap_blockers_catastrophic():
    spec = {"scenes": [
        {"scene_type": "promise", "headline": "Never tune both simultaneously ever",
         "checklist": ["a", "b", "c"], "shot_recipe": "gauge-readout"},
        {"scene_type": "cta", "headline": "Comment X", "narration": "bye"},
    ]}
    blockers = layout_overlap_blockers(spec)
    assert any("gauge-readout" in b for b in blockers)
    assert any("outro/cta narration" in b for b in blockers)


def test_clean_spec_no_blockers():
    spec = {"scenes": [
        {"scene_type": "promise", "headline": "3 fixes locked",
         "checklist": ["Trap", "Fix", "Rule"], "shot_recipe": "deck-deal-flyin"},
        {"scene_type": "cta", "headline": "Comment SAMPLING",
         "narration": "Comment SAMPLING and I will DM you the free PDF. "
                      "Follow @dataaimentor for Data and AI learning."},
    ]}
    assert layout_overlap_blockers(spec) == []
