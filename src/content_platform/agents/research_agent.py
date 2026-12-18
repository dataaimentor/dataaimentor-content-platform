"""Agent 1: Research and Content Intelligence Agent."""

from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any

from content_platform.agents.base_agent import BaseAgent
from content_platform.utils.hashing import hash_text


_STOP_WORDS = {"what", "is", "are", "a", "an", "the", "of", "for", "to", "in", "on", "with", "and", "vs"}

# Field list for the model, so free models that ignore JSON mode still return every required field.
RESEARCH_BRIEF_SKELETON = """{
  "brief_id": "short id",
  "topic": "<the requested topic, exactly>",
  "category": "<the requested category, exactly>",
  "target_audience": "who this is for",
  "learning_objective": "one sentence",
  "difficulty": "beginner | intermediate | advanced",
  "key_concepts": ["at least two concepts about the topic"],
  "technical_explanation": "a paragraph about the topic",
  "practical_example": {"language": "python", "code": "short example", "explanation": "what it shows"},
  "common_mistakes": ["at least one"],
  "official_references": [{"title": "doc title", "url": "https://...", "checked_at": "YYYY-MM-DD"}],
  "recommended_formats": ["reel", "carousel", "guide"],
  "differentiation": "what makes this angle useful",
  "confidence_level": "high | medium | low",
  "version_caveats": [],
  "checked_at": "YYYY-MM-DD"
}"""


def _topic_terms(topic: str) -> list[str]:
    """Distinct non-stop words of a topic, in order."""
    terms: list[str] = []
    for term in re.findall(r"[a-z0-9]+", topic.casefold()):
        if term not in _STOP_WORDS and term not in terms:
            terms.append(term)
    return terms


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
            "Guides structure/dimensions only (not style): one focal idea per scene, "
            "2-4 labelled elements in narration order, screen labels not transcript, "
            "no duplicate headline/body/card text, filled hero, contrast-safe. "
            "You are research_agent for Data AI Mentor. Produce an evidence-backed JSON research brief about the EXACT requested topic. "
            "The topic and category fields must exactly match the requested Topic and Category. Every key concept, technical explanation, and practical example must be about that topic; never substitute a related or unrelated topic. "
            "Never invent benchmarks, statistics, or unsupported claims. Prefer official documentation. When revision_feedback is provided, re-research and correct the current_brief rather than merely restating it."
        )
        user_prompt = (
            f"Topic: {topic}\n"
            f"Category: {category}\n"
            f"Previously covered topics: {existing_topics[:10]}\n"
            f"Current brief to revise: {current_brief}\n"
            f"QA feedback and blockers to resolve: {revision_feedback}\n"
            "Return a complete JSON object matching the research_brief schema. The topic/category values must match the requested values exactly. Before responding, verify that every key concept and the technical explanation directly discuss the requested topic. If you cannot research that exact topic, do not substitute another topic; return a concise topic-specific limitation.\n"
            f"Use these exact words from the topic in key_concepts and technical_explanation: {', '.join(_topic_terms(topic))}.\n"
            "Return ONLY the JSON object, with every one of these fields:\n"
            + RESEARCH_BRIEF_SKELETON
        )
        return system_prompt, user_prompt

    def postprocess(self, output: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        today = datetime.now(timezone.utc).date().isoformat()
        expected_topic = str(payload.get("topic", "")).strip()
        expected_category = str(payload.get("category", "")).strip()
        actual_topic = str(output.get("topic", "")).strip()
        actual_category = str(output.get("category", "")).strip()

        if actual_topic.casefold() != expected_topic.casefold():
            raise ValueError(
                f"Research topic mismatch: expected {expected_topic!r}, got {actual_topic!r}"
            )
        if expected_category and actual_category.casefold() != expected_category.casefold():
            raise ValueError(
                f"Research category mismatch: expected {expected_category!r}, got {actual_category!r}"
            )

        topic_terms = set(_topic_terms(expected_topic))
        example = output.get("practical_example", {})
        evidence_text = " ".join([
            " ".join(str(x) for x in output.get("key_concepts", [])),
            str(output.get("technical_explanation", "")),
            str(example.get("explanation", "")) if isinstance(example, dict) else "",
            str(example.get("code", "")) if isinstance(example, dict) else "",
        ]).casefold()
        # Accept plural forms ("databases" for "database") so a correct brief is not rejected.
        missing_terms = sorted(
            term for term in topic_terms
            if not re.search(rf"\b{re.escape(term)}(?:s|es)?\b", evidence_text)
        )
        if missing_terms:
            raise ValueError(
                "Research content is not grounded in the requested topic; missing topic terms: "
                + ", ".join(missing_terms)
            )

        output["topic"] = expected_topic
        output["category"] = expected_category or actual_category
        output.setdefault("checked_at", today)
        if not output.get("brief_id"):
            output["brief_id"] = f"brief-{hash_text(expected_topic)[:8]}"
        return output

    def deterministic_fallback(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Topic-specific deterministic brief (never stock Python filler).

        References are an explicit placeholder only: sanitize_brief drops it
        before script/PDF generation rather than citing an unrelated page.
        """
        from content_platform.quality.topic_specific import (
            build_topic_specific_brief,
            sanitize_brief,
        )

        today = datetime.now(timezone.utc).date().isoformat()
        current = payload.get("current_brief")
        if isinstance(current, dict) and current:
            clean, _ = sanitize_brief(
                {**current, "checked_at": today})
            if not clean.get("official_references"):
                clean["official_references"] = [{
                    "title": f"Official documentation for {clean.get('topic', '')} "
                             "(placeholder - verify before citing)",
                    "url": "https://example.com/official-documentation-placeholder",
                    "checked_at": today,
                }]
            return clean
        topic = payload.get("topic", "Python Generators for Streaming ETL")
        category = payload.get("category", "Python")
        brief = build_topic_specific_brief(
            topic, category,
            brief_id=f"brief-{hash_text(topic)[:8]}",
            checked_at=today,
            difficulty=str(payload.get("difficulty", "intermediate")),
        )
        if not brief["official_references"]:
            brief["official_references"] = [{
                "title": f"Official documentation for {topic} "
                         "(placeholder - verify before citing)",
                "url": "https://example.com/official-documentation-placeholder",
                "checked_at": today,
            }]
        return brief
