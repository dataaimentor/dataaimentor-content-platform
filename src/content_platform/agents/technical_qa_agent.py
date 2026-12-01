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
            "Return exactly one JSON object with overall_score, technical_correctness_score, "
            "educational_clarity_score, evidence_quality_score (numeric 0-10), critical_blockers "
            "(list), suggested_corrections (list), and approval_recommendation (approve or reject). "
            "Do not omit any required field. Do not return markdown, commentary, or a separate "
            "reasoning block. The overall_score approval threshold is STRICTLY GREATER THAN 7.5/10 "
            "(equivalent to strictly greater than 75/100); 7.5 or lower must be reject."
        )
        user_prompt = (
            f"Format: {content_format}\n"
            "Review the complete generated artifact below, not just its topic. "
            "Inspect every scene/slide/section, all code, numerical claims, narration, "
            "references, and consistency with the learning objective.\n"
            f"COMPLETE CONTENT SPEC JSON:\n{json.dumps(content_spec, ensure_ascii=False, indent=2)}\n"
            "Score every dimension from 0 to 10. List concrete blockers with the exact "
            "claim or section. Recommend approve only when every material claim is supported, "
            "all critical blockers are empty, and overall_score is strictly greater than 7.5. "
            "Return all required keys even when rejecting; use numeric scores, not strings."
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
