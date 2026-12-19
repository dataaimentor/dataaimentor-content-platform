"""Free-only: HF Inference Providers (credits) disabled, never in chain."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
REGISTRY=json.loads((ROOT/"config/model_registry.json").read_text())
def test_hf_disabled_not_in_pool():
    assert REGISTRY["providers"]["huggingface"]["enabled"] is False
    assert not any(k.startswith("hf-") for k in REGISTRY["agent_fallback_pool"])
    assert REGISTRY["cost_control"]["free_only"] is True
