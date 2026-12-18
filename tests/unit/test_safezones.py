"""IG safe zones + HUGE scale (user screenshots, TIMEZONE reel run #89):
captions hidden behind IG bottom UI, mascot over the share rail,
handle under top UI, empty bottom half, clipped ghost word.

Contract (remotion/src/safe.ts): nothing important in the bottom 25%
(y>1440), right rail (x>880, lower 2/3) or top UI (y<220); captions
in the middle-lower band (bottom=580, lower edge y=1340, left of
rail); content distributed y=336..1200 x=56..880 (~76% frame width).
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REEL = (ROOT / "remotion/src/Reel.tsx").read_text(encoding="utf-8")
STICKERS = (ROOT / "remotion/src/stickers.tsx").read_text(encoding="utf-8")
SAFE = (ROOT / "remotion/src/safe.ts").read_text(encoding="utf-8")


def test_safe_zone_constants():
    for token in ("topUi: 220", "headerTop: 248", "contentTop: 336",
                  "contentBottom: 1200", "left: 56", "contentWidth: 824",
                  "rightRailX: 880", "bottomDangerY: 1440",
                  "captionBottom: 580"):
        assert token in SAFE, token
    # Content column ends exactly at the rail; captions end above the
    # bottom danger zone (1920 - 580 = 1340 < 1440).
    assert 56 + 824 == 880
    assert 1920 - 580 < 1440
    # Hero content width is 70-90% of the 1080 frame.
    assert 0.70 <= 824 / 1080 <= 0.90


def test_legacy_unsafe_positions_gone():
    for bad in ("bottom: 104", "bottom: 330", "top: 56", "top: 90",
                "fontSize: 340", "top={520}", "top={640}",
                "top: 1400", "top: 1280", "bottom: 360"):
        assert bad not in REEL, bad
    for bad in ("top: 96,", "top: 150,", "top: 210,", "bottom: 470,",
                "bottom: 500", "1560"):
        assert bad not in STICKERS, bad


def test_captions_and_mascot_use_safe_band():
    assert "bottom: SAFE.captionBottom" in REEL
    assert "width: SAFE.contentWidth" in REEL
    # Mascot in the top-right safe corner, not over the share rail.
    assert "top: SAFE.headerTop, right: 52" in REEL
    # Handle below IG top UI.
    assert "top: SAFE.headerTop + 14" in REEL


def test_ghost_word_fit_to_width():
    assert "ghostLines" in REEL and "fitFontSize(longest" in REEL
    assert 'whiteSpace: "nowrap"' in REEL  # lines pre-split, never clipped


def test_all_formats_present_and_no_progress_or_slide_numbers():
    for fmt in ("trap", "list", "split", "kinetic", "screen",
                "cinematic", "manual"):
        assert f'"{fmt}"' in REEL, fmt
    assert "globalProgress" not in REEL
    assert "UNLOCKED" not in REEL
