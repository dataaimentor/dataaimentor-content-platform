"""Agent 3: Technical Content QA Agent."""

from __future__ import annotations

import json

from typing import Any

from content_platform.agents.base_agent import BaseAgent
from content_platform.quality.deterministic_checks import run_deterministic_checks
from content_platform.quality.factual_checks import run_factual_checks

DEFAULT_FACTUAL_RULES: dict[str, Any] = {
    "factual_integrity": {
        "require_sources": True,
        "block_unsupported_percentages": True,
        "forbidden_unverified_phrases": [
            "10x faster",
            "100x faster",
            "99.9% accurate",
            "guaranteed to",
            "always faster than",
            "never fails",
        ],
    }
}


# Keys that describe the content itself; ids, file paths and references are left out.
_REVIEW_SKIP_KEYS = {"content_id", "references", "output_path", "media_path", "cover_path"}
_REVIEW_MAX_CHARS = 8000


def _content_for_review(content_spec: dict[str, Any]) -> str:
    """The script, scenes, slides or sections a reviewer needs, as compact JSON.

    Before 12 Dec the QA prompt held only the topic and objective, so a real model
    answered "No content was provided for review" and scored every reel 0.
    """
    body = {k: v for k, v in content_spec.items() if k not in _REVIEW_SKIP_KEYS}
    text = json.dumps(body, ensure_ascii=False, default=str)
    if len(text) > _REVIEW_MAX_CHARS:
        text = text[:_REVIEW_MAX_CHARS] + " ...[truncated]"
    return text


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
            "Content to review (JSON):\n"
            f"{_content_for_review(content_spec)}\n"
            "Critically review this content. Scores are numbers from 0 to 10."
        )
        return system_prompt, user_prompt

    @staticmethod
    def _run_code_and_factual_checks(payload: dict[str, Any]) -> list[str]:
        spec = payload.get("content_spec", {})
        fmt = payload.get("format", "reel")
        rules = payload.get("quality_rules") or DEFAULT_FACTUAL_RULES
        blockers: list[str] = []
        blockers.extend(run_deterministic_checks(fmt, spec))
        blockers.extend(run_factual_checks(spec, rules))
        return list(dict.fromkeys(blockers))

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

        det_blockers = self._run_code_and_factual_checks(payload)
        if det_blockers:
            output["critical_blockers"] = list(dict.fromkeys([*output["critical_blockers"], *det_blockers]))
            output["approval_recommendation"] = "reject"
            output["overall_score"] = min(float(output["overall_score"]), 4.0)
            output["technical_correctness_score"] = min(float(output["technical_correctness_score"]), 4.0)
        return output

    def determine_status(self, output: dict[str, Any]) -> str:
        if output.get("critical_blockers") or output.get("approval_recommendation") == "reject":
            return "BLOCKED"
        return "COMPLETED"

    def deterministic_fallback(self, payload: dict[str, Any]) -> dict[str, Any]:
        blockers = self._run_code_and_factual_checks(payload)
        approved = len(blockers) == 0
        return {
            "overall_score": 8.0 if approved else 3.5,
            "technical_correctness_score": 8.0 if approved else 3.0,
            "educational_clarity_score": 8.0,
            "evidence_quality_score": 8.0 if approved else 3.0,
            "critical_blockers": blockers,
            "suggested_corrections": blockers if not approved else [],
            "approval_recommendation": "approve" if approved else "reject",
            "notes": "Deterministic QA review.",
        }
