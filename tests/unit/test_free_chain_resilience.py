"""Free-chain resilience: missing GROQ, GitHub DNS, budget, mock guarantee."""
import json, os, socket, urllib.error
from pathlib import Path
from unittest import mock
from content_platform.models.inference_gateway import InferenceGateway
from content_platform.models.model_router import ModelRouter, DEFAULT_AGENT_FALLBACK_POOL
from content_platform.models.provider_adapters import (
    BaseProviderAdapter, OpenAICompatibleAdapter, ProviderError, ProviderResponse)
ROOT=Path(__file__).resolve().parents[2]
REG=json.loads((ROOT/"config/model_registry.json").read_text())

def test_more_free_variants_in_pool():
    assert len(DEFAULT_AGENT_FALLBACK_POOL)>=13
    assert REG["agent_fallback_pool"]==list(DEFAULT_AGENT_FALLBACK_POOL)
    for k in DEFAULT_AGENT_FALLBACK_POOL:
        m=REG["models"][k]; assert m["is_paid"] is False
        if m["provider"]=="openrouter" and m["model_id"]!="openrouter/free":
            assert m["model_id"].endswith(":free"), k

def test_budget_default_raised():
    assert InferenceGateway.call_budget_seconds>=360 or os.environ.get("MODEL_CALL_BUDGET_SECONDS")

class Fail(BaseProviderAdapter):
    def generate(self,**kw): raise ProviderError("boom")

def test_mock_guarantee_completes(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY","x"); monkeypatch.delenv("GROQ_API_KEY",raising=False)
    monkeypatch.setenv("CONTENT_MODEL","google/gemini-3.8-flash")
    gw=InferenceGateway(ModelRouter(REG),adapters={"openrouter":Fail(),"mock":Fail()})
    gw.retry_backoff_seconds=(0,0,0); gw.call_budget_seconds=30
    parsed,resp=gw.generate_json("default_reasoning",system_prompt="s",user_prompt="u",
        timeout_seconds=5,max_retries=0,agent_name="hook_agent")
    assert parsed=={} and resp.provider=="mock"
    assert any(e["type"]=="mock_guarantee" for e in gw.events)

def test_dns_retry(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN","x")
    a=OpenAICompatibleAdapter("github_models","https://models.inference.ai.azure.com","GITHUB_TOKEN")
    ok=mock.MagicMock(); ok.read.return_value=json.dumps(
        {"choices":[{"message":{"content":"{}"},"finish_reason":"stop"}],"model":"m"}).encode()
    ok.__enter__=lambda s,*x: ok; ok.__exit__=lambda s,*x: False
    err=urllib.error.URLError(socket.gaierror(-2,"Name or service not known"))
    with mock.patch("urllib.request.urlopen",side_effect=[err,err,ok]), \
         mock.patch("time.sleep",lambda *_: None):
        r=a.generate(model_id="gpt-4o-mini",system_prompt="s",user_prompt="u")
    assert r.content=="{}"
