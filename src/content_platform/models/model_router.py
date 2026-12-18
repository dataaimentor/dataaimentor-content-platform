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


MODEL_OVERRIDE_ENV = "CONTENT_MODEL"


class ModelRouter:
    """Resolves model aliases and enforces explicit cost-control policies.

    Set the ``CONTENT_MODEL`` environment variable to a model key from
    ``config/model_registry.json`` (for example ``openrouter-qwen-2.5-free``),
    to a registered ``model_id``, or to a raw OpenRouter model id containing
    ``/`` (for example ``google/gemini-3.8-flash``) to route every alias
    (``default_reasoning``, ``default_qa``, ``default_fast``) to that model
    for one run. A raw OpenRouter id is an explicit operator choice, so it
    is allowed even when the model is paid; it falls back to the mock model
    if inference fails, so a bad model id never blocks publishing. When the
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
                "fallback": "mock-reasoning" if "mock-reasoning" in self.models else None,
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
        )

    def get_fallback(self, resolved: ResolvedModel) -> ResolvedModel | None:
        """Return the explicit fallback model if configured and policy-compliant."""
        if not resolved.fallback:
            return None
        return self.resolve(resolved.fallback)
