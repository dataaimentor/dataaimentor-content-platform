"""CHECKS-reel structure regression: guides dimensions, filled hero."""
from pathlib import Path
from content_platform.agents.shotcraft import layout_overlap_blockers
ROOT = Path(__file__).resolve().parents[2]
REEL = (ROOT / "remotion/src/Reel.tsx").read_text()
STICKERS = (ROOT / "remotion/src/stickers.tsx").read_text()

def test_pills_inside_safe_width_autofit():
    assert "width: SAFE.contentWidth" in STICKERS
    assert "fitFontSize(cat, 330" in STICKERS
    assert "right: 52" not in STICKERS.split("PillBadges")[1].split("Procedural")[0]

def test_manual_panel_filled_not_empty_gradient_book():
    manual = REEL[REEL.index("const ManualScene:"):REEL.index("/* ShotCraft")]
    assert "bookW" not in manual and "bookH" not in manual
    assert "maxHeight: SAFE.contentBottom - SAFE.contentTop" in manual
    assert "cards.map" in manual and "Animated diagram actor INSIDE" in manual
    assert "color: P.ink" in manual  # contrast-safe, not white-on-gradient

def test_poster_outro_structure():
    poster = REEL[REEL.index("const Poster:"):REEL.index("const Outro:")]
    outro = REEL[REEL.index("const Outro:"):REEL.index("const SceneView:")]
    assert "SAFE.contentWidth" in poster and "fitFontSize" in poster
    assert "logo" in poster and "Comment {scene.keyword}" in poster
    assert "width: 320" in outro and "Follow" in outro
    assert "Comment {keyword} for the free PDF" in outro

def test_empty_manual_and_duplicate_blockers():
    spec = {"format": "manual", "scenes": [
        {"scene_type": "mechanism", "headline": "Trap duplicates",
         "body": "Trap duplicates everywhere", "checklist": []}]}
    b = layout_overlap_blockers(spec)
    assert any("duplicates headline" in x for x in b)
