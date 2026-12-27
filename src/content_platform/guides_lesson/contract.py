"""Guides-framework lesson contract (content-platform reimplementation).

Guides repo is read-only reference; this is original code copying its
*framework*: typed scenes, hard text budgets, cover-hook first frame,
diagram/code/compare visuals, recap last. No guides code/assets used.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

RENDERER_ID = "guides-lesson-pillow-ffmpeg-v1"
CANVAS = (1080, 1920)
SAFE = {"top": 210, "bottom": 360, "left": 64, "right": 64}
CAPTION_BAND = (1208, 1372)
POSTER_SECONDS = 1.0
OUTRO_SECONDS = 1.0
COVER_STYLES = ("question", "negative", "warning", "number", "versus")
SCENE_TYPES = ("hook", "code", "flow", "compare", "scenario", "stat",
               "terminal", "points", "recap")
# hard char limits: overflow is a contract violation, never shrink-to-fit
LIMITS = {"headline": 42, "body": 90, "label": 28, "code_line": 44,
          "narration": 180, "cover": 48}
GENERIC_HOOK = re.compile(
    r"^(why|what is|how to|introduction to|understanding|learn|master)\b"
    r"|matters in production|explained|overview|deep dive", re.I)
CONCRETE = re.compile(r"\d|never|stop|wrong|break|fail|lose|slow|cheap|"
                      r"expensive|vs\.?|before|after|mistake|trap|kills?", re.I)


@dataclass
class Scene:
    type: str
    headline: str
    narration: str
    body: str = ""
    items: list[str] = field(default_factory=list)   # points/flow/compare rows
    code: list[str] = field(default_factory=list)    # code/terminal lines
    stat: str = ""
    stat_label: str = ""


@dataclass
class LessonSpec:
    topic: str
    keyword: str
    hook: str
    cover_style: str
    scenes: list[Scene]
    hook_pattern: str = "mistake"
    archetype: str = "guides_lesson"
    layout: str = "guides_lesson_v1"
    renderer: str = RENDERER_ID
    poster_seconds: float = POSTER_SECONDS
    outro_seconds: float = OUTRO_SECONDS
    palette: dict = field(default_factory=dict)  # poster-maker chosen, contrast-checked

    @property
    def narration_words(self) -> int:
        return sum(len(s.narration.split()) for s in self.scenes)

    def tags(self) -> dict[str, str]:
        return {"hook_pattern": self.hook_pattern, "archetype": self.archetype,
                "layout": self.layout, "cover_style": self.cover_style,
                "renderer": self.renderer, "format": "guides_lesson",
                "poster_seconds": str(self.poster_seconds),
                "outro_seconds": str(self.outro_seconds),
                "palette_bg": str(self.palette.get("background") or ""),
                "palette_accent": str(self.palette.get("accent") or ""),
                "palette_seed": str(self.palette.get("seed") or "")}


def validate(spec: LessonSpec) -> list[str]:
    """Return blockers; empty = pass. Fail-closed, no silent repair."""
    b: list[str] = []
    if spec.poster_seconds != POSTER_SECONDS:
        b.append(f"poster must be exactly {POSTER_SECONDS}s (guides structure)")
    if spec.outro_seconds != OUTRO_SECONDS:
        b.append(f"outro must be exactly {OUTRO_SECONDS}s logo+follow+keyword")
    if spec.cover_style not in COVER_STYLES:
        b.append(f"cover_style {spec.cover_style!r} not in {COVER_STYLES}")
    if len(spec.hook) > LIMITS["cover"]:
        b.append(f"hook {len(spec.hook)} chars > {LIMITS['cover']}")
    if GENERIC_HOOK.search(spec.hook.strip()):
        b.append(f"generic hook banned: {spec.hook!r}")
    if not CONCRETE.search(spec.hook):
        b.append("hook lacks concrete mistake/number/receipt signal")
    if spec.palette:
        fg, bg = spec.palette.get("foreground"), spec.palette.get("background")
        if fg and bg:
            def _rgb(h):
                h = str(h).lstrip("#")
                return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))
            try:
                if contrast(_rgb(fg), _rgb(bg)) < 4.5:
                    b.append("palette contrast < 4.5 (WCAG AA)")
            except Exception:
                b.append("palette colours unparseable")
    if spec.keyword.upper() in spec.hook.upper():
        b.append("keyword must not compete in opening hook")
    if not 5 <= len(spec.scenes) <= 9:
        b.append(f"scene count {len(spec.scenes)} outside 5-9")
    if spec.scenes and spec.scenes[0].type != "hook":
        b.append("scene 1 must be hook with visual payoff")
    if spec.scenes and spec.scenes[-1].type != "recap":
        b.append("last scene must be recap")
    if not 85 <= spec.narration_words <= 140:
        b.append(f"narration {spec.narration_words} words outside 85-140")
    for i, s in enumerate(spec.scenes):
        if s.type not in SCENE_TYPES:
            b.append(f"scene {i} type {s.type!r} unknown")
        for name, val in (("headline", s.headline), ("body", s.body),
                          ("narration", s.narration)):
            if len(val) > LIMITS[name]:
                b.append(f"scene {i} {name} {len(val)} > {LIMITS[name]}")
        for it in s.items:
            if len(it) > LIMITS["label"] + 22:
                b.append(f"scene {i} item too long: {it!r}")
        for line in s.code:
            if len(line) > LIMITS["code_line"]:
                b.append(f"scene {i} code line too long: {line!r}")
        if s.type in ("code", "terminal") and not s.code:
            b.append(f"scene {i} {s.type} needs code lines")
        if s.type in ("flow", "compare", "points") and len(s.items) < 2:
            b.append(f"scene {i} {s.type} needs >=2 items")
        if s.type == "stat" and not s.stat:
            b.append(f"scene {i} stat needs stat value")
    # spoken keyword: recap/end only, never opening narration
    if spec.scenes and spec.keyword.upper() in spec.scenes[0].narration.upper():
        b.append("keyword in opening narration competes with hook")
    # 27 Dec 2026 (owner): any comment gets the PDF, so "comment any word"
    # is the spoken CTA as much as the keyword is.
    last = spec.scenes[-1].narration.upper() if spec.scenes else ""
    if spec.scenes and spec.keyword.upper() not in last and "COMMENT ANY WORD" not in last:
        b.append("recap narration must speak keyword CTA")
    blob = " ".join(s.headline + s.body for s in spec.scenes).upper()
    if "3 FIXES" in blob or "LOCKED" in blob:
        b.append("banned scaffolding: 3 FIXES / LOCKED")
    return b


def _lum(rgb: tuple[int, int, int]) -> float:
    def f(c: int) -> float:
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = rgb
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def contrast(fg: tuple[int, int, int], bg: tuple[int, int, int]) -> float:
    a, b = sorted((_lum(fg), _lum(bg)), reverse=True)
    return round((a + 0.05) / (b + 0.05), 2)


def from_dict(d: dict[str, Any]) -> LessonSpec:
    scenes = [Scene(type=s["type"], headline=s["headline"],
                    narration=s["narration"], body=s.get("body", ""),
                    items=list(s.get("items", [])), code=list(s.get("code", [])),
                    stat=s.get("stat", ""), stat_label=s.get("stat_label", ""))
              for s in d["scenes"]]
    return LessonSpec(topic=d["topic"], keyword=d["keyword"], hook=d["hook"],
                      cover_style=d.get("cover_style", "negative"), scenes=scenes,
                      hook_pattern=d.get("hook_pattern", "mistake"))
