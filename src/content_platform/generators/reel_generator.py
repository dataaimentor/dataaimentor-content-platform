"""Reel specification generator producing reel.schema.json-validated specs."""

from __future__ import annotations

from typing import Any

from content_platform.core.state_manager import StateManager


class ReelGenerator:
    """Generates structured Reel specs from a ResearchBrief and strategy."""

    SCHEMA_FILE = "reel.schema.json"

    def __init__(self, state_manager: StateManager) -> None:
        self.state = state_manager

    def generate(
        self,
        content_id: str,
        brief: dict[str, Any],
        strategy: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Build and validate a ReelSpec from a research brief."""
        strategy = strategy or {}
        topic = brief["topic"]
        archetype = strategy.get("archetype", "concept_explanation")
        hook = strategy.get("hook") or f"Why {topic} matters in production."
        example = brief.get("practical_example", {})
        mistakes = brief.get("common_mistakes", [])
        concepts = brief.get("key_concepts", [])
        refs = [r["url"] for r in brief.get("official_references", []) if r.get("url")]

        scenes: list[dict[str, Any]] = [
            {
                "scene_type": "hook",
                "headline": topic,
                "body": hook,
                "narration": f"{hook} Let's break down {topic} in under a minute.",
                "duration_sec": 4.0,
            },
            {
                "scene_type": "concept",
                "headline": "How It Works",
                "body": brief["technical_explanation"][:220],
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
                "body": mistakes[0] if mistakes else (concepts[0] if concepts else brief["learning_objective"]),
                "narration": f"Watch out for this common pitfall: {mistakes[0]}" if mistakes else brief["learning_objective"],
                "duration_sec": 4.5,
            },
            {
                "scene_type": "cta",
                "headline": "Save & Follow @dataaimentor",
                "body": "Save this for your next pipeline review. Follow Data AI Mentor for daily Data & AI engineering lessons.",
                "narration": "Save this post for reference and follow Data AI Mentor for more practical engineering breakdowns.",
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
