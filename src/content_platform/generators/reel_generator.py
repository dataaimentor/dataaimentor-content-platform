"""Reel specification generator producing reel.schema.json-validated specs."""

from __future__ import annotations

from typing import Any

from content_platform.core.state_manager import StateManager
from content_platform.lead_magnet.per_reel import derive_keyword, suggested_keyword_from


class ReelGenerator:
    """Generates structured Reel specs (standard or deep >30s explainer) from a ResearchBrief."""

    SCHEMA_FILE = "reel.schema.json"

    def __init__(self, state_manager: StateManager) -> None:
        self.state = state_manager

    def generate(
        self,
        content_id: str,
        brief: dict[str, Any],
        strategy: dict[str, Any] | None = None,
        deep_mode: bool = False,
        keyword: str | None = None,
    ) -> dict[str, Any]:
        """Build and validate a ReelSpec. Set deep_mode=True for >30s deep explainer Reels."""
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

        if deep_mode:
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
