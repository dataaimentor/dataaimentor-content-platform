"""Base agent class with schema validation, config controls, and graceful degradation."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

import jsonschema

from content_platform.core.state_manager import StateManager
from content_platform.models.inference_gateway import InferenceError, InferenceGateway
from content_platform.utils.logging import get_logger


@dataclass
class AgentResult:
    """Structured result returned by every agent execution."""

    agent_name: str
    success: bool
    status: str  # COMPLETED | FAILED | BLOCKED | NEEDS_REVIEW
    data: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    used_fallback: bool = False


class BaseAgent(ABC):
    """Base class for all Data AI Mentor platform agents."""

    name: str = "base_agent"
    output_schema: str | None = None

    def __init__(
        self,
        gateway: InferenceGateway,
        state_manager: StateManager,
        agent_config: dict[str, Any],
    ) -> None:
        self.gateway = gateway
        self.state = state_manager
        self.config = agent_config.get("agents", {}).get(self.name, {})
        self.enabled = bool(self.config.get("enabled", True))
        self.model_alias = self.config.get("model_alias", "default_reasoning")
        self.timeout_seconds = int(self.config.get("timeout_seconds", 45))
        self.max_retries = int(self.config.get("max_retries", 1))
        self.logger = get_logger(f"agent.{self.name}")

    def run(self, payload: dict[str, Any]) -> AgentResult:
        """Execute the agent with enablement check, schema validation, and fallback."""
        if not self.enabled:
            self.logger.info("Agent %s is disabled; using deterministic fallback.", self.name)
            fallback_data = self.deterministic_fallback(payload)
            self._validate_output(fallback_data)
            return AgentResult(
                agent_name=self.name,
                success=True,
                status="COMPLETED",
                data=fallback_data,
                used_fallback=True,
            )

        try:
            system_prompt, user_prompt = self.build_prompts(payload)
            raw_output, response = self.gateway.generate_json(
                model_alias=self.model_alias,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                timeout_seconds=self.timeout_seconds,
                max_retries=self.max_retries,
            )
            processed = self.postprocess(raw_output, payload)
            self._validate_output(processed)
            primary = self.gateway.router.resolve(self.model_alias)
            used_fallback = (
                response.provider != primary.provider or response.model_id != primary.model_id
            )
            status = "NEEDS_REVIEW" if used_fallback else self.determine_status(processed)
            return AgentResult(
                agent_name=self.name,
                success=True,
                status=status,
                data=processed,
                used_fallback=used_fallback,
            )
        except (InferenceError, jsonschema.ValidationError, ValueError) as exc:
            self.logger.warning("Agent %s failed (%s); attempting deterministic fallback.", self.name, exc)
            try:
                fallback_data = self.deterministic_fallback(payload)
                self._validate_output(fallback_data)
                return AgentResult(
                    agent_name=self.name,
                    success=True,
                    status="NEEDS_REVIEW",
                    data=fallback_data,
                    error=str(exc),
                    used_fallback=True,
                )
            except Exception as fb_exc:
                return AgentResult(
                    agent_name=self.name,
                    success=False,
                    status="FAILED",
                    error=f"Primary error: {exc}; Fallback error: {fb_exc}",
                )

    def _validate_output(self, data: dict[str, Any]) -> None:
        if self.output_schema:
            self.state.validate(data, self.output_schema)

    def postprocess(self, output: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        """Hook for subclasses to normalize or enrich model output."""
        return output

    def determine_status(self, output: dict[str, Any]) -> str:
        """Determine final task status from validated output."""
        return "COMPLETED"

    @abstractmethod
    def build_prompts(self, payload: dict[str, Any]) -> tuple[str, str]:
        """Return (system_prompt, user_prompt) for the inference gateway."""

    @abstractmethod
    def deterministic_fallback(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Return a valid schema-compliant fallback output when AI is unavailable."""
