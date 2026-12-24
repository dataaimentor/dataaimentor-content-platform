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
    # Deterministic (non-model) fallback. Mock-model answers are separate:
    # used_mock / model_provider below, so "the model answered" can never
    # again hide that the answering model was mock.
    used_fallback: bool = False
    model_provider: str | None = None
    model_name: str | None = None
    requested_provider: str | None = None
    requested_model_name: str | None = None
    used_mock: bool = False
    used_model_fallback: bool = False
    fallback_reason: str | None = None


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
            from content_platform.utils.logging import loud_model_warning
            loud_model_warning(
                f"Agent {self.name} is disabled; using DETERMINISTIC fallback "
                "(no model was called)")
            fallback_data = self.deterministic_fallback(payload)
            self._validate_output(fallback_data)
            return AgentResult(
                agent_name=self.name,
                success=True,
                status="COMPLETED",
                data=fallback_data,
                used_fallback=True,
                model_provider="deterministic",
                model_name="deterministic-fallback",
                fallback_reason="agent disabled",
            )

        try:
            system_prompt, user_prompt = self.build_prompts(payload)
            processed, resp = self._generate_with_content_retry(
                system_prompt, user_prompt, payload)
            if resp.provider == "mock" or resp.used_fallback:
                self.logger.warning(
                    "Agent %s answered by %s/%s (requested %s/%s)%s",
                    self.name, resp.provider, resp.model_id,
                    resp.requested_provider, resp.requested_model_id,
                    f"; fallback reason: {resp.fallback_reason}"
                    if resp.fallback_reason else " -- MOCK MODEL")
            return AgentResult(
                agent_name=self.name,
                success=True,
                status=self.determine_status(processed),
                data=processed,
                model_provider=resp.provider,
                model_name=resp.model_id,
                requested_provider=resp.requested_provider,
                requested_model_name=resp.requested_model_id,
                used_mock=resp.provider == "mock",
                used_model_fallback=resp.used_fallback,
                fallback_reason=resp.fallback_reason,
            )
        except (InferenceError, jsonschema.ValidationError, ValueError) as exc:
            from content_platform.utils.logging import loud_model_warning
            loud_model_warning(
                f"Agent {self.name} model path failed ({exc}); using "
                "DETERMINISTIC fallback (no real model output)")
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
                    model_provider="deterministic",
                    model_name="deterministic-fallback",
                    fallback_reason=str(exc),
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
    ) -> tuple[dict[str, Any], Any]:
        """Call the model, and when it answers but the answer is rejected, ask again with the reason.

        Returns (processed_output, ProviderResponse) so callers can record
        which provider/model actually answered.

        Transport failures (InferenceError) are not retried here; the gateway already retried them.
        """
        attempts = 1 + max(0, self.content_retries)
        prompt = user_prompt
        try:  # 25 Dec 2026: department rule book + latest numbers first
            from content_platform.playbooks import prompt_preamble
            system_prompt = prompt_preamble(self.name) + system_prompt
        except Exception:  # noqa: BLE001 - books never block an agent
            pass
        for attempt in range(attempts):
            raw_output, resp = self.gateway.generate_json(
                model_alias=self.model_alias,
                system_prompt=system_prompt,
                user_prompt=prompt,
                timeout_seconds=self.timeout_seconds,
                max_retries=self.max_retries,
                agent_name=self.name,
            )
            try:
                processed = self.postprocess(raw_output, payload)
                self._validate_output(processed)
                return processed, resp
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
