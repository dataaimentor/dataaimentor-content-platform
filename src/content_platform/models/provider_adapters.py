"""Provider adapters: mock, OpenAI-compatible tiers (incl. Hugging Face), Ollama."""

from __future__ import annotations

import json
import os
import socket
import time
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable


class ProviderError(RuntimeError):
    """Base error for model provider failures."""


class RateLimitError(ProviderError):
    """Raised when a provider returns HTTP 429 or quota exhaustion."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


def _retry_after_seconds(exc: urllib.error.HTTPError) -> float | None:
    """Read the Retry-After header (seconds) that Groq and OpenRouter send with HTTP 429."""
    headers = getattr(exc, "headers", None)
    value = headers.get("retry-after") if headers is not None else None
    try:
        return max(0.0, float(value)) if value is not None else None
    except (TypeError, ValueError):
        return None


class AuthenticationError(ProviderError):
    """Raised when a provider API key is missing or rejected."""


def _http_error_detail(exc: urllib.error.HTTPError) -> str:
    """Return the provider's own error message (for example an unknown model id), if any."""
    try:
        raw = exc.read().decode("utf-8", errors="replace")
    except Exception:  # noqa: BLE001 - the detail is best effort only
        return ""
    message = raw
    try:
        data = json.loads(raw)
        if isinstance(data, dict) and isinstance(data.get("error"), dict):
            message = str(data["error"].get("message", raw))
        elif isinstance(data, dict) and isinstance(data.get("error"), str):
            message = data["error"]  # Hugging Face router error shape
    except ValueError:
        pass
    message = " ".join(message.split())[:300]
    return f": {message}" if message else ""


@dataclass(frozen=True)
class ProviderResponse:
    """Normalized response from any model provider."""

    content: str
    provider: str
    model_id: str
    latency_ms: float
    prompt_tokens: int = 0
    completion_tokens: int = 0
    # Set by the gateway when this response is NOT the requested model
    # (e.g. mock after the real model failed), with the failure reason.
    used_fallback: bool = False
    fallback_reason: str | None = None
    requested_provider: str | None = None
    requested_model_id: str | None = None


class BaseProviderAdapter(ABC):
    """Abstract interface for LLM provider adapters."""

    @abstractmethod
    def generate(
        self,
        model_id: str,
        system_prompt: str,
        user_prompt: str,
        timeout_seconds: int = 30,
        expect_json: bool = True,
        max_tokens: int | None = None,
    ) -> ProviderResponse:
        """Generate a completion from the provider."""


class MockProviderAdapter(BaseProviderAdapter):
    """Deterministic mock adapter for offline testing and CI."""

    def __init__(
        self,
        custom_handler: Callable[[str, str, str], str] | None = None,
    ) -> None:
        self.custom_handler = custom_handler

    def generate(
        self,
        model_id: str,
        system_prompt: str,
        user_prompt: str,
        timeout_seconds: int = 30,
        expect_json: bool = True,
        max_tokens: int | None = None,
    ) -> ProviderResponse:
        start = time.perf_counter()
        if self.custom_handler is not None:
            content = self.custom_handler(model_id, system_prompt, user_prompt)
        else:
            content = self._default_response(system_prompt, user_prompt)
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        return ProviderResponse(
            content=content,
            provider="mock",
            model_id=model_id,
            latency_ms=round(elapsed_ms, 2),
            prompt_tokens=max(1, len(user_prompt) // 4),
            completion_tokens=max(1, len(content) // 4),
        )

    def _default_response(self, system_prompt: str, user_prompt: str) -> str:
        """Topic-specific deterministic mock content.

        The old mock returned the same stock sentences and Python-generator
        example for every topic; when the real model failed silently, that
        filler was published. Mock content is now derived from the requested
        topic/concepts (see quality/topic_specific.py) and the gateway marks
        every mock response loudly, so it can never pass as a real model.
        """
        from content_platform.quality.topic_specific import (
            build_topic_specific_brief,
            sanitize_strategy,
        )

        sys_lower = system_prompt.lower()
        prompt_lower = (system_prompt + "\n" + user_prompt).lower()
        today = datetime.now(timezone.utc).date().isoformat()
        fields: dict[str, str] = {}
        for line in user_prompt.splitlines():
            for key in ("topic", "category", "learning objective"):
                if line.lower().startswith(key + ":"):
                    fields[key] = line.split(":", 1)[1].strip()
        topic = fields.get("topic") or "Python Generators vs Lists for Memory-Efficient ETL"
        category = fields.get("category") or "Data Engineering"

        if "technical_qa_agent" in sys_lower or "technical qa" in sys_lower:
            return json.dumps(
                {
                    "overall_score": 8.8,
                    "technical_correctness_score": 9.0,
                    "educational_clarity_score": 8.7,
                    "evidence_quality_score": 8.6,
                    "critical_blockers": [],
                    "suggested_corrections": [],
                    "approval_recommendation": "approve",
                    "notes": "MOCK QA: deterministic checks only; no real model reviewed this content.",
                }
            )

        if "content_strategy_agent" in sys_lower or "content strategy" in sys_lower:
            brief_stub = {
                "topic": topic,
                "category": category,
                "learning_objective": fields.get("learning objective", ""),
            }
            strategy, _ = sanitize_strategy({}, brief_stub, force_cards=True)
            return json.dumps(
                {
                    "recommended_format": "reel",
                    "archetype": "mistake_vs_correct",
                    "hook": strategy["hook"],
                    "target_audience": "Data and AI engineers preparing for interviews and production work",
                    "learning_objective": strategy["learning_objective"],
                    "companion_formats": ["carousel", "guide"],
                    "rationale": strategy.get("rationale", f"Topic-specific checks for {topic}."),
                    "motion_cards": strategy.get("motion_cards", []),
                }
            )

        if "reliability_agent" in sys_lower or "model reliability" in sys_lower:
            return json.dumps(
                {
                    "status": "healthy",
                    "recommended_action": "none",
                    "notes": "MOCK reliability check: no real model evaluated provider health.",
                }
            )

        if "research_agent" in sys_lower or "research brief" in prompt_lower:
            brief = build_topic_specific_brief(
                topic,
                category,
                brief_id=f"brief-{abs(hash(topic)) % 100000:05d}",
                checked_at=today,
            )
            if not brief["official_references"]:
                # Schema requires >=1 reference; this explicit placeholder is
                # dropped by sanitize_brief before script/PDF generation and
                # must never be presented as a real citation.
                brief["official_references"] = [{
                    "title": f"Official documentation for {topic} (placeholder - verify before citing)",
                    "url": "https://example.com/official-documentation-placeholder",
                    "checked_at": today,
                }]
            return json.dumps(brief)

        return json.dumps({"status": "ok", "message": "Mock response"})


class OpenAICompatibleAdapter(BaseProviderAdapter):
    """Adapter for OpenAI-compatible chat completions endpoints (GitHub Models, Groq, OpenRouter)."""

    def __init__(self, provider_name: str, base_url: str, api_key_env: str) -> None:
        self.provider_name = provider_name
        self.base_url = base_url.rstrip("/")
        self.api_key_env = api_key_env

    def generate(
        self,
        model_id: str,
        system_prompt: str,
        user_prompt: str,
        timeout_seconds: int = 30,
        expect_json: bool = True,
        max_tokens: int | None = None,
    ) -> ProviderResponse:
        api_key = os.environ.get(self.api_key_env, "").strip()
        if not api_key:
            raise AuthenticationError(
                f"Missing API key in environment variable {self.api_key_env} for {self.provider_name}"
            )

        url = f"{self.base_url}/chat/completions"
        payload: dict[str, Any] = {
            "model": model_id,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.2,
        }
        if expect_json:
            payload["response_format"] = {"type": "json_object"}
        if max_tokens:
            payload["max_tokens"] = int(max_tokens)

        start = time.perf_counter()
        body = None
        # DNS retry: GitHub Models host intermittently fails resolution
        # in Actions (gaierror); a fresh lookup usually succeeds.
        for dns_attempt in range(4):
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {api_key}",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as exc:
                if exc.code == 429:
                    raise RateLimitError(
                        f"{self.provider_name} rate limit exceeded (HTTP 429){_http_error_detail(exc)}",
                        retry_after=_retry_after_seconds(exc)) from exc
                if exc.code in (401, 403):
                    raise AuthenticationError(
                        f"{self.provider_name} authentication failed (HTTP {exc.code})") from exc
                raise ProviderError(
                    f"{self.provider_name} HTTP error {exc.code}{_http_error_detail(exc)}") from exc
            except TimeoutError as exc:
                raise ProviderError(
                    f"{self.provider_name} network/timeout error: {exc}") from exc
            except urllib.error.URLError as exc:
                reason = getattr(exc, "reason", exc)
                is_dns = isinstance(reason, socket.gaierror) or any(
                    m in str(reason).lower() for m in (
                        "name or service not known", "temporary failure",
                        "nodename nor servname", "getaddrinfo failed"))
                if not is_dns or dns_attempt == 3:
                    raise ProviderError(
                        f"{self.provider_name} network/timeout error: {exc}") from exc
                time.sleep(min(2 ** dns_attempt, 4))
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        if isinstance(body.get("error"), dict):
            # OpenRouter can report an upstream failure inside an HTTP 200 body.
            raise ProviderError(
                f"{self.provider_name} upstream error: {str(body['error'].get('message', ''))[:300]}"
            )
        choices = body.get("choices") or []
        if not choices:
            raise ProviderError(f"{self.provider_name} returned no choices")
        finish_reason = choices[0].get("finish_reason")
        content = (choices[0].get("message") or {}).get("content")
        if finish_reason == "length":
            # Reasoning models (Gemini via OpenRouter) can spend the whole
            # max_tokens budget thinking and return truncated JSON. Surface
            # it so the gateway retries with a larger budget instead of
            # silently falling back to mock on a JSON parse error.
            raise ProviderError(
                f"{self.provider_name} response truncated (finish_reason=length, "
                f"max_tokens={max_tokens}); increase max_tokens"
            )
        if not isinstance(content, str) or not content.strip():
            # Some models return only reasoning, or null content; retry instead of crashing.
            raise ProviderError(
                f"{self.provider_name} returned an empty message "
                f"(finish_reason={finish_reason}, max_tokens={max_tokens})"
            )
        usage = body.get("usage", {})
        return ProviderResponse(
            content=content,
            provider=self.provider_name,
            model_id=str(body.get("model") or model_id),
            latency_ms=round(elapsed_ms, 2),
            prompt_tokens=int(usage.get("prompt_tokens", 0)),
            completion_tokens=int(usage.get("completion_tokens", 0)),
        )


class HuggingFaceAdapter(OpenAICompatibleAdapter):
    """Hugging Face Inference Providers via the OpenAI-compatible router.

    POST https://router.huggingface.co/v1/chat/completions with
    ``Authorization: Bearer $HF_TOKEN`` and a Hub model id (``org/model``,
    optionally ``org/model:provider`` to pin a serving provider). Open
    models only in our registry; billing is HF credits (pay-as-you-go /
    included), so the fair budget slice in the gateway caps each call.
    Some serving providers reject ``response_format`` JSON mode -- the
    gateway already retries the same model without it on HTTP 400/404.
    """

    def __init__(self, provider_name: str = "huggingface",
                 base_url: str = "https://router.huggingface.co/v1",
                 api_key_env: str = "HF_TOKEN") -> None:
        super().__init__(provider_name, base_url, api_key_env)


class OllamaAdapter(BaseProviderAdapter):
    """Adapter for local Ollama /api/chat endpoint."""

    def __init__(self, base_url: str = "http://localhost:11434") -> None:
        self.base_url = base_url.rstrip("/")

    def generate(
        self,
        model_id: str,
        system_prompt: str,
        user_prompt: str,
        timeout_seconds: int = 60,
        expect_json: bool = True,
        max_tokens: int | None = None,
    ) -> ProviderResponse:
        url = f"{self.base_url}/api/chat"
        payload: dict[str, Any] = {
            "model": model_id,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
        }
        if expect_json:
            payload["format"] = "json"

        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        start = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as exc:
            raise ProviderError(f"Ollama error: {exc}") from exc

        elapsed_ms = (time.perf_counter() - start) * 1000.0
        content = body.get("message", {}).get("content", "")
        return ProviderResponse(
            content=content,
            provider="ollama",
            model_id=model_id,
            latency_ms=round(elapsed_ms, 2),
            prompt_tokens=int(body.get("prompt_eval_count", 0)),
            completion_tokens=int(body.get("eval_count", 0)),
        )
