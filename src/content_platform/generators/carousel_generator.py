"""Carousel specification generator producing carousel.schema.json-validated specs."""

from __future__ import annotations

from typing import Any

from content_platform.core.state_manager import StateManager


class CarouselGenerator:
    """Generates multi-slide educational Carousel specs from a ResearchBrief."""

    SCHEMA_FILE = "carousel.schema.json"

    def __init__(self, state_manager: StateManager) -> None:
        self.state = state_manager

    def generate(
        self,
        content_id: str,
        brief: dict[str, Any],
    ) -> dict[str, Any]:
        """Build and validate a CarouselSpec with dynamic slide count (5-7 slides)."""
        topic = brief["topic"]
        concepts = brief.get("key_concepts", [])
        example = brief.get("practical_example", {})
        mistakes = brief.get("common_mistakes", [])
        refs = [r["url"] for r in brief.get("official_references", []) if r.get("url")]

        slides: list[dict[str, Any]] = [
            {
                "slide_type": "cover",
                "title": topic,
                "subtitle": f"{brief.get('category', 'Engineering')} • {brief.get('difficulty', 'intermediate').title()}",
                "bullets": [brief["learning_objective"]],
            },
            {
                "slide_type": "concept",
                "title": "Core Mechanics",
                "bullets": [
                    brief["technical_explanation"][:180],
                    *[c for c in concepts[:3]],
                ],
            },
            {
                "slide_type": "code",
                "title": "Production Pattern",
                "bullets": [example.get("explanation", "Practical implementation.")],
                "code": example.get("code", ""),
                "language": example.get("language", "python"),
            },
        ]

        if mistakes:
            slides.append(
                {
                    "slide_type": "comparison",
                    "title": "Common Pitfalls to Avoid",
                    "bullets": mistakes[:3],
                }
            )

        slides.append(
            {
                "slide_type": "takeaway",
                "title": "Key Takeaways",
                "bullets": [
                    brief["learning_objective"],
                    *concepts[:2],
                ],
            }
        )

        slides.append(
            {
                "slide_type": "cta",
                "title": "Save & Share With Your Team",
                "subtitle": "@dataaimentor",
                "bullets": [
                    "Bookmark this carousel for architecture & interview prep.",
                    f"Source: {refs[0]}" if refs else "Check official documentation.",
                ],
            }
        )

        spec: dict[str, Any] = {
            "content_id": content_id,
            "topic": topic,
            "difficulty": brief.get("difficulty", "intermediate"),
            "learning_objective": brief["learning_objective"],
            "slides": slides,
            "cta": "Save this carousel and follow @dataaimentor for daily Data & AI guides.",
            "references": refs,
        }
        self.state.validate(spec, self.SCHEMA_FILE)
        return spec
