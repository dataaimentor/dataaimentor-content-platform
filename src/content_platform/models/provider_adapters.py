"""Provider adapters for mock, OpenAI-compatible free tiers, and local Ollama."""

from __future__ import annotations

import json
import os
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
        sys_lower = system_prompt.lower()
        prompt_lower = (system_prompt + "\n" + user_prompt).lower()
        today = datetime.now(timezone.utc).date().isoformat()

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
                    "notes": "Code is syntactically valid, explanation is accurate, and no unsupported claims found.",
                }
            )

        if "content_strategy_agent" in sys_lower or "content strategy" in sys_lower:
            return json.dumps(
                {
                    "recommended_format": "reel",
                    "archetype": "mistake_vs_correct",
                    "hook": "Stop loading million-row ETL files into Python lists.",
                    "target_audience": "Data Engineers building Python ingestion jobs",
                    "learning_objective": "Use Python generators to stream records without materializing full lists.",
                    "companion_formats": ["carousel", "guide"],
                    "rationale": "High practical value for daily pipeline reliability.",
                }
            )

        if "reliability_agent" in sys_lower or "model reliability" in sys_lower:
            return json.dumps(
                {
                    "status": "healthy",
                    "recommended_action": "none",
                    "notes": "All configured free-tier and mock providers are operating within thresholds.",
                }
            )

        if "research_agent" in sys_lower or "research brief" in prompt_lower:
            topic = "Python Generators vs Lists for Memory-Efficient ETL"
            category = "Data Engineering"
            for line in user_prompt.splitlines():
                if line.lower().startswith("topic:"):
                    topic = line.split(":", 1)[1].strip() or topic
                elif line.lower().startswith("category:"):
                    category = line.split(":", 1)[1].strip() or category
            return json.dumps(
                {
                    "brief_id": f"brief-{abs(hash(topic)) % 100000:05d}",
                    "topic": topic,
                    "category": category,
                    "target_audience": "Junior to intermediate Data and AI Engineers",
                    "learning_objective": f"Understand how {topic} works in production pipelines and when to apply it.",
                    "difficulty": "intermediate",
                    "key_concepts": [
                        f"Core concepts and architecture of {topic}",
                        f"How {topic} works in production systems",
                        f"Operational trade-offs and common pitfalls of {topic}",
                    ],
                    "technical_explanation": (
                        f"{topic} is the requested technical subject in {category}. "
                        f"Its core architecture, operating model, and production trade-offs should be "
                        f"understood from the official references for {topic}."
                    ),
                    "practical_example": {
                        "language": "python",
                        "code": (
                            "def stream_rows(rows):\n"
                            "    for row in rows:\n"
                            "        if row.get('active'):\n"
                            "            yield row['id']\n\n"
                            "ids = list(stream_rows([{'id': 1, 'active': True}, {'id': 2, 'active': False}]))\n"
                            "print(ids)"
                        ),
                        "explanation": f"Illustrative example for {topic}; validate the implementation against its official documentation.",
                        "expected_output": "[1]",
                    },
                    "common_mistakes": [
                        "Trying to iterate over the same generator object twice.",
                        "Calling len() directly on a generator instead of a sized collection.",
                    ],
                    "official_references": [
                        {
                            "title": "Python Glossary - Generator",
                            "url": "https://docs.python.org/3/glossary.html#term-generator",
                            "checked_at": today,
                            "version_note": "Python 3.11+",
                        }
                    ],
                    "recommended_formats": ["reel", "carousel", "guide"],
                    "differentiation": "Focuses on ETL memory safety and single-pass pitfalls rather than basic syntax.",
                    "confidence_level": "high",
                    "version_caveats": ["Applies to Python 3.8+."],
                    "checked_at": today,
                }
            )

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

        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
            method="POST",
        )
        start = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                raise RateLimitError(
                    f"{self.provider_name} rate limit exceeded (HTTP 429){_http_error_detail(exc)}",
                    retry_after=_retry_after_seconds(exc),
                ) from exc
            if exc.code in (401, 403):
                raise AuthenticationError(f"{self.provider_name} authentication failed (HTTP {exc.code})") from exc
            raise ProviderError(
                f"{self.provider_name} HTTP error {exc.code}{_http_error_detail(exc)}"
            ) from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise ProviderError(f"{self.provider_name} network/timeout error: {exc}") from exc

        elapsed_ms = (time.perf_counter() - start) * 1000.0
        if isinstance(body.get("error"), dict):
            # OpenRouter can report an upstream failure inside an HTTP 200 body.
            raise ProviderError(
                f"{self.provider_name} upstream error: {str(body['error'].get('message', ''))[:300]}"
            )
        choices = body.get("choices") or []
        if not choices:
            raise ProviderError(f"{self.provider_name} returned no choices")
        content = (choices[0].get("message") or {}).get("content")
        if not isinstance(content, str) or not content.strip():
            # Some free models return only reasoning, or null content; retry instead of crashing.
            raise ProviderError(f"{self.provider_name} returned an empty message")
        usage = body.get("usage", {})
        return ProviderResponse(
            content=content,
            provider=self.provider_name,
            model_id=model_id,
            latency_ms=round(elapsed_ms, 2),
            prompt_tokens=int(usage.get("prompt_tokens", 0)),
            completion_tokens=int(usage.get("completion_tokens", 0)),
        )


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
