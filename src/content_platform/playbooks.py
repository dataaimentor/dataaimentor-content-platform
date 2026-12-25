"""Department rule books and playbooks (25 Dec 2026).

Owner's direction: instead of adding more agents, group agents into
departments that share one RULEBOOK.md (hard rules) and one PLAYBOOK.md
(how we do the work, what worked and what did not, with numbers). Managers
and the orchestrator read every department's books. The playbooks' "Latest
numbers" section is rewritten from analytics after each ingest
(scripts/update_playbooks.py), so what the agents read stays current.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config" / "departments.json"
BOOKS = ROOT / "playbooks"
NUMBERS_START = "<!-- latest-numbers:start -->"
NUMBERS_END = "<!-- latest-numbers:end -->"


@lru_cache(maxsize=1)
def departments() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def department_of(agent: str) -> str | None:
    for name, d in departments()["departments"].items():
        if agent in d["agents"]:
            return name
    return None


def is_manager(agent: str) -> bool:
    cfg = departments()
    return agent == cfg.get("chief") or any(
        d["manager"] == agent for d in cfg["departments"].values())


def readable_departments(agent: str) -> list[str]:
    """Own department; every department for managers and the chief."""
    cfg = departments()
    own = department_of(agent)
    if is_manager(agent) and cfg.get("managers_read_all", True):
        # Own department first (25 Dec 2026): the preamble is cut at its
        # length limit, so a manager must read its own rules before the rest.
        rest = [d for d in cfg["departments"] if d != own]
        return ([own] if own else []) + rest
    return [own] if own else []


def book_path(department: str, kind: str) -> Path:
    return BOOKS / department / f"{kind.upper()}.md"


def read_book(department: str, kind: str) -> str:
    p = book_path(department, kind)
    return p.read_text(encoding="utf-8") if p.exists() else ""


def _rules(text: str) -> list[str]:
    return [ln.strip()[2:].strip() for ln in text.splitlines() if ln.strip().startswith("- ")]


def prompt_preamble(agent: str, limit: int = 2400) -> str:
    """Short text for an agent's system prompt: its department's rules
    first, then the latest numbers. Managers get every department's rules."""
    depts = readable_departments(agent)
    if not depts:
        return ""
    parts = []
    for d in depts:
        rules = _rules(read_book(d, "rulebook"))
        if rules:
            parts.append(f"[{d} rules] " + " | ".join(rules))
    for d in depts[:1] if len(depts) > 1 else depts:
        pb = read_book(d, "playbook")
        m = re.search(re.escape(NUMBERS_START) + r"(.*?)" + re.escape(NUMBERS_END), pb, re.S)
        if m and m.group(1).strip():
            parts.append(f"[{d} latest numbers] " + " ".join(m.group(1).split()))
    text = "\n".join(parts)
    if len(text) > limit:
        text = text[: limit - 1].rsplit(" ", 1)[0] + "…"
    return f"Follow your department's rule book.\n{text}\n\n" if text else ""


def write_numbers(department: str, body: str) -> bool:
    """Replace the playbook's latest-numbers block; True if it changed."""
    p = book_path(department, "playbook")
    text = p.read_text(encoding="utf-8") if p.exists() else ""
    block = f"{NUMBERS_START}\n{body.strip()}\n{NUMBERS_END}"
    if NUMBERS_START in text:
        new = re.sub(re.escape(NUMBERS_START) + r".*?" + re.escape(NUMBERS_END), block, text, flags=re.S)
    else:
        new = text.rstrip() + "\n\n## Latest numbers (written by the workflow)\n\n" + block + "\n"
    if new == text:
        return False
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(new, encoding="utf-8")
    return True
