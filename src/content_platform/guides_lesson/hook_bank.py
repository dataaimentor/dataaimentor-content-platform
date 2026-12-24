"""Which hook pattern to open with, decided from numbers (25 Dec 2026).

Order of evidence:
1. our own reels (analytics_history): a pattern needs 2+ measured reels;
2. competitor outliers (data/competitor_intel/latest.json): the patterns
   used by accounts that win many views per follower;
3. a daily rotation, so we keep testing instead of repeating one opener.

The templates replace the old "Stop breaking {topic} in production" fallback
that opened most reels. Every template passes the lesson contract (a
concrete number or a mistake word, under 48 characters).
"""
from __future__ import annotations

import datetime as _dt
import json
import re
from pathlib import Path
from typing import Any

_DANGLING = {"vs", "vs.", "for", "with", "of", "and", "or", "the", "in", "on", "to", "a",
             "an", "that", "from", "by", "at", "into", "versus"}
PATTERNS = ("mistake", "number", "question", "negative", "receipt")

TEMPLATES = {
    "mistake": ["Your {t} is wrong and nothing warns you",
                "The {t} mistake in most code reviews",
                "This {t} looks right. It is wrong."],
    "number": ["3 seconds to spot this {t} bug",
               "1 line breaks your {t}",
               "{t}: 2 ways, only 1 is right"],
    "question": ["Can you spot the {t} bug? 5 seconds",
                 "Which {t} is wrong: A or B?"],
    "negative": ["Never write {t} like this",
                 "Stop trusting {t} like this"],
    "receipt": ["I ran it: {t} gave the wrong number",
                "Same data, 2 answers: {t}"],
}


def _short(topic: str, room: int) -> str:
    t = re.sub(r"\s+", " ", re.sub(r"^(SQL|Data) Trap #\d+:\s*", "", str(topic or ""))).strip()
    t = re.sub(r"\s*\(.*?\)", "", t)
    if len(t) <= room:
        return t
    words, out = t.split(), []
    for w in words:
        if len(" ".join(out + [w])) > room:
            break
        out.append(w)
    while len(out) > 1 and out[-1].casefold().strip(",:;") in _DANGLING:
        out.pop()
    return " ".join(out) or t[:room]


def hook_for(pattern: str, topic: str, seed: int = 0, keyword: str = "") -> str:
    """A concrete opener for this pattern; never contains the keyword."""
    opts = TEMPLATES.get(pattern) or TEMPLATES["mistake"]
    if keyword:  # the keyword belongs to the CTA, never the opener
        topic = re.sub(rf"\b{re.escape(keyword)}\w*", "", str(topic), flags=re.I)
        topic = re.sub(r"\s{2,}", " ", topic).strip() or "this query"
    for i in range(len(opts)):
        tpl = opts[(seed + i) % len(opts)]
        room = 46 - len(tpl.replace("{t}", ""))
        hook = tpl.replace("{t}", _short(topic, max(room, 8)))
        if len(hook) <= 48 and (not keyword or keyword.upper() not in hook.upper()):
            return hook
    return "This query looks right. It is wrong."


def competitor_patterns(root: Path) -> dict[str, float]:
    """Hook-pattern shares from outlier competitors, weighted by how many
    views per follower each account earns."""
    path = Path(root) / "data" / "competitor_intel" / "latest.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}
    agg: dict[str, float] = {}
    for a in data.get("analyses", []):
        weight = float(a.get("views_per_follower") or 0) + (1.0 if a.get("efficiency_outlier") else 0)
        counts = a.get("hook_patterns") or {}
        total = sum(counts.values()) or 1
        for p, n in counts.items():
            agg[p] = agg.get(p, 0) + weight * n / total
    s = sum(agg.values()) or 1
    return {p: round(v / s, 3) for p, v in agg.items()}


def choose_pattern(own_weights: dict[str, float], killed: list[str], root: Path,
                   today: _dt.date | None = None) -> dict[str, Any]:
    today = today or _dt.date.today()
    usable = {p: w for p, w in (own_weights or {}).items() if p not in (killed or [])}
    if usable:
        best = max(usable, key=usable.get)
        return {"pattern": best, "source": "own analytics", "weights": usable}
    comp = {p: w for p, w in competitor_patterns(root).items()
            if p in PATTERNS and p not in (killed or [])}
    # "statement" is what competitors' captions mostly are; it tells us
    # nothing about the opener, so it never wins by itself.
    if comp:
        best = max(comp, key=comp.get)
        return {"pattern": best, "source": "competitor outliers", "weights": comp}
    alive = [p for p in PATTERNS if p not in (killed or [])] or list(PATTERNS)
    return {"pattern": alive[today.toordinal() % len(alive)], "source": "daily rotation",
            "weights": {}}
