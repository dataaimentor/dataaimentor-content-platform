"""CLI script to check system, model, and publishing safety health."""

from __future__ import annotations

import json

from content_platform.agents.reliability_agent import ReliabilityAgent
from content_platform.core.state_manager import StateManager
from content_platform.models.inference_gateway import InferenceGateway
from content_platform.models.model_health import ModelHealthTracker
from content_platform.models.model_router import ModelRouter
from content_platform.utils.config_loader import load_platform_config


def main() -> None:
    cfg = load_platform_config()
    sm = StateManager(cfg.resolve_path("data_dir"), cfg.resolve_path("schemas_dir"))
    health = ModelHealthTracker(sm)
    gw = InferenceGateway(ModelRouter(cfg.models), health)
    agent = ReliabilityAgent(gw, sm, cfg.agents)
    res = agent.run({"health_summary": health.get_summary()})

    report = {
        "brand": cfg.settings["brand_name"],
        "auto_publish": cfg.auto_publish,
        "reliability": res.data,
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
