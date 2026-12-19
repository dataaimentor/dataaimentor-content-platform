import json, os, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]/"src"))
from content_platform.models.model_router import ModelRouter, DEFAULT_AGENT_FALLBACK_POOL
REG=json.loads((pathlib.Path(__file__).resolve().parents[2]/"config/model_registry.json").read_text())
def test_pool_all_free():
    for k in DEFAULT_AGENT_FALLBACK_POOL:
        assert REG["models"][k]["is_paid"] is False, k
    assert REG["agent_fallback_pool"]==list(DEFAULT_AGENT_FALLBACK_POOL)
    assert REG["providers"]["huggingface"]["enabled"] is False
def test_paid_override_demoted(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY","x")
    r=ModelRouter(REG, model_override="google/gemini-3.8-flash")
    assert r.resolve("default_reasoning").model_key=="openrouter-qwen-2.5-free"
    r=ModelRouter(REG, model_override="hf:openai/gpt-oss-120b")
    assert r.resolve("default_reasoning").is_paid is False
def test_chain_no_paid(monkeypatch):
    for e in ("OPENROUTER_API_KEY","GROQ_API_KEY","GITHUB_TOKEN","HF_TOKEN"): monkeypatch.setenv(e,"x")
    r=ModelRouter(REG)
    chain=r.get_agent_chain(r.resolve("default_reasoning"),"hook_agent")
    assert all(not c.is_paid for c in chain)
    assert chain[-1].provider=="mock"
