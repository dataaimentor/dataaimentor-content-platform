"""19 Dec 2026 regressions: dead comment poller + run #93 job timeout.

1. comment_poller.py used a nested same-quote f-string
   (f"...{offer["title"]}..."), legal only from Python 3.12. The workflows
   run 3.11, so every comment_to_pdf run died at import (SyntaxError)
   while the file compiled fine on a 3.12 dev box. CI now compile-checks
   everything on 3.11, and the scan below catches the pattern even when
   the test itself runs on 3.12.
2. Daily Standard Reels run #93 was cancelled at the 15-minute job
   timeout: Gemini truncated at 8192, 402'd, then openrouter/free
   truncated 4096 -> 8192 -> 16384 inside one inference. The gateway now
   caps max_tokens at 8192, allows one truncation retry per candidate,
   fails over immediately on a tiny-credit 402, and enforces a
   per-inference wall-clock budget. Combined with PR #68's speed budgets
   (150s call budget via MODEL_CALL_BUDGET_SECONDS, one 8s-max 429 wait,
   5s rate-limit backoff): inference_budget_seconds is an alias for
   call_budget_seconds, and the 8192 cap / one-truncation-retry / 402
   failover rules above are kept. The generation workflows also pass
   GROQ_API_KEY/GITHUB_TOKEN (previously only OPENROUTER_API_KEY, so the
   rotated Groq/GitHub pool candidates were silently skipped) and get a
   45-minute timeout.
"""

from __future__ import annotations

import io
import time
import tokenize
from pathlib import Path

from content_platform.models.inference_gateway import InferenceGateway
from content_platform.models.model_router import ModelRouter
from content_platform.models.provider_adapters import (
    BaseProviderAdapter,
    MockProviderAdapter,
    ProviderError,
    ProviderResponse,
)
from content_platform.utils.config_loader import load_platform_config

ROOT = Path(__file__).resolve().parents[2]


# --- 1. Python 3.11 syntax safety -------------------------------------------

def _nested_same_quote_fstrings(source: str) -> list[int]:
    """Line numbers of f-strings reusing their quote inside an expression.

    On 3.11 tokenize/compile already rejects these, so this scan matters
    on 3.12+ where they parse: FSTRING_START carries the opening quote,
    and any STRING token inside the f-string using the same quote is the
    exact pattern that killed the poller.
    """
    fstring_start = getattr(tokenize, "FSTRING_START", None)
    if fstring_start is None:  # Python < 3.12: compile() below is the check
        return []
    bad: list[int] = []
    stack: list[str] = []
    tokens = tokenize.generate_tokens(io.StringIO(source).readline)
    for tok in tokens:
        if tok.type == fstring_start:
            text = tok.string.lstrip("fFrRbBuU")
            stack.append(text[0] if text else '"')
        elif tok.type == tokenize.FSTRING_END:
            if stack:
                stack.pop()
        elif stack and tok.type == tokenize.STRING:
            text = tok.string.lstrip("fFrRbBuU")
            if text and text[0] == stack[-1]:
                bad.append(tok.start[0])
    return bad


def test_all_python_sources_compile_and_avoid_nested_fstring_quotes() -> None:
    offenders: list[str] = []
    for base in ("src", "scripts", "tests"):
        for path in sorted((ROOT / base).rglob("*.py")):
            source = path.read_text(encoding="utf-8")
            # Real syntax check under the running interpreter (3.11 in CI).
            compile(source, str(path), "exec")
            for line in _nested_same_quote_fstrings(source):
                offenders.append(f"{path.relative_to(ROOT)}:{line}")
    assert offenders == [], (
        "nested same-quote f-strings break Python 3.11 workflows: "
        + ", ".join(offenders))


def test_ci_compile_checks_on_python311() -> None:
    ci = (ROOT / ".github/workflows/ci.yml").read_text()
    assert 'python-version: "3.11"' in ci
    assert "python -m compileall -q src scripts tests" in ci


# --- 2. Gateway failover budgets --------------------------------------------

class _Adapter(BaseProviderAdapter):
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls: list[tuple[str, int | None]] = []

    def generate(self, model_id, system_prompt, user_prompt,
                 timeout_seconds=30, expect_json=True, max_tokens=None):
        self.calls.append((model_id, max_tokens))
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return ProviderResponse(content=outcome, provider="openrouter",
                                model_id=model_id, latency_ms=1.0)


def _gateway(monkeypatch, adapter):
    monkeypatch.setenv("CONTENT_MODEL", "google/gemini-3.8-flash")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    gw = InferenceGateway(
        ModelRouter(load_platform_config().models),
        adapters={"openrouter": adapter, "mock": MockProviderAdapter()})
    gw._sleep = lambda _s: None
    return gw


_TRUNC = ProviderError(
    "openrouter response truncated (finish_reason=length, max_tokens=4096)")


def test_second_truncation_fails_over_instead_of_escalating(monkeypatch) -> None:
    # Run #93 shape: primary truncates twice; even with retries to spare
    # it must hand over to openrouter/free, never request 16384.
    adapter = _Adapter([_TRUNC, _TRUNC, '{"ok": true}'])
    gw = _gateway(monkeypatch, adapter)
    parsed, resp = gw.generate_json("default_reasoning", "s", "u", max_retries=5)
    assert parsed == {"ok": True}
    assert resp.model_id == "openrouter/free" and resp.used_fallback
    assert [c[1] for c in adapter.calls] == [4096, 8192, 4096]
    assert any(e["type"] == "truncation_failover" for e in gw.events)


def test_tiny_credit_402_fails_over_without_retrying_same_model(monkeypatch) -> None:
    adapter = _Adapter([
        ProviderError("openrouter HTTP error 402: requires more credits, or "
                      "fewer max_tokens. You requested up to 8192 tokens, "
                      "but can only afford 1237"),
        '{"ok": true}',
    ])
    gw = _gateway(monkeypatch, adapter)
    _parsed, resp = gw.generate_json("default_reasoning", "s", "u", max_retries=5)
    assert resp.model_id == "openrouter/free" and resp.used_fallback
    assert len(adapter.calls) == 2  # one primary attempt, then failover
    assert any(e["type"] == "credits_too_low_failover" for e in gw.events)


def test_second_402_after_adaptive_shrink_fails_over(monkeypatch) -> None:
    err = ProviderError("openrouter HTTP error 402: more credits, fewer "
                        "max_tokens. You requested up to 4096 tokens, "
                        "but can only afford 3000")
    adapter = _Adapter([err, err, '{"ok": true}'])
    gw = _gateway(monkeypatch, adapter)
    _parsed, resp = gw.generate_json("default_reasoning", "s", "u", max_retries=5)
    assert resp.model_id == "openrouter/free"
    assert [c[1] for c in adapter.calls] == [4096, 2700, 4096]


def test_combined_speed_and_failover_budgets() -> None:
    # PR #68 speed budgets + PR #67 failover caps, together.
    assert InferenceGateway.max_rate_limit_waits == 1
    assert InferenceGateway.max_rate_limit_wait_seconds == 8.0
    assert InferenceGateway.rate_limit_backoff_seconds == 5.0
    assert InferenceGateway.call_budget_seconds <= 180  # 150s default
    assert InferenceGateway.max_tokens_cap == 8192
    assert InferenceGateway.max_truncation_retries == 1
    assert InferenceGateway.min_afford_tokens == 2048


def test_inference_budget_skips_real_candidates_mock_still_answers(monkeypatch) -> None:
    adapter = _Adapter(['{"ok": true}'])
    gw = _gateway(monkeypatch, adapter)
    # Alias stays in sync with the #68 name; the deadline itself is
    # floored at 10s, so simulate an already-spent budget via the clock.
    gw.inference_budget_seconds = 0.0
    assert gw.call_budget_seconds == 0.0
    gw._clock = lambda: time.monotonic() + 10000.0
    _parsed, resp = gw.generate_json(
        "default_reasoning", "You are research_agent",
        "Topic: SQL RANK\nCategory: SQL", max_retries=2)
    assert adapter.calls == []  # no real candidate may consume the job
    assert resp.provider == "mock" and resp.used_fallback
    assert any(e["type"] == "inference_budget_exceeded" for e in gw.events)


# --- 3. Workflow wiring -------------------------------------------------------

def test_generation_workflows_wire_all_provider_keys_and_timeout() -> None:
    for name in ("daily_reels.yml", "daily_deep_reels.yml",
                 "daily_carousels.yml", "content_generation.yml",
                 "youtube_publish.yml"):
        text = (ROOT / ".github/workflows" / name).read_text()
        assert "OPENROUTER_API_KEY: ${{ secrets.OPENROUTER_API_KEY }}" in text, name
        assert "GROQ_API_KEY: ${{ secrets.GROQ_API_KEY }}" in text, name
        assert "GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}" in text, name
    for name in ("daily_reels.yml", "daily_deep_reels.yml",
                 "daily_carousels.yml", "content_generation.yml"):
        text = (ROOT / ".github/workflows" / name).read_text()
        # 25 Dec 2026: daily reels get 60 min for voice cloning on CPU
        assert __import__("re").search(r"timeout-minutes: (45|60)\b", text), name
    daily = (ROOT / ".github/workflows/daily_reels.yml").read_text()
    assert "pipeline-result" in daily and "if: always()" in daily


def test_comment_workflow_sets_follow_gate_explicitly() -> None:
    text = (ROOT / ".github/workflows/comment_to_pdf.yml").read_text()
    assert 'FOLLOW_GATE: "true"' in text
