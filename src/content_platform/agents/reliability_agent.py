"""Agent 4: Model Reliability and Evaluation Agent."""

from __future__ import annotations

from typing import Any

from content_platform.agents.base_agent import BaseAgent


class ReliabilityAgent(BaseAgent):
    """Monitors model health telemetry and recommends safe free-tier fallbacks."""

    name = "reliability_agent"
    output_schema = None

    def build_prompts(self, payload: dict[str, Any]) -> tuple[str, str]:
        health_summary = payload.get("health_summary", {})
        system_prompt = (
            "You are reliability_agent for Data AI Mentor. Analyze model health telemetry, "
            "detect rate limits or failures, and recommend safe non-paid fallbacks. "
            "Never recommend switching to paid APIs without approval."
        )
        user_prompt = f"Health summary: {health_summary}\nReturn JSON with status, recommended_action, notes."
        return system_prompt, user_prompt

    def postprocess(self, output: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        if "status" not in output:
            raise ValueError("Reliability output missing 'status'")
        return output

    def deterministic_fallback(self, payload: dict[str, Any]) -> dict[str, Any]:
        health_summary = payload.get("health_summary", {})
        degraded = [
            k for k, v in health_summary.items() if v.get("calls", 0) > 0 and v.get("success_rate", 1.0) < 0.8
        ]
        if degraded:
            return {
                "status": "degraded",
                "recommended_action": f"Investigate or switch fallback for: {', '.join(degraded)}",
                "notes": "Deterministic health check detected elevated failure rate.",
            }
        return {
            "status": "healthy",
            "recommended_action": "none",
            "notes": "All tracked models within healthy thresholds.",
        }
