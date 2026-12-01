"""Unit tests for Phase 1 foundation: config, state, tasks, logging, and model gateway."""

from __future__ import annotations

import json
import copy
import os
from pathlib import Path

import jsonschema
import pytest

from content_platform.core.event_manager import EventManager
from content_platform.core.state_manager import StateManager
from content_platform.core.task_manager import DuplicateTaskError, TaskManager
from content_platform.models.inference_gateway import InferenceError, InferenceGateway
from content_platform.models.model_health import ModelHealthTracker
from content_platform.models.model_router import ModelPolicyError, ModelRouter
from content_platform.models.provider_adapters import MockProviderAdapter, ProviderError
from content_platform.utils.config_loader import load_platform_config
from content_platform.utils.hashing import hash_file, hash_json, hash_text
from content_platform.utils.logging import redact_secrets


def test_load_platform_config() -> None:
    cfg = load_platform_config()
    assert cfg.settings["brand_name"] == "Data AI Mentor"
    assert cfg.auto_publish is False
    assert "research_agent" in cfg.agents["agents"]
    assert "mock" in cfg.models["providers"]


def test_secret_redaction(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GROQ_API_KEY", "gsk_supersecret123456")
    masked = redact_secrets("Authorization: Bearer gsk_supersecret123456")
    assert "gsk_supersecret123456" not in masked
    assert "REDACTED" in masked


def test_hashing_determinism(tmp_path: Path) -> None:
    assert hash_text("abc") == hash_text("abc")
    assert hash_json({"b": 2, "a": 1}) == hash_json({"a": 1, "b": 2})
    sample = tmp_path / "sample.txt"
    sample.write_text("hello world", encoding="utf-8")
    assert len(hash_file(sample)) == 64


def test_state_manager_atomic_and_schema(tmp_path: Path) -> None:
    cfg = load_platform_config()
    sm = StateManager(data_dir=tmp_path, schemas_dir=cfg.resolve_path("schemas_dir"))
    sm.write_json_atomic("registry/test.json", {"ok": True})
    assert sm.read_json("registry/test.json") == {"ok": True}

    with pytest.raises(jsonschema.ValidationError):
        sm.validate({"task_id": "x"}, "agent_task.schema.json")


def test_task_manager_lifecycle_and_dedup(tmp_path: Path) -> None:
    cfg = load_platform_config()
    sm = StateManager(data_dir=tmp_path, schemas_dir=cfg.resolve_path("schemas_dir"))
    tm = TaskManager(sm)

    task = tm.create_task(
        agent_name="research_agent",
        task_type="research_topic",
        input_ref={"topic": "SQL Window Functions"},
        max_retries=2,
        idempotency_key="research:sql-windows",
    )
    assert task["status"] == "CREATED"

    with pytest.raises(DuplicateTaskError):
        tm.create_task(
            agent_name="research_agent",
            task_type="research_topic",
            input_ref={"topic": "SQL Window Functions"},
            idempotency_key="research:sql-windows",
        )

    running = tm.transition(task["task_id"], "RUNNING", increment_attempt=True)
    assert running["attempt_count"] == 1
    assert tm.can_retry(running)

    completed = tm.transition(task["task_id"], "COMPLETED", output_ref="brief-123")
    assert completed["status"] == "COMPLETED"
    assert completed["output_ref"] == "brief-123"


def test_event_manager(tmp_path: Path) -> None:
    cfg = load_platform_config()
    sm = StateManager(data_dir=tmp_path, schemas_dir=cfg.resolve_path("schemas_dir"))
    em = EventManager(sm)
    ev = em.emit("test_event", "unit_test", {"step": 1})
    assert ev["event_type"] == "test_event"
    stored = sm.read_json(EventManager.MEMORY_FILE)
    assert len(stored["events"]) == 1


def test_model_router_blocks_paid_by_default() -> None:
    registry = {
        "cost_control": {"allow_paid_fallback": False},
        "aliases": {"paid_alias": "paid-model"},
        "providers": {"openai": {"enabled": True}},
        "models": {
            "paid-model": {
                "provider": "openai",
                "model_id": "gpt-4o",
                "is_paid": True,
                "fallback": None,
            }
        },
    }
    router = ModelRouter(registry)
    with pytest.raises(ModelPolicyError):
        router.resolve("paid_alias")


def test_inference_gateway_mock_and_fallback() -> None:
    cfg = load_platform_config()
    test_models = copy.deepcopy(cfg.models)
    test_models["providers"]["mock"]["enabled"] = True
    test_models["cost_control"]["require_open_source_license"] = False
    test_models["models"]["test-mock"] = {
        "provider": "mock", "model_id": "test-mock-v1",
        "license_category": "test_fixture", "license_name": "test-only",
        "is_paid": False, "supports_json": True, "fallback": None,
    }
    test_models["aliases"]["test_mock"] = "test-mock"
    router = ModelRouter(test_models)
    health = ModelHealthTracker()
    gateway = InferenceGateway(router=router, health_tracker=health)

    parsed, resp = gateway.generate_json(
        model_alias="test_mock",
        system_prompt="You are research_agent.",
        user_prompt="Topic: PySpark Partitioning",
    )
    assert resp.provider == "mock"
    assert parsed["topic"] == "PySpark Partitioning"
    assert health.get_summary()["test-mock"]["successes"] == 1


def test_inference_gateway_failure_handling() -> None:
    def failing_handler(_m: str, _s: str, _u: str) -> str:
        raise ProviderError("Simulated outage")

    cfg = load_platform_config()
    test_models = copy.deepcopy(cfg.models)
    test_models["providers"]["mock"]["enabled"] = True
    test_models["cost_control"]["require_open_source_license"] = False
    test_models["models"]["test-mock"] = {
        "provider": "mock", "model_id": "test-mock-v1",
        "license_category": "test_fixture", "license_name": "test-only",
        "is_paid": False, "supports_json": True, "fallback": None,
    }
    router = ModelRouter(test_models)
    gateway = InferenceGateway(
        router=router,
        adapters={"mock": MockProviderAdapter(custom_handler=failing_handler)},
    )
    with pytest.raises(InferenceError):
        gateway.generate_json("test-mock", "sys", "usr", max_retries=1)

def test_model_router_enforces_open_source_license_policy() -> None:
    registry = {
        "cost_control": {
            "allow_paid_fallback": False,
            "require_open_source_license": True,
            "allowed_license_names": ["Apache-2.0", "MIT"],
        },
        "aliases": {},
        "providers": {"openrouter": {"enabled": True}},
        "models": {
            "apache-model": {
                "provider": "openrouter", "model_id": "open-model",
                "license_category": "osi_approved", "license_name": "Apache-2.0",
                "is_paid": False, "fallback": None,
            },
            "proprietary-model": {
                "provider": "openrouter", "model_id": "closed-model",
                "license_category": "proprietary", "license_name": "Proprietary",
                "is_paid": False, "fallback": None,
            },
        },
    }
    router = ModelRouter(registry)
    assert router.resolve("apache-model").model_id == "open-model"
    with pytest.raises(ModelPolicyError):
        router.resolve("proprietary-model")

