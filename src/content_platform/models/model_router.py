"""Model router enforcing licensing, free-tier rules, and explicit fallbacks."""

from __future__ import annotations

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


class ModelRouter:
    """Resolves model aliases and enforces explicit cost-control policies."""

    def __init__(self, model_registry: dict[str, Any]) -> None:
        self.registry = model_registry
        self.cost_control = model_registry.get("cost_control", {})
        self.aliases = model_registry.get("aliases", {})
        self.providers = model_registry.get("providers", {})
        self.models = model_registry.get("models", {})

    def resolve(self, alias_or_key: str) -> ResolvedModel:
        """Resolve an alias or direct model key to a validated ResolvedModel."""
        model_key = self.aliases.get(alias_or_key, alias_or_key)
        if model_key not in self.models:
            raise KeyError(f"Unknown model key or alias: {alias_or_key}")

        cfg = self.models[model_key]
        if self.cost_control.get("require_open_source_license", False):
            allowed_licenses = set(self.cost_control.get("allowed_license_names", ["Apache-2.0", "MIT"]))
            license_category = cfg.get("license_category", "unknown")
            license_name = cfg.get("license_name", "unknown")
            if license_category != "osi_approved" or license_name not in allowed_licenses:
                raise ModelPolicyError(
                    f"Model '{model_key}' violates the open-source license policy "
                    f"(category={license_category}, license={license_name})"
                )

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
        )

    def get_fallback(self, resolved: ResolvedModel) -> ResolvedModel | None:
        """Return the explicit fallback model if configured and policy-compliant."""
        if not resolved.fallback:
            return None
        return self.resolve(resolved.fallback)
