"""Uniqueness + combinatorial variation engine (18 Dec 2026 user mandate).

Every reel must be unique in everything — colour, format, concept, fonts,
animations, layout, mascot, CTA, voice pace. Dimensions are enumerated as a
mixed-radix permutation space and walked in a deterministic shuffled order
(Feistel permutation over the index), so no combination repeats until the
space is exhausted. A uniqueness critic compares the candidate fingerprint
against recent history and re-rolls to the next combination when too similar
(anti-repeat windows per dimension). History lives in
data/uniqueness/history.json and is committed by the workflow persist step.
"""
from __future__ import annotations

import colorsys
import hashlib
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
HISTORY_PATH = ROOT / "data" / "uniqueness" / "history.json"

# --- Combinatorial dimensions (palette x format x font x layout x mascot
#     x CTA x voice pace x animation-sequence seed x colour scheme) --------
FORMATS = ["trap", "list", "split", "kinetic", "screen", "cinematic",
           "manual"]  # manual = book-on-stage (@elevatedecodes transfer)
FONT_PAIRS = [
    {"id": "poppins-jetbrains", "headline": "Poppins", "mono": "JetBrains Mono"},
    {"id": "grotesk-plex", "headline": "Space Grotesk", "mono": "IBM Plex Mono"},
    {"id": "archivo-jetbrains", "headline": "Archivo", "mono": "JetBrains Mono"},
    {"id": "sora-plex", "headline": "Sora", "mono": "IBM Plex Mono"},
    {"id": "manrope-jetbrains", "headline": "Manrope", "mono": "JetBrains Mono"},
    {"id": "grotesk-jetbrains", "headline": "Space Grotesk", "mono": "JetBrains Mono"},
    # Marker-display pairings (@elevatedecodes): OFL Caveat / Patrick Hand.
    {"id": "caveat-plex", "headline": "Caveat", "mono": "IBM Plex Mono"},
    {"id": "patrick-jetbrains", "headline": "Patrick Hand", "mono": "JetBrains Mono"},
]
LAYOUTS = ["left-hero", "center-stage", "bottom-third", "top-heavy", "offset-right", "full-bleed"]
MASCOTS = ["orb", "cube", "ring", "spark", "bot", "none"]
CTA_VARIANTS = ["comment-thread", "keyword-stamp", "dm-card", "keyword-pill", "split-cta"]
VOICE_PACES = [0.92, 1.0, 1.08, 1.16]          # relative TTS pace multiplier
SCHEMES = ["analogous", "triadic", "complementary", "split-complementary", "tetradic"]
HUE_STEPS = 24                                  # generated palettes, not 4 fixed
ANIM_SEEDS = 12                                 # recipe-sequence rotations
# Sticker/animation packs (@surya_kethepalli scrapbook transfer): rendered
# procedurally in Remotion (remotion/src/stickers.tsx), max 2 per scene.
STICKER_PACKS = ["none", "ransom-tiles", "torn-paper", "emoji-pop",
                 "doodle-arrows", "pill-badges", "lottie-burst", "die-cut-icons"]
MAX_STICKERS_PER_SCENE = 2
# Light paper families (@elevatedecodes) vs the dark jewel base: instant
# visual variety across consecutive reels.
THEMES = ["dark", "light-paper", "light-pastel"]

DIMENSIONS: list[tuple[str, int]] = [
    ("hue", HUE_STEPS), ("scheme", len(SCHEMES)), ("format", len(FORMATS)),
    ("font", len(FONT_PAIRS)), ("layout", len(LAYOUTS)),
    ("mascot", len(MASCOTS)), ("cta", len(CTA_VARIANTS)),
    ("pace", len(VOICE_PACES)), ("anim", ANIM_SEEDS),
    ("sticker", len(STICKER_PACKS)), ("theme", len(THEMES)),
]
SPACE_SIZE = 1
for _name, _n in DIMENSIONS:
    SPACE_SIZE *= _n  # 24*5*7*8*6*6*5*4*12*8*3 = 1,393,459,200 combinations

ANTI_REPEAT_WINDOW = 6        # reels before a dimension value may repeat
SIMILARITY_LIMIT = 0.45       # max fingerprint overlap vs any recent reel


def _feistel(index: int, size: int, rounds: int = 6) -> int:
    """Deterministic permutation of [0, size): shuffled walk, no repeats."""
    if size <= 1:
        return 0
    bits = max(2, size.bit_length())
    half = bits // 2
    mask = (1 << half) - 1
    x = index % size
    while True:
        left, right = x >> half, x & mask
        for r in range(rounds):
            f = int(hashlib.sha256(f"uniq:{r}:{right}".encode()).hexdigest()[:8], 16) & mask
            left, right = right, left ^ f
        y = (left << half) | right
        if y < size:
            return y
        x = y  # cycle-walking keeps it a true permutation of [0, size)


def combo_at(position: int) -> dict[str, int]:
    """The combination at shuffled position `position` in the space."""
    index = _feistel(position, SPACE_SIZE)
    combo: dict[str, int] = {}
    for name, n in DIMENSIONS:
        combo[name] = index % n
        index //= n
    combo["index"] = _feistel(position, SPACE_SIZE)
    combo["position"] = position
    return combo


def _hex(h: float, s: float, v: float) -> str:
    r, g, b = colorsys.hsv_to_rgb(h % 1.0, max(0.0, min(1.0, s)), max(0.0, min(1.0, v)))
    return "#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))


def generate_palette(hue_step: int, scheme: str,
                     theme: str = "dark") -> dict[str, str]:
    """Harmonious generated palette. Dark jewel base by default; light
    paper/pastel families (@elevatedecodes: #F3F4EE paper, stage ellipse,
    ink text, pastel accents) when theme is light-*."""
    h = hue_step / HUE_STEPS
    offsets = {
        "analogous": [0.0, 0.08, 0.16],
        "triadic": [0.0, 1 / 3, 2 / 3],
        "complementary": [0.0, 0.5, 0.08],
        "split-complementary": [0.0, 0.42, 0.58],
        "tetradic": [0.0, 0.25, 0.5, 0.75],
    }[scheme]
    if theme.startswith("light"):
        paper = theme == "light-paper"
        return {
            "base": _hex(h, 0.05 if paper else 0.16, 0.97),
            "base2": _hex(h + 0.03, 0.10 if paper else 0.24, 0.93),
            "primary": _hex(h + offsets[0], 0.72, 0.72),
            "secondary": _hex(h + offsets[1], 0.68, 0.66),
            "tertiary": _hex(h + offsets[2], 0.60, 0.62),
            "ink": "#1a1a1a", "dim": "rgba(26,26,26,0.62)",
            "success": "#1d9e57", "danger": "#d92d20",
            "onPrimary": "#ffffff", "theme": theme,
            "stage": _hex(h, 0.18, 0.84), "highlight": "#d8c690",
            "panel": "rgba(255,255,255,0.82)",
        }
    return {
        "base": _hex(h, 0.72, 0.10), "base2": _hex(h + 0.04, 0.68, 0.20),
        "primary": _hex(h + offsets[0], 0.62, 1.0),
        "secondary": _hex(h + offsets[1], 0.72, 1.0),
        "tertiary": _hex(h + offsets[2], 0.58, 1.0),
        "ink": _hex(h, 0.06, 1.0), "dim": "rgba(255,250,240,0.62)",
        "success": "#2bff88", "danger": "#ff4757",
        "onPrimary": _hex(h, 0.75, 0.12), "theme": "dark",
        "stage": _hex(h, 0.55, 0.22), "highlight": _hex(h + offsets[1], 0.7, 0.55),
        "panel": "rgba(8,4,24,0.72)",
    }


def load_history(path: Path | None = None) -> list[dict[str, Any]]:
    p = path or HISTORY_PATH
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return list(data.get("reels", [])) if isinstance(data, dict) else list(data)
    except (OSError, ValueError):
        return []


def record_history(entry: dict[str, Any], path: Path | None = None) -> None:
    p = path or HISTORY_PATH
    history = load_history(p)
    if any(e.get("combo_id") == entry.get("combo_id") for e in history):
        return
    history.append(entry)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"reels": history[-500:]}, indent=1), encoding="utf-8")


def fingerprint(u: dict[str, Any]) -> dict[str, Any]:
    return {k: u.get(k) for k in
            ("hue", "scheme", "format", "font", "layout", "mascot", "cta",
             "pace", "anim", "sticker_pack", "theme", "topic", "archetype")}


def similarity(a: dict[str, Any], b: dict[str, Any]) -> float:
    keys = [k for k in fingerprint(a) if k not in ("topic",)]
    if not keys:
        return 0.0
    same = sum(1 for k in keys if a.get(k) == b.get(k))
    topic_same = 1.0 if a.get("topic") and a.get("topic") == b.get("topic") else 0.0
    return max(same / len(keys), topic_same)


def uniqueness_blockers(u: dict[str, Any], history: list[dict[str, Any]]) -> list[str]:
    """Critic: exact combo repeat or near-duplicate vs recent reels."""
    blockers = []
    if any(e.get("combo_id") == u.get("combo_id") for e in history):
        blockers.append(f"Combination {u.get('combo_id')} already used")
    for entry in history[-ANTI_REPEAT_WINDOW:]:
        sim = similarity(u, entry)
        if sim > SIMILARITY_LIMIT:
            blockers.append(
                f"Too similar to recent reel {entry.get('combo_id')} ({sim:.0%})")
    return blockers


def pick_combination(topic: str, archetype: str,
                     history: list[dict[str, Any]]) -> dict[str, Any]:
    """Next unused combination, re-rolled until unique vs recent history."""
    used_positions = {int(e.get("position", -1)) for e in history}
    position = (max(used_positions) + 1) if used_positions else 0
    # Deterministic offset so different topics don't collide on a fresh repo.
    if not history:
        position = int(hashlib.sha256(topic.encode()).hexdigest()[:6], 16) % 997
    for _ in range(SPACE_SIZE):
        while position in used_positions:
            position += 1
        combo = combo_at(position)
        candidate = _materialise(combo, topic, archetype)
        if not uniqueness_blockers(candidate, history):
            return candidate
        position += 1  # re-roll: next combination in the shuffled space
    raise RuntimeError("combination space exhausted")  # pragma: no cover


def _materialise(combo: dict[str, int], topic: str, archetype: str) -> dict[str, Any]:
    scheme = SCHEMES[combo["scheme"]]
    font = FONT_PAIRS[combo["font"]]
    theme = THEMES[combo["theme"]]
    sticker_pack = STICKER_PACKS[combo["sticker"]]
    # Opportunity template (@elevatedecodes): announcement -> proof ->
    # numbered curriculum cards -> code proof -> DM CTA, staged as the
    # manual/book-on-stage format. Other dimensions still permute.
    fmt = "manual" if archetype.startswith("opportunity") else FORMATS[combo["format"]]
    return {
        "combo_id": f"u{combo['index']:08d}",
        "position": combo["position"], "index": combo["index"],
        "space_size": SPACE_SIZE,
        "hue": combo["hue"], "scheme": scheme,
        "palette": generate_palette(combo["hue"], scheme, theme),
        "format": fmt,
        "font": font["id"], "font_pair": font,
        "layout": LAYOUTS[combo["layout"]],
        "mascot": MASCOTS[combo["mascot"]],
        "cta": CTA_VARIANTS[combo["cta"]],
        "pace": VOICE_PACES[combo["pace"]],
        "anim": combo["anim"],
        "sticker_pack": sticker_pack,
        "sticker_seed": combo["index"] % 1_000_003,
        "max_stickers_per_scene": MAX_STICKERS_PER_SCENE,
        "theme": theme,
        "topic": topic, "archetype": archetype,
    }


def apply_uniqueness(spec: dict[str, Any],
                     history: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Attach the unique combination to a spec (all reel types)."""
    history = load_history() if history is None else history
    u = pick_combination(str(spec.get("topic", "")), str(spec.get("archetype", "")), history)
    spec["uniqueness"] = u
    spec["format"] = u["format"]
    spec["voice_pace"] = u["pace"]
    return spec
