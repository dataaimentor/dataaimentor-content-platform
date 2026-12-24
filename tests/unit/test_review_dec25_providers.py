"""25 Dec 2026: guides' free providers are in the content platform chain."""
import json
from pathlib import Path

from content_platform.models.inference_gateway import InferenceGateway
from content_platform.models.model_router import ModelRouter

REG = json.loads((Path(__file__).resolve().parents[2] / "config/model_registry.json").read_text())
KEYS = ("GROQ_API_KEY", "NVIDIA_API_KEY", "CLOUDFLARE_API_TOKEN", "MISTRAL_API_KEY",
        "GEMINI_API_KEY", "SAMBANOVA_API_KEY", "ZAI_API_KEY", "OPENROUTER_API_KEY")


def test_keyed_providers_come_before_openrouter(monkeypatch):
    for k in KEYS:
        monkeypatch.setenv(k, "test")
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "acc")
    router = ModelRouter(REG)
    chain = router.get_agent_chain(router.resolve("default_reasoning"), "scriptwriter")
    providers = [c.provider for c in chain]
    first_or = providers.index("openrouter")
    assert {"nvidia", "mistral", "google", "sambanova", "zai"} <= set(providers[:first_or])
    gw = InferenceGateway(router)
    assert {"nvidia", "cloudflare", "mistral", "sambanova", "google", "zai"} <= set(gw.adapters)
    assert gw.adapters["cloudflare"].base_url.endswith("/accounts/acc/ai/v1")


def test_missing_keys_are_skipped_not_tried(monkeypatch):
    for k in KEYS + ("CLOUDFLARE_ACCOUNT_ID",):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    router = ModelRouter(REG)
    chain = router.get_agent_chain(router.resolve("default_reasoning"), "scriptwriter")
    assert not {"nvidia", "mistral", "google", "sambanova", "zai"} & {c.provider for c in chain}
    assert "cloudflare" not in InferenceGateway(router).adapters
