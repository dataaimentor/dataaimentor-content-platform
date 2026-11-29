"""CLI script to discover non-duplicate topics and generate a 30-day plan."""

from __future__ import annotations

import argparse
import json

from content_platform.core.state_manager import StateManager
from content_platform.intelligence.content_planner import ContentPlanner
from content_platform.intelligence.content_registry import ContentRegistry
from content_platform.utils.config_loader import load_platform_config


def main() -> None:
    parser = argparse.ArgumentParser(description="Discover topics and generate content plan")
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--daily-reels", type=int, default=2)
    parser.add_argument("--save-report", action="store_true")
    args = parser.parse_args()

    cfg = load_platform_config()
    sm = StateManager(cfg.resolve_path("data_dir"), cfg.resolve_path("schemas_dir"))
    reg = ContentRegistry(sm)
    planner = ContentPlanner(cfg.strategy)
    plan = planner.generate_plan(reg.list_items(), days=args.days, daily_reels=args.daily_reels)

    if args.save_report:
        out = cfg.resolve_path("output_dir") / "reports" / "sample_30_day_plan.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({"total": len(plan), "plan": plan}, indent=2), encoding="utf-8")
        print(f"Saved {len(plan)}-item plan to {out}")
    else:
        print(json.dumps({"total": len(plan), "plan": plan[:5]}, indent=2))


if __name__ == "__main__":
    main()
