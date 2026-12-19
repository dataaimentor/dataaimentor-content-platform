"""CLI for scheduled publishing, credential validation, monitoring, and manual live testing."""

from __future__ import annotations

import argparse
import json
import sys
import sys as _sys
from pathlib import Path as _Path
_SRC = str(_Path(__file__).resolve().parents[1] / "src")
if _SRC not in _sys.path:
    _sys.path.insert(0, _SRC)

from content_platform.core.event_manager import EventManager
from content_platform.core.state_manager import StateManager
from content_platform.intelligence.content_registry import ContentRegistry
from content_platform.publishing.content_lock import ContentLockManager
from content_platform.publishing.executor import execute_single_publish
from content_platform.publishing.manual_publisher import ManualPublisher
from content_platform.publishing.meta_adapter import MetaPublishingAdapter
from content_platform.publishing.monitor import build_publication_report
from content_platform.publishing.publication_history import PublicationHistory
from content_platform.publishing.publishing_queue import PublishingQueue
from content_platform.publishing.scheduler import PublishingScheduler
from content_platform.publishing.zapier_adapter import ZapierPublishingAdapter
from content_platform.storage.media_url_resolver import MediaURLResolver
from content_platform.utils.config_loader import load_platform_config


def main() -> None:
    parser = argparse.ArgumentParser(description="Data AI Mentor Instagram Publishing CLI")
    parser.add_argument("--report", action="store_true", help="Print publication monitoring report")
    parser.add_argument("--validate-meta", action="store_true", help="Validate Meta credentials against Graph API")
    parser.add_argument("--run-scheduler", action="store_true", help="Run one deterministic scheduler pass")
    parser.add_argument("--drain-queue", action="store_true", help="Publish all eligible queued items by priority")
    parser.add_argument("--publish-generated-from-result", metavar="JSON_PATH", help="Immediately publish only QA-approved Instagram items in a pipeline result JSON file")
    parser.add_argument("--publish-now", metavar="CONTENT_ID", help="Additive manual publish for an unscheduled item")
    parser.add_argument("--publish-early", metavar="CONTENT_ID", help="Option A: publish a scheduled item early")
    parser.add_argument("--duplicate-publish-now", metavar="CONTENT_ID", help="Option B: duplicate scheduled item and publish copy now")
    parser.add_argument("--live-test", metavar="CONTENT_ID", help="Manually live-test publishing a single approved item")
    parser.add_argument("--confirm-live", action="store_true", help="Explicit confirmation required for manual/live publish")
    args = parser.parse_args()

    cfg = load_platform_config()
    pub_cfg = cfg.settings.get("publishing", {})
    sched_cfg = pub_cfg.get("schedule", {})
    meta_cfg = pub_cfg.get("meta", {})

    sm = StateManager(cfg.resolve_path("data_dir"), cfg.resolve_path("schemas_dir"))
    events = EventManager(sm)
    queue = PublishingQueue(sm)
    history = PublicationHistory(sm)
    locks = ContentLockManager(cfg.resolve_path("data_dir") / "locks")
    resolver = MediaURLResolver(cfg.resolve_path("storage_dir"))

    meta_adapter = MetaPublishingAdapter(
        login_flow=meta_cfg.get("login_flow"),
        api_version=meta_cfg.get("api_version"),
        poll_interval_seconds=float(meta_cfg.get("poll_interval_seconds", 5)),
        poll_timeout_seconds=float(meta_cfg.get("poll_timeout_seconds", 180)),
        share_to_feed=bool(meta_cfg.get("share_to_feed", True)),
        media_url_resolver=resolver,
    )
    zapier_adapter = ZapierPublishingAdapter(media_url_resolver=resolver)

    if args.validate_meta:
        info = meta_adapter.validate_credentials()
        print(json.dumps({"meta_credentials_valid": True, "account": info}, indent=2))
        return

    if args.publish_generated_from_result:
        if not cfg.auto_publish:
            print("Refusing immediate publish: AUTO_PUBLISH must be true.", file=sys.stderr)
            sys.exit(2)
        with open(args.publish_generated_from_result, encoding="utf-8") as result_file:
            pipeline_result = json.load(result_file)
        generated = [
            item for item in pipeline_result.get("items", [])
            if item.get("approved") and item.get("format") in ("reel", "carousel")
        ]
        results = []
        registry = ContentRegistry(sm)
        # Publish half of loop-until-publish (owner 19 Dec): retry with
        # backoff, routed to ops/publisher_agent, until Instagram
        # confirms. Duplicate-safe: never retry an item the queue
        # already marks published; uncertain Meta containers reconcile
        # inside execute_single_publish via creation_id.
        import os as _os
        import time as _time
        from content_platform.core.autonomous_loop import (
            LoopPolicy, route_failure)
        _policy = LoopPolicy.from_env()
        for item in generated:
            result = None
            for pub_attempt in range(1, _policy.publish_retries + 1):
                queued = queue.get_item(item["content_id"]) or {}
                if queued.get("publishing_status") == "published":
                    result = {"status": "ok", "content_id": item["content_id"],
                              "permalink": queued.get("permalink"),
                              "already_published": True}
                    break
                try:
                    result = execute_single_publish(
                        content_id=item["content_id"],
                        publication_mode="immediate",
                        queue=queue,
                        history=history,
                        events=events,
                        lock_manager=locks,
                        meta_adapter=meta_adapter,
                        zapier_adapter=zapier_adapter,
                        default_provider=pub_cfg.get("default_provider", "meta"),
                        auto_publish=True,
                        registry=registry,
                    )
                except Exception as exc:  # noqa: BLE001 - loop, don't die
                    result = {"status": "error", "content_id": item["content_id"],
                              "error": str(exc)}
                if result.get("status") == "ok":
                    break
                route = route_failure("publish", str(result.get("error") or result))
                print(f"::warning title=Publish loop::attempt {pub_attempt}/"
                      f"{_policy.publish_retries} route={route['department']}/"
                      f"{route['manager']} repair={route['repair_ladder'][min(pub_attempt - 1, len(route['repair_ladder']) - 1)]}"
                      f" :: {str(result.get('error') or result)[:240]}",
                      file=sys.stderr, flush=True)
                if pub_attempt < _policy.publish_retries:
                    _time.sleep(_policy.backoff(pub_attempt))
            results.append(result)
        summary = {"mode": "immediate", "generated_count": len(generated), "results": results}
        print(json.dumps(summary, indent=2))
        if not generated:
            # qa_blocked / nothing approved must FAIL the workflow, not
            # silently succeed with zero posts (19 Dec standard+deep).
            print("::error title=Nothing published::No QA-approved reel/carousel "
                  "in pipeline result; nothing was published. Check qa_blocked "
                  "blockers and model fallback events in the pipeline result.",
                  file=sys.stderr)
            sys.exit(1)
        if any(item.get("status") != "ok" for item in results):
            sys.exit(1)
        return

    if args.live_test:
        if not args.confirm_live or not cfg.auto_publish:
            print(
                "Refusing live test: requires both --confirm-live and AUTO_PUBLISH=true.",
                file=sys.stderr,
            )
            sys.exit(2)
        item = queue.get_item(args.live_test)
        if not item:
            print(f"Queue item not found: {args.live_test}", file=sys.stderr)
            sys.exit(1)
        provider = item.get("provider", pub_cfg.get("default_provider", "meta"))
        if provider == "meta":
            res = meta_adapter.publish(item, auto_publish=True)
        else:
            res = zapier_adapter.publish(item, auto_publish=True)
        print(json.dumps(res, indent=2))
        return

    manual_pub = ManualPublisher(
        queue=queue,
        history=history,
        events=events,
        lock_manager=locks,
        meta_adapter=meta_adapter,
        zapier_adapter=zapier_adapter,
        default_provider=pub_cfg.get("default_provider", "meta"),
    )

    if args.publish_now or args.publish_early or args.duplicate_publish_now:
        if not args.confirm_live or not cfg.auto_publish:
            print("Refusing manual publish: requires --confirm-live and AUTO_PUBLISH=true.", file=sys.stderr)
            sys.exit(2)
        if args.publish_now:
            res = manual_pub.publish_now(args.publish_now, auto_publish=True)
        elif args.publish_early:
            res = manual_pub.publish_scheduled_early(args.publish_early, auto_publish=True)
        else:
            res = manual_pub.duplicate_and_publish_now(args.duplicate_publish_now, auto_publish=True)
        print(json.dumps(res, indent=2))
        return

    scheduler_failed = False
    if args.drain_queue:
        scheduler = PublishingScheduler(
            queue=queue,
            events=events,
            meta_adapter=meta_adapter,
            zapier_adapter=zapier_adapter,
            default_provider=pub_cfg.get("default_provider", "meta"),
            history=history,
            lock_manager=locks,
        )
        summary = scheduler.drain_queue(auto_publish=cfg.auto_publish)
        print(json.dumps(summary, indent=2))
        scheduler_failed = any(item.get("status") not in ("ok", "skipped_locked") for item in summary.get("results", []))

    if args.run_scheduler:
        scheduler = PublishingScheduler(
            queue=queue,
            events=events,
            meta_adapter=meta_adapter,
            zapier_adapter=zapier_adapter,
            default_provider=pub_cfg.get("default_provider", "meta"),
            slots_ist=tuple(sched_cfg.get("slots_ist", ["08:00", "19:00"])),
            history=history,
            lock_manager=locks,
        )
        summary = scheduler.run_once(auto_publish=cfg.auto_publish)
        print(json.dumps(summary, indent=2))
        scheduler_failed = any(item.get("status") != "ok" for item in summary.get("results", []))

    if args.report or not (args.validate_meta or args.run_scheduler or args.drain_queue or args.live_test or args.publish_generated_from_result):
        report = build_publication_report(
            queue=queue,
            default_provider=pub_cfg.get("default_provider", "meta"),
            daily_posts_target=int(sched_cfg.get("daily_posts_target", 2)),
            target_buffer_days=int(sched_cfg.get("approved_buffer_days", 7)),
        )
        print(json.dumps(report, indent=2))

    if scheduler_failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
