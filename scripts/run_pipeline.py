"""CLI entry point to run the full end-to-end content pipeline."""

from __future__ import annotations

import argparse
import json

from content_platform.core.pipeline import ContentPipeline
from content_platform.utils.config_loader import load_platform_config


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Data AI Mentor content pipeline")
    parser.add_argument("--topic", required=True, help="Technical topic to produce")
    parser.add_argument("--category", default="Data Engineering", help="Topic category")
    parser.add_argument("--pillar", default="Data Engineering", choices=["Data Engineering", "AI Engineering"])
    parser.add_argument(
        "--formats",
        nargs="+",
        default=["reel", "carousel", "guide"],
        choices=["reel", "carousel", "guide"],
    )
    parser.add_argument("--target-pages", type=int, default=20, help="Target page count for PDF guide")
    args = parser.parse_args()

    cfg = load_platform_config()
    pipeline = ContentPipeline(cfg)
    result = pipeline.run_for_topic(
        topic=args.topic,
        category=args.category,
        pillar=args.pillar,
        formats=args.formats,
        guide_target_pages=args.target_pages,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
