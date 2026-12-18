"""Model router enforcing licensing, free-tier rules, and explicit fallbacks."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any


class ModelPolicyError(RuntimeError):
    """Raised when a model violates cost-control or availability rules."""


@dataclass(frozen=True)
class ResolvedModel:
    """Resolved model configuration ready for inference."""

    model_key: str
    provider: str
    model_id: str
    license_category: str
    license_name: str
    is_paid: bool
    supports_json: bool
    fallback: str | None
    # Caps the reply length. Groq counts the requested maximum against its tokens-per-minute limit.
    max_tokens: int | None = None
    explicit_override: bool = False
    api_key_env: str | None = None


MODEL_OVERRIDE_ENV = "CONTENT_MODEL"


class ModelRouter:
    """Resolves model aliases and enforces explicit cost-control policies.

    Set the ``CONTENT_MODEL`` environment variable to a model key from
    ``config/model_registry.json`` (for example ``openrouter-qwen-2.5-free``),
    to a registered ``model_id``, or to a raw OpenRouter model id containing
    ``/`` (for example ``google/gemini-3.8-flash``) to route every alias
    (``default_reasoning``, ``default_qa``, ``default_fast``) to that model
    for one run. A raw OpenRouter id is an explicit operator choice, so it
    is allowed even when the model is paid; if inference fails after retries
    it falls back through the free OpenRouter router, then Groq,
    then mock *loudly* (gateway warning + recorded
    reason), so a bad model id never silently publishes mock content and
    never blocks publishing either. When the
    variable is unset or empty the registry's own aliases apply, which keeps
    CI and the scheduled workflows on their configured defaults.
    """

    def __init__(self, model_registry: dict[str, Any], model_override: str | None = None) -> None:
        self.registry = model_registry
        self.cost_control = model_registry.get("cost_control", {})
        self.aliases = dict(model_registry.get("aliases", {}))
        self.providers = model_registry.get("providers", {})
        # Copy so a dynamic override entry never mutates the caller's registry.
        self.models = dict(model_registry.get("models", {}))
        override = (model_override if model_override is not None else os.environ.get(MODEL_OVERRIDE_ENV, "")).strip()
        self.model_override_raw = override or None
        if override:
            override = self._register_override(override)
            self.aliases = {alias: override for alias in self.aliases}
        self.model_override = override or None

    def _register_override(self, override: str) -> str:
        """Return the registry key for a CONTENT_MODEL override, registering raw ids."""
        if override in self.models:
            return override
        for key, cfg in self.models.items():
            if cfg.get("model_id") == override:
                return key
        if "/" in override:
            # Raw OpenRouter model id (vendor/model), set explicitly by the
            # operator via INSTAGRAM_CONTENT_MODEL / CONTENT_MODEL. Previously
            # this raised KeyError and killed the daily Reel run instantly.
            key = f"openrouter:{override}"
            self.models[key] = {
                "provider": "openrouter",
                "model_id": override,
                "license_category": "unknown",
                "license_name": "Explicit CONTENT_MODEL override via OpenRouter",
                "is_paid": True,
                "supports_json": True,
                "max_tokens": 4096,
                "fallback": ("openrouter-qwen-2.5-free" if "openrouter-qwen-2.5-free"
                             in self.models else
                             "mock-reasoning" if "mock-reasoning" in self.models else None),
                "explicit_override": True,
            }
            return key
        raise KeyError(
            f"{MODEL_OVERRIDE_ENV}={override!r} is not a model key in the model registry; "
            f"choose one of: {', '.join(sorted(self.models))}, or a raw OpenRouter model id like 'google/gemini-3.8-flash'"
        )

    def resolve(self, alias_or_key: str) -> ResolvedModel:
        """Resolve an alias or direct model key to a validated ResolvedModel."""
        model_key = self.aliases.get(alias_or_key, alias_or_key)
        if model_key not in self.models:
            raise KeyError(f"Unknown model key or alias: {alias_or_key}")

        cfg = self.models[model_key]
        provider_name = cfg["provider"]
        provider_cfg = self.providers.get(provider_name, {})
        if not provider_cfg.get("enabled", False):
            raise ModelPolicyError(f"Provider '{provider_name}' is disabled")

        is_paid = bool(cfg.get("is_paid", False))
        # An explicit CONTENT_MODEL override is the operator opting in to that
        # model (and its cost); the paid block guards automatic fallbacks.
        allow_paid = bool(self.cost_control.get("allow_paid_fallback", False)) or bool(
            cfg.get("explicit_override")
        )
        if is_paid and not allow_paid:
            raise ModelPolicyError(
                f"Model '{model_key}' is marked paid and allow_paid_fallback is false"
            )

        return ResolvedModel(
            model_key=model_key,
            provider=provider_name,
            model_id=cfg["model_id"],
            license_category=cfg.get("license_category", "unknown"),
            license_name=cfg.get("license_name", "unknown"),
            is_paid=is_paid,
            supports_json=bool(cfg.get("supports_json", True)),
            fallback=cfg.get("fallback"),
            max_tokens=int(cfg["max_tokens"]) if cfg.get("max_tokens") else None,
            explicit_override=bool(cfg.get("explicit_override")),
            api_key_env=provider_cfg.get("api_key_env"),
        )

    def get_fallback(self, resolved: ResolvedModel) -> ResolvedModel | None:
        """Return the explicit fallback model if configured and policy-compliant."""
        if not resolved.fallback:
            return None
        return self.resolve(resolved.fallback)

    def get_fallback_chain(self, resolved: ResolvedModel) -> list[ResolvedModel]:
        """Walk fallback links (primary -> free -> cheaper -> mock), cycle-safe.

        Previously only ONE fallback was tried, so a raw paid model fell
        straight to mock on a 402 even though free models were registered.
        """
        chain: list[ResolvedModel] = []
        seen = {resolved.model_key}
        current = resolved
        while current.fallback and current.fallback not in seen:
            try:
                nxt = self.resolve(current.fallback)
            except Exception:  # noqa: BLE001 - skip unresolvable link, keep chain
                break
            chain.append(nxt)
            seen.add(nxt.model_key)
            current = nxt
        return chain


    def describe(self) -> dict[str, Any]:
        """Resolved model per alias + loud warnings (mock / missing key).

        Presence of an API key is reported as a boolean only, never the value.
        """
        aliases: dict[str, Any] = {}
        warnings: list[str] = []
        for alias in sorted(self.aliases):
            try:
                resolved = self.resolve(alias)
            except Exception as exc:  # noqa: BLE001 - describe must not crash a run
                aliases[alias] = {"error": str(exc)}
                warnings.append(f"alias {alias} does not resolve: {exc}")
                continue
            key_env = resolved.api_key_env
            key_present = bool(os.environ.get(key_env, "").strip()) if key_env else None
            aliases[alias] = {
                "provider": resolved.provider,
                "model_id": resolved.model_id,
                "model_key": resolved.model_key,
                "fallback": resolved.fallback,
                "max_tokens": resolved.max_tokens,
                "supports_json": resolved.supports_json,
                "explicit_override": resolved.explicit_override,
                "api_key_env": key_env,
                "api_key_present": key_present,
            }
            if resolved.provider == "mock":
                warnings.append(
                    f"alias {alias} resolves to MOCK model {resolved.model_id} "
                    f"(CONTENT_MODEL={self.model_override_raw or 'unset'}); "
                    "content will be deterministic/mock, not a real model")
            elif key_env and not key_present:
                warnings.append(
                    f"alias {alias} resolves to {resolved.provider}/{resolved.model_id} "
                    f"but {key_env} is missing/empty; inference will fail and fall back")
        return {
            "content_model_override": self.model_override_raw,
            "content_model_override_key": self.model_override,
            "aliases": aliases,
            "warnings": warnings,
        }
