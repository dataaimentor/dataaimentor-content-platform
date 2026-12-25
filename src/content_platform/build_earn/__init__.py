"""Build and earn with Data & AI (25 Dec 2026, owner's ask).

A pillar that runs inside the two daily slots rather than a new one (he said
not yet to a third slot): how to build agentic workflows and pipelines,
which tools to use and how, how to find and scope client projects, how to
build a portfolio, how to make a reel that spreads.

- builds: Data Trap format for the 08:00 slot; the numbers on screen come
  from running the code (trap_series.prove), never written by a model.
- explainers: simple explainer format for the 17:00 slot.
- About 1 reel in 3 comes from this pillar (``share``); analytics can move
  it between 0.2 and 0.6 by comparing reach, and BUILD_EARN_SHARE overrides.
- Practical steps only. No income promises, earnings screenshots or anything
  that reads as a scheme: it keeps the account clear of misleading-claim
  filters and of the owner's no-flag rule.
- Each entry has an action-first checklist that opens its PDF, because most
  people who comment never act on a long PDF.

BUILD_EARN=off turns the pillar off.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

CONFIG = Path(__file__).resolve().parents[3] / "config" / "build_earn.json"
ANALYTICS = Path(__file__).resolve().parents[3] / "data" / "registry" / "analytics_history.json"
PILLAR = "build_earn"
BANNED = ("guaranteed", "get rich", "passive income", "lakhs", "per month", "/month", "earn $",
          "make $", "₹", "100k", "quit your job", "easy money")


def enabled() -> bool:
    return os.environ.get("BUILD_EARN", "on").strip().lower() not in ("off", "0", "false", "no")


def _load(path: Path = CONFIG) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def builds(path: Path = CONFIG) -> list[dict]:
    return [{**b, "pillar": PILLAR} for b in _load(path).get("builds", [])] if enabled() else []


def explainers(path: Path = CONFIG) -> list[dict]:
    return [{**e, "pillar": PILLAR} for e in _load(path).get("explainers", [])] if enabled() else []


def keywords(path: Path = CONFIG) -> set[str]:
    d = _load(path)
    return {str(e.get("keyword", "")).upper() for e in d.get("builds", []) + d.get("explainers", [])}


def share(records: list[dict] | None = None, path: Path = CONFIG) -> float:
    """Share of slot runs for this pillar. Starts at the config value (1 in 3);
    once at least 3 pillar reels and 3 others have numbers, scales by how the
    pillar's average reach compares, kept between 0.2 and 0.6."""
    env = os.environ.get("BUILD_EARN_SHARE", "").strip()
    if env:
        try:
            return max(0.0, min(1.0, float(env)))
        except ValueError:
            pass
    base = float(_load(path).get("share", 0.33) or 0.33)
    if records is None:
        try:
            records = json.loads(ANALYTICS.read_text(encoding="utf-8")).get("records", [])
        except (OSError, ValueError):
            records = []
    kws = keywords(path)
    recent = [r for r in records if isinstance(r.get("reach"), (int, float))][-40:]
    ours = [r["reach"] for r in recent if str(r.get("keyword", "")).upper() in kws]
    rest = [r["reach"] for r in recent if str(r.get("keyword", "")).upper() not in kws]
    if len(ours) < 3 or len(rest) < 3:
        return base
    ratio = (sum(ours) / len(ours)) / max(1e-9, sum(rest) / len(rest))
    return round(max(0.2, min(0.6, base * ratio)), 2)


def pick(unused: list[dict], used: list[dict], share_value: float) -> dict | None:
    """Next entry for a slot. unused/used are that slot's entries (core and
    pillar together). Takes a pillar entry when the pillar is behind its
    share of the slot's runs, else the next core entry; falls back to
    whichever still has entries."""
    core = sorted((e for e in unused if e.get("pillar") != PILLAR), key=lambda e: e["n"])
    extra = sorted((e for e in unused if e.get("pillar") == PILLAR), key=lambda e: e["n"])
    used_extra = sum(1 for e in used if e.get("pillar") == PILLAR)
    behind = (used_extra + 1) <= share_value * (len(used) + 1) + 1e-9
    if extra and (behind or not core):
        return extra[0]
    return core[0] if core else None


def checklist_section(entry: dict[str, Any]) -> tuple[str, list[str]] | None:
    items = [str(x) for x in entry.get("checklist", []) if str(x).strip()]
    if not items:
        return None
    return ("Do this today: your 1-page checklist",
            [f"[ ] {i + 1}. {x}" for i, x in enumerate(items)]
            + ["Tick these off first. The rest of this guide is the detail behind each step."])


def explainer_pdf_sections(entry: dict[str, Any]) -> list[tuple[str, list[str]]]:
    """Action-first PDF for a build-and-earn explainer: checklist, the idea,
    the steps, mistakes, an optional template and a 7-day plan."""
    out: list[tuple[str, list[str]]] = []
    first = checklist_section(entry)
    if first:
        out.append(first)
    out.append(("The idea in one picture", [s["narration"] for s in entry.get("scenes", [])]))
    if entry.get("steps"):
        out.append(("Step by step", [f"{i + 1}. {s}" for i, s in enumerate(entry["steps"])]))
    if entry.get("mistakes"):
        out.append(("Mistakes to avoid", [f"- {m}" for m in entry["mistakes"]]))
    if entry.get("template"):
        out.append(("A message you can adapt", [*entry["template"],
                    "Send it to someone who already knows you, one person at a time; never bulk messages."]))
    steps = entry.get("checklist", [])
    plan = [f"Day {i + 1}: {s}" for i, s in enumerate(steps[:6])] + ["Day 7: look back at what worked and do one step again."]
    out.append(("Your next 7 days", plan))
    return out


def claims_problems(entry: dict[str, Any]) -> list[str]:
    """Words that read as income promises; must be empty for every entry."""
    text = json.dumps(entry, ensure_ascii=False).lower()
    return [w for w in BANNED if w in text]
