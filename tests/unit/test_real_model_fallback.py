"""Real model must actually be used; any mock/fallback must be loud + recorded.

Regression suite for 18 Dec 2026: live runs set
INSTAGRAM_CONTENT_MODEL=google/gemini-3.8-flash, but provider failures
silently fell back to mock, archive metadata always claimed mock, and mock
stock sentences / the Python-generator example reached scripts and PDFs.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from content_platform.agents.research_agent import ResearchAgent
from content_platform.core.state_manager import StateManager
from content_platform.generators.guide_generator import GuideGenerator
from content_platform.generators.reel_generator import ReelGenerator, _clip
from content_platform.lead_magnet.per_reel import pdf_sections
from content_platform.models.inference_gateway import InferenceGateway
from content_platform.models.model_router import ModelRouter
from content_platform.models.provider_adapters import (
    AuthenticationError,
    BaseProviderAdapter,
    MockProviderAdapter,
    ProviderError,
    ProviderResponse,
)
from content_platform.quality.topic_specific import (
    sanitize_brief,
    sentence_trim,
    word_trim,
)
from content_platform.storage.archive_manager import ArchiveManager
from content_platform.utils.config_loader import load_platform_config

ROOT = Path(__file__).resolve().parents[2]


class _ScriptedAdapter(BaseProviderAdapter):
    """Real-provider stand-in replaying scripted outcomes, recording calls."""

    def __init__(self, outcomes, provider="openrouter"):
        self.outcomes = list(outcomes)
        self.provider = provider
        self.calls: list[dict] = []

    def generate(self, model_id, system_prompt, user_prompt,
                 timeout_seconds=30, expect_json=True, max_tokens=None):
        self.calls.append({"model_id": model_id, "expect_json": expect_json,
                           "max_tokens": max_tokens,
                           "timeout_seconds": timeout_seconds})
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return ProviderResponse(content=outcome, provider=self.provider,
                                model_id=model_id, latency_ms=1.0)


def _gateway(monkeypatch, adapter, model="google/gemini-3.8-flash"):
    monkeypatch.setenv("CONTENT_MODEL", model)
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    gw = InferenceGateway(
        ModelRouter(load_platform_config().models),
        adapters={"openrouter": adapter, "mock": MockProviderAdapter()})
    gw._sleep = lambda _s: None
    return gw


# --- router -----------------------------------------------------------------

def test_raw_gemini_override_describe_and_budget(monkeypatch) -> None:
    monkeypatch.setenv("CONTENT_MODEL", "google/gemini-3.8-flash")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    router = ModelRouter(load_platform_config().models)
    resolved = router.resolve("default_reasoning")
    assert resolved.provider == "openrouter"
    assert resolved.model_id == "google/gemini-3.8-flash"
    # Reasoning model: 4096 was consumed by thinking before the JSON brief.
    assert resolved.max_tokens == 4096  # 8192 exceeded credit affordance (402)
    info = router.describe()
    assert info["aliases"]["default_reasoning"]["api_key_present"] is False
    assert any("OPENROUTER_API_KEY is missing" in w for w in info["warnings"])


def test_mock_aliases_are_warned_in_describe(monkeypatch) -> None:
    monkeypatch.delenv("CONTENT_MODEL", raising=False)
    info = ModelRouter(load_platform_config().models).describe()
    assert any("MOCK" in w for w in info["warnings"])


# --- gateway: loud fallback, retries ---------------------------------------

def test_real_failure_falls_back_to_mock_loudly(monkeypatch, capsys) -> None:
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    adapter = _ScriptedAdapter([ProviderError("openrouter HTTP error 502")] * 6)  # primary + free fallback
    gw = _gateway(monkeypatch, adapter)
    parsed, resp = gw.generate_json(
        "default_reasoning", "You are research_agent",
        "Topic: SQL RANK\nCategory: SQL", max_retries=2)
    assert parsed["topic"] == "SQL RANK"
    assert len(adapter.calls) == 6  # primary+free retried before mock
    assert resp.provider == "mock"
    assert resp.used_fallback is True
    assert resp.requested_provider == "openrouter"
    assert resp.requested_model_id == "google/gemini-3.8-flash"
    assert "502" in (resp.fallback_reason or "")
    out = capsys.readouterr()
    assert "::warning" in out.out and "MOCK CONTENT" in out.out
    info = gw.describe()
    assert info["used_mock"] is True and info["used_fallback"] is True
    assert info["actual"]["default_reasoning"]["provider"] == "mock"
    assert info["events"][0]["type"] == "fallback"


def test_auth_failure_is_not_retried(monkeypatch) -> None:
    adapter = _ScriptedAdapter(
        [AuthenticationError("Missing API key in environment variable OPENROUTER_API_KEY")] * 2)  # primary+free
    gw = _gateway(monkeypatch, adapter)
    _parsed, resp = gw.generate_json(
        "default_reasoning", "You are research_agent",
        "Topic: Kafka Lag\nCategory: Kafka", max_retries=2)
    assert len(adapter.calls) == 2
    assert resp.used_fallback is True
    assert "OPENROUTER_API_KEY" in (resp.fallback_reason or "")


def test_json_mode_rejection_retries_same_model_without_response_format(monkeypatch) -> None:
    adapter = _ScriptedAdapter([
        ProviderError("openrouter HTTP error 400: response_format not supported"),
        '{"ok": true}',
    ])
    gw = _gateway(monkeypatch, adapter)
    parsed, resp = gw.generate_json("default_reasoning", "s", "u", max_retries=2)
    assert parsed == {"ok": True}
    assert resp.provider == "openrouter" and resp.used_fallback is False
    assert [c["expect_json"] for c in adapter.calls] == [True, False]


def test_truncation_retries_with_larger_max_tokens(monkeypatch) -> None:
    adapter = _ScriptedAdapter([
        ProviderError("openrouter response truncated (finish_reason=length, max_tokens=8192)"),
        '{"ok": true}',
    ])
    gw = _gateway(monkeypatch, adapter)
    parsed, resp = gw.generate_json("default_reasoning", "s", "u", max_retries=2)
    assert parsed == {"ok": True} and resp.used_fallback is False
    assert [c["max_tokens"] for c in adapter.calls] == [4096, 8192]


def test_mock_primary_is_loud(monkeypatch, capsys) -> None:
    monkeypatch.delenv("CONTENT_MODEL", raising=False)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    gw = InferenceGateway(ModelRouter(load_platform_config().models))
    _parsed, resp = gw.generate_json(
        "default_reasoning", "You are research_agent",
        "Topic: dbt Tests\nCategory: dbt")
    assert resp.provider == "mock" and resp.used_fallback is False
    assert "::warning" in capsys.readouterr().out
    assert gw.describe()["used_mock"] is True


# --- agent threading ---------------------------------------------------------

def test_agent_result_records_actual_mock_model(monkeypatch, tmp_path) -> None:
    monkeypatch.delenv("CONTENT_MODEL", raising=False)
    cfg = load_platform_config()
    sm = StateManager(tmp_path, cfg.resolve_path("schemas_dir"))
    gw = InferenceGateway(ModelRouter(cfg.models))
    res = ResearchAgent(gw, sm, cfg.agents).run(
        {"topic": "Apache Spark OOM Errors", "category": "Spark"})
    assert res.success
    assert res.used_fallback is False  # deterministic fallback is separate
    assert res.used_mock is True
    assert res.model_provider == "mock"
    assert res.model_name == "mock-reasoning-v1"
    # Mock brief is topic-specific now, not Python-generator filler.
    blob = json.dumps(res.data)
    assert "stream_rows" not in blob
    assert "generator object twice" not in blob
    assert "Spark" in blob


def test_agent_deterministic_fallback_is_labelled(monkeypatch, tmp_path) -> None:
    cfg = load_platform_config()
    sm = StateManager(tmp_path, cfg.resolve_path("schemas_dir"))
    bad = InferenceGateway(
        ModelRouter(cfg.models),
        adapters={"mock": MockProviderAdapter(
            custom_handler=lambda _m, _s, _u: "{bad json")})
    res = ResearchAgent(bad, sm, cfg.agents).run(
        {"topic": "Kafka Consumer Lag", "category": "Kafka"})
    assert res.used_fallback is True
    assert res.model_provider == "deterministic"
    assert res.fallback_reason
    assert "validate_records" not in json.dumps(res.data)
    assert "Kafka Consumer Lag" in json.dumps(res.data)


# --- archive metadata ---------------------------------------------------------

def test_archive_metadata_records_actual_model(tmp_path) -> None:
    archive = ArchiveManager(tmp_path / "archive")
    brief = {"brief_id": "brief-1", "topic": "SQL RANK", "category": "SQL",
             "difficulty": "intermediate", "learning_objective": "Rank rows",
             "technical_explanation": "x", "key_concepts": ["RANK"],
             "official_references": []}
    target = archive.archive_research(
        brief, model_provider="openrouter",
        model_name="google/gemini-3.8-flash",
        model_info={"used_mock": False})
    meta = json.loads((target / "metadata.json").read_text())
    assert meta["model_provider"] == "openrouter"
    assert meta["model_name"] == "google/gemini-3.8-flash"
    assert meta["model_info"] == {"used_mock": False}


def test_archive_metadata_default_is_unknown_not_mock(tmp_path) -> None:
    archive = ArchiveManager(tmp_path / "archive")
    brief = {"brief_id": "brief-2", "topic": "SQL RANK", "category": "SQL",
             "difficulty": "intermediate", "learning_objective": "Rank rows",
             "technical_explanation": "x", "key_concepts": ["RANK"],
             "official_references": []}
    target = archive.archive_research(brief)
    meta = json.loads((target / "metadata.json").read_text())
    assert meta["model_provider"] == "unknown"
    assert meta["model_name"] == "unknown"


# --- topic-specific content / truncation -------------------------------------

_STOCK_BRIEF = {
    "brief_id": "brief-stock",
    "topic": "SQL Window Functions",
    "category": "SQL",
    "target_audience": "Data engineers",
    "learning_objective": "Understand how SQL Window Functions works in production pipelines and when to apply it.",
    "difficulty": "intermediate",
    "key_concepts": ["Core concepts and architecture of SQL Window Functions"],
    "technical_explanation": (
        "SQL Window Functions is the requested technical subject in SQL. "
        "Its core architecture should be understood from the official "
        "references for SQL Window Functions."),
    "practical_example": {
        "language": "python",
        "code": "def stream_rows(rows):\n    yield rows[0]",
        "explanation": "Illustrative example for SQL Window Functions",
    },
    "common_mistakes": ["Trying to iterate over the same generator object twice."],
    "official_references": [{
        "title": "Python Glossary - Generator",
        "url": "https://docs.python.org/3/glossary.html#term-generator",
        "checked_at": "2026-12-18",
    }],
    "recommended_formats": ["reel"],
    "differentiation": "Focuses on ETL memory safety and single-pass pitfalls rather than basic syntax.",
    "confidence_level": "high",
    "version_caveats": ["Applies to Python 3.8+."],
    "checked_at": "2026-12-18",
}


def test_sanitize_brief_kills_stock_filler() -> None:
    clean, changed = sanitize_brief(dict(_STOCK_BRIEF))
    blob = json.dumps(clean)
    for filler in ("stream_rows", "generator object twice", "requested technical subject",
                   "docs.python.org", "Core concepts and architecture"):
        assert filler not in blob, filler
    assert "SQL Window Functions" in blob
    assert changed  # fields were replaced, not silently kept


def test_sentence_and_word_trim_never_ellipsis() -> None:
    long_text = ("First complete sentence about RANK. "
                 "Second sentence that is far too long to fit in the budget at all.")
    assert sentence_trim(long_text, 45) == "First complete sentence about RANK."
    trimmed = sentence_trim("One very long sentence without any boundary " * 5, 60)
    assert "…" not in trimmed and not trimmed.endswith("...")
    assert trimmed.endswith(".")
    assert "…" not in word_trim("alpha beta gamma delta epsilon", 12)
    assert "…" not in _clip("alpha beta gamma delta epsilon zeta", 12)


def test_reel_script_has_no_ellipsis_or_stock(tmp_path) -> None:
    cfg = load_platform_config()
    sm = StateManager(tmp_path, cfg.resolve_path("schemas_dir"))
    brief = dict(_STOCK_BRIEF)
    brief["technical_explanation"] = (
        "Window functions compute across related rows without collapsing them. "
        + "This extra sentence keeps going well past the old two hundred "
          "character body budget so the old code cut it mid-thought. " * 3)
    spec = ReelGenerator(sm).generate(
        "cnt-test", brief,
        {"archetype": "concept_explanation",
         "hook": "Stop loading million-row ETL files into Python lists."})
    blob = json.dumps(spec)
    assert "…" not in blob
    assert "stream_rows" not in blob
    assert "million-row" not in blob
    for scene in spec["scenes"]:
        assert not scene["narration"].rstrip().endswith("...")
        assert not scene["body"].rstrip().endswith("...")


def test_pdf_sections_are_topic_specific() -> None:
    spec = {"topic": "SQL Window Functions",
            "hook": "Stop loading million-row ETL files into Python lists.",
            "learning_objective": _STOCK_BRIEF["learning_objective"],
            "scenes": [{"scene_type": "mechanism", "headline": "Core",
                        "body": "SQL Window Functions is the requested technical subject…"}]}
    sections = pdf_sections(spec, dict(_STOCK_BRIEF))
    blob = json.dumps(sections)
    for filler in ("stream_rows", "generator object", "million-row",
                   "requested technical subject", "docs.python.org", "…"):
        assert filler not in blob, filler
    assert "SQL Window Functions" in blob


def test_guide_sections_use_named_concepts(tmp_path) -> None:
    cfg = load_platform_config()
    sm = StateManager(tmp_path, cfg.resolve_path("schemas_dir"))
    spec = GuideGenerator(sm).generate("cnt-guide", dict(_STOCK_BRIEF), target_pages=20)
    blob = json.dumps(spec)
    assert "stream_rows" not in blob
    assert "SQL Window Functions: inputs, state and outputs" in blob


# --- workflows / config --------------------------------------------------------

def test_reel_workflows_default_to_real_model_with_key() -> None:
    for name in ("daily_reels.yml", "daily_deep_reels.yml", "daily_carousels.yml"):
        text = (ROOT / ".github" / "workflows" / name).read_text()
        assert "vars.INSTAGRAM_CONTENT_MODEL || 'google/gemini-3.8-flash'" in text, name
        assert "OPENROUTER_API_KEY: ${{ secrets.OPENROUTER_API_KEY }}" in text, name
        assert "::warning" in text, name


def test_agent_timeouts_fit_reasoning_model() -> None:
    # Bounded for the 15-min workflow timeout (19 Dec run cancelled at
    # 14.4 min in generate): per-call timeouts stay generous for reasoning
    # models, but retries/content-retries are capped and the gateway's
    # 150s call budget bounds the whole fallback chain.
    agents = json.loads((ROOT / "config" / "agent_config.json").read_text())["agents"]
    assert 60 <= agents["research_agent"]["timeout_seconds"] <= 90
    assert agents["content_strategy_agent"]["timeout_seconds"] <= 60
    assert agents["technical_qa_agent"]["timeout_seconds"] <= 60
    assert agents["research_agent"]["max_retries"] <= 1
