"""ExplainerSpec: a LessonSpec with everyday-picture scenes, so the
pipeline's poster maker, voice, copyright gate, frame QA and publisher all
work unchanged."""
from __future__ import annotations

from dataclasses import dataclass, field

from content_platform.guides_lesson.contract import LessonSpec, Scene

RENDERER_ID = "explainer-pillow-ffmpeg-v1"
KINDS = ("question", "mess", "sort", "flow", "versus", "map", "stat", "recap")
NEEDS = {"mess": ("icon",), "sort": ("icon",), "flow": ("stations",), "versus": ("left", "right"),
         "map": ("pairs",), "stat": ("value", "label"), "recap": ("rule",), "question": ("icon",)}


@dataclass
class ExplainerScene(Scene):
    visual: dict = field(default_factory=dict)


@dataclass
class ExplainerSpec(LessonSpec):
    archetype: str = "simple_explainer"
    layout: str = "explainer_v1"
    renderer: str = RENDERER_ID

    def tags(self) -> dict[str, str]:
        t = super().tags()
        t["format"] = "simple_explainer"
        return t


def validate(spec: ExplainerSpec) -> list[str]:
    b: list[str] = []
    if not 5 <= len(spec.scenes) <= 7:
        b.append(f"{len(spec.scenes)} scenes, need 5-7")
    if spec.scenes and spec.scenes[0].type != "question":
        b.append("first scene must be the question hook")
    if spec.scenes and spec.scenes[-1].type != "recap":
        b.append("last scene must be the recap")
    if len(spec.hook) > 48:
        b.append(f"hook {len(spec.hook)} chars > 48")
    if spec.keyword.upper() in spec.hook.upper():
        b.append("keyword must not be in the hook")
    words = sum(len(s.narration.split()) for s in spec.scenes)
    if not 65 <= words <= 125:
        b.append(f"narration {words} words, need 65-125 (about 25-45 s)")
    for i, s in enumerate(spec.scenes):
        if s.type not in KINDS:
            b.append(f"scene {i} kind {s.type!r} unknown")
            continue
        if len(s.headline) > 40:
            b.append(f"scene {i} headline {len(s.headline)} > 40")
        if len(s.narration) > 200:
            b.append(f"scene {i} narration {len(s.narration)} > 200")
        for key in NEEDS.get(s.type, ()):
            if key not in (s.visual or {}) and not (key == "icon" and "icons" in (s.visual or {})):
                b.append(f"scene {i} {s.type} needs visual.{key}")
    return b
