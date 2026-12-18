"""Scaled candidate agents (open-source, stdlib only).

Topic/hook/script candidates are generated in parallel-shaped batches and
scored deterministically. A tiny TF-IDF retriever (RAG-lite) over past
content/analytics text files in ``data/`` biases scoring toward words that
appeared in previously published, keyword-bearing reels. No network, no
proprietary model: the existing LLM strategy hook is just one candidate.
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any

_WORD = re.compile(r"[a-z0-9]+")
_NEG = {"stop", "never", "wrong", "skip", "breaks", "fails", "slow", "trap", "mistake", "free",
        "nobody", "secret", "hidden", "myth", "lie", "kills", "silent", "why", "vs"}
_GENERIC = ("matters in production", "explained", "overview", "introduction",
            "guide to", "deep dive", "everything you need", "mastering")


def _tokens(text: str) -> list[str]:
    return _WORD.findall((text or "").lower())


class PastContentRetriever:
    """TF-IDF over local past-content text (RAG-lite, fully offline)."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self.docs: list[Counter[str]] = []
        roots = [data_dir] if data_dir else [Path("data")]
        for root in roots:
            if not root or not root.exists():
                continue
            for path in sorted(root.rglob("*.json"))[:200]:
                try:
                    text = path.read_text(encoding="utf-8", errors="ignore")[:20000]
                except OSError:
                    continue
                toks = _tokens(text)
                if toks:
                    self.docs.append(Counter(toks))
        df: Counter[str] = Counter()
        for doc in self.docs:
            df.update(doc.keys())
        n = max(1, len(self.docs))
        self.idf = {w: math.log((n + 1) / (c + 1)) + 1.0 for w, c in df.items()}

    def relevance(self, text: str) -> float:
        if not self.docs:
            return 0.0
        toks = _tokens(text)
        if not toks:
            return 0.0
        return sum(self.idf.get(t, 0.0) for t in set(toks)) / (10.0 + len(set(toks)))


def hook_candidates(topic: str, brief: dict[str, Any], strategy_hook: str = "") -> list[str]:
    mistakes = [m for m in brief.get("common_mistakes", []) if m]
    short_topic = " ".join(topic.split()[:5])
    cands = [
        strategy_hook,
        f"Stop getting {short_topic} wrong.",
        f"3 {short_topic} fixes nobody teaches.",
        f"Your {short_topic} will break in production.",
        f"Skip the course. Learn {short_topic} visually.",
        f"The {short_topic} trap interviewers love.",
    ]
    if mistakes:
        cands.append(" ".join(str(mistakes[0]).split()[:7]).rstrip(".") + ".")
    seen: list[str] = []
    for c in cands:
        c = " ".join((c or "").split())
        if c and c.lower() not in {s.lower() for s in seen}:
            seen.append(c)
    return seen


def score_hook(hook: str, retriever: PastContentRetriever | None = None) -> float:
    words = _tokens(hook)
    if not words:
        return -10.0
    score = 0.0
    score += 2.0 if 4 <= len(words) <= 8 else -abs(len(words) - 6) * 0.25
    score += 1.5 * len(_NEG & set(words))
    score += 1.2 if any(w.isdigit() for w in words) else 0.0
    score += 0.8 if hook.strip().endswith(("?", "!")) else 0.0
    score -= 0.15 * max(0, len(hook) - 52)
    # Keyword must be spoken inside first 3s: hook <=8 words before it.
    score -= 0.6 * max(0, len(words) - 8)
    # Generic lesson-title hooks are a rejection, not a hook.
    if any(g in hook.lower() for g in _GENERIC):
        score -= 3.0
    if retriever:
        score += min(1.5, retriever.relevance(hook))
    return round(score, 3)


def pick_best_hook(topic: str, brief: dict[str, Any], strategy_hook: str = "",
                   data_dir: Path | None = None) -> tuple[str, list[dict[str, Any]]]:
    retriever = PastContentRetriever(data_dir)
    scored = [
        # Strategy/LLM hook is authored for this topic; templates must beat
        # it clearly, not by generic negativity points.
        {"hook": h, "score": score_hook(h, retriever)
         + (2.5 if strategy_hook and h == strategy_hook else 0.0)}
        for h in hook_candidates(topic, brief, strategy_hook)
    ]
    scored.sort(key=lambda x: x["score"], reverse=True)
    return (scored[0]["hook"] if scored else strategy_hook), scored


def card_candidates(brief: dict[str, Any], topic: str) -> list[dict[str, str]]:
    """Parallel-shaped card pool from every brief signal; caller picks top 3
    distinct, deliverable cards so promised count always equals delivered."""
    pool: list[dict[str, str]] = []
    explanation = str(brief.get("technical_explanation", ""))
    sentences = [x.strip() for x in explanation.replace("\n", " ").split(". ") if x.strip()]
    for c in brief.get("key_concepts", []) or []:
        if c:
            # Body must be about THIS concept, not the same explanation
            # paragraph clipped identically onto all three cards.
            concept_terms = {t for t in _tokens(str(c)) if len(t) > 3}
            matching = next(
                (x for x in sentences if concept_terms & set(_tokens(x))), "")
            body = (matching.rstrip(".") + ".") if matching else (
                f"{c}. Test it on one real {topic} input and compare the output.")
            pool.append({"title": str(c), "body": body, "kind": "concept"})
    for m in brief.get("common_mistakes", []) or []:
        if m:
            pool.append({"title": "The trap that bites in prod", "body": str(m), "kind": "trap"})
    ex = brief.get("practical_example", {}) or {}
    if ex:
        pool.append({"title": "See it in code",
                     "body": str(ex.get("explanation", "The production pattern, end to end.")),
                     "kind": "code"})
    pool.append({"title": f"How {topic} really works",
                 "body": str(brief.get("learning_objective", "")), "kind": "concept"})
    # Score: real named concepts first (DuckDB, Partition skew...), then
    # concrete body. Generic "trap/code" cards are filler, not content.
    for p in pool:
        p["score"] = str(round(min(2.0, len(p["body"]) / 90.0)
                               + (2.0 if p["kind"] == "concept"
                                  and not p["title"].lower().startswith("how ")
                                  else 0.0), 3))
    pool.sort(key=lambda p: float(p["score"]), reverse=True)
    picked: list[dict[str, str]] = []
    seen_titles: set[str] = set()
    for p in pool:
        key = p["title"].lower()[:40]
        if key in seen_titles:
            continue
        seen_titles.add(key)
        picked.append(p)
        if len(picked) == 3:
            break
    while len(picked) < 3:  # guarantee deliverable count, never promise > delivered
        picked.append({"title": f"{topic} check {len(picked) + 1}",
                       "body": str(brief.get("learning_objective", f"Verify {topic} before deploy.")),
                       "kind": "concept", "score": "0"})
    return picked
