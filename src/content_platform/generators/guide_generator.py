"""Educational PDF Guide specification generator producing guide.schema.json-validated specs."""

from __future__ import annotations

from typing import Any

from content_platform.core.state_manager import StateManager


class GuideGenerator:
    """Generates structured, substantial educational Guide specs from a ResearchBrief."""

    SCHEMA_FILE = "guide.schema.json"

    def __init__(self, state_manager: StateManager) -> None:
        self.state = state_manager

    def generate(
        self,
        content_id: str,
        brief: dict[str, Any],
        target_pages: int = 3,
    ) -> dict[str, Any]:
        """Build and validate a GuideSpec from a research brief."""
        topic = brief["topic"]
        category = brief.get("category", "Engineering")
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

        if target_pages >= 20:
            extra_topics = [
                ("4. Execution Model & Data Flow", f"Trace how {topic} processes records step by step across stages without silent state corruption."),
                ("5. Memory & Resource Footprint", f"Analyze memory allocation, streaming vs batching trade-offs, and resource bounds for {topic}."),
                ("6. Schema & Input Validation", f"Enforce explicit schema contracts at ingestion boundaries before applying {topic}."),
                ("7. Edge-Case & Empty-Input Handling", f"Design deterministic guards for null values, empty collections, and malformed payloads in {topic}."),
                ("8. Error Handling & Retry Boundaries", f"Separate transient failures from permanent validation errors when running {topic} in production."),
                ("9. Idempotency & State Safety", f"Ensure re-running {topic} pipelines produces consistent results without duplicate side effects."),
                ("10. Unit Testing Strategy", f"Write fast, isolated unit tests covering happy paths, boundary conditions, and failure modes for {topic}."),
                ("11. Integration & Contract Testing", f"Verify end-to-end data contracts and downstream consumers for {topic} without relying on fragile mocks."),
                ("12. Observability & Structured Logging", f"Emit structured logs, latency metrics, and correlation IDs for {topic} without exposing secrets."),
                ("13. Performance & Bottleneck Diagnosis", f"Profile I/O, serialization, and compute stages in {topic} using reproducible measurements rather than guesswork."),
                ("14. Security & Least-Privilege Access", f"Apply least-privilege credentials, input sanitization, and safe path handling around {topic}."),
                ("15. Configuration & Environment Parity", f"Keep environment-specific settings externalized and validated across local, CI, and production runs for {topic}."),
                ("16. Migration & Backfill Patterns", f"Plan safe incremental rollouts and historical backfills when introducing {topic} into existing {category} systems."),
                ("17. Architecture Trade-Off Matrix", f"Compare {topic} against simpler alternatives based on operational complexity, team skills, and SLA needs."),
                ("18. Production Readiness Checklist", f"Confirm schema validation, deterministic tests, rollback paths, and monitoring alerts before shipping {topic}."),
            ]
            for heading, body in extra_topics:
                sections.append(
                    {
                        "heading": heading,
                        "body": f"{body} {brief['learning_objective']}",
                        "callout": f"Engineering Checkpoint ({category}): Verify behavior against official documentation before deployment.",
                    }
                )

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
