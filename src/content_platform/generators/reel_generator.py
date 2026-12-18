"""Reel specification generator producing reel.schema.json-validated specs."""

from __future__ import annotations

import re
from typing import Any

from content_platform.core.state_manager import StateManager
from content_platform.lead_magnet.per_reel import derive_keyword, suggested_keyword_from


def _emphasis(text: str) -> list[str]:
    """Words worth popping in kinetic type: numbers, acronyms, negations."""
    out: list[str] = []
    for w in re.findall(r"[A-Za-z0-9_']+", text or ""):
        if any(c.isdigit() for c in w) or (len(w) >= 3 and w.isupper()) or w.lower() in {
            "not", "never", "stop", "wrong", "slow", "breaks", "fails", "free",
        }:
            if w not in out:
                out.append(w)
    return out[:4]


def _terminal_lines(code: str, fallback: str) -> list[str]:
    lines = [ln.rstrip()[:54] for ln in (code or "").splitlines() if ln.strip()]
    if not lines:
        lines = [f"$ {fallback}"[:54]]
    return lines[:4]


def _clip(text: str, limit: int) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


class ReelGenerator:
    """Generates structured Reel specs (standard or deep >30s explainer) from a ResearchBrief."""

    SCHEMA_FILE = "reel.schema.json"

    def __init__(self, state_manager: StateManager) -> None:
        self.state = state_manager

    def _motion_scenes(
        self, brief: dict[str, Any], strategy: dict[str, Any], topic: str, hook: str, kw: str
    ) -> list[dict[str, Any]]:
        example = brief.get("practical_example", {}) or {}
        mistakes = [m for m in brief.get("common_mistakes", []) if m]
        concepts = [c for c in brief.get("key_concepts", []) if c]
        objective = brief.get("learning_objective", f"Master {topic} in production.")
        # Optional LLM-filled cards from the strategy agent; validated, else
        # deterministic cards from the brief. Never invent facts here.
        llm_cards = strategy.get("motion_cards")
        cards: list[dict[str, Any]] = []
        if isinstance(llm_cards, list):
            for c in llm_cards[:3]:
                if isinstance(c, dict) and c.get("title") and c.get("body"):
                    cards.append(c)
        if len(cards) < 3:
            cards = [
                {
                    "title": _clip(concepts[0], 42) if concepts else f"How {topic} really works",
                    "body": _clip(brief.get("technical_explanation", objective), 150),
                    "terminal_lines": _terminal_lines("", f"explain {topic.lower()}"),
                },
                {
                    "title": "See it in code",
                    "body": _clip(example.get("explanation", "The production pattern, end to end."), 150),
                    "terminal_lines": _terminal_lines(
                        example.get("code", ""),
                        f"run {topic.lower()} example",
                    )
                    + ([f"✓ {_clip(str(example.get('expected_output')), 48)}"]
                       if example.get("expected_output") else []),
                },
                {
                    "title": "The trap that bites in prod",
                    "body": _clip(mistakes[0], 150) if mistakes else _clip(objective, 150),
                    "terminal_lines": _terminal_lines(
                        "", f"check: {_clip(mistakes[0], 40).lower()}" if mistakes else "verify before deploy"
                    ),
                },
            ]
        before = _clip(mistakes[0], 110) if mistakes else f"Guessing how {topic} behaves in production."
        scenes: list[dict[str, Any]] = [
            {
                "scene_type": "hook",
                "headline": hook,
                "body": f"3 fixes. One PDF. Comment {kw}.",
                "narration": hook,
                "duration_sec": 3.0,
                "emphasis_words": _emphasis(hook),
                "sfx": "riser",
                "keyword": kw,
            },
            {
                "scene_type": "before_after",
                "headline": "Before vs after",
                "body": _clip(objective, 130),
                "before": before,
                "after": _clip(objective, 110),
                "narration": (
                    f"Before: {before} After these three fixes, {objective[0].lower() + objective[1:] if objective else ''}"
                ),
                "duration_sec": 6.0,
                "emphasis_words": ["Before", "after"],
                "sfx": "whoosh",
            },
        ]
        for i, card in enumerate(cards[:3], start=1):
            title = _clip(str(card["title"]), 48)
            body = _clip(str(card["body"]), 160)
            scenes.append(
                {
                    "scene_type": "tool_card",
                    "headline": title,
                    "body": body,
                    "card_index": i,
                    "terminal_lines": [
                        _clip(str(ln), 54) for ln in (card.get("terminal_lines") or [])[:4]
                    ] or _terminal_lines("", title.lower()),
                    "narration": f"Fix {i}. {title}. {body}",
                    "duration_sec": 7.0,
                    "emphasis_words": _emphasis(title),
                    "sfx": "pop",
                }
            )
        scenes.append(
            {
                "scene_type": "counter",
                "headline": "3 fixes unlocked",
                "body": "Save this before your next interview or on-call.",
                "counter": {"from": 0, "to": 3, "label": "fixes unlocked", "suffix": "/3"},
                "narration": "That's all three fixes. Save this, and share it with one engineer who needs it.",
                "duration_sec": 5.0,
                "emphasis_words": ["3"],
                "sfx": "ding",
            }
        )
        scenes.append(
            {
                "scene_type": "cta",
                "headline": f"Comment {kw} for the PDF",
                "body": f"Comment {kw} and get the free {topic} PDF in your DMs.",
                "narration": f"Comment {kw} and I'll DM you the free {topic} PDF. Follow Data AI Mentor for daily fixes.",
                "duration_sec": 4.5,
                "emphasis_words": [kw],
                "sfx": "ding",
                "keyword": kw,
            }
        )
        return scenes

    def generate(
        self,
        content_id: str,
        brief: dict[str, Any],
        strategy: dict[str, Any] | None = None,
        deep_mode: bool = False,
        keyword: str | None = None,
        motion_mode: bool = False,
    ) -> dict[str, Any]:
        """Build and validate a ReelSpec.

        deep_mode: >30s deep explainer. motion_mode: motion_tutorial archetype
        (kinetic hook -> before/after -> 3 numbered cards -> counter -> CTA,
        ~40-45s), modelled on high-comment tutorial reels: numbered fixes,
        terminal panels and a comment-keyword end card.
        """
        strategy = strategy or {}
        topic = brief["topic"]
        archetype = strategy.get("archetype", "concept_explanation")
        hook = strategy.get("hook") or f"Why {topic} matters in production."
        example = brief.get("practical_example", {})
        mistakes = brief.get("common_mistakes", [])
        concepts = brief.get("key_concepts", [])
        refs = [r["url"] for r in brief.get("official_references", []) if r.get("url")]
        # Per-Reel keyword (18 Dec 2026): specific to this Reel, matching the caption
        # CTA and the PDF built for it in the pipeline. Page count is not known until
        # the PDF is built after QA, so the scene does not promise one.
        kw = keyword or derive_keyword(topic, hook, suggested_keyword_from(strategy, brief))

        if motion_mode:
            archetype = "motion_tutorial"
            scenes = self._motion_scenes(brief, strategy, topic, hook, kw)
        elif deep_mode:
            scenes: list[dict[str, Any]] = [
                {
                    "scene_type": "hook",
                    "headline": topic,
                    "body": hook,
                    "narration": f"{hook} Let's do a deep engineering breakdown of {topic} and why it matters in production.",
                    "duration_sec": 4.5,
                },
                {
                    "scene_type": "concept",
                    "headline": "Why Naive Pipelines Break",
                    "body": brief["technical_explanation"][:220],
                    "narration": f"Here is the core problem. {brief['technical_explanation']}",
                    "duration_sec": 6.5,
                },
                {
                    "scene_type": "concept",
                    "headline": "3 Core Engineering Pillars",
                    "body": "Master these fundamentals before deploying to production:",
                    "pillars": concepts[:3],
                    "narration": (
                        "There are three key concepts to internalize: "
                        + ", ".join(concepts[:3])
                        + "."
                    ),
                    "duration_sec": 6.5,
                },
                {
                    "scene_type": "code",
                    "headline": "Production Implementation",
                    "body": example.get("explanation", "Concrete production pattern."),
                    "code": example.get("code", "# Example"),
                    "language": example.get("language", "python"),
                    "narration": (
                        f"Look at this implementation pattern. {example.get('explanation', '')} "
                        f"When executed, it produces {example.get('expected_output', 'clean validated output')}."
                    ),
                    "duration_sec": 7.5,
                },
                {
                    "scene_type": "comparison",
                    "headline": "Common Production Pitfall",
                    "body": mistakes[0] if mistakes else "Skipping input boundary validation.",
                    "narration": (
                        f"The most common mistake engineers make is: {mistakes[0]}"
                        if mistakes
                        else "Avoid skipping schema and boundary checks in production."
                    ),
                    "duration_sec": 5.5,
                },
                {
                    "scene_type": "takeaway",
                    "headline": "Production Checklist",
                    "body": brief["learning_objective"],
                    "pillars": [
                        brief["learning_objective"],
                        *brief.get("version_caveats", ["Verify against official docs."])[:2],
                    ],
                    "narration": f"Your key takeaway: {brief['learning_objective']}",
                    "duration_sec": 5.5,
                },
                {
                    "scene_type": "cta",
                    "headline": f"Comment {kw} for the PDF",
                    "body": f"Comment {kw} and get the free {topic} PDF in your DMs.",
                    "narration": f"Comment {kw} and I'll send you the free {topic} guide. Follow Data AI Mentor for more.",
                    "duration_sec": 4.5,
                },
            ]
        else:
            scenes = [
                {
                    "scene_type": "hook",
                    "headline": topic,
                    "body": hook,
                    "narration": f"{hook} Let's break down {topic} in under thirty seconds.",
                    "duration_sec": 4.0,
                },
                {
                    "scene_type": "concept",
                    "headline": "Core Mechanics",
                    "body": brief["technical_explanation"][:200],
                    "pillars": concepts[:2],
                    "narration": brief["technical_explanation"],
                    "duration_sec": 6.0,
                },
                {
                    "scene_type": "code",
                    "headline": "Practical Example",
                    "body": example.get("explanation", "Concrete implementation example."),
                    "code": example.get("code", "# Example"),
                    "language": example.get("language", "python"),
                    "narration": f"Here is how it looks in practice. {example.get('explanation', '')}",
                    "duration_sec": 6.0,
                },
                {
                    "scene_type": "takeaway",
                    "headline": "Avoid This Mistake" if mistakes else "Key Takeaway",
                    "body": mistakes[0] if mistakes else brief["learning_objective"],
                    "narration": f"Watch out for this pitfall: {mistakes[0]}" if mistakes else brief["learning_objective"],
                    "duration_sec": 4.5,
                },
                {
                    "scene_type": "cta",
                    "headline": f"Comment {kw} for the PDF",
                    "body": f"Comment {kw} and get the free {topic} PDF in your DMs.",
                    "narration": f"Comment {kw} and I'll send you the free {topic} guide. Follow Data AI Mentor for more.",
                    "duration_sec": 3.5,
                },
            ]

        voiceover = " ".join(s["narration"] for s in scenes)
        spec: dict[str, Any] = {
            "content_id": content_id,
            "topic": topic,
            "archetype": archetype,
            "difficulty": brief.get("difficulty", "intermediate"),
            "learning_objective": brief["learning_objective"],
            "hook": hook,
            "scenes": scenes,
            "cta": "Save this breakdown and follow @dataaimentor.",
            "voiceover_script": voiceover,
            "references": refs,
        }
        self.state.validate(spec, self.SCHEMA_FILE)
        return spec
