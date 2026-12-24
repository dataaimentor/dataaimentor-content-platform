"""Provider-independent inference gateway with retries, JSON parsing, and telemetry.

Failure policy (18 Dec 2026): a real-model failure must never silently become
mock content. The gateway retries the real model (backoff, larger
``max_tokens`` after truncation/empty/parse failures, and one retry without
``response_format`` when the provider rejects JSON mode), and any fallback to
another model -- especially mock -- is recorded in ``events``/``describe()``,
annotated on the returned ``ProviderResponse``, and emitted as a loud
``::warning::`` in GitHub Actions. Publishing still proceeds (warn-not-block);
what changed is that nobody has to guess which model actually wrote a Reel.
"""

from __future__ import annotations

import json
import os
import re
import time
from dataclasses import replace
from typing import Any

from content_platform.models.model_health import ModelHealthTracker
from content_platform.models.model_router import ModelRouter, ResolvedModel
from content_platform.models.provider_adapters import (
    AuthenticationError,
    BaseProviderAdapter,
    HuggingFaceAdapter,
    MockProviderAdapter,
    OllamaAdapter,
    OpenAICompatibleAdapter,
    ProviderError,
    ProviderResponse,
    RateLimitError,
)
from content_platform.utils.logging import get_logger, loud_model_warning

logger = get_logger(__name__)


class InferenceError(RuntimeError):
    """Raised when inference fails after configured retries and fallbacks."""


class InferenceGateway:
    """Unified inference gateway decoupling agents from model providers."""

    # A 429 gets ONE short wait, then the rotated chain moves to the next
    # provider. The old policy (6 waits x up to 65s, per candidate, across
    # a 5-candidate chain) could burn >30 min in sleeps alone and killed
    # the 19 Dec 08:00 run at the workflow's 15-min timeout.
    max_rate_limit_waits = 1
    max_rate_limit_wait_seconds = 8.0
    rate_limit_backoff_seconds = 5.0
    # Backoff between real-model retries (transient 5xx/timeouts on OpenRouter).
    retry_backoff_seconds = (0.5, 1.5, 3.0)
    # Hard wall-clock budget for one agent call across the whole chain.
    # After it, remaining real candidates are skipped and mock (last in
    # every chain) answers immediately -- loud, never a silent hang.
    call_budget_seconds = float(os.environ.get("MODEL_CALL_BUDGET_SECONDS", "360"))
    # Never escalate a reply ceiling past 8192: beyond that a truncating
    # (especially free) model is failing, not nearly succeeding -- fail
    # over to the next provider instead of paying for a longer truncation
    # (19 Dec run #93 escalated 4096 -> 8192 -> 16384 in one inference).
    max_tokens_cap = 8192
    _sleep = staticmethod(time.sleep)
    _clock = staticmethod(time.monotonic)
    # At most ONE truncation retry per candidate per inference, then the
    # next provider in the chain gets its turn (loud truncation_failover).
    max_truncation_retries = 1
    # A 402 whose affordable ceiling is below this cannot hold a usable
    # JSON brief; do not retry the same model, fail over immediately.
    # A larger 402 gets one adaptive shrink retry; a second 402 fails over.
    min_afford_tokens = 2048

    @property
    def inference_budget_seconds(self) -> float:
        """Alias for call_budget_seconds (pre-#68 name, kept in sync)."""
        return self.call_budget_seconds

    @inference_budget_seconds.setter
    def inference_budget_seconds(self, value: float) -> None:
        self.call_budget_seconds = float(value)

    def __init__(
        self,
        router: ModelRouter,
        health_tracker: ModelHealthTracker | None = None,
        adapters: dict[str, BaseProviderAdapter] | None = None,
    ) -> None:
        self.router = router
        self.health = health_tracker or ModelHealthTracker()
        self.adapters = adapters or self._build_default_adapters()
        # Audit trail: every fallback/mock use, with the reason. Pipeline
        # copies this into the result file and archive metadata.
        self.events: list[dict[str, Any]] = []
        self.actual: dict[str, dict[str, Any]] = {}
        self._warned_mock_aliases: set[str] = set()

    def _build_default_adapters(self) -> dict[str, BaseProviderAdapter]:
        providers = self.router.providers
        result: dict[str, BaseProviderAdapter] = {"mock": MockProviderAdapter()}

        for name in ("github_models", "groq", "openrouter", "huggingface",
                     "nvidia", "cloudflare", "mistral", "sambanova", "google", "zai"):
            cfg = providers.get(name, {})
            if cfg.get("enabled"):
                adapter_cls = (HuggingFaceAdapter if name == "huggingface"
                               else OpenAICompatibleAdapter)
                base_url = cfg["base_url"]
                if "{account}" in base_url:
                    # Cloudflare Workers AI: account id from its own env var;
                    # without it the provider is skipped like a missing key.
                    account = os.environ.get(cfg.get("account_env", ""), "").strip()
                    if not account:
                        continue
                    base_url = base_url.replace("{account}", account)
                result[name] = adapter_cls(
                    provider_name=name,
                    base_url=base_url,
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

    def describe(self) -> dict[str, Any]:
        """Resolved models + what actually answered + every fallback event."""
        info = self.router.describe()
        info["actual"] = dict(self.actual)
        info["events"] = list(self.events)
        info["used_mock"] = any(
            a.get("provider") == "mock" for a in self.actual.values()
        )
        info["used_fallback"] = any(e.get("type") == "fallback" for e in self.events)
        return info

    def _record_event(self, event: dict[str, Any], *, loud: bool = True) -> None:
        self.events.append(event)
        if loud:
            loud_model_warning(str(event.get("message") or event))

    def generate_json(
        self,
        model_alias: str,
        system_prompt: str,
        user_prompt: str,
        timeout_seconds: int = 30,
        max_retries: int = 1,
        agent_name: str | None = None,
    ) -> tuple[dict[str, Any], ProviderResponse]:
        """Generate and parse a JSON object; fallback is explicit and loud.

        With ``agent_name`` the candidate chain is that agent's rotated
        per-agent chain (different starting provider per agent, mock
        last); without it the legacy primary->fallback order applies.
        """
        resolved = self.router.resolve(model_alias)
        if agent_name:
            candidates = self.router.get_agent_chain(resolved, agent_name)
        else:
            candidates = [resolved]
            candidates.extend(self.router.get_fallback_chain(resolved))
        chain_keys = [c.model_key for c in candidates]
        for skipped in getattr(self.router, "last_skipped_missing_key", []):
            self._record_event({
                "type": "missing_api_key_skip",
                "alias": model_alias,
                "agent": agent_name,
                "chain": chain_keys,
                "actual_provider": skipped["provider"],
                "actual_model_id": skipped["model_key"],
                "reason": f"{skipped['api_key_env']} not set in environment",
                "message": (
                    f"SKIPPED {skipped['model_key']}: {skipped['api_key_env']} "
                    "is absent/empty in the workflow env, so this fallback "
                    "candidate was never tried. Add it to the workflow env "
                    "(and repo secrets) or the chain collapses to mock."),
            })

        if candidates and candidates[0].provider == "mock" and model_alias not in self._warned_mock_aliases:
            self._warned_mock_aliases.add(model_alias)
            self._record_event({
                "type": "mock_primary",
                "alias": model_alias,
                    "agent": agent_name,
                    "chain": chain_keys,
                "requested_provider": resolved.provider,
                "requested_model_id": resolved.model_id,
                "message": (
                    f"{model_alias} resolves directly to MOCK model "
                    f"{resolved.model_id} (CONTENT_MODEL="
                    f"{self.router.model_override_raw or 'unset'}); this content "
                    "is NOT from a real model"),
            })

        last_exc: Exception | None = None
        first_exc: Exception | None = None
        deadline = time.monotonic() + max(10.0, self.call_budget_seconds)
        for index, candidate in enumerate(candidates):
            if candidate.provider != "mock" and time.monotonic() >= deadline:
                last_exc = last_exc or InferenceError(
                    f"model call budget {self.call_budget_seconds:.0f}s exhausted")
                logger.warning(
                    "Model budget exhausted; skipping %s/%s, chain continues to mock",
                    candidate.provider, candidate.model_id)
                continue
            is_fallback = index > 0
            if is_fallback:
                self._record_event({
                    "type": "fallback",
                    "alias": model_alias,
                    "agent": agent_name,
                    "chain": chain_keys,
                    "requested_provider": resolved.provider,
                    "requested_model_id": resolved.model_id,
                    "actual_provider": candidate.provider,
                    "actual_model_id": candidate.model_id,
                    "reason": str(last_exc),
                    "message": (
                        f"FALLBACK for {model_alias}: requested "
                        f"{resolved.provider}/{resolved.model_id} failed "
                        f"({last_exc}); using {candidate.provider}/"
                        f"{candidate.model_id} instead"
                        + (" -- MOCK CONTENT, not a real model"
                           if candidate.provider == "mock" else "")),
                })
            adapter = self.adapters.get(candidate.provider)
            if adapter is None:
                last_exc = ProviderError(
                    f"no adapter registered for provider {candidate.provider!r}")
                first_exc = first_exc or last_exc
                self._record_event({
                    "type": "missing_adapter",
                    "alias": model_alias,
                    "agent": agent_name,
                    "chain": chain_keys,
                    "actual_provider": candidate.provider,
                    "actual_model_id": candidate.model_id,
                    "reason": str(last_exc),
                    "message": f"No adapter for provider {candidate.provider} "
                               f"({candidate.model_id}); cannot call it",
                })
                continue

            # Cap every real candidate (github-gpt-4o-mini had none, so its
            # request was unbounded and truncation retries were identical).
            max_tokens = candidate.max_tokens or 4096
            # Fair time slice: early candidates (e.g. two OpenRouter models
            # sharing one exhausted-credit key) must not burn the whole
            # 150s budget and starve later Groq/GitHub/HF candidates into a
            # budget-skip straight to mock. Last real candidate gets all
            # remaining time.
            remaining_real = sum(
                1 for c in candidates[index:] if c.provider != "mock")
            if candidate.provider == "mock" or remaining_real <= 1:
                candidate_deadline = deadline
            else:
                # Fair slice floor 45s: with GROQ missing + GitHub DNS
                # failures the old 150s/remaining slices (~18s) timed out
                # every free candidate before it could answer.
                slice_seconds = max(
                    45.0, (deadline - time.monotonic()) / remaining_real)
                candidate_deadline = min(
                    deadline, time.monotonic() + slice_seconds)
            expect_json = candidate.supports_json
            attempt = 0
            rate_limit_waits = 0
            truncation_retries = 0
            adaptive_retries = 0
            while attempt <= max_retries:
                if candidate.provider != "mock" and candidate_deadline - self._clock() <= 0:
                    # Budget spent mid-candidate (e.g. after retries/waits):
                    # fail over loudly; remaining real candidates are then
                    # skipped above and mock still answers last.
                    last_exc = ProviderError(
                        f"inference budget {self.call_budget_seconds:.0f}s "
                        f"exhausted before {candidate.provider}/"
                        f"{candidate.model_id} could answer")
                    first_exc = first_exc or last_exc
                    self._record_event({
                        "type": "inference_budget_exceeded",
                        "alias": model_alias,
                        "agent": agent_name,
                        "chain": chain_keys,
                        "actual_provider": candidate.provider,
                        "actual_model_id": candidate.model_id,
                        "reason": str(last_exc),
                        "message": (f"BUDGET: {last_exc}; failing over "
                                    "instead of consuming the job")})
                    break
                try:
                    resp = adapter.generate(
                        model_id=candidate.model_id,
                        system_prompt=system_prompt,
                        user_prompt=user_prompt,
                        timeout_seconds=max(5, min(
                            timeout_seconds,
                            int(candidate_deadline - time.monotonic()) or 5)),
                        # Only request JSON mode where supported; if the
                        # provider rejects it we retry without (below) --
                        # prompts already demand a bare JSON object and the
                        # parser extracts it from prose/reasoning wrappers.
                        expect_json=expect_json,
                        max_tokens=max_tokens,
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
                    resp = replace(
                        resp,
                        used_fallback=is_fallback,
                        fallback_reason=str(first_exc or last_exc) if is_fallback else None,
                        requested_provider=resolved.provider,
                        requested_model_id=resolved.model_id,
                    )
                    self.actual[model_alias] = {
                        "agent": agent_name,
                        "chain": chain_keys,
                        "provider": resp.provider,
                        "model_id": resp.model_id,
                        "requested_provider": resolved.provider,
                        "requested_model_id": resolved.model_id,
                        "used_fallback": is_fallback,
                        "fallback_reason": resp.fallback_reason,
                    }
                    logger.info(
                        "Inference %s%s: %s/%s answered (requested %s/%s%s)",
                        model_alias, f"[{agent_name}]" if agent_name else "", resp.provider, resp.model_id,
                        resolved.provider, resolved.model_id,
                        ", FALLBACK" if is_fallback else "",
                    )
                    return parsed, resp
                except RateLimitError as exc:
                    # Free tiers answer 429 for a few seconds at a time.
                    # Wait as the provider asks instead of spending a retry.
                    last_exc = exc
                    first_exc = first_exc or exc
                    self.health.record(
                        model_key=candidate.model_key,
                        provider=candidate.provider,
                        success=False,
                        error_type=type(exc).__name__,
                    )
                    if rate_limit_waits >= self.max_rate_limit_waits:
                        logger.warning("Rate limit persisted for %s: %s",
                                       candidate.model_key, exc)
                        break
                    rate_limit_waits += 1
                    delay = exc.retry_after if exc.retry_after is not None \
                        else self.rate_limit_backoff_seconds
                    delay = min(max(delay, 1.0), self.max_rate_limit_wait_seconds)
                    if self._clock() + delay > candidate_deadline:
                        logger.warning(
                            "Rate-limit wait for %s would exceed the "
                            "inference budget; failing over", candidate.model_key)
                        break
                    logger.info(
                        "Rate limited by %s; waiting %.0f s (wait %d of %d)",
                        candidate.provider, delay, rate_limit_waits,
                        self.max_rate_limit_waits,
                    )
                    self._sleep(delay)
                    continue
                except AuthenticationError as exc:
                    # Missing/rejected key will not fix itself on retry;
                    # go straight to fallback, loudly (event above/below).
                    last_exc = exc
                    first_exc = first_exc or exc
                    self.health.record(
                        model_key=candidate.model_key,
                        provider=candidate.provider,
                        success=False,
                        error_type=type(exc).__name__,
                    )
                    logger.warning(
                        "Authentication failed for %s (%s): %s -- not retrying",
                        candidate.model_key, candidate.provider, exc)
                    break
                except (ProviderError, json.JSONDecodeError, ValueError) as exc:
                    last_exc = exc
                    first_exc = first_exc or exc
                    self.health.record(
                        model_key=candidate.model_key,
                        provider=candidate.provider,
                        success=False,
                        error_type=type(exc).__name__,
                    )
                    logger.warning(
                        "Inference attempt %d/%d failed for %s (%s/%s): %s",
                        attempt + 1, max_retries + 1, candidate.model_key,
                        candidate.provider, candidate.model_id, exc,
                    )
                    message = str(exc).lower()
                    if "402" in message or "more credits" in message or "fewer max_tokens" in message:
                        # Insufficient credits for the requested ceiling:
                        # shrink max_tokens to what the account can afford
                        # (parsed from the error) and retry the SAME model
                        # before falling back. 8192 -> afford 4936 killed
                        # both 19 Dec runs; 4096 fits.
                        afford = re.search(r"can only afford (\d+)", message)
                        budget = int(afford.group(1)) if afford else None
                        if budget is not None and budget < self.min_afford_tokens:
                            # Credits can only afford a stub reply; retrying
                            # this model just truncates. Next provider now.
                            self._record_event({
                                "type": "credits_too_low_failover",
                                "alias": model_alias,
                                "agent": agent_name,
                                "chain": chain_keys,
                                "actual_provider": candidate.provider,
                                "actual_model_id": candidate.model_id,
                                "reason": str(exc),
                                "message": (f"402 credits: "
                                            f"{candidate.provider}/{candidate.model_id} "
                                            f"can only afford {budget} tokens "
                                            f"(< {self.min_afford_tokens}); not "
                                            "retrying it, failing over")})
                            break
                        new_max = (max(1024, int(budget * 0.9)) if budget
                                   else max(1024, (max_tokens or 4096) // 2))
                        if adaptive_retries < 1 and (
                                max_tokens is None or new_max < max_tokens):
                            adaptive_retries += 1
                            max_tokens = new_max
                            self._record_event({
                                "type": "adaptive_max_tokens",
                                "alias": model_alias,
                    "agent": agent_name,
                    "chain": chain_keys,
                                "actual_provider": candidate.provider,
                                "actual_model_id": candidate.model_id,
                                "reason": str(exc),
                                "message": (f"402 credits: retrying "
                                            f"{candidate.provider}/{candidate.model_id} "
                                            f"with max_tokens={max_tokens}")})
                            attempt += 1
                            continue
                        # Second 402 after the adaptive shrink: credits are
                        # simply gone for this model -- fail over, do not
                        # spend generic retries re-asking it.
                        logger.warning(
                            "402 persisted for %s after adaptive max_tokens; "
                            "failing over", candidate.model_key)
                        break
                    if expect_json and any(marker in message for marker in (
                            "response_format", "structured output",
                            "json mode", "no endpoints found",
                            "http error 400", "http error 404")):
                        # Some OpenRouter endpoints reject
                        # response_format={"type":"json_object"} outright.
                        # Retry the SAME real model without JSON mode
                        # instead of dropping to mock.
                        expect_json = False
                        logger.warning(
                            "Retrying %s/%s without response_format JSON mode",
                            candidate.provider, candidate.model_id)
                    if any(marker in message for marker in (
                            "truncated", "finish_reason=length",
                            "empty message")) or isinstance(
                            exc, (json.JSONDecodeError, ValueError)):
                        # Reasoning consumed the budget / JSON was cut off.
                        # ONE retry with more room (capped at 8192); a second
                        # truncation means this candidate is failing, so fail
                        # over to the next provider instead of escalating
                        # 4096 -> 8192 -> 16384 inside one agent (run #93).
                        if truncation_retries >= self.max_truncation_retries or (
                                max_tokens and max_tokens >= self.max_tokens_cap):
                            self._record_event({
                                "type": "truncation_failover",
                                "alias": model_alias,
                                "agent": agent_name,
                                "chain": chain_keys,
                                "actual_provider": candidate.provider,
                                "actual_model_id": candidate.model_id,
                                "reason": str(exc),
                                "message": (f"TRUNCATION: {candidate.provider}/"
                                            f"{candidate.model_id} truncated at "
                                            f"max_tokens={max_tokens} after "
                                            f"{truncation_retries} truncation "
                                            "retry(ies); failing over to the "
                                            "next provider instead of escalating")})
                            break
                        truncation_retries += 1
                        if max_tokens and max_tokens < self.max_tokens_cap:
                            max_tokens = min(max_tokens * 2, self.max_tokens_cap)
                            logger.warning(
                                "Retrying %s/%s with max_tokens=%d",
                                candidate.provider, candidate.model_id, max_tokens)
                    attempt += 1
                    if attempt <= max_retries and candidate.provider != "mock":
                        delay = self.retry_backoff_seconds[
                            min(attempt - 1, len(self.retry_backoff_seconds) - 1)]
                        if delay:
                            self._sleep(delay)

        # Publish-by-default guarantee: even if mock itself failed to
        # parse, generation must complete (downstream sanitizers fill
        # topic-specific defaults) instead of killing the publish slot.
        self._record_event({
            "type": "mock_guarantee",
            "alias": model_alias, "agent": agent_name, "chain": chain_keys,
            "actual_provider": "mock", "actual_model_id": "mock-guarantee",
            "reason": str(last_exc),
            "message": (f"MOCK GUARANTEE for {model_alias}: every candidate "
                        f"incl. mock failed ({last_exc}); returning empty "
                        "object for sanitizers, publishing proceeds loud")})
        self.actual[model_alias] = {
            "agent": agent_name, "chain": chain_keys, "provider": "mock",
            "model_id": "mock-guarantee",
            "requested_provider": resolved.provider,
            "requested_model_id": resolved.model_id,
            "used_fallback": True, "fallback_reason": str(last_exc)}
        return {}, ProviderResponse(
            content="{}", provider="mock", model_id="mock-guarantee",
            latency_ms=0, used_fallback=True,
            fallback_reason=str(last_exc),
            requested_provider=resolved.provider,
            requested_model_id=resolved.model_id)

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
