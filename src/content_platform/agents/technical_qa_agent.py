"""Agent 3: Technical Content QA Agent."""

from __future__ import annotations

from typing import Any

from content_platform.agents.base_agent import BaseAgent


class TechnicalQAAgent(BaseAgent):
    """Independently evaluates technical accuracy, factual integrity, and clarity."""

    name = "technical_qa_agent"
    output_schema = None

    def build_prompts(self, payload: dict[str, Any]) -> tuple[str, str]:
        content_spec = payload.get("content_spec", {})
        content_format = payload.get("format", "reel")
        system_prompt = (
            "You are technical_qa_agent for Data AI Mentor. Critically evaluate technical accuracy, "
            "code validity, unsupported numerical claims, and educational clarity. "
            "Return JSON with overall_score, technical_correctness_score, educational_clarity_score, "
            "evidence_quality_score, critical_blockers (list), suggested_corrections (list), approval_recommendation."
        )
        user_prompt = (
            f"Format: {content_format}\n"
            f"Topic: {content_spec.get('topic') or content_spec.get('title', '')}\n"
            f"Learning Objective: {content_spec.get('learning_objective', '')}\n"
            f"References: {content_spec.get('references', [])}\n"
            "Critically review this content."
        )
        return system_prompt, user_prompt

    def postprocess(self, output: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        for field in (
            "overall_score",
            "technical_correctness_score",
            "educational_clarity_score",
            "evidence_quality_score",
            "approval_recommendation",
        ):
            if field not in output:
                raise ValueError(f"QA output missing required field: {field}")
        output.setdefault("critical_blockers", [])
        output.setdefault("suggested_corrections", [])
        return output

    def determine_status(self, output: dict[str, Any]) -> str:
        if output.get("critical_blockers") or output.get("approval_recommendation") == "reject":
            return "BLOCKED"
        return "COMPLETED"

    def deterministic_fallback(self, payload: dict[str, Any]) -> dict[str, Any]:
        spec = payload.get("content_spec", {})
        has_refs = bool(spec.get("references"))
        blockers = [] if has_refs else ["Missing official references."]
        return {
            "overall_score": 8.0 if has_refs else 4.0,
            "technical_correctness_score": 8.0,
            "educational_clarity_score": 8.0,
            "evidence_quality_score": 8.0 if has_refs else 3.0,
            "critical_blockers": blockers,
            "suggested_corrections": [],
            "approval_recommendation": "approve" if has_refs else "reject",
            "notes": "Deterministic QA fallback review.",
        }
