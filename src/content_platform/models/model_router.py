"""Model router enforcing licensing, free-tier rules, and explicit fallbacks."""

from __future__ import annotations

import hashlib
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

# Canonical 20-agent roster (mirrors agents/registry.AGENTS; a test asserts
# they stay in sync). Rotation offset = roster position, so neighbouring
# agents start on different providers and no two adjacent agents share an
# order. Non-roster model agents (research_agent etc.) rotate by a stable
# hash of their name -- deterministic across runs, never random.
AGENT_ROSTER: tuple[str, ...] = (
    "topic_scout", "opportunity_scout", "hook_agent", "scriptwriter",
    "fact_check", "visual_director", "storyboard_agent", "uniqueness_agent",
    "typography_agent", "palette_agent", "motion_agent", "voice_agent",
    "caption_cta", "pdf_agent", "qa_critic", "frame_qa_critic",
    "analytics_feedback", "community_agent", "publisher_agent",
    "archivist_agent",
)

# Real-model pool every agent rotates through. The operator's primary
# (e.g. raw Gemini via CONTENT_MODEL) is prepended dynamically; mock is
# NEVER in the pool -- it is appended last, always.
# ENTIRELY FREE ONLY (owner 2026-12-19): no prepaid/paid/credits model in
# any chain. Hugging Face Inference Providers is credits-billed (402
# without prepaid credits) and raw paid OpenRouter ids (e.g. Gemini) are
# therefore excluded/demoted; free = OpenRouter :free variants, Groq free
# tier, GitHub Models free tier. Mock last, loud, publish-by-default.
DEFAULT_AGENT_FALLBACK_POOL: tuple[str, ...] = (
    "openrouter-qwen-2.5-free",        # openrouter/free router ($0)
    "openrouter-nemotron-ultra-free",  # nvidia/...:free
    "openrouter-nemotron-nano-free",   # nvidia/...:free
    "openrouter-gemma-free",           # google/gemma-4-31b-it:free
    "openrouter-glm-free",             # z-ai/glm-5.3:free
    "openrouter-gemma-26b-free",       # google/gemma-4-26b-a4b-it:free
    "openrouter-nemotron-lightning-free",  # nvidia/nemotron-3.5-lightning:free
    "openrouter-nemotron-super-vl-free",   # nvidia/nemotron-3.5-super-vl:free
    "openrouter-liquid-free",          # liquid/lfm-3-1.7b:free
    "groq-gpt-oss-120b",               # Groq free tier
    "groq-gpt-oss-20b",                # Groq free tier
    "groq-llama-3.3-70b",              # Groq free tier
    "github-gpt-4o-mini",              # GitHub Models free tier
)

# Extra open models without a code change: HF_MODELS="org/model,org/model2"
# (comma-separated Hub ids served by an Inference Provider, capped).
HF_MODELS_ENV = "HF_MODELS"
HF_MODELS_CAP = 8


def agent_rotation_offset(agent_name: str, pool_size: int) -> int:
    """Deterministic rotation offset for one agent."""
    if pool_size <= 1:
        return 0
    if agent_name in AGENT_ROSTER:
        return AGENT_ROSTER.index(agent_name) % pool_size
    digest = hashlib.sha256(agent_name.encode()).hexdigest()
    return int(digest[:8], 16) % pool_size


def rotated_keys(agent_name: str, pool: list[str]) -> list[str]:
    """Pool rotated by the agent's offset (deduplicated, order preserved)."""
    seen: list[str] = []
    for key in pool:
        if key not in seen:
            seen.append(key)
    if not seen:
        return seen
    offset = agent_rotation_offset(agent_name, len(seen))
    return seen[offset:] + seen[:offset]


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
        self.last_skipped_missing_key: list[dict[str, str]] = []
        self.hf_env_model_keys: list[str] = []  # free-only: HF_MODELS ignored (credits-billed)
        override = (model_override if model_override is not None else os.environ.get(MODEL_OVERRIDE_ENV, "")).strip()
        self.model_override_raw = override or None
        if override:
            override = self._register_override(override)
            self.aliases = {alias: override for alias in self.aliases}
        self.model_override = override or None

    def _register_hf_model(self, model_id: str) -> str:
        """Register any Hub open model served by Inference Providers."""
        key = f"hf:{model_id}"
        if key not in self.models:
            self.models[key] = {
                "provider": "huggingface",
                "model_id": model_id,
                "license_category": "open_weight",
                "license_name": "Hub model licence (verify on model card)",
                "is_paid": True,
                "billing": "huggingface_inference_credits",
                "supports_json": True,
                "max_tokens": 4096,
                "fallback": "mock-reasoning",
            }
        return key

    def _register_hf_env_models(self) -> list[str]:
        keys: list[str] = []
        for raw in os.environ.get(HF_MODELS_ENV, "").split(","):
            model_id = raw.strip().removeprefix("hf:")
            if "/" in model_id and len(keys) < HF_MODELS_CAP:
                key = self._register_hf_model(model_id)
                if key not in keys:
                    keys.append(key)
        return keys

    def _register_override(self, override: str) -> str:
        """Return the registry key for a CONTENT_MODEL override, registering raw ids."""
        if override.startswith("hf:"):
            # Free-only: HF Inference Providers needs prepaid credits.
            print(f"FREE-ONLY: demoting paid HF override {override!r} to free pool")
            return "openrouter-qwen-2.5-free"
        if override in self.models:
            return override
        for key, cfg in self.models.items():
            if cfg.get("model_id") == override:
                return key
        if "/" in override:
            # Raw OpenRouter model id (vendor/model), set explicitly by the
            # operator via INSTAGRAM_CONTENT_MODEL / CONTENT_MODEL. Previously
            # this raised KeyError and killed the daily Reel run instantly.
            if not (override.endswith(":free") or override == "openrouter/free"):
                # Free-only: paid raw id (e.g. google/gemini-*) demoted.
                print(f"FREE-ONLY: demoting paid override {override!r} to free pool")
                return "openrouter-qwen-2.5-free"
            key = f"openrouter:{override}"
            self.models[key] = {
                "provider": "openrouter",
                "model_id": override,
                "license_category": "open_weight",
                "license_name": "Free OpenRouter variant (:free, $0)",
                "is_paid": False,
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
        # Hugging Face is credits-billed, but the operator explicitly asked
        # for it (19 Dec 2026) and adding the HF_TOKEN secret is the opt-in;
        # without the token the candidate is skipped loudly, never called.
        # Free-only hard rule: paid never resolves, no exemptions.
        allow_paid = False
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

    def agent_fallback_pool(self, resolved: ResolvedModel) -> list[str]:
        """Real-model pool keys for rotation (primary first, mock excluded)."""
        configured = self.registry.get("agent_fallback_pool") or list(
            DEFAULT_AGENT_FALLBACK_POOL)
        pool: list[str] = []
        if resolved.provider != "mock":
            pool.append(resolved.model_key)
        for key in configured:
            cfg = self.models.get(key, {})
            if cfg.get("provider") == "mock" or cfg.get("is_paid"):
                continue  # mock last; paid never in chain (free-only)
            pool.append(key)
        pool.extend(self.hf_env_model_keys)  # HF_MODELS extras, rotated too
        return pool

    def get_agent_chain(self, resolved: ResolvedModel,
                        agent_name: str) -> list[ResolvedModel]:
        """Per-agent rotated candidate chain; mock last, always.

        Each agent starts at a different point in the real-model pool
        (Gemini primary / openrouter-free / Groq 120b / Groq 20b /
        GitHub), so one provider's 402/429/credit exhaustion does not hit
        every agent in the same order. Candidates whose API key env is
        absent are skipped (the gateway records the chain, so the skip is
        visible, not silent); unresolvable/paid-blocked links are skipped
        the same way. Mock is appended last even when the alias itself
        resolves to mock -- real models with keys get tried first.
        """
        chain: list[ResolvedModel] = []
        seen: set[str] = set()
        # Recorded so the gateway can emit a loud event per skip: a chain
        # that merely omits Groq/GitHub/HF looks identical to one that tried
        # them (19 Dec proof run: workflow env lacked their keys, chain
        # silently collapsed to OpenRouter-only, then mock).
        self.last_skipped_missing_key = []
        for key in rotated_keys(agent_name, self.agent_fallback_pool(resolved)):
            try:
                candidate = self.resolve(key)
            except Exception:  # noqa: BLE001 - paid-blocked/unknown link
                continue
            if candidate.provider == "mock" or candidate.model_key in seen:
                continue
            if candidate.api_key_env and not os.environ.get(
                    candidate.api_key_env, "").strip():
                self.last_skipped_missing_key.append({
                    "model_key": candidate.model_key,
                    "provider": candidate.provider,
                    "api_key_env": candidate.api_key_env,
                })
                continue  # no credential: cannot answer, do not stall on it
            chain.append(candidate)
            seen.add(candidate.model_key)
        # Mock last only: the alias's own mock, else the chain's mock,
        # else the registry default.
        mock_key = resolved.model_key if resolved.provider == "mock" else next(
            (c.model_key for c in self.get_fallback_chain(resolved)
             if c.provider == "mock"),
            "mock-reasoning" if "mock-reasoning" in self.models else None)
        if mock_key and mock_key not in seen:
            try:
                chain.append(self.resolve(mock_key))
            except Exception:  # noqa: BLE001
                pass
        return chain

    def agent_chain_keys(self, agent_name: str,
                         resolved: ResolvedModel | None = None) -> list[str]:
        """Rotated chain as model keys (for registry/describe/audit)."""
        if resolved is None:
            # Roster view without a run: pool + mock, as configured.
            pool = list(self.registry.get("agent_fallback_pool")
                        or DEFAULT_AGENT_FALLBACK_POOL)
            return rotated_keys(agent_name, pool) + ["mock-reasoning"]
        return [c.model_key for c in self.get_agent_chain(resolved, agent_name)]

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
        hf_present = bool(os.environ.get("HF_TOKEN", "").strip())
        warnings.append(
            "FREE-ONLY policy: paid/credits models (Gemini paid, HF "
            "Inference Providers) are excluded; chain is OpenRouter :free "
            "+ Groq free + GitHub Models free, mock last loud.")
        return {
            "huggingface": {
                "api_key_env": "HF_TOKEN",
                "api_key_present": hf_present,
                "pool_models": [k for k in (self.registry.get("agent_fallback_pool") or [])
                                if self.models.get(k, {}).get("provider") == "huggingface"],
                "env_models": list(self.hf_env_model_keys),
                "media_models": self.registry.get("media_models", {}),
            },
            "agent_fallback_chains": {
                agent: self.agent_chain_keys(agent) for agent in AGENT_ROSTER},
            "content_model_override": self.model_override_raw,
            "content_model_override_key": self.model_override,
            "aliases": aliases,
            "warnings": warnings,
        }
