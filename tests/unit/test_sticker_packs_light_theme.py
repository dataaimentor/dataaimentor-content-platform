"""Sticker packs + light-paper/manual format (@surya_kethepalli scrapbook,
@elevatedecodes book-on-stage): uniqueness dimensions, Remotion components,
clutter cap, props threading."""
from __future__ import annotations

from pathlib import Path

from content_platform.agents.motion_studio import ClutterCritic
from content_platform.agents.uniqueness import (
    FONT_PAIRS, FORMATS, MAX_STICKERS_PER_SCENE, SPACE_SIZE, STICKER_PACKS,
    THEMES, apply_uniqueness, fingerprint, generate_palette,
    pick_combination, similarity,
)
from content_platform.renderers.remotion_renderer import build_props

ROOT = Path(__file__).resolve().parents[2]


def test_sticker_pack_dimension_eight_values():
    assert STICKER_PACKS == ["none", "ransom-tiles", "torn-paper", "emoji-pop",
                             "doodle-arrows", "pill-badges", "lottie-burst",
                             "die-cut-icons"]
    assert MAX_STICKERS_PER_SCENE == 2
    assert SPACE_SIZE == 24 * 5 * 7 * 8 * 6 * 6 * 5 * 4 * 12 * 8 * 3


def test_every_pack_has_remotion_component():
    stickers = (ROOT / "remotion/src/stickers.tsx").read_text(encoding="utf-8")
    for pack in STICKER_PACKS:
        assert f'"{pack}"' in stickers, pack
    for component in ("TornPaper", "RansomTiles", "EmojiPop", "DoodleArrows",
                      "PillBadges", "LottieBurst", "DieCutIcons",
                      "StickerLayer", "MAX_STICKERS_PER_SCENE = 2"):
        assert component in stickers, component
    reel = (ROOT / "remotion/src/Reel.tsx").read_text(encoding="utf-8")
    assert "StickerLayer" in reel and "ManualScene" in reel
    assert '"manual"' in reel


def test_light_palettes_and_marker_fonts():
    assert THEMES == ["dark", "light-paper", "light-pastel"]
    assert "manual" in FORMATS
    ids = {p["id"] for p in FONT_PAIRS}
    assert {"caveat-plex", "patrick-jetbrains"} <= ids
    for theme in ("light-paper", "light-pastel"):
        p = generate_palette(4, "analogous", theme)
        assert p["ink"] == "#1a1a1a" and p["theme"] == theme
        assert p["stage"] and p["highlight"] and p["panel"]
    dark = generate_palette(4, "analogous")
    assert dark["theme"] == "dark" and dark["ink"] != "#1a1a1a"


def test_materialised_combo_carries_sticker_and_theme():
    history, combos = [], []
    for i in range(16):
        u = pick_combination(f"Topic {i}", "motion_tutorial", history)
        assert u["sticker_pack"] in STICKER_PACKS
        assert u["theme"] in THEMES
        assert u["max_stickers_per_scene"] == 2
        assert u["palette"]["theme"] == u["theme"]
        combos.append(u)
        history.append({**fingerprint(u), "combo_id": u["combo_id"],
                        "position": u["position"]})
    # Similarity critic sees sticker_pack/theme: identical fingerprints = 1.
    assert similarity(combos[0], combos[0]) == 1.0
    assert "sticker_pack" in fingerprint(combos[0])
    assert "theme" in fingerprint(combos[0])


def test_opportunity_archetype_uses_manual_template():
    spec = {"topic": "Google ADK free course", "archetype": "opportunity_alert",
            "scenes": []}
    apply_uniqueness(spec, history=[])
    assert spec["format"] == "manual"
    assert spec["uniqueness"]["sticker_pack"] in STICKER_PACKS


def test_build_props_threads_sticker_pack():
    spec = {"topic": "T", "archetype": "opportunity_alert", "format": "manual",
            "uniqueness": {"palette": {"base": "#f3f4ee"}, "font_pair": {"id": "caveat-plex"},
                           "layout": "center-stage", "mascot": "none",
                           "cta": "keyword-pill", "combo_id": "u9",
                           "sticker_pack": "ransom-tiles", "sticker_seed": 42,
                           "max_stickers_per_scene": 2, "theme": "light-paper"},
            "scenes": [{"scene_type": "hook", "headline": "H", "narration": "n"}]}
    props = build_props(spec, [3.0])
    assert props["stickerPack"] == "ransom-tiles"
    assert props["stickerSeed"] == 42 and props["maxStickersPerScene"] == 2
    assert props["theme"] == "light-paper" and props["format"] == "manual"
    assert props["category"]


def test_clutter_critic_caps_stickers_at_two():
    critic = ClutterCritic()
    ok = {"uniqueness": {"sticker_pack": "emoji-pop",
                         "max_stickers_per_scene": 2},
          "scenes": [{"scene_type": "hook", "headline": "H", "body": "",
                      "stickers": ["a", "b"]}]}
    assert not critic.review(ok).blockers
    bad = {"uniqueness": {"sticker_pack": "emoji-pop",
                          "max_stickers_per_scene": 5},
           "scenes": [{"scene_type": "hook", "headline": "H", "body": "",
                       "stickers": ["a", "b", "c"]}]}
    assert len(critic.review(bad).blockers) == 2
