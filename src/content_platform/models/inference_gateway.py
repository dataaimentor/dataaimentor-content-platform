"""Provider-independent inference gateway with retries, JSON parsing, and telemetry."""

from __future__ import annotations

import json
import os
from typing import Any

from content_platform.models.model_health import ModelHealthTracker
from content_platform.models.model_router import ModelRouter, ResolvedModel
from content_platform.models.provider_adapters import (
    BaseProviderAdapter,
    MockProviderAdapter,
    OllamaAdapter,
    OpenAICompatibleAdapter,
    ProviderError,
    ProviderResponse,
)
from content_platform.utils.logging import get_logger

logger = get_logger(__name__)


class InferenceError(RuntimeError):
    """Raised when inference fails after configured retries and fallbacks."""


class InferenceGateway:
    """Unified inference gateway decoupling agents from model providers."""

    def __init__(
        self,
        router: ModelRouter,
        health_tracker: ModelHealthTracker | None = None,
        adapters: dict[str, BaseProviderAdapter] | None = None,
    ) -> None:
        self.router = router
        self.health = health_tracker or ModelHealthTracker()
        self.adapters = adapters or self._build_default_adapters()

    def _build_default_adapters(self) -> dict[str, BaseProviderAdapter]:
        providers = self.router.providers
        result: dict[str, BaseProviderAdapter] = {"mock": MockProviderAdapter()}

        for name in ("github_models", "groq", "openrouter"):
            cfg = providers.get(name, {})
            if cfg.get("enabled"):
                result[name] = OpenAICompatibleAdapter(
                    provider_name=name,
                    base_url=cfg["base_url"],
                    api_key_env=cfg["api_key_env"],
                )

        ollama_cfg = providers.get("ollama", {})
        if ollama_cfg.get("enabled"):
            env_name = ollama_cfg.get("base_url_env", "OLLAMA_BASE_URL")
            base_url = os.environ.get(env_name) or ollama_cfg.get(
                "default_base_url", "http://localhost:11434"
            )
            result["ollama"] = OllamaAdapter(base_url=base_url)

        return result

    def generate_json(
        self,
        model_alias: str,
        system_prompt: str,
        user_prompt: str,
        timeout_seconds: int = 30,
        max_retries: int = 1,
    ) -> tuple[dict[str, Any], ProviderResponse]:
        """Generate and parse a JSON object with explicit fallback on failure."""
        resolved = self.router.resolve(model_alias)
        candidates: list[ResolvedModel] = [resolved]
        fallback = self.router.get_fallback(resolved)
        if fallback is not None:
            candidates.append(fallback)

        last_exc: Exception | None = None
        for candidate in candidates:
            adapter = self.adapters.get(candidate.provider)
            if adapter is None:
                continue

            for attempt in range(max_retries + 1):
                try:
                    resp = adapter.generate(
                        model_id=candidate.model_id,
                        system_prompt=system_prompt,
                        user_prompt=user_prompt,
                        timeout_seconds=timeout_seconds,
                        # Free OpenRouter endpoints often reject response_format with a 404,
                        # so only request JSON mode where the registry says it is supported.
                        expect_json=candidate.supports_json,
                    )
                    parsed = self._parse_json_object(resp.content)
                    self.health.record(
                        model_key=candidate.model_key,
                        provider=candidate.provider,
                        success=True,
                        latency_ms=resp.latency_ms,
                        prompt_tokens=resp.prompt_tokens,
                        completion_tokens=resp.completion_tokens,
                    )
                    return parsed, resp
                except (ProviderError, json.JSONDecodeError, ValueError) as exc:
                    last_exc = exc
                    self.health.record(
                        model_key=candidate.model_key,
                        provider=candidate.provider,
                        success=False,
                        error_type=type(exc).__name__,
                    )
                    logger.warning(
                        "Inference attempt %d failed for %s (%s): %s",
                        attempt + 1,
                        candidate.model_key,
                        candidate.provider,
                        exc,
                    )

        raise InferenceError(f"All inference attempts failed for '{model_alias}': {last_exc}")

    @staticmethod
    def _parse_json_object(raw: str) -> dict[str, Any]:
        text = raw.strip()
        # Without JSON mode, open models may prepend a reasoning block or a sentence.
        if "</think>" in text:
            text = text.rsplit("</think>", 1)[1].strip()
        if text.startswith("```"):
            lines = text.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines).strip()
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            start, end = text.find("{"), text.rfind("}")
            if start == -1 or end <= start:
                raise
            data = json.loads(text[start : end + 1])
        if not isinstance(data, dict):
            raise ValueError(f"Expected JSON object, got {type(data).__name__}")
        return data
