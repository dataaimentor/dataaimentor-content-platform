"""YouTube runs on GPT-OSS via Groq's free tier, and HTTP 429 waits instead of failing the run."""

from __future__ import annotations

import io
import json
import urllib.error
from email.message import Message
from pathlib import Path

import pytest

from content_platform.models import provider_adapters
from content_platform.models.inference_gateway import InferenceError, InferenceGateway
from content_platform.models.model_router import ModelRouter
from content_platform.models.provider_adapters import (
    BaseProviderAdapter,
    ProviderResponse,
    RateLimitError,
)
from content_platform.utils.config_loader import load_platform_config

ROOT = Path(__file__).resolve().parents[2]


def test_groq_model_is_free_json_and_capped(monkeypatch) -> None:
    monkeypatch.delenv("CONTENT_MODEL", raising=False)
    router = ModelRouter(load_platform_config().models)
    primary = router.resolve("groq-gpt-oss-120b")
    assert primary.provider == "groq"
    assert primary.model_id == "openai/gpt-oss-120b"
    assert primary.is_paid is False
    assert primary.supports_json is True
    assert primary.max_tokens == 4096
    fallback = router.get_fallback(primary)
    assert fallback is not None and fallback.model_id == "openai/gpt-oss-20b"


def test_instagram_aliases_stay_on_mock(monkeypatch) -> None:
    monkeypatch.delenv("CONTENT_MODEL", raising=False)
    router = ModelRouter(load_platform_config().models)
    for alias in ("default_reasoning", "default_qa", "default_fast"):
        assert router.resolve(alias).provider == "mock"


def test_preview_workflow_mirrors_the_instagram_reel() -> None:
    # 25 Dec 2026: the preview makes the same reel the 08:00 run would post.
    text = (ROOT / ".github" / "workflows" / "content_generation.yml").read_text()
    reels = (ROOT / ".github" / "workflows" / "daily_reels.yml").read_text()
    model = "vars.INSTAGRAM_CONTENT_MODEL || 'google/gemini-3.8-flash'"
    assert model in text and model in reels
    assert 'AUTO_PUBLISH: "false"' in text
    assert "GROQ_API_KEY: ${{ secrets.GROQ_API_KEY }}" in text


@pytest.mark.parametrize("workflow", ["youtube_publish.yml"])
def test_youtube_workflows_default_to_groq(workflow: str) -> None:
    text = (ROOT / ".github" / "workflows" / workflow).read_text()
    assert "vars.YOUTUBE_CONTENT_MODEL || 'groq-gpt-oss-120b'" in text
    assert "GROQ_API_KEY: ${{ secrets.GROQ_API_KEY }}" in text


def test_adapter_sends_max_tokens_and_reads_retry_after(monkeypatch) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    sent: list[dict] = []

    class _Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def ok_urlopen(req, timeout=0):
        sent.append(json.loads(req.data.decode("utf-8")))
        return _Resp(json.dumps({"choices": [{"message": {"content": "{}"}}]}).encode())

    adapter = provider_adapters.OpenAICompatibleAdapter(
        provider_name="groq", base_url="https://groq.example/openai/v1", api_key_env="GROQ_API_KEY"
    )
    monkeypatch.setattr(provider_adapters.urllib.request, "urlopen", ok_urlopen)
    adapter.generate("openai/gpt-oss-120b", "s", "u", max_tokens=4096)
    adapter.generate("openai/gpt-oss-120b", "s", "u")
    assert sent[0]["max_tokens"] == 4096
    assert "max_tokens" not in sent[1]

    headers = Message()
    headers["retry-after"] = "7"
    body = json.dumps({"error": {"message": "Rate limit reached on tokens per minute (TPM)"}}).encode()

    def limited_urlopen(req, timeout=0):
        raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", headers, io.BytesIO(body))

    monkeypatch.setattr(provider_adapters.urllib.request, "urlopen", limited_urlopen)
    with pytest.raises(RateLimitError) as info:
        adapter.generate("openai/gpt-oss-120b", "s", "u")
    assert info.value.retry_after == 7.0
    assert "tokens per minute" in str(info.value)


class _ScriptedAdapter(BaseProviderAdapter):
    def __init__(self, outcomes: list) -> None:
        self.outcomes = outcomes
        self.calls: list[dict] = []

    def generate(self, model_id, system_prompt, user_prompt, timeout_seconds=30, expect_json=True, **kwargs):
        self.calls.append({"model_id": model_id, **kwargs})
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return ProviderResponse(content=outcome, provider="groq", model_id=model_id, latency_ms=1.0)


def _gateway(adapter: _ScriptedAdapter, sleeps: list[float]) -> InferenceGateway:
    router = ModelRouter(load_platform_config().models, model_override="groq-gpt-oss-120b")
    gateway = InferenceGateway(router, adapters={"groq": adapter})
    gateway._sleep = sleeps.append
    return gateway


def test_rate_limit_waits_without_spending_retries() -> None:
    adapter = _ScriptedAdapter(
        [RateLimitError("429", retry_after=3), RateLimitError("429"), '{"ok": true}']
    )
    sleeps: list[float] = []
    parsed, _ = _gateway(adapter, sleeps).generate_json("default_reasoning", "s", "u", max_retries=0)
    assert parsed == {"ok": True}
    assert sleeps == [3, 20.0]
    assert all(call["model_id"] == "openai/gpt-oss-120b" for call in adapter.calls)
    assert all(call["max_tokens"] == 4096 for call in adapter.calls)


def test_persistent_rate_limit_moves_to_fallback() -> None:
    outcomes: list = [RateLimitError("429", retry_after=3600)] * 7 + ['{"ok": 1}']
    adapter = _ScriptedAdapter(list(outcomes))
    sleeps: list[float] = []
    parsed, resp = _gateway(adapter, sleeps).generate_json("default_qa", "s", "u", max_retries=1)
    assert parsed == {"ok": 1}
    assert resp.model_id == "openai/gpt-oss-20b"
    assert sleeps == [65.0] * 6


def test_all_rate_limited_raises_inference_error() -> None:
    adapter = _ScriptedAdapter([RateLimitError("429", retry_after=1)] * 14)
    with pytest.raises(InferenceError):
        _gateway(adapter, []).generate_json("default_fast", "s", "u", max_retries=0)
