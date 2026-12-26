"""Which hook pattern to open with, decided from numbers (25 Dec 2026).

Order of evidence:
1. our own reels (analytics_history): a pattern needs 2+ measured reels;
2. competitor outliers (data/competitor_intel/latest.json): the patterns
   used by accounts that win many views per follower;
3. a daily rotation, so we keep testing instead of repeating one opener.

The templates replace the old "Stop breaking {topic} in production" fallback
that opened most reels. Every template passes the lesson contract (a
concrete number or a mistake word, under 48 characters).

27 Dec 2026: four viral formula families adapted (structure only, original
wording) from high-performing hook lists such as @marketingharry's 150
hooks, translated to Data+AI traps: start_over (restart from zero),
stopped_habit (quit a habit for 30 days), worst_advice (the worst advice
you were given), result_no_extra (the result without extra work). They
enter the same evidence loop as every pattern: judged on skip rate,
comments and follows (analytics.pattern_weights), killed after 3
underperformers, never judged on views alone. Until a viral pattern has
2+ measured reels it gets an exploration slot every third day so the
loop actually collects its numbers instead of starving it.
"""
from __future__ import annotations

import datetime as _dt
import json
import re
from pathlib import Path
from typing import Any

_DANGLING = {"vs", "vs.", "for", "with", "of", "and", "or", "the", "in", "on", "to", "a",
             "an", "that", "from", "by", "at", "into", "versus"}
PATTERNS = ("mistake", "number", "question", "negative", "receipt",
            "start_over", "stopped_habit", "worst_advice", "result_no_extra")
VIRAL_PATTERNS = ("start_over", "stopped_habit", "worst_advice",
                  "result_no_extra")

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
    # Viral families, Data+AI trap translation. Each keeps a concrete
    # signal (digit / stop / wrong / break) for the lesson contract and
    # fits the 1s poster + first-3s spoken window (<=48 chars, <=9 words
    # once the topic is clipped).
    "start_over": ["Starting {t} from zero? Avoid this trap",
                   "Day 1 of {t}: the mistake nobody warns you",
                   "If I restarted {t}, I'd skip this trap first"],
    "stopped_habit": ["I stopped this {t} habit for 30 days",
                      "30 days without this {t} mistake",
                      "Quit this {t} habit. Watch what breaks"],
    "worst_advice": ["Worst {t} advice, and it was wrong",
                     "This {t} advice is wrong. Stop using it",
                     "Bad {t} advice breaks pipelines twice"],
    "result_no_extra": ["Same {t} result, 0 extra queries",
                        "Fix {t} without 1 extra tool",
                        "Faster {t}, 0 extra cluster needed"],
}

# Signals that a hook actually uses its formula family (adapter uses this
# to replace a model hook that ignores the chosen pattern).
FORMULA_SIGNALS = {
    "start_over": r"start|restart|zero|day 1|from scratch|beginner",
    "stopped_habit": r"stopped|quit|30 days|without this",
    "worst_advice": r"worst|bad .*advice|advice is wrong",
    "result_no_extra": r"without|no extra|0 extra|same .*result|fewer",
}


def score_hook(hook: str, pattern: str = "", keyword: str = "") -> dict[str, Any]:
    """First-3s hook score 0-100: poster fit, spoken length, concrete
    signal, curiosity gap, formula match. Deterministic, no model call.
    Used to reject model hooks that ignore the chosen pattern; the
    pattern itself is judged later on skip/comments/follows."""
    h = re.sub(r"\s+", " ", str(hook or "")).strip()
    words = h.split()
    reasons: list[str] = []
    score = 0
    if 0 < len(h) <= 48:
        score += 25
    else:
        reasons.append("poster overflow >48 chars")
    if 4 <= len(words) <= 9:  # speakable inside the first 3 seconds
        score += 20
    else:
        reasons.append(f"{len(words)} words, want 4-9 for first 3s")
    if re.search(r"\d|never|stop|wrong|break|fail|mistake|trap|worst", h, re.I):
        score += 25
    else:
        reasons.append("no concrete mistake/number signal")
    if re.search(r"\byou\b|\byour\b|\bI\b", h):
        score += 10
    else:
        reasons.append("no person in the hook")
    sig = FORMULA_SIGNALS.get(pattern or "")
    formula_match = True
    if sig:
        if re.search(sig, h, re.I):
            score += 20
        else:
            formula_match = False
            reasons.append(f"does not use the {pattern} formula")
    else:
        score += 20
    if keyword and keyword.upper() in h.upper():
        score -= 40
        reasons.append("keyword competes in opener")
    if re.match(r"(why|what is|how to|learn|master)\b", h, re.I):
        score -= 30
        reasons.append("generic lesson-title opener")
    return {"score": max(0, min(100, score)), "reasons": reasons,
            "formula_match": formula_match}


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
                   today: _dt.date | None = None,
                   tested_counts: dict[str, int] | None = None) -> dict[str, Any]:
    today = today or _dt.date.today()
    usable = {p: w for p, w in (own_weights or {}).items()
              if p in PATTERNS and p not in (killed or [])}
    # Exploration: a viral formula with <2 measured reels has no weight
    # yet, so pure exploitation would starve it forever. Every third day
    # it gets the slot; after 2 reels it competes on skip/comments/follows.
    if tested_counts is not None and today.toordinal() % 3 == 0:
        untested = [p for p in VIRAL_PATTERNS
                    if p not in (killed or [])
                    and int(tested_counts.get(p) or 0) < 2]
        if untested:
            pick = untested[today.toordinal() // 3 % len(untested)]
            return {"pattern": pick, "source": "viral formula exploration",
                    "weights": usable}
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
