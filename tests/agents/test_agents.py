"""Unit tests for all four specialized agents and the orchestrator."""

from __future__ import annotations

from pathlib import Path

import pytest

from content_platform.agents.content_strategy_agent import ContentStrategyAgent
from content_platform.agents.reliability_agent import ReliabilityAgent
from content_platform.agents.research_agent import ResearchAgent
from content_platform.agents.technical_qa_agent import TechnicalQAAgent
from content_platform.core.event_manager import EventManager
from content_platform.core.orchestrator import Orchestrator
from content_platform.core.state_manager import StateManager
from content_platform.core.task_manager import TaskManager
from content_platform.models.inference_gateway import InferenceGateway
from content_platform.models.model_router import ModelRouter
from content_platform.models.provider_adapters import MockProviderAdapter
from content_platform.utils.config_loader import load_platform_config


def _build_orchestrator(tmp_path: Path, disable_research: bool = False, custom_mock=None) -> Orchestrator:
    cfg = load_platform_config()
    agent_cfg = dict(cfg.agents)
    if disable_research:
        agent_cfg = {
            "agents": {
                **cfg.agents["agents"],
                "research_agent": {**cfg.agents["agents"]["research_agent"], "enabled": False},
            }
        }

    sm = StateManager(data_dir=tmp_path, schemas_dir=cfg.resolve_path("schemas_dir"))
    tm = TaskManager(sm)
    em = EventManager(sm)
    models = dict(cfg.models)
    models["aliases"] = {
        **cfg.models.get("aliases", {}),
        "default_reasoning": "mock-reasoning",
        "default_qa": "mock-qa",
        "default_fast": "mock-fast",
    }
    router = ModelRouter(models)
    adapters = {"mock": MockProviderAdapter(custom_handler=custom_mock)}
    gateway = InferenceGateway(router=router, adapters=adapters)

    agents = {
        "research_agent": ResearchAgent(gateway, sm, agent_cfg),
        "content_strategy_agent": ContentStrategyAgent(gateway, sm, agent_cfg),
        "technical_qa_agent": TechnicalQAAgent(gateway, sm, agent_cfg),
        "reliability_agent": ReliabilityAgent(gateway, sm, agent_cfg),
    }
    return Orchestrator(tm, em, agents)


def test_all_four_agents_via_orchestrator(tmp_path: Path) -> None:
    orch = _build_orchestrator(tmp_path)

    t1, r1 = orch.execute_task(
        "research_agent",
        "research_topic",
        {"topic": "SQL Window Functions", "category": "SQL"},
    )
    assert t1["status"] == "COMPLETED"
    assert r1.success and r1.data["topic"] == "SQL Window Functions"

    t2, r2 = orch.execute_task(
        "content_strategy_agent",
        "plan_content",
        {"brief": r1.data},
    )
    assert t2["status"] == "COMPLETED"
    assert r2.data["recommended_format"] == "reel"

    t3, r3 = orch.execute_task(
        "technical_qa_agent",
        "review_content",
        {
            "format": "reel",
            "content_spec": {
                "topic": "SQL Window Functions",
                "learning_objective": "Understand SQL window functions.",
                "references": ["https://postgresql.org"],
                "scenes": [
                    {"narration": "Hook narration"},
                    {"narration": "Concept narration"},
                    {"narration": "CTA narration"},
                ],
            },
        },
    )
    assert t3["status"] == "COMPLETED"
    assert r3.data["approval_recommendation"] == "approve"

    t4, r4 = orch.execute_task(
        "reliability_agent",
        "check_health",
        {"health_summary": {"mock-reasoning": {"calls": 3, "success_rate": 1.0}}},
    )
    assert t4["status"] == "COMPLETED"
    assert r4.data["status"] == "healthy"


def test_disabled_agent_degrades_gracefully(tmp_path: Path) -> None:
    orch = _build_orchestrator(tmp_path, disable_research=True)
    task, res = orch.execute_task(
        "research_agent",
        "research_topic",
        {"topic": "Airflow DAG Idempotency", "category": "Airflow"},
    )
    assert task["status"] == "COMPLETED"
    assert res.success and res.used_fallback is True
    assert res.data["topic"] == "Airflow DAG Idempotency"


def test_invalid_model_output_triggers_fallback(tmp_path: Path) -> None:
    orch = _build_orchestrator(tmp_path, custom_mock=lambda _m, _s, _u: "not valid json")
    task, res = orch.execute_task(
        "research_agent",
        "research_topic",
        {"topic": "Databricks Delta Lake", "category": "Databricks"},
    )
    assert task["status"] == "NEEDS_REVIEW"
    assert res.success and res.used_fallback is True
    assert res.error is not None



def test_research_rejects_unrelated_content_for_requested_topic() -> None:
    agent = ResearchAgent.__new__(ResearchAgent)
    brief = {
        "brief_id": "brief-test",
        "topic": "What Is a Vector Database?",
        "category": "AI Engineering",
        "key_concepts": ["Lazy evaluation with yield", "Single-pass iterator exhaustion"],
        "technical_explanation": "Python generators yield items lazily to reduce memory usage.",
        "practical_example": {
            "explanation": "Streams rows from an ETL source.",
            "code": "def rows(): yield 1",
        },
    }
    with pytest.raises(ValueError, match="not grounded"):
        agent.postprocess(
            brief,
            {"topic": "What Is a Vector Database?", "category": "AI Engineering"},
        )


def test_research_accepts_plural_topic_terms() -> None:
    agent = ResearchAgent.__new__(ResearchAgent)
    brief = {
        "brief_id": "brief-test",
        "topic": "What Is a Vector Database?",
        "category": "AI Engineering",
        "key_concepts": ["Vector embeddings", "Approximate nearest neighbour indexes"],
        "technical_explanation": "Vector databases store embeddings and answer similarity queries.",
        "practical_example": {"explanation": "Index embeddings and query the closest vectors.", "code": ""},
    }
    out = agent.postprocess(brief, {"topic": "What Is a Vector Database?", "category": "AI Engineering"})
    assert out["topic"] == "What Is a Vector Database?"


def test_rejected_answer_is_retried_before_fallback(tmp_path: Path) -> None:
    calls: list[str] = []
    default_mock = MockProviderAdapter()

    def handler(model_id: str, system_prompt: str, user_prompt: str) -> str:
        calls.append(user_prompt)
        if len(calls) == 1:
            return '{"topic": "Something Else", "category": "Databricks"}'
        return default_mock._default_response(system_prompt, user_prompt)

    orch = _build_orchestrator(tmp_path, custom_mock=handler)
    task, res = orch.execute_task(
        "research_agent",
        "research_topic",
        {"topic": "Databricks Delta Lake", "category": "Databricks"},
    )
    assert len(calls) == 2
    assert "previous answer was rejected" in calls[1]
    assert res.used_fallback is False


def test_research_prompt_lists_required_fields_and_topic_words() -> None:
    agent = ResearchAgent.__new__(ResearchAgent)
    _sys, user = agent.build_prompts({"topic": "What Is a Vector Database?", "category": "AI Engineering"})
    assert "vector, database" in user
    for field in ("target_audience", "common_mistakes", "official_references", "confidence_level"):
        assert f'"{field}"' in user


def test_qa_prompt_contains_the_content_itself() -> None:
    agent = TechnicalQAAgent.__new__(TechnicalQAAgent)
    spec = {
        "content_id": "cnt-1",
        "topic": "What Is a Vector Database?",
        "learning_objective": "Understand vector search",
        "hook": "AI turns words into coordinates.",
        "voiceover_script": "A vector database stores embeddings and finds the nearest ones.",
        "references": [{"title": "Docs", "url": "https://example.com"}],
    }
    _sys, user = agent.build_prompts({"format": "reel", "content_spec": spec})
    assert "A vector database stores embeddings" in user
    assert "AI turns words into coordinates." in user
