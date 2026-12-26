"""Adapt existing pipeline spec/brief into guides-lesson contract.

Deterministic, no model call. Drops song/locked scaffolding, moves
keyword out of opening, guarantees recap CTA. Raises on invalid lesson
(fail-closed) instead of silently rendering old template.
"""
from __future__ import annotations

import re
from typing import Any

from .contract import LessonSpec, Scene, validate

DROP = re.compile(r"fixes\.?\s*locked|all unlocked|fix \d+ unlocked|"
                  r"we unlock|comment \w+ for the free pdf", re.I)
TYPE_MAP = {"hook": "hook", "concept": "points", "mechanism": "flow",
            "comparison": "compare", "split": "compare", "code": "code",
            "terminal": "terminal", "scenario": "scenario", "stat": "stat",
            "takeaway": "points", "payoff": "points", "unlock": "points",
            "promise": "points", "cta": "recap"}


_DANGLING = {"a", "an", "the", "and", "or", "of", "for", "to", "in", "on", "at", "by",
             "with", "that", "which", "vs", "vs.", "from", "into", "your", "is", "are"}


def _clip(text: str, n: int) -> str:
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(text) <= n:
        return text
    cut = text[:n].rsplit(" ", 1)[0].rstrip(" ,;:")
    # Never end on a dangling joining word ("Grain Mistakes That").
    words = cut.split()
    while len(words) > 1 and words[-1].casefold() in _DANGLING:
        words.pop()
    return " ".join(words).rstrip(" ,;:-")


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", str(text or "")) if s.strip()]


def _hook(topic: str, raw: str, pattern: str | None = None, keyword: str = "") -> str:
    hook = _clip(DROP.sub("", raw), 46).strip(" .")
    weak = (not re.search(r"\d|never|stop|wrong|break|fail|slow|vs|mistake|trap", hook, re.I)
            or re.match(r"(why|what|how|learn|master)\b", hook, re.I) or len(hook) < 12
            or re.match(r"stop (breaking|getting)\b", hook, re.I))
    if not weak and pattern:
        # 27 Dec 2026: the chosen formula must be the poster + first-3s
        # spoken hook, not a model hook that ignores it. Score <70
        # (e.g. no formula signal) falls back to the hook bank.
        from .hook_bank import VIRAL_PATTERNS, score_hook
        scored = score_hook(hook, pattern, keyword)
        if pattern in VIRAL_PATTERNS and (scored["score"] < 70
                                          or not scored["formula_match"]):
            weak = True
    if weak:
        # 25 Dec 2026: pattern chosen from analytics/competitors (hook_bank),
        # not the old "Stop breaking {topic} in production" for every reel.
        from .hook_bank import hook_for
        seed = sum(map(ord, topic)) % 7
        hook = hook_for(pattern or "mistake", topic, seed=seed, keyword=keyword)
    return hook


def build_lesson(spec: dict[str, Any], brief: dict[str, Any],
                 keyword: str, hook_pattern: str | None = None,
                 cover_style: str | None = None,
                 palette: dict | None = None) -> LessonSpec:
    topic = str(spec.get("topic") or brief.get("topic") or "Data pipelines")
    hook = _hook(topic, str(spec.get("hook") or ""), hook_pattern, keyword)
    if keyword.upper() in hook.upper():
        from .hook_bank import hook_for
        hook = hook_for(hook_pattern or "mistake", "this query", keyword=keyword)
    raw = [s for s in spec.get("scenes", []) if isinstance(s, dict)]
    middle: list[Scene] = []
    for s in raw:
        st = TYPE_MAP.get(str(s.get("scene_type") or ""), "points")
        if st in ("hook", "recap"):
            continue
        headline = _clip(s.get("headline") or topic, 42)
        body = _clip(DROP.sub("", str(s.get("body") or "")), 90)
        if DROP.search(headline) or "locked" in headline.lower():
            continue
        narr = _clip(DROP.sub("", str(s.get("narration") or body)), 180)
        if len(narr.split()) < 6:
            narr = _clip(f"{headline}. {body}", 180)
        items = [_clip(x, 50) for x in (s.get("items") or s.get("cards") or [])
                 if isinstance(x, str)][:4]
        code = [_clip(x, 44) for x in (s.get("code") or []) if isinstance(x, str)][:8]
        if st in ("code", "terminal") and not code:
            st = "points"
        if st in ("flow", "compare", "points") and len(items) < 2:
            items = [x for x in (_clip(headline, 50), _clip(body, 50)) if x]
            if len(items) < 2:
                items.append("Verify before shipping")
        middle.append(Scene(st, headline, narr, body=body, items=items, code=code,
                            stat=str(s.get("stat") or ""), stat_label=_clip(s.get("stat_label") or body, 60)))
        if len(middle) >= 6:
            break
    # pad from brief explanation sentences (real content, not filler)
    expl = _sentences(brief.get("technical_explanation") or brief.get("learning_objective") or "")
    i = 0
    while len(middle) < 3 and i < len(expl):
        sent = expl[i]; i += 1
        middle.append(Scene("points", _clip(sent, 42), _clip(sent, 180),
                            items=[_clip(sent, 50), "Verify before shipping"]))
    objective = _clip(brief.get("learning_objective") or f"Use {topic} safely", 50)
    scenes = [Scene("hook", _clip(hook, 42),
                    _clip(f"{hook}. Here is the exact failure, and the fix that prevents it.", 180),
                    items=[f"✗ Broken: {_clip(topic, 34)}", "✓ Fixed: verified output"])]
    scenes += middle[:6]
    scenes.append(Scene("recap", _clip(objective, 42),
                        f"Remember this rule. Comment {keyword} for the free PDF, "
                        f"and follow @dataaimentor.",
                        items=["✓ Apply the rule", "✓ Verify the output"]))
    lesson = LessonSpec(topic=topic, keyword=keyword.upper(), hook=hook,
                        cover_style=cover_style or ("negative" if re.search(r"stop|never|wrong|break", hook, re.I)
                        else "number" if re.search(r"\d", hook) else "warning"),
                        scenes=scenes,
                        hook_pattern=hook_pattern or str(
                            (spec.get("studio") or {}).get("hook_pattern") or "mistake"),
                        palette=palette or {})
    # narration budget: trim middle narrations sentence-wise if over,
    # extend with objective sentence if under (deterministic, loud via validate)
    while lesson.narration_words > 140:
        cand = max(scenes[1:-1], key=lambda s: len(s.narration.split()), default=None)
        if not cand or len(_sentences(cand.narration)) < 2:
            break
        cand.narration = " ".join(_sentences(cand.narration)[:-1])
    if lesson.narration_words < 85 and len(scenes) > 2:
        scenes[-2].narration = _clip(
            scenes[-2].narration + f" This is the difference between a demo that "
            f"works once and a system you can trust in production every day.", 180)
    blockers = validate(lesson)
    if blockers:
        raise ValueError("guides-lesson contract: " + "; ".join(blockers))
    return lesson
