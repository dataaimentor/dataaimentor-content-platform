"""CLI entry point to run the full end-to-end content pipeline."""

from __future__ import annotations

import argparse
import json

from content_platform.core.pipeline import ContentPipeline
from content_platform.core.state_manager import StateManager
from content_platform.intelligence.content_registry import ContentRegistry
from content_platform.intelligence.topic_discovery import TopicDiscovery
from content_platform.utils.config_loader import load_platform_config


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Data AI Mentor content pipeline")
    parser.add_argument("--topic", default="", help="Technical topic to produce")
    parser.add_argument("--auto-topic", action="store_true", help="Pick next non-duplicate topic automatically")
    parser.add_argument("--category", default="Data Engineering", help="Topic category")
    parser.add_argument("--pillar", default="Data Engineering", choices=["Data Engineering", "AI Engineering"])
    parser.add_argument(
        "--formats",
        nargs="+",
        default=["reel", "carousel", "guide"],
        choices=["reel", "carousel", "guide"],
    )
    parser.add_argument("--target-pages", type=int, default=20, help="Target page count for PDF guide")
    parser.add_argument("--deep-reel", action="store_true", help="Generate >30s deep explainer Reel")
    parser.add_argument("--result-file", default="", help="Write the complete pipeline result JSON to this path")
    args = parser.parse_args()

    cfg = load_platform_config()
    topic = args.topic.strip()
    category = args.category
    pillar = args.pillar

    if args.auto_topic or not topic:
        sm = StateManager(cfg.resolve_path("data_dir"), cfg.resolve_path("schemas_dir"))
        reg = ContentRegistry(sm)
        cooldown = int(cfg.strategy.get("deduplication", {}).get("cooldown_days", 30))
        picked = TopicDiscovery().next_topic(reg.list_items(), cooldown_days=cooldown)
        if not picked:
            raise RuntimeError("The topic bank is empty.")
        topic = picked["topic"]
        category = picked["category"]
        pillar = picked["pillar"]

    # Ops self-healing without a new workflow (Muse GitHub App cannot
    # push workflow files): OPS_MONITOR=1 polls recent Actions runs,
    # classifies failures, reruns failed jobs per config/ops_playbooks.json.
    # Warn-not-block: monitor failure never stops content generation.
    import os
    if os.environ.get("OPS_MONITOR", "").strip() == "1":
        try:
            from content_platform.ops.monitor import monitor_from_env
            print("OPS_MONITOR:", monitor_from_env(
                dry_run=os.environ.get("OPS_MONITOR_DRY_RUN") == "1"))
        except Exception as exc:  # noqa: BLE001
            print(f"OPS_MONITOR warning (continuing): {exc}")

    pipeline = ContentPipeline(cfg)  # prints resolved provider/model + loud mock warnings
    try:
        result = pipeline.run_for_topic(
            topic=topic,
            category=category,
            pillar=pillar,
            formats=args.formats,
            guide_target_pages=args.target_pages,
            deep_reel=args.deep_reel,
        )
    except Exception as exc:
        # Even on failure, leave a result file naming the resolved/actual
        # model and every fallback event, so a mock run is diagnosable.
        if args.result_file:
            from pathlib import Path
            Path(args.result_file).write_text(json.dumps({
                "error": str(exc),
                "topic": topic,
                "model_info": pipeline.gateway.describe(),
                "model_warnings": [
                    str(e.get("message")) for e in pipeline.gateway.events],
            }, indent=2) + "\n", encoding="utf-8")
        raise
    rendered_result = json.dumps(result, indent=2)
    if args.result_file:
        from pathlib import Path
        Path(args.result_file).write_text(rendered_result + "\n", encoding="utf-8")
    print(rendered_result)


if __name__ == "__main__":
    main()
