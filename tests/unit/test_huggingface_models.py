"""Hugging Face open models in the fallback chain (19 Dec 2026).

Owner: integrate Hugging Face to use as many open-source models as
possible. HF joins the per-agent rotated pool (gpt-oss-120b + DeepSeek-V3),
HF_MODELS adds more Hub models with no code change, CONTENT_MODEL=hf:org/model
runs one directly, Kokoro voice is wired into TTS, FLUX image is opt-in.
Missing HF_TOKEN must be loud, never a silent chain collapse.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from content_platform.models import huggingface_media
from content_platform.models.inference_gateway import InferenceGateway
from content_platform.models.model_router import ModelRouter
from content_platform.models.provider_adapters import (
    AuthenticationError, BaseProviderAdapter, HuggingFaceAdapter,
    MockProviderAdapter, ProviderResponse)
from content_platform.utils.config_loader import load_platform_config

ROOT = Path(__file__).resolve().parents[2]
REGISTRY = json.loads((ROOT / "config/model_registry.json").read_text())


def _router(monkeypatch, env):
    for k in ("CONTENT_MODEL", "OPENROUTER_API_KEY", "GROQ_API_KEY",
              "GITHUB_TOKEN", "HF_TOKEN", "HF_MODELS"):
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    return ModelRouter(load_platform_config().models)


def test_registry_huggingface_provider_and_open_models():
    provider = REGISTRY["providers"]["huggingface"]
    assert provider["api_key_env"] == "HF_TOKEN"
    assert provider["base_url"] == "https://router.huggingface.co/v1"
    assert provider["is_free_tier"] is False  # credits, honestly labelled
    for key, model_id in (("hf-gpt-oss-120b", "openai/gpt-oss-120b"),
                          ("hf-deepseek-v3", "deepseek-ai/DeepSeek-V3-0324"),
                          ("hf-gpt-oss-20b", "openai/gpt-oss-20b")):
        cfg = REGISTRY["models"][key]
        assert cfg["provider"] == "huggingface" and cfg["model_id"] == model_id
        assert cfg["license_category"] == "osi_approved"
        assert cfg["max_tokens"] == 4096
    assert REGISTRY["agent_fallback_pool"][-2:] == [
        "hf-gpt-oss-120b", "hf-deepseek-v3"]
    assert REGISTRY["media_models"]["voice"]["model_id"] == "hexgrad/Kokoro-82M"
    assert REGISTRY["media_models"]["image"]["opt_in_only"] is True


def test_hf_in_every_agent_chain_when_token_present(monkeypatch):
    router = _router(monkeypatch, {"HF_TOKEN": "k", "GROQ_API_KEY": "k"})
    chain = router.agent_chain_keys(
        "hook_agent", router.resolve("default_reasoning"))
    assert "hf-gpt-oss-120b" in chain and "hf-deepseek-v3" in chain
    assert chain[-1] == "mock-reasoning"
    info = router.describe()["huggingface"]
    assert info["api_key_present"] is True
    assert info["pool_models"] == ["hf-gpt-oss-120b", "hf-deepseek-v3"]


def test_missing_hf_token_is_loud_skip(monkeypatch):
    router = _router(monkeypatch, {"OPENROUTER_API_KEY": "k"})
    chain = router.agent_chain_keys(
        "hook_agent", router.resolve("default_reasoning"))
    assert not any(k.startswith("hf-") for k in chain)
    skipped = {s["model_key"] for s in router.last_skipped_missing_key}
    assert {"hf-gpt-oss-120b", "hf-deepseek-v3"} <= skipped
    assert any("HF_TOKEN" in w for w in router.describe()["warnings"])


def test_hf_models_env_adds_open_models_without_code(monkeypatch):
    router = _router(monkeypatch, {
        "HF_TOKEN": "k",
        "HF_MODELS": "Qwen/Qwen2.5-72B-Instruct, hf:meta-llama/Llama-3.1-8B-Instruct, junk"})
    assert router.hf_env_model_keys == [
        "hf:Qwen/Qwen2.5-72B-Instruct", "hf:meta-llama/Llama-3.1-8B-Instruct"]
    chain = router.agent_chain_keys(
        "scriptwriter", router.resolve("default_reasoning"))
    assert "hf:Qwen/Qwen2.5-72B-Instruct" in chain
    resolved = router.resolve("hf:Qwen/Qwen2.5-72B-Instruct")
    assert resolved.provider == "huggingface"
    assert resolved.api_key_env == "HF_TOKEN"


def test_content_model_hf_override(monkeypatch):
    router = _router(monkeypatch, {
        "HF_TOKEN": "k", "CONTENT_MODEL": "hf:openai/gpt-oss-120b"})
    resolved = router.resolve("default_reasoning")
    assert resolved.provider == "huggingface"
    assert resolved.model_id == "openai/gpt-oss-120b"


class _FakeHF(BaseProviderAdapter):
    def generate(self, model_id, system_prompt, user_prompt,
                 timeout_seconds=30, expect_json=True, max_tokens=None):
        return ProviderResponse(content='{"ok": true}', provider="huggingface",
                                model_id=model_id, latency_ms=1.0)


def test_gateway_can_answer_from_huggingface(monkeypatch):
    router = _router(monkeypatch, {"HF_TOKEN": "k"})
    gw = InferenceGateway(router, adapters={
        "huggingface": _FakeHF(), "mock": MockProviderAdapter()})
    gw._sleep = lambda _s: None
    parsed, resp = gw.generate_json(
        "default_reasoning", "s", "u", max_retries=0, agent_name="hook_agent")
    assert parsed == {"ok": True} and resp.provider == "huggingface"


def test_hf_adapter_request_shape(monkeypatch):
    monkeypatch.setenv("HF_TOKEN", "test-token")
    captured = {}

    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps({"model": "openai/gpt-oss-120b", "choices": [
                {"finish_reason": "stop",
                 "message": {"content": '{"ok": true}'}}],
                "usage": {"prompt_tokens": 3, "completion_tokens": 2}}).encode()

    def fake_urlopen(req, timeout=None):
        captured["url"] = req.full_url
        captured["auth"] = req.headers.get("Authorization")
        captured["payload"] = json.loads(req.data.decode())
        return _Resp()

    monkeypatch.setattr(
        "content_platform.models.provider_adapters.urllib.request.urlopen",
        fake_urlopen)
    resp = HuggingFaceAdapter().generate(
        "openai/gpt-oss-120b", "s", "u", max_tokens=4096)
    assert captured["url"] == "https://router.huggingface.co/v1/chat/completions"
    assert captured["auth"] == "Bearer test-token"
    assert captured["payload"]["model"] == "openai/gpt-oss-120b"
    assert resp.provider == "huggingface"


def test_media_missing_token_raises_loudly(monkeypatch, tmp_path):
    monkeypatch.delenv("HF_TOKEN", raising=False)
    with pytest.raises(AuthenticationError, match="HF_TOKEN"):
        huggingface_media.synthesize_speech("hello", tmp_path / "v.mp3")
    with pytest.raises(AuthenticationError, match="HF_TOKEN"):
        huggingface_media.generate_image("a chart", tmp_path / "i.png")


def test_media_speech_and_image_request_shape(monkeypatch, tmp_path):
    monkeypatch.setenv("HF_TOKEN", "test-token")
    calls = []

    def fake_post(url, payload, timeout_seconds):
        calls.append((url, payload))
        if "audio/speech" in url:
            return b"x" * 2048, "audio/mpeg"
        return b"y" * 2048, "image/png"

    monkeypatch.setattr(huggingface_media, "_post", fake_post)
    voice = huggingface_media.synthesize_speech("hello", tmp_path / "v.mp3")
    image = huggingface_media.generate_image("a chart", tmp_path / "i.png")
    assert voice.stat().st_size == 2048 and image.stat().st_size == 2048
    assert calls[0][0].endswith("/v1/audio/speech")
    assert calls[0][1]["model"] == "hexgrad/Kokoro-82M"
    assert calls[1][0].endswith(
        "/hf-inference/models/black-forest-labs/FLUX.1-schnell")
