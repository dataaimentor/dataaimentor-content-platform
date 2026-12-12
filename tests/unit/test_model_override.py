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
