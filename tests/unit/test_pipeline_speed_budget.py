"""Speed budget guards: 19 Dec 08:00 run died at the 15-min workflow
timeout inside the generate step (14.4 min, cancelled, nothing published).
These pin the worst-case sleeps/attempts so it cannot recur silently."""
import json
from pathlib import Path

from content_platform.models.inference_gateway import InferenceGateway

ROOT = Path(__file__).resolve().parents[2]


def test_rate_limit_waits_are_short_and_single():
    assert InferenceGateway.max_rate_limit_waits <= 1
    assert InferenceGateway.max_rate_limit_wait_seconds <= 8
    assert InferenceGateway.rate_limit_backoff_seconds <= 5
    assert sum(InferenceGateway.retry_backoff_seconds) <= 5
    assert InferenceGateway.call_budget_seconds <= 180


def test_agent_timeouts_and_retries_bounded():
    agents = json.loads((ROOT / "config/agent_config.json").read_text())["agents"]
    for cfg in agents.values():
        assert cfg["timeout_seconds"] <= 90
        assert cfg["max_retries"] <= 1
        assert cfg["content_retries"] == 0


def test_qa_rework_at_most_one_retry():
    settings = json.loads((ROOT / "config/settings.json").read_text())
    assert settings["qa_rework"]["max_retries"] <= 1


def test_fast_fallback_renderer_chain_wired():
    src = (ROOT / "src/content_platform/renderers/reel_renderer.py").read_text()
    assert "render_fast" in src
    assert "RENDER_TIME_BUDGET_SECONDS" in src
    fast = (ROOT / "src/content_platform/renderers/fast_renderer.py").read_text()
    assert "zoompan" in fast and "Comment {keyword}" in fast
