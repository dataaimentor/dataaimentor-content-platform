"""Department rule books (25 Dec 2026): every agent belongs to one
department, managers read every book, numbers block is rewritten safely."""
from __future__ import annotations

from content_platform import playbooks as pb
from content_platform.agents.registry import AGENTS


def test_every_registered_agent_has_a_department_and_books():
    for a in AGENTS:
        d = pb.department_of(a.id)
        assert d, a.id
    for d in pb.departments()["departments"]:
        assert pb.read_book(d, "rulebook").strip() and pb.read_book(d, "playbook").strip(), d


def test_llm_agents_are_covered():
    for name in ("research_agent", "content_strategy_agent", "technical_qa_agent", "reliability_agent"):
        assert pb.department_of(name), name


def test_members_read_own_book_managers_read_all():
    assert pb.readable_departments("scriptwriter") == ["content"]
    every = sorted(pb.departments()["departments"])
    for d in pb.departments()["departments"].values():
        assert sorted(pb.readable_departments(d["manager"])) == every
    assert sorted(pb.readable_departments("orchestrator")) == every


def test_preamble_carries_rules_and_stays_short():
    t = pb.prompt_preamble("scriptwriter")
    assert "[content rules]" in t and "Stop breaking" in t and len(t) < 1700
    assert pb.prompt_preamble("unknown_agent") == ""


def test_numbers_block_replaced_not_duplicated(tmp_path, monkeypatch):
    monkeypatch.setattr(pb, "BOOKS", tmp_path)
    (tmp_path / "qa").mkdir()
    (tmp_path / "qa" / "PLAYBOOK.md").write_text("# QA\n\nkeep me\n")
    assert pb.write_numbers("qa", "one") and pb.write_numbers("qa", "two")
    text = (tmp_path / "qa" / "PLAYBOOK.md").read_text()
    assert "keep me" in text and "two" in text and "one" not in text
    assert text.count(pb.NUMBERS_START) == 1
    assert not pb.write_numbers("qa", "two")
