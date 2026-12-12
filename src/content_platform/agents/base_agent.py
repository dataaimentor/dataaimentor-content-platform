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
        # Extra model calls when the model answers but its answer fails postprocess or the schema.
        self.content_retries = int(self.config.get("content_retries", 1))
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
            processed = self._generate_with_content_retry(system_prompt, user_prompt, payload)
            return AgentResult(
                agent_name=self.name,
                success=True,
                status=self.determine_status(processed),
                data=processed,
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

    def _generate_with_content_retry(
        self, system_prompt: str, user_prompt: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        """Call the model, and when it answers but the answer is rejected, ask again with the reason.

        Transport failures (InferenceError) are not retried here; the gateway already retried them.
        """
        attempts = 1 + max(0, self.content_retries)
        prompt = user_prompt
        for attempt in range(attempts):
            raw_output, _resp = self.gateway.generate_json(
                model_alias=self.model_alias,
                system_prompt=system_prompt,
                user_prompt=prompt,
                timeout_seconds=self.timeout_seconds,
                max_retries=self.max_retries,
            )
            try:
                processed = self.postprocess(raw_output, payload)
                self._validate_output(processed)
                return processed
            except (jsonschema.ValidationError, ValueError) as exc:
                if attempt == attempts - 1:
                    raise
                reason = getattr(exc, "message", None) or str(exc)
                self.logger.warning(
                    "Agent %s answer rejected (%s); asking the model again.", self.name, reason
                )
                prompt = (
                    f"{user_prompt}\n\nYour previous answer was rejected: {reason}. "
                    "Correct that and return the complete JSON object again."
                )
        raise AssertionError("unreachable")  # pragma: no cover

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
