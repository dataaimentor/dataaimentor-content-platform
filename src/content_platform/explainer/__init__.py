"""Simple explainer reels (25 Dec 2026, owner's ask): one Data & AI idea a
day told with an everyday picture, in English on @dataaimentor. Runs in the
17:00 IST slot. EXPLAINERS=off turns it off. Telugu/Hindi come later."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .spec import ExplainerScene, ExplainerSpec, validate

ROOT = Path(__file__).resolve().parents[3]
CONFIG = ROOT / "config" / "explainers.json"


def enabled() -> bool:
    return os.environ.get("EXPLAINERS", "on").strip().lower() not in ("off", "false", "0")


def load(path: Path = CONFIG) -> list[dict]:
    """Explainers, plus the build-and-earn explainers for the default file."""
    items = json.loads(path.read_text(encoding="utf-8"))["explainers"]
    if path == CONFIG:
        from content_platform import build_earn
        items = items + build_earn.explainers()
    return items


def by_title(title: str, items: list[dict] | None = None) -> dict | None:
    t = str(title or "").strip().casefold()
    return next((e for e in (items or load()) if e["title"].casefold() == t), None)


def next_explainer(existing_items: list[dict[str, Any]], items: list[dict] | None = None,
                   share: float | None = None) -> dict | None:
    """Next unused explainer for 17:00; about 1 in 3 is a build-and-earn one."""
    from content_platform import build_earn
    used_titles = {str(i.get("topic", "")).strip().casefold() for i in existing_items}
    pool = items or load()
    unused = [e for e in pool if e["title"].casefold() not in used_titles]
    used = [e for e in pool if e["title"].casefold() in used_titles]
    return build_earn.pick(unused, used, build_earn.share() if share is None else share)


def build(entry: dict, keyword: str | None = None) -> ExplainerSpec:
    scenes = [ExplainerScene(type=s["kind"], headline=s["headline"], narration=s["narration"],
                             body=s.get("body", ""), visual=s.get("visual", {}))
              for s in entry["scenes"]]
    return ExplainerSpec(topic=entry["title"], keyword=keyword or entry["keyword"], hook=entry["hook"],
                         cover_style="question", scenes=scenes, hook_pattern="question")


def lesson_for_topic(topic: str, keyword: str | None = None) -> ExplainerSpec | None:
    if not enabled():
        return None
    e = by_title(topic)
    return build(e, keyword) if e else None


__all__ = ["ExplainerSpec", "build", "by_title", "enabled", "lesson_for_topic", "load",
           "next_explainer", "validate"]
