"""19 Dec proof-run regressions (run 50456198631).

Chain collapsed to mock because (a) workflow env lacked GROQ_API_KEY /
GITHUB_TOKEN so those candidates were silently skipped, and (b) the two
OpenRouter candidates sharing one near-exhausted key could burn the whole
per-call budget before later providers were tried. Also github-gpt-4o-mini
had no max_tokens cap. Hugging Face candidates obey the same loud-skip rule.
"""
import json
from pathlib import Path

from content_platform.models.inference_gateway import InferenceGateway
from content_platform.models.model_router import ModelRouter
from content_platform.models.provider_adapters import (
    BaseProviderAdapter, MockProviderAdapter, ProviderError, ProviderResponse)

ROOT = Path(__file__).resolve().parents[2]
REGISTRY = json.loads((ROOT / "config/model_registry.json").read_text())


class FakeAdapter(BaseProviderAdapter):
    def __init__(self, provider, behaviour):
        self.provider = provider
        self.behaviour = behaviour
        self.calls = []

    def generate(self, *, model_id, system_prompt, user_prompt,
                 timeout_seconds=30, expect_json=True, max_tokens=None):
        self.calls.append({"model_id": model_id,
                           "timeout": timeout_seconds,
                           "max_tokens": max_tokens})
        action = self.behaviour(model_id, len(self.calls))
        if isinstance(action, Exception):
            raise action
        return ProviderResponse(provider=self.provider, model_id=model_id,
                                content=action, latency_ms=1)


def _gateway(monkeypatch, adapters, env):
    for k in ("OPENROUTER_API_KEY", "GROQ_API_KEY", "GITHUB_TOKEN",
              "HF_TOKEN", "HF_MODELS"):
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setenv("CONTENT_MODEL", "google/gemini-3.8-flash")
    router = ModelRouter(REGISTRY)
    gw = InferenceGateway(router, adapters=adapters)
    gw.retry_backoff_seconds = (0, 0, 0)
    return gw


def test_missing_key_skip_is_loud_not_silent(monkeypatch):
    adapters = {
        "openrouter": FakeAdapter("openrouter", lambda m, n: ProviderError(
            "HTTP 402: can only afford 2244 tokens, fewer max_tokens")),
        "mock": FakeAdapter("mock", lambda m, n: '{"mock": true}'),
    }
    gw = _gateway(monkeypatch, adapters, {"OPENROUTER_API_KEY": "x"})
    parsed, resp = gw.generate_json(
        "default_reasoning", system_prompt="s", user_prompt="u",
        timeout_seconds=45, max_retries=1, agent_name="content_strategy_agent")
    assert resp.provider == "mock"  # nothing else had a key: honest mock
    skips = [e for e in gw.events if e["type"] == "missing_api_key_skip"]
    assert {e["actual_model_id"] for e in skips} == {
        "groq-gpt-oss-120b", "groq-gpt-oss-20b", "groq-llama-3.3-70b",
        "github-gpt-4o-mini",
        # guides' free providers (25 Dec 2026), skipped without their keys
        "nvidia-deepseek-v4.1-flash", "nvidia-glm-5.3-flash", "nvidia-nemotron-ultra",
        "cloudflare-gpt-oss-120b", "cloudflare-qwen3.8-27b", "mistral-small", "mistral-large",
        "google-gemma-4-31b", "sambanova-gpt-oss-120b", "zai-glm-4.7-flash"}
    assert any("GROQ_API_KEY" in e["message"] for e in skips)
    assert not any("HF_TOKEN" in e["message"] for e in skips)


def test_later_provider_not_starved_by_budget(monkeypatch):
    # OpenRouter always 402s; Groq answers. Groq must be reached and its
    # per-attempt timeout must be a fair slice, not the whole budget.
    adapters = {
        "openrouter": FakeAdapter("openrouter", lambda m, n: ProviderError(
            "HTTP 402: can only afford 2244 tokens")),
        "groq": FakeAdapter("groq", lambda m, n: '{"ok": true}'),
        "github_models": FakeAdapter(
            "github_models", lambda m, n: '{"ok": true}'),
        "huggingface": FakeAdapter(
            "huggingface", lambda m, n: '{"ok": true}'),
        "mock": FakeAdapter("mock", lambda m, n: '{"mock": true}'),
    }
    gw = _gateway(monkeypatch, adapters, {
        "OPENROUTER_API_KEY": "x", "GROQ_API_KEY": "x", "GITHUB_TOKEN": "x",
        "HF_TOKEN": "x"})
    gw.call_budget_seconds = 150
    parsed, resp = gw.generate_json(
        "default_reasoning", system_prompt="s", user_prompt="u",
        timeout_seconds=45, max_retries=1, agent_name="content_strategy_agent")
    assert parsed == {"ok": True}
    assert resp.provider in ("groq", "github_models")
    for a in adapters.values():
        if isinstance(a, FakeAdapter):
            for c in a.calls:
                assert c["max_tokens"] and c["max_tokens"] <= 8192
                assert c["timeout"] <= 45


def test_github_model_has_max_tokens_cap():
    assert REGISTRY["models"]["github-gpt-4o-mini"]["max_tokens"] == 4096
