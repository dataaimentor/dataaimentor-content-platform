"""CLI for scheduled publishing, credential validation, monitoring, and manual live testing."""

from __future__ import annotations

import argparse
import json
import os
import sys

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


def _assert_publish_success(result: dict[str, object], provider: str) -> None:
    """Make CLI exit status reflect an actual provider delivery, not merely a returned JSON object."""
    if result.get("status") != "ok":
        raise SystemExit(1)
    if provider == "meta" and not result.get("instagram_media_id"):
        print("Publishing failed: Meta did not return a published Instagram media ID.", file=sys.stderr)
        raise SystemExit(1)
    if provider == "zapier" and result.get("webhook_delivery_status") != "delivered":
        print("Publishing failed: Zapier did not confirm webhook delivery.", file=sys.stderr)
        raise SystemExit(1)


def main() -> None:
    parser = argparse.ArgumentParser(description="Data AI Mentor Instagram Publishing CLI")
    parser.add_argument("--report", action="store_true", help="Print publication monitoring report")
    parser.add_argument("--validate-meta", action="store_true", help="Validate Meta credentials against Graph API")
    parser.add_argument("--run-scheduler", action="store_true", help="Run one deterministic scheduler pass")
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
        login_flow=os.environ.get("META_LOGIN_FLOW", meta_cfg.get("login_flow")),
        api_version=os.environ.get("META_API_VERSION", meta_cfg.get("api_version")),
        poll_interval_seconds=float(meta_cfg.get("poll_interval_seconds", 60)),
        poll_timeout_seconds=float(meta_cfg.get("poll_timeout_seconds", 300)),
        share_to_feed=bool(meta_cfg.get("share_to_feed", True)),
        media_url_resolver=resolver,
    )
    zapier_adapter = ZapierPublishingAdapter(media_url_resolver=resolver)

    if args.validate_meta:
        info = meta_adapter.validate_credentials()
        print(json.dumps({"meta_credentials_valid": True, "account": info}, indent=2))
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
        # Route live tests through the same locked, idempotent executor as scheduled
        # and manual publishing; never call a provider adapter as a bypass.
        res = execute_single_publish(
            content_id=args.live_test,
            publication_mode="manual",
            queue=queue,
            history=history,
            events=events,
            lock_manager=locks,
            meta_adapter=meta_adapter,
            zapier_adapter=zapier_adapter,
            default_provider=os.environ.get("PUBLISH_PROVIDER", pub_cfg.get("default_provider", "meta")),
            auto_publish=True,
            registry=ContentRegistry(sm),
        )
        print(json.dumps(res, indent=2))
        _assert_publish_success(res, str(res.get("provider") or os.environ.get("PUBLISH_PROVIDER", pub_cfg.get("default_provider", "meta"))))
        return

    manual_pub = ManualPublisher(
        queue=queue,
        history=history,
        events=events,
        lock_manager=locks,
        meta_adapter=meta_adapter,
        zapier_adapter=zapier_adapter,
        default_provider=os.environ.get("PUBLISH_PROVIDER", pub_cfg.get("default_provider", "meta")),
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
        _assert_publish_success(res, str(res.get("provider") or os.environ.get("PUBLISH_PROVIDER", pub_cfg.get("default_provider", "meta"))))
        return

    if args.run_scheduler:
        scheduler = PublishingScheduler(
            queue=queue,
            events=events,
            meta_adapter=meta_adapter,
            zapier_adapter=zapier_adapter,
            default_provider=os.environ.get("PUBLISH_PROVIDER", pub_cfg.get("default_provider", "meta")),
            slots_ist=tuple(sched_cfg.get("slots_ist", ["08:00", "19:00"])),
            history=history,
            lock_manager=locks,
        )
        summary = scheduler.run_once(auto_publish=cfg.auto_publish)
        print(json.dumps(summary, indent=2))
        failed = [item for item in summary.get("results", []) if item.get("status") != "ok"]
        if failed:
            print(f"Scheduled publishing had {len(failed)} unsuccessful item(s).", file=sys.stderr)
            raise SystemExit(1)

    if args.report or not (args.validate_meta or args.run_scheduler or args.live_test):
        report = build_publication_report(
            queue=queue,
            default_provider=os.environ.get("PUBLISH_PROVIDER", pub_cfg.get("default_provider", "meta")),
            daily_posts_target=int(sched_cfg.get("daily_posts_target", 2)),
            target_buffer_days=int(sched_cfg.get("approved_buffer_days", 7)),
        )
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
