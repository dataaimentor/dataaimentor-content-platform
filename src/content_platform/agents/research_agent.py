"""Agent 1: Research and Content Intelligence Agent."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from content_platform.agents.base_agent import BaseAgent
from content_platform.utils.hashing import hash_text


class ResearchAgent(BaseAgent):
    """Discovers technical topics and produces evidence-backed research briefs."""

    name = "research_agent"
    output_schema = "research_brief.schema.json"

    def build_prompts(self, payload: dict[str, Any]) -> tuple[str, str]:
        topic = payload.get("topic", "Python Data Engineering Best Practices")
        category = payload.get("category", "Data Engineering")
        existing_topics = payload.get("existing_topics", [])
        current_brief = payload.get("current_brief", {})
        revision_feedback = payload.get("revision_feedback", [])

        system_prompt = (
            "You are research_agent for Data AI Mentor. Produce an evidence-backed JSON research brief. "
            "Never invent benchmarks, statistics, or unsupported claims. Prefer official documentation. When revision_feedback is provided, re-research and correct the current_brief rather than merely restating it."
        )
        user_prompt = (
            f"Topic: {topic}\n"
            f"Category: {category}\n"
            f"Previously covered topics: {existing_topics[:10]}\n"
            f"Current brief to revise: {current_brief}\n"
            f"QA feedback and blockers to resolve: {revision_feedback}\n"
            "Return a complete corrected JSON object matching the research_brief schema. Preserve valid facts and citations; correct unsupported or unclear claims."
        )
        return system_prompt, user_prompt

    def postprocess(self, output: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        today = datetime.now(timezone.utc).date().isoformat()
        output.setdefault("checked_at", today)
        if not output.get("brief_id"):
            output["brief_id"] = f"brief-{hash_text(output.get('topic', 'topic'))[:8]}"
        return output

    def deterministic_fallback(self, payload: dict[str, Any]) -> dict[str, Any]:
        current = payload.get("current_brief")
        if isinstance(current, dict) and current:
            return {**current, "checked_at": datetime.now(timezone.utc).date().isoformat()}
        topic = payload.get("topic", "Python Generators for Streaming ETL")
        category = payload.get("category", "Python")
        today = datetime.now(timezone.utc).date().isoformat()
        return {
            "brief_id": f"brief-{hash_text(topic)[:8]}",
            "topic": topic,
            "category": category,
            "target_audience": "Data Engineers and AI Engineers",
            "learning_objective": f"Understand the core mechanics and practical trade-offs of {topic}.",
            "difficulty": payload.get("difficulty", "intermediate"),
            "key_concepts": [
                f"Core architecture of {topic}",
                "Memory and reliability trade-offs in production",
            ],
            "technical_explanation": (
                f"{topic} is a foundational pattern in {category} that improves maintainability "
                "when applied with explicit input validation and clear error boundaries."
            ),
            "practical_example": {
                "language": "python",
                "code": (
                    "def validate_records(records):\n"
                    "    return [r for r in records if isinstance(r, dict) and 'id' in r]\n"
                ),
                "explanation": "Demonstrates deterministic record validation before downstream processing.",
                "expected_output": "[{'id': 1}]",
            },
            "common_mistakes": [
                "Skipping schema validation at pipeline boundaries.",
            ],
            "official_references": [
                {
                    "title": "Python Official Documentation",
                    "url": "https://docs.python.org/3/",
                    "checked_at": today,
                    "version_note": "Python 3.11+",
                }
            ],
            "recommended_formats": ["reel", "carousel"],
            "differentiation": "Deterministic fallback brief emphasizing practical validation.",
            "confidence_level": "medium",
            "version_caveats": ["Verify version-specific behavior against official docs."],
            "checked_at": today,
        }
