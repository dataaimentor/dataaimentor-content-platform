"""Configurable specialist agents used by the Agent Command Center.

Specialists share the provider-independent inference gateway but retain
individual names, descriptions, task records and execution histories.
"""

from __future__ import annotations

from typing import Any

from content_platform.agents.base_agent import BaseAgent


class SpecialistAgent(BaseAgent):
    """A role-specific agent with structured prompts and a deterministic fallback."""

    output_schema = None

    def __init__(
        self,
        name: str,
        description: str,
        gateway: Any,
        state_manager: Any,
        agent_config: dict[str, Any],
        model_alias: str = "default_reasoning",
    ) -> None:
        self.name = name
        self.description = description
        self._model_alias_override = model_alias
        super().__init__(gateway, state_manager, agent_config)
        self.model_alias = model_alias or self.model_alias

    def build_prompts(self, payload: dict[str, Any]) -> tuple[str, str]:
        system = (
            f"You are {self.name}, a specialist agent for Data AI Mentor. "
            f"Your responsibility: {self.description} "
            "Be accurate, concise, evidence-aware, and explicit about uncertainty. "
            "Do not claim to have published, sent, uploaded, or verified anything "
            "unless the supplied tools/results prove it. Return one JSON object with "
            "summary, findings, recommendations, risks, and next_steps."
        )
        user = (
            "Complete this specialist task using only the supplied context. "
            "If context is insufficient, state what is missing instead of inventing facts.\n"
            f"Task payload:\n{payload}"
        )
        return system, user

    def postprocess(self, output: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(output, dict):
            raise ValueError("Specialist output must be a JSON object")
        output.setdefault("summary", "")
        output.setdefault("findings", [])
        output.setdefault("recommendations", [])
        output.setdefault("risks", [])
        output.setdefault("next_steps", [])
        output["agent_name"] = self.name
        output["task_context"] = payload
        return output

    def deterministic_fallback(self, payload: dict[str, Any]) -> dict[str, Any]:
        task = payload.get("task") or payload.get("topic") or "Review the supplied context"
        return {
            "agent_name": self.name,
            "summary": f"{self.description} Task recorded for: {task}",
            "findings": [],
            "recommendations": [
                "Configure an available inference provider for model-assisted analysis.",
                "Supply primary sources or concrete input data before making factual claims.",
            ],
            "risks": ["Model-assisted execution is unavailable; deterministic fallback was used."],
            "next_steps": ["Review the task context", "Configure the selected model provider", "Re-run this agent"],
            "task_context": payload,
            "used_fallback": True,
        }
