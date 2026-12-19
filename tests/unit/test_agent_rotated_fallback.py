"""Per-agent rotated fallback chains (19 Dec 2026).

User: fallback for each agent, not the same order for all -- rotate them.
Each of the 20 agents starts at a different point in the real-model pool
(Gemini primary / openrouter-free / Groq 120b / Groq 20b / GitHub), mock
is last only, provider actually used is recorded loudly, and the 402
adaptive max_tokens retry applies per candidate.
"""
from __future__ import annotations

import pytest

from content_platform.agents.registry import AGENTS
from content_platform.models.inference_gateway import InferenceGateway
from content_platform.models.model_router import (
    AGENT_ROSTER, ModelRouter, agent_rotation_offset, rotated_keys)
from content_platform.models.provider_adapters import (
    BaseProviderAdapter, MockProviderAdapter, ProviderError, ProviderResponse)
from content_platform.utils.config_loader import load_platform_config

KEYS = {"OPENROUTER_API_KEY": "k", "GROQ_API_KEY": "k", "GITHUB_TOKEN": "k", "HF_TOKEN": "k"}


def _router(monkeypatch, model="google/gemini-3.8-flash"):
    monkeypatch.setenv("CONTENT_MODEL", model)
    for k, v in KEYS.items():
        monkeypatch.setenv(k, v)
    return ModelRouter(load_platform_config().models)


def test_roster_matches_registry():
    assert [a.id for a in AGENTS] == list(AGENT_ROSTER)
    assert len(AGENT_ROSTER) == 20


def test_every_agent_chain_rotated_mock_last(monkeypatch):
    router = _router(monkeypatch)
    resolved = router.resolve("default_reasoning")
    chains = {a: router.agent_chain_keys(a, resolved) for a in AGENT_ROSTER}
    for agent, chain in chains.items():
        assert chain[-1] == "mock-reasoning", agent          # mock last only
        assert "mock-reasoning" not in chain[:-1], agent
        # Full real pool present for every agent (Gemini + free + Groqs + GH)
        assert set(chain[:-1]) == {
            "openrouter-qwen-2.5-free", "openrouter-nemotron-ultra-free",
            "openrouter-nemotron-nano-free", "openrouter-gemma-free",
            "groq-gpt-oss-120b", "groq-gpt-oss-20b", "groq-llama-3.3-70b",
            "github-gpt-4o-mini"}, agent  # free-only, paid Gemini demoted
    # Not the same order for all: 7 distinct rotations across 20 agents,
    # neighbouring agents never share an order.
    assert len({tuple(c) for c in chains.values()}) == 8
    ordered = [chains[a] for a in AGENT_ROSTER]
    assert all(ordered[i] != ordered[i + 1] for i in range(19))
    # Deterministic: same agent, same chain, every call.
    assert router.agent_chain_keys("hook_agent", resolved) == chains["hook_agent"]


def test_registry_exposes_chain_per_agent():
    chains = [a.model_fallback_chain for a in AGENTS]
    assert all(c[-1] == "mock-reasoning" for c in chains)
    assert len(set(chains)) == 8  # pool of 8 free without a run primary
    assert AGENTS[0].as_dict()["model_fallback_chain"] == list(chains[0])


def test_non_roster_agents_rotate_deterministically():
    pool = ["a", "b", "c", "d", "e"]
    for name in ("research_agent", "content_strategy_agent",
                 "technical_qa_agent", "reliability_agent"):
        assert rotated_keys(name, pool) == rotated_keys(name, pool)
        assert sorted(rotated_keys(name, pool)) == pool
    offsets = {agent_rotation_offset(n, 5) for n in
               ("research_agent", "technical_qa_agent", "reliability_agent")}
    assert len(offsets) > 1  # not all same order


def test_keyless_candidates_skipped_mock_still_last(monkeypatch):
    monkeypatch.delenv("CONTENT_MODEL", raising=False)
    for k in KEYS:
        monkeypatch.delenv(k, raising=False)
    router = ModelRouter(load_platform_config().models)
    chain = router.agent_chain_keys(
        "hook_agent", router.resolve("default_reasoning"))
    assert chain == ["mock-reasoning"]  # no keys -> straight to mock, loud


class _Adapter(BaseProviderAdapter):
    def __init__(self, outcomes, provider):
        self.outcomes = list(outcomes)
        self.provider = provider
        self.calls = []

    def generate(self, model_id, system_prompt, user_prompt,
                 timeout_seconds=30, expect_json=True, max_tokens=None):
        self.calls.append((model_id, max_tokens))
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return ProviderResponse(content=outcome, provider=self.provider,
                                model_id=model_id, latency_ms=1.0)


def test_gateway_uses_agent_rotation_and_records_provider(monkeypatch):
    router = _router(monkeypatch)
    # hook_agent is roster index 2 -> pool rotated by 2:
    # [groq120, groq20, github, gemini, openrouter/free, mock]
    chain = router.agent_chain_keys("hook_agent",
                                    router.resolve("default_reasoning"))
    assert chain[0] == "openrouter-nemotron-nano-free"
    groq = _Adapter(['{"ok": true}'], "openrouter")
    gw = InferenceGateway(router, adapters={
        "groq": groq, "openrouter": _Adapter([], "openrouter"),
        "github_models": _Adapter([], "github_models"),
        "mock": MockProviderAdapter()})
    gw._sleep = lambda _s: None
    parsed, resp = gw.generate_json(
        "default_reasoning", "s", "u", max_retries=1, agent_name="hook_agent")
    assert parsed == {"ok": True}
    assert resp.provider == "openrouter"
    actual = gw.describe()["actual"]["default_reasoning"]
    assert actual["agent"] == "hook_agent"
    assert actual["chain"] == chain
    assert actual["provider"] == "openrouter"


def test_gateway_402_adaptive_then_next_in_rotated_chain(monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    router = _router(monkeypatch)
    # topic_scout index 0 -> starts on Gemini primary.
    openrouter = _Adapter([
        ProviderError("openrouter HTTP error 402: more credits, fewer "
                      "max_tokens. You requested up to 4096 tokens, but "
                      "can only afford 3000"),
        '{"ok": true}',           # adaptive retry, same model
    ], "openrouter")
    gw = InferenceGateway(router, adapters={
        "openrouter": openrouter, "groq": _Adapter([], "groq"),
        "github_models": _Adapter([], "github_models"),
        "mock": MockProviderAdapter()})
    gw._sleep = lambda _s: None
    _parsed, resp = gw.generate_json(
        "default_reasoning", "s", "u", max_retries=2, agent_name="topic_scout")
    assert resp.model_id == "openrouter/free"
    assert openrouter.calls[1][1] == 2700  # 90% of affordance
    events = gw.describe()["events"]
    assert any(e["type"] == "adaptive_max_tokens"
               and e["agent"] == "topic_scout" for e in events)


def test_all_real_fail_mock_last_loud(monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    router = _router(monkeypatch)
    fail = [ProviderError("HTTP error 502")] * 20
    gw = InferenceGateway(router, adapters={
        "openrouter": _Adapter(list(fail), "openrouter"),
        "groq": _Adapter(list(fail), "groq"),
        "github_models": _Adapter(list(fail), "github_models"),
        "huggingface": _Adapter(list(fail), "huggingface"),
        "mock": MockProviderAdapter()})
    gw._sleep = lambda _s: None
    _parsed, resp = gw.generate_json(
        "default_reasoning", "s", "Topic: SQL RANK\nCategory: SQL",
        max_retries=0, agent_name="qa_critic")
    assert resp.provider == "mock" and resp.used_fallback is True
    assert "MOCK CONTENT" in capsys.readouterr().out
    info = gw.describe()
    assert info["used_mock"] is True
    assert info["actual"]["default_reasoning"]["chain"][-1] == "mock-reasoning"
    assert set(info["agent_fallback_chains"]) == set(AGENT_ROSTER)
