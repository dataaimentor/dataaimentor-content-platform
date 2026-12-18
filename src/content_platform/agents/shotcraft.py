"""ShotCraft skill layer: shot recipe cards + storyboard + frame QA.

Inspired by Video ShotCraft (Vincentwei1021/video-shotcraft, Apache-2.0):
124 shot recipe cards, storyboard, real captures, Remotion animation, beat
sync, sound design, frame QA. Cards here (skills/shotcraft/recipes.json)
are original for data/AI reels; no upstream code/assets copied. See NOTICE.
"""
from __future__ import annotations
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
RECIPES_PATH = ROOT / "skills" / "shotcraft" / "recipes.json"

# Beat -> preferred recipe categories (opening first, outro last).
BEAT_CATEGORIES: dict[str, list[str]] = {
    "hook": ["opening"],
    "promise": ["ui-entrance", "rhythm"],
    "unlock": ["effects", "ui-entrance"],
    "mechanism": ["data", "interaction", "camera"],
    "split": ["transition", "data"],
    "payoff": ["data", "rhythm"],
    "cta": ["outro"],
}

COLLIDING_OVERLAYS = {"chart-live-grow", "gauge-readout",
                      "cursor-click-proof", "countdown-scatter",
                      "timeline-travel", "chip-select-blackout"}

def load_recipes(path: Path | None = None) -> list[dict[str, Any]]:
    data = json.loads((path or RECIPES_PATH).read_text(encoding="utf-8"))
    return list(data.get("recipes", []))

def list_shots(category: str | None = None) -> list[dict[str, Any]]:
    recipes = load_recipes()
    return [r for r in recipes if not category or r["category"] == category]

def get_recipe(recipe_id: str) -> dict[str, Any] | None:
    return next((r for r in load_recipes() if r["id"] == recipe_id), None)

def storyboard(spec: dict[str, Any]) -> list[dict[str, Any]]:
    """Map every scene/beat to one shot recipe.

    Recipe choice is seeded by the reel's uniqueness combination (anim
    dimension) so the animation sequence differs per reel and never
    repeats a recipe inside one reel when the pool allows it."""
    recipes = [r for r in load_recipes() if r["id"] not in COLLIDING_OVERLAYS]
    by_cat: dict[str, list[dict[str, Any]]] = {}
    for r in recipes:
        by_cat.setdefault(r["category"], []).append(r)
    used: dict[str, int] = {}
    seen: set[str] = set()
    seed = int((spec.get("uniqueness") or {}).get("anim", 0))
    board = []
    for i, scene in enumerate(spec.get("scenes", [])):
        beat = str(scene.get("scene_type", "mechanism"))
        cats = BEAT_CATEGORIES.get(beat, ["camera"])
        cat = cats[i % len(cats)]
        pool = by_cat.get(cat) or recipes
        idx = used.get(cat, 0)
        recipe = pool[(idx + seed) % len(pool)]
        for _ in range(len(pool)):  # anti-repeat inside the reel
            if recipe["id"] not in seen:
                break
            idx += 1
            recipe = pool[(idx + seed) % len(pool)]
        seen.add(recipe["id"])
        used[cat] = idx + 1
        scene["shot_recipe"] = recipe["id"]
        scene["shot_category"] = cat
        board.append({
            "beat": beat, "recipe": recipe["id"], "category": cat,
            "headline": scene.get("headline", ""),
            "duration_sec": scene.get("duration_sec"),
            "focal": recipe.get("focal", "one object"),
            "qa": recipe.get("qa", []),
        })
    return board

def frame_qa(spec: dict[str, Any]) -> list[str]:
    """Frame-QA critic rules (ShotCraft final-review, minimalist edition)."""
    blockers: list[str] = []
    board = spec.get("storyboard") or []
    if spec.get("scenes") and len(board) != len(spec["scenes"]):
        blockers.append("Storyboard must map every beat to a shot recipe")
    for scene in spec.get("scenes", []):
        if not scene.get("shot_recipe"):
            blockers.append(f"{scene.get('scene_type')} beat has no shot recipe")
        words = len(str(scene.get("headline", "")).split()) + len(str(scene.get("body", "")).split())
        if words > 24:
            blockers.append(f"{scene.get('scene_type')} frame cluttered: {words} words")
        if float(scene.get("duration_sec", 0)) > 6:
            blockers.append(f"{scene.get('scene_type')} beat holds >6s")
    blockers.extend(layout_overlap_blockers(spec))
    cats = [b.get("category") for b in board]
    if board and cats[0] not in ("opening", "typography"):
        blockers.append("First beat must be an opening/typography shot")
    if board and cats[-1] != "outro":
        blockers.append("Final beat must be an outro/CTA shot")
    return blockers

def render_plan(spec: dict[str, Any]) -> dict[str, Any]:
    return {
        "engine": "remotion", "fps": 30, "resolution": "1080x1920",
        "storyboard": spec.get("storyboard") or storyboard(spec),
        "rules": ["one focal object", "no progress bar/slide numbers",
                  "real proof footage", "beat-synced cuts",
                  "english voice, translation-safe"],
    }


# --- Layout zone contract (mirrors remotion/src/safe.ts) ---
# Prevention by construction (Remotion field practice: flow slots +
# reserved zones + measured text), verified here deterministically.
# SAMPLING reel (19 Dec) defects this catches: ransom tiles wrapping
# over the headline, duplicate eyebrow+tiles, cards overflowing into
# the caption band, captions dragged by recipe transforms.
LAYOUT = {
    "header_top": 248, "header_height": 76,
    "content_top": 336, "content_bottom": 1152,
    "caption_top": 1208, "caption_height": 164,
    "content_width": 952, "left": 64, "center_x": 540, "right_rail_x": 950,
}
def _est_headline_height(headline: str, size: int = 112) -> int:
    words = headline.split()[:9]
    if not words:
        return 0
    lines, cur = 1, 0.0
    for w in words:
        ww = len(w) * 0.68 * size
        if cur and cur + 0.3 * size + ww > LAYOUT["content_width"]:
            lines += 1; cur = ww
        else:
            cur += (0.3 * size if cur else 0) + ww
    return int(min(lines, 3) * size * 1.04)

def layout_overlap_blockers(spec: dict[str, Any]) -> list[str]:
    """Catastrophic layout overlaps only — these block publish.

    Renderer auto-fixes by construction (single-row ransom strip,
    reserved caption band, compact cards); anything still estimated
    to collide here is the scrambled/rugged class the owner rejected.
    """
    blockers: list[str] = []
    pack = str((spec.get("uniqueness") or {}).get("sticker_pack")
               or spec.get("sticker_pack") or "")
    band = LAYOUT["content_bottom"] - LAYOUT["content_top"]
    for scene in spec.get("scenes", []):
        beat = scene.get("scene_type", "scene")
        kicker = str(scene.get("kicker") or "")
        # Long ransom kicker: renderer skips the strip by construction
        # (auto-fixed, not catastrophic) — prompts keep kickers <=12.
        if scene.get("shot_recipe") in COLLIDING_OVERLAYS:
            blockers.append(
                f"layout overlap: {beat} recipe "
                f"{scene['shot_recipe']} overlay collides with focal/cards")
        cards = len(scene.get("checklist") or [])
        if cards:
            est = (_est_headline_height(str(scene.get("headline", "")))
                   + 90 + min(cards, 3) * 118 + 40)
            if est > band:
                blockers.append(
                    f"layout overlap: {beat} headline+{cards} cards "
                    f"est {est}px exceeds content band {band}px "
                    f"(would hit caption band)")
        # CHECKS class: empty hero / duplicate text / clipped pills.
        headline = str(scene.get("headline") or "")
        body = str(scene.get("body") or "")
        if body and headline and (headline.lower()[:24] in body.lower() or body.lower()[:24] in headline.lower()):
            blockers.append(f"layout overlap: {beat} body duplicates headline")
        if str(scene.get("format") or spec.get("format") or "") == "manual" \
                and not cards and not body and not scene.get("keyword"):
            blockers.append(f"layout overlap: {beat} manual hero panel would be empty")
        narration = str(scene.get("narration") or "")
        if beat == "cta":
            low = narration.lower()
            if "comment" not in low or "follow" not in low:
                blockers.append(
                    "layout overlap: outro/cta narration must speak "
                    "comment-keyword + follow ask")
    return blockers
