"""Numbered "Data Trap #N" reel series (25 Dec 2026; started as SQL Trap,
widened the same night to all of Data & AI on the owner's word).

What made the hand-built SQL Trap #1 work, made repeatable:
- a numbered series (a reason to follow for the next one),
- a "pause and spot the bug" hook on a real, common mistake,
- proof computed by running the bug and the fix on the same tiny table in
  DuckDB (or the same Python snippet), so the number on screen is real, never written by a model,
- the comment-keyword PDF ask after the hook, not before it.

Traps live in config/trap_series.json, written and checked by hand. The
pipeline uses a trap only when the run's topic is that trap's title, so
nothing else changes when the series is off (TRAP_SERIES=off).
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from content_platform.guides_lesson.contract import LessonSpec, Scene, validate

CONFIG = Path(__file__).resolve().parents[3] / "config" / "trap_series.json"


def enabled() -> bool:
    return os.environ.get("TRAP_SERIES", "on").strip().lower() not in ("off", "0", "false", "no")


def load(path: Path = CONFIG) -> list[dict[str, Any]]:
    """Traps, plus the build-and-earn builds (same format) for the default file."""
    traps = list(json.loads(path.read_text(encoding="utf-8")).get("traps", []))
    if path == CONFIG:
        from content_platform import build_earn
        traps += build_earn.builds()
    return traps


def by_title(title: str, traps: list[dict] | None = None) -> dict | None:
    want = str(title or "").strip().casefold()
    return next((t for t in (traps or load()) if t["title"].casefold() == want), None)


def next_trap(existing_items: list[dict[str, Any]], traps: list[dict] | None = None,
              share: float | None = None) -> dict | None:
    """Next unused entry for the 08:00 slot: the lowest-numbered trap, except
    that about 1 run in 3 takes the next build-and-earn build instead."""
    from content_platform import build_earn
    used_titles = {str(i.get("topic", "")).strip().casefold() for i in existing_items}
    pool = traps or load()
    unused = [t for t in pool if t["title"].casefold() not in used_titles]
    used = [t for t in pool if t["title"].casefold() in used_titles]
    return build_earn.pick(unused, used, build_earn.share() if share is None else share)


def _show(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value)


def _prove_python(trap: dict[str, Any]) -> tuple[Any, Any]:
    """Hand-written, repo-reviewed snippets: run setup, then evaluate the bug
    and the fix expressions in one fresh namespace (bug first, like the reel)."""
    ns: dict[str, Any] = {}
    exec(compile(trap["setup"], f"<trap {trap['id']} setup>", "exec"), ns)  # noqa: S102
    bug = eval(compile(trap["bug"], f"<trap {trap['id']} bug>", "eval"), ns)  # noqa: S307
    fix = eval(compile(trap["fix"], f"<trap {trap['id']} fix>", "eval"), ns)  # noqa: S307
    return bug, fix


def prove(trap: dict[str, Any]) -> tuple[str, str]:
    """Run the bug and the fix; return both answers as shown on screen.
    SQL traps run in DuckDB, Python traps in a fresh namespace."""
    if trap.get("lang", "sql") == "python":
        bug, fix = _prove_python(trap)
        if bug == fix:
            raise ValueError(f"trap {trap['id']}: bug and fix agree ({bug!r}); no proof")
        return _show(bug), _show(fix)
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


def _sql_lines(sql: str) -> list[str]:
    """Readable code lines for the PDF: one statement per line block."""
    out: list[str] = []
    for stmt in [s.strip() for s in sql.split(";") if s.strip()]:
        stmt = re.sub(r"\s+", " ", stmt)
        stmt = re.sub(r"\s+(from|where|and|values|group by|order by|join|on)\s+",
                      lambda m: "\n  " + m.group(1).upper() + " ", stmt, flags=re.I)
        stmt = re.sub(r"\),\(", "),\n    (", stmt)
        out += [f"    {ln}" for ln in (stmt + ";").split("\n")]
    return out


def pdf_sections(trap: dict[str, Any]) -> list[tuple[str, list[str]]]:
    """Real, checked content for this trap's comment PDF (goes first)."""
    bug, fix = prove(trap)
    py = trap.get("lang", "sql") == "python"
    scenes = trap["scenes"]
    fill = lambda s: str(s).replace("{bug}", bug).replace("{fix}", fix).replace("{kw}", trap.get("keyword", ""))  # noqa: E731
    compare = next((s for s in scenes if s["type"] == "compare"), {})
    fix_scene = [s for s in scenes if s["type"] == "code"][-1]
    recap = scenes[-1]
    from content_platform import build_earn
    first = build_earn.checklist_section(trap)
    return ([first] if first else []) + [
        ((f"The build: " if trap.get("pillar") else "The trap: ") + trap['title'].split(': ', 1)[-1], [
            fill(scenes[0]["narration"]),
            ("Why it matters: the code runs without an error or a warning, so nobody notices until a number is wrong."
             if trap.get("pillar") else
             f"Why it matters: the query runs without an error or a warning, so nobody notices until a number is wrong."),
        ]),
        ("Run it yourself", [
            "Paste this into DuckDB (or any SQL engine) to build the tiny table:",
            *_sql_lines(trap["setup"]),
            "Now run the query most people write:",
            *_sql_lines(trap["bug"]),
        ] if not py else [
            "Paste this into Python to set it up:",
            *[f"    {ln}" for ln in trap["setup"].splitlines()],
            "Now run what most people write:",
            f"    {trap['bug']}",
        ]),
        ("What goes wrong", [
            fill(compare.get("narration", "")),
            *[f"- {fill(i)}" for i in compare.get("items", [])],
        ]),
        ("The fix", [
            fill(fix_scene["narration"]),
            *(_sql_lines(trap["fix"]) if not py else [f"    {trap['fix']}"]),
        ]),
        ("The proof", [
            ("Code | Result | What it means" if py else "Query | Result on the same table | What it means"),
            f"{'Usual code' if py else 'Usual query'} | {bug} | Wrong, and silent",
            f"{'Fixed code' if py else 'Fixed query'} | {fix} | The real answer",
            f"Prove it: run both {'lines' if py else 'queries'} above. You get {bug} and {fix}, exactly as in the reel.",
        ]),
        ("Remember", [
            *[f"- {fill(i)}" for i in recap.get("items", []) if "{kw}" not in i],
            ("Try it: run both versions on your own data this week and compare the numbers."
             if trap.get("pillar") else
             f"Q: In an interview, explain this trap in two sentences, then write the fixed query from memory."),
        ]),
    ]
