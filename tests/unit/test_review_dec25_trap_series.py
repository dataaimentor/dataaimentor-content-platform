"""SQL Trap series: every trap passes the lesson contract and its on-screen
numbers come from really running the bug and the fix (25 Dec 2026)."""
from __future__ import annotations

import pytest

from content_platform import trap_series as ts
from content_platform.guides_lesson.contract import validate

TRAPS = ts.load()


def test_series_is_numbered_and_unique():
    assert [t["n"] for t in TRAPS] == list(range(1, len(TRAPS) + 1))
    assert len({t["title"] for t in TRAPS}) == len(TRAPS)
    assert len({t["keyword"] for t in TRAPS}) == len(TRAPS)
    for t in TRAPS:
        assert t["title"].startswith(f"SQL Trap #{t['n']}: ")


@pytest.mark.parametrize("trap", TRAPS, ids=[t["id"] for t in TRAPS])
def test_trap_proof_and_contract(trap):
    bug, fix = ts.prove(trap)
    assert bug != fix
    lesson = ts.build_lesson(trap, trap["keyword"])
    assert validate(lesson) == []
    text = " ".join(s.headline + s.body + s.narration + s.stat + " ".join(s.items)
                    for s in lesson.scenes)
    assert "{" not in text and "}" not in text
    assert bug in text and fix in text
    assert trap["keyword"] in lesson.scenes[-1].narration


def test_null_shows_as_NULL():
    trap = next(t for t in TRAPS if t["id"] == "sum-no-rows-null")
    assert ts.prove(trap)[0] == "NULL"


def test_next_trap_skips_used_titles():
    assert ts.next_trap([])["n"] == 1
    used = [{"topic": t["title"]} for t in TRAPS[:3]]
    assert ts.next_trap(used)["n"] == 4
    assert ts.next_trap([{"topic": t["title"]} for t in TRAPS]) is None


def test_off_switch(monkeypatch):
    monkeypatch.setenv("TRAP_SERIES", "off")
    assert ts.lesson_for_topic(TRAPS[0]["title"], "SQLTRAP1") is None
    monkeypatch.setenv("TRAP_SERIES", "on")
    assert ts.lesson_for_topic(TRAPS[0]["title"], "SQLTRAP1") is not None
    assert ts.lesson_for_topic("Some other topic", "X") is None
