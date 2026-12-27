"""SQL Trap series: every trap passes the lesson contract and its on-screen
numbers come from really running the bug and the fix (25 Dec 2026)."""
from __future__ import annotations

import pytest

from content_platform import trap_series as ts
from content_platform.guides_lesson.contract import validate

TRAPS = [t for t in ts.load() if not t.get("pillar")]  # build-and-earn builds share the file loader


def test_series_is_numbered_and_unique():
    assert [t["n"] for t in TRAPS] == list(range(1, len(TRAPS) + 1))
    assert len({t["title"] for t in TRAPS}) == len(TRAPS)
    assert len({t["keyword"] for t in TRAPS}) == len(TRAPS)
    for t in TRAPS:
        assert t["title"].startswith(f"Data Trap #{t['n']}: ")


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
    last = lesson.scenes[-1].narration  # 27 Dec 2026 (owner): any comment gets the PDF
    assert trap["keyword"] in last or "Comment any word" in last


def test_null_shows_as_NULL():
    trap = next(t for t in TRAPS if t["id"] == "sum-no-rows-null")
    assert ts.prove(trap)[0] == "NULL"


def test_next_trap_skips_used_titles():
    assert ts.next_trap([], traps=TRAPS)["n"] == 1
    used = [{"topic": t["title"]} for t in TRAPS[:3]]
    assert ts.next_trap(used, traps=TRAPS)["n"] == 4
    assert ts.next_trap([{"topic": t["title"]} for t in TRAPS], traps=TRAPS) is None


def test_off_switch(monkeypatch):
    monkeypatch.setenv("TRAP_SERIES", "off")
    assert ts.lesson_for_topic(TRAPS[0]["title"], "SQLTRAP1") is None
    monkeypatch.setenv("TRAP_SERIES", "on")
    assert ts.lesson_for_topic(TRAPS[0]["title"], "SQLTRAP1") is not None
    assert ts.lesson_for_topic("Some other topic", "X") is None


def test_series_covers_more_than_sql_and_alternates():
    """Owner, 25 Dec: 'we explain all things related to Data AI, not only SQL'."""
    cats = [t.get("category", "SQL") for t in TRAPS]
    assert {"Python", "Machine Learning", "Data Cleaning"} <= set(cats)
    assert all(cats[i] != "SQL" for i in range(1, 10, 2))  # every other one, first ten


def test_python_proofs_are_real_and_version_proof():
    py = [t for t in TRAPS if t.get("lang") == "python"]
    assert len(py) >= 5
    got = {t["id"]: ts.prove(t) for t in py}
    assert got["python-round-half"] == ("2", "3")
    assert got["float-money"] == ("False", "True")
    assert got["ml-accuracy-imbalance"] == ("95%", "0%")


def test_next_trap_says_next_number_in_narration():
    for t in TRAPS[:-1]:
        assert "follow for trap" in t["scenes"][-1]["narration"]
    assert "trap three" in TRAPS[1]["scenes"][-1]["narration"]


def test_python_pdf_sections_use_python_wording():
    t = next(t for t in TRAPS if t.get("lang") == "python")
    text = " ".join(" ".join(lines) for _, lines in ts.pdf_sections(t))
    assert "DuckDB" not in text and "Paste this into Python" in text
