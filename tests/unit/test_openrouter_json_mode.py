"""OpenRouter free models: JSON mode follows the registry, and HTTP errors keep the provider's message."""

from __future__ import annotations

import io
import json
import urllib.error

from content_platform.models import provider_adapters
from content_platform.models.model_router import ModelRouter
from content_platform.utils.config_loader import load_platform_config


def test_youtube_alias_uses_free_router_without_json_mode(monkeypatch) -> None:
    monkeypatch.delenv("CONTENT_MODEL", raising=False)
    router = ModelRouter(load_platform_config().models)
    primary = router.resolve("openrouter-qwen-2.5-free")
    assert primary.provider == "openrouter"
    assert primary.model_id == "openrouter/free"
    assert primary.is_paid is False
    assert primary.supports_json is False


def _adapter() -> provider_adapters.OpenAICompatibleAdapter:
    return provider_adapters.OpenAICompatibleAdapter(
        provider_name="openrouter",
        base_url="https://openrouter.example/api/v1",
        api_key_env="OPENROUTER_API_KEY",
    )


def test_response_format_only_when_json_supported(monkeypatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    sent: list[dict] = []

    class _Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_urlopen(req, timeout=0):
        sent.append(json.loads(req.data.decode("utf-8")))
        return _Resp(json.dumps({"choices": [{"message": {"content": "{}"}}]}).encode())

    monkeypatch.setattr(provider_adapters.urllib.request, "urlopen", fake_urlopen)
    adapter = _adapter()
    adapter.generate("m", "s", "u", expect_json=False)
    adapter.generate("m", "s", "u", expect_json=True)
    assert "response_format" not in sent[0]
    assert sent[1]["response_format"] == {"type": "json_object"}


def test_http_error_includes_provider_message(monkeypatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    body = json.dumps({"error": {"message": "No endpoints found for qwen/old:free."}}).encode()

    def fake_urlopen(req, timeout=0):
        raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, io.BytesIO(body))

    monkeypatch.setattr(provider_adapters.urllib.request, "urlopen", fake_urlopen)
    try:
        _adapter().generate("qwen/old:free", "s", "u")
    except provider_adapters.ProviderError as exc:
        assert "404" in str(exc)
        assert "No endpoints found" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("expected ProviderError")


def test_parser_accepts_reasoning_and_prose_around_json() -> None:
    from content_platform.models.inference_gateway import InferenceGateway

    parse = InferenceGateway._parse_json_object
    assert parse('<think>plan</think>\n{"a": 1}') == {"a": 1}
    assert parse('Here is the brief:\n```json\n{"a": 2}\n```') == {"a": 2}
    assert parse('Sure. {"a": 3} Hope this helps.') == {"a": 3}


def _fake_ok(body: dict):
    class _Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_urlopen(req, timeout=0):
        return _Resp(json.dumps(body).encode())

    return fake_urlopen


def test_null_content_is_a_provider_error(monkeypatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setattr(
        provider_adapters.urllib.request,
        "urlopen",
        _fake_ok({"choices": [{"message": {"content": None, "reasoning": "thinking"}}]}),
    )
    try:
        _adapter().generate("m", "s", "u", expect_json=False)
    except provider_adapters.ProviderError as exc:
        assert "empty" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("expected ProviderError")


def test_error_in_ok_body_is_a_provider_error(monkeypatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setattr(
        provider_adapters.urllib.request,
        "urlopen",
        _fake_ok({"error": {"message": "Provider returned error", "code": 502}}),
    )
    try:
        _adapter().generate("m", "s", "u", expect_json=False)
    except provider_adapters.ProviderError as exc:
        assert "upstream error" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("expected ProviderError")
