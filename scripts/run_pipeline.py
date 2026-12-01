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
    parser.add_argument("--topic-offset", type=int, default=0, help="Select a distinct deterministic candidate for concurrent workflows (0-based)")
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
    args = parser.parse_args()

    cfg = load_platform_config()
    topic = args.topic.strip()
    category = args.category
    pillar = args.pillar

    if not topic:
        sm = StateManager(cfg.resolve_path("data_dir"), cfg.resolve_path("schemas_dir"))
        reg = ContentRegistry(sm)
        existing_items = reg.list_items()

        # Registry state can be empty after a clean checkout while the Git archive
        # already contains prior publications. Include archived titles in dedupe.
        archive_index = cfg.root_dir / "archive" / "archive_index.json"
        if archive_index.exists():
            try:
                archived = json.loads(archive_index.read_text(encoding="utf-8"))
                for section in ("reels", "carousels", "guides", "research"):
                    for record in archived.get(section, []):
                        title = record.get("title") or record.get("topic")
                        if title:
                            existing_items.append({"topic": title, "learning_objective": ""})
            except (OSError, json.JSONDecodeError) as exc:
                raise RuntimeError(f"Cannot safely read archive topic history: {exc}") from exc

        if args.topic_offset < 0:
            raise ValueError("--topic-offset must be zero or greater.")
        picked = TopicDiscovery().discover_topics(existing_items, limit=args.topic_offset + 1)
        if len(picked) <= args.topic_offset:
            raise RuntimeError(f"Not enough fresh topics for offset {args.topic_offset}; found {len(picked)}.")
        selected = picked[args.topic_offset]
        topic = selected["topic"]
        category = selected["category"]
        pillar = selected["pillar"]

    pipeline = ContentPipeline(cfg)
    result = pipeline.run_for_topic(
        topic=topic,
        category=category,
        pillar=pillar,
        formats=args.formats,
        guide_target_pages=args.target_pages,
        deep_reel=args.deep_reel,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
