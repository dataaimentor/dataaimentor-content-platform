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
    ``config/model_registry.json`` (for example ``openrouter-qwen-2.5-free``)
    to route every alias (``default_reasoning``, ``default_qa``,
    ``default_fast``) to that model for one run. When it is unset or empty the
    registry's own aliases apply, which keeps CI and the scheduled workflows on
    their configured defaults.
    """

    def __init__(self, model_registry: dict[str, Any], model_override: str | None = None) -> None:
        self.registry = model_registry
        self.cost_control = model_registry.get("cost_control", {})
        self.aliases = dict(model_registry.get("aliases", {}))
        self.providers = model_registry.get("providers", {})
        self.models = model_registry.get("models", {})
        override = (model_override if model_override is not None else os.environ.get(MODEL_OVERRIDE_ENV, "")).strip()
        if override:
            if override not in self.models:
                raise KeyError(
                    f"{MODEL_OVERRIDE_ENV}={override!r} is not a model key in the model registry; "
                    f"choose one of: {', '.join(sorted(self.models))}"
                )
            self.aliases = {alias: override for alias in self.aliases}
        self.model_override = override or None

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
        allow_paid = bool(self.cost_control.get("allow_paid_fallback", False))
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
