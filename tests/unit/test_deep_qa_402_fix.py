"""19 Dec: 402/mock QA qa_blocked silently, workflow success, nothing posted."""
import json, subprocess, sys
from pathlib import Path
from content_platform.models.inference_gateway import InferenceGateway
from content_platform.models.model_router import ModelRouter
from content_platform.models.provider_adapters import BaseProviderAdapter, MockProviderAdapter, ProviderError, ProviderResponse
from content_platform.quality.factual_checks import run_factual_checks
from content_platform.utils.config_loader import load_platform_config
ROOT=Path(__file__).resolve().parents[2]
class A(BaseProviderAdapter):
    def __init__(s,outcomes): s.outcomes=list(outcomes); s.calls=[]
    def generate(s,model_id,system_prompt,user_prompt,timeout_seconds=30,expect_json=True,max_tokens=None):
        s.calls.append((model_id,max_tokens)); o=s.outcomes.pop(0)
        if isinstance(o,Exception): raise o
        return ProviderResponse(content=o,provider="openrouter",model_id=model_id,latency_ms=1)
def gw(monkeypatch,adapter):
    monkeypatch.setenv("CONTENT_MODEL","google/gemini-3.8-flash"); monkeypatch.setenv("OPENROUTER_API_KEY","k")
    g=InferenceGateway(ModelRouter(load_platform_config().models),adapters={"openrouter":adapter,"mock":MockProviderAdapter()})
    g._sleep=lambda _s:None; return g
def test_chain_free_before_mock(monkeypatch):
    monkeypatch.setenv("CONTENT_MODEL","google/gemini-3.8-flash")
    r=ModelRouter(load_platform_config().models)
    chain=[c.model_key for c in r.get_fallback_chain(r.resolve("default_reasoning"))]
    assert chain==["openrouter-qwen-2.5-free","groq-gpt-oss-120b","groq-gpt-oss-20b","hf-gpt-oss-120b","hf-deepseek-v3","hf-gpt-oss-20b","mock-reasoning"]
def test_402_adaptive_retry_same_model(monkeypatch):
    a=A([ProviderError("openrouter HTTP error 402: requires more credits, or fewer max_tokens. You requested up to 4096 tokens, but can only afford 3000"),'{"topic":"SQL"}'])
    parsed,resp=gw(monkeypatch,a).generate_json("default_reasoning","s","Topic: SQL",max_retries=2)
    assert parsed["topic"]=="SQL" and resp.provider=="openrouter"
    assert a.calls[1][1]==2700
def test_402_then_free_fallback_not_mock(monkeypatch):
    # afford 100 is below the usable floor: fail over immediately, no
    # same-model adaptive retry (19 Dec run #93 budget fix).
    a=A([ProviderError("402 more credits can only afford 100")]+['{"topic":"SQL"}'])
    parsed,resp=gw(monkeypatch,a).generate_json("default_reasoning","s","Topic: SQL",max_retries=1)
    assert resp.model_id=="openrouter/free" and resp.used_fallback
def test_missing_references_not_blocker():
    assert run_factual_checks({"topic":"SQL"},load_platform_config().quality_rules)==[]
def test_publish_nothing_fails_loudly(tmp_path):
    f=tmp_path/"r.json"; f.write_text(json.dumps({"items":[{"approved":False,"format":"reel"}]}))
    env={"AUTO_PUBLISH":"true","PATH":"/usr/bin:/bin"}
    import os; env={**os.environ,"AUTO_PUBLISH":"true","PYTHONPATH":str(ROOT/"src")}
    r=subprocess.run([sys.executable,str(ROOT/"scripts/publish_scheduled.py"),"--publish-generated-from-result",str(f)],capture_output=True,text=True,env=env,cwd=ROOT)
    assert r.returncode==1 and "Nothing published" in r.stderr
