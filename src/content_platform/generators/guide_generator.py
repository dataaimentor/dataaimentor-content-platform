"""Educational PDF Guide specification generator producing guide.schema.json-validated specs."""

from __future__ import annotations

from typing import Any

from content_platform.core.state_manager import StateManager


class GuideGenerator:
    """Generates structured, substantial educational Guide specs from a ResearchBrief."""

    SCHEMA_FILE = "guide.schema.json"

    def __init__(self, state_manager: StateManager) -> None:
        self.state = state_manager

    def generate(self, content_id: str, brief: dict[str, Any]) -> dict[str, Any]:
        """Build and validate a GuideSpec from a research brief."""
        topic = brief["topic"]
        concepts = brief.get("key_concepts", [])
        example = brief.get("practical_example", {})
        mistakes = brief.get("common_mistakes", [])
        caveats = brief.get("version_caveats", [])
        refs = [
            {"title": r["title"], "url": r["url"]}
            for r in brief.get("official_references", [])
            if r.get("url")
        ]

        sections: list[dict[str, Any]] = [
            {
                "heading": "1. Core Architecture & Concepts",
                "body": (
                    f"{brief['technical_explanation']} "
                    f"Key concepts covered in this guide include: {', '.join(concepts)}."
                ),
                "callout": f"Target Audience: {brief.get('target_audience', 'Data & AI Engineers')}",
            },
            {
                "heading": "2. Practical Implementation",
                "body": (
                    f"{example.get('explanation', 'Hands-on implementation example.')} "
                    "Review the code carefully and verify edge cases before deploying to production."
                ),
                "code": example.get("code", ""),
                "language": example.get("language", "python"),
                "expected_output": example.get("expected_output", ""),
            },
            {
                "heading": "3. Common Mistakes & Version Caveats",
                "body": (
                    "Production failures often stem from subtle misunderstandings: "
                    + " ".join(mistakes)
                    + (" " + " ".join(caveats) if caveats else "")
                ),
                "callout": brief.get("differentiation", "Verify behavior against official release notes."),
            },
        ]

        spec: dict[str, Any] = {
            "content_id": content_id,
            "title": topic,
            "subtitle": f"Data AI Mentor Field Guide • {brief.get('category', 'Engineering')}",
            "difficulty": brief.get("difficulty", "intermediate"),
            "learning_objective": brief["learning_objective"],
            "sections": sections,
            "exercises": [
                {
                    "prompt": f"Adapt the {topic} example to handle malformed or empty input records gracefully.",
                    "hint": "Add explicit boundary checks and unit tests for empty inputs.",
                }
            ],
            "summary": [
                brief["learning_objective"],
                *[f"Remember: {c}" for c in concepts[:3]],
            ],
            "references": refs,
        }
        self.state.validate(spec, self.SCHEMA_FILE)
        return spec
