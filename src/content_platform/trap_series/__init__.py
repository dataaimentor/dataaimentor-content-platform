"""Numbered "SQL Trap #N" reel series (25 Dec 2026).

What made the hand-built SQL Trap #1 work, made repeatable:
- a numbered series (a reason to follow for the next one),
- a "pause and spot the bug" hook on a real, common mistake,
- proof computed by running the bug and the fix on the same tiny table in
  DuckDB, so the number on screen is real, never written by a model,
- the comment-keyword PDF ask after the hook, not before it.

Traps live in config/trap_series.json, written and checked by hand. The
pipeline uses a trap only when the run's topic is that trap's title, so
nothing else changes when the series is off (TRAP_SERIES=off).
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from content_platform.guides_lesson.contract import LessonSpec, Scene, validate

CONFIG = Path(__file__).resolve().parents[3] / "config" / "trap_series.json"


def enabled() -> bool:
    return os.environ.get("TRAP_SERIES", "on").strip().lower() not in ("off", "0", "false", "no")


def load(path: Path = CONFIG) -> list[dict[str, Any]]:
    return list(json.loads(path.read_text(encoding="utf-8")).get("traps", []))


def by_title(title: str, traps: list[dict] | None = None) -> dict | None:
    want = str(title or "").strip().casefold()
    return next((t for t in (traps or load()) if t["title"].casefold() == want), None)


def next_trap(existing_items: list[dict[str, Any]], traps: list[dict] | None = None) -> dict | None:
    """Lowest-numbered trap whose title has never been used as a topic."""
    used = {str(i.get("topic", "")).strip().casefold() for i in existing_items}
    for trap in sorted(traps or load(), key=lambda t: t["n"]):
        if trap["title"].casefold() not in used:
            return trap
    return None


def _show(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value)


def prove(trap: dict[str, Any]) -> tuple[str, str]:
    """Run the bug and the fix on the trap's table; return both answers."""
    import duckdb
    con = duckdb.connect()
    try:
        con.execute(trap["setup"])
        bug = con.execute(trap["bug"]).fetchone()[0]
        fix = con.execute(trap["fix"]).fetchone()[0]
    finally:
        con.close()
    if bug == fix:
        raise ValueError(f"trap {trap['id']}: bug and fix agree ({bug!r}); no proof")
    return _show(bug), _show(fix)


def build_lesson(trap: dict[str, Any], keyword: str) -> LessonSpec:
    """Lesson for the guides-lesson renderer; raises if the contract fails."""
    bug, fix = prove(trap)
    kw = str(keyword or "SQL").upper()
    fill = lambda s: str(s).replace("{bug}", bug).replace("{fix}", fix).replace("{kw}", kw)  # noqa: E731
    scenes = [Scene(type=s["type"], headline=fill(s["headline"]), narration=fill(s["narration"]),
                    body=fill(s.get("body", "")), items=[fill(i) for i in s.get("items", [])],
                    code=list(s.get("code", [])), stat=fill(s.get("stat", "")),
                    stat_label=fill(s.get("stat_label", "")))
              for s in trap["scenes"]]
    lesson = LessonSpec(topic=trap["title"], keyword=kw, hook=trap["hook"],
                        cover_style="negative", scenes=scenes, hook_pattern="negative")
    blockers = validate(lesson)
    if blockers:
        raise ValueError(f"trap {trap['id']} fails the lesson contract: {blockers}")
    return lesson


def lesson_for_topic(topic: str, keyword: str) -> LessonSpec | None:
    if not enabled():
        return None
    trap = by_title(topic)
    return build_lesson(trap, keyword) if trap else None
