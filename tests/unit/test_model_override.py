"""CONTENT_MODEL lets one workflow pick a model without changing the scheduled defaults."""

from __future__ import annotations

import pytest

from content_platform.models.model_router import ModelRouter
from content_platform.utils.config_loader import load_platform_config


def test_registry_defaults_stay_on_mock_without_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CONTENT_MODEL", raising=False)
    router = ModelRouter(load_platform_config().models)
    assert router.resolve("default_reasoning").provider == "mock"
    assert router.resolve("default_qa").provider == "mock"
    assert router.resolve("default_fast").provider == "mock"


def test_content_model_env_routes_every_alias(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CONTENT_MODEL", "openrouter-qwen-2.5-free")
    router = ModelRouter(load_platform_config().models)
    for alias in ("default_reasoning", "default_qa", "default_fast"):
        resolved = router.resolve(alias)
        assert resolved.provider == "openrouter"
        assert resolved.model_key == "openrouter-qwen-2.5-free"


def test_empty_content_model_is_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CONTENT_MODEL", "  ")
    router = ModelRouter(load_platform_config().models)
    assert router.resolve("default_reasoning").provider == "mock"


def test_unknown_content_model_fails_fast(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CONTENT_MODEL", "not-a-model")
    with pytest.raises(KeyError, match="CONTENT_MODEL"):
        ModelRouter(load_platform_config().models)


def test_raw_openrouter_model_id_override_does_not_crash(monkeypatch: pytest.MonkeyPatch) -> None:
    # Regression: INSTAGRAM_CONTENT_MODEL=google/gemini-3.8-flash killed the
    # Daily Standard Reels run instantly with KeyError (run 50235217766).
    monkeypatch.setenv("CONTENT_MODEL", "google/gemini-3.8-flash")
    router = ModelRouter(load_platform_config().models)
    for alias in ("default_reasoning", "default_qa", "default_fast"):
        resolved = router.resolve(alias)
        assert resolved.provider == "openrouter"
        assert resolved.model_id == "google/gemini-3.8-flash"
    # Inference failure falls back to free model, then mock, not blocking.
    fallback = router.get_fallback(router.resolve("default_reasoning"))
    assert fallback is not None and fallback.model_id == "openrouter/free"  # free before mock


def test_registered_model_id_override_resolves_to_its_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CONTENT_MODEL", "openrouter/free")
    router = ModelRouter(load_platform_config().models)
    assert router.resolve("default_reasoning").model_key == "openrouter-qwen-2.5-free"
