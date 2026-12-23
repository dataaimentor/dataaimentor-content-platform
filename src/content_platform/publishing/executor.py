"""Shared per-content publication executor with locking, reconciliation, and history."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
from typing import Any

from content_platform.core.event_manager import EventManager
from content_platform.intelligence.content_registry import ContentRegistry
from content_platform.publishing.content_lock import ContentLockManager
from content_platform.publishing.meta_adapter import MetaPublishingAdapter
from content_platform.publishing.publication_history import PublicationHistory
from content_platform.publishing.publishing_queue import PublishingQueue
from content_platform.publishing.publishing_safety import assert_publishing_allowed, resolve_active_provider
from content_platform.publishing.zapier_adapter import ZapierPublishingAdapter
from content_platform.utils.logging import redact_secrets


def _reconcile_uncertain_meta(
    item: dict[str, Any],
    queue: PublishingQueue,
    meta_adapter: MetaPublishingAdapter,
    reconciliation_log: list[dict[str, Any]],
) -> dict[str, Any] | None:
    creation_id = item.get("creation_id")
    if not creation_id:
        return None
    status_obj = meta_adapter.get_container_status(creation_id)
    code = str(status_obj.get("status_code", "")).upper()
    reconciliation_log.append(
        {
            "action": "reconcile_container",
            "creation_id": creation_id,
            "status_code": code,
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    if code == "FINISHED":
        media_id = meta_adapter.publish_container(creation_id)
        details = meta_adapter.get_publication_details(media_id)
        return {
            "provider": "meta",
            "creation_id": creation_id,
            "instagram_media_id": media_id,
            "permalink": details.get("permalink"),
            "published_at": details.get("timestamp"),
        }
    if code in ("ERROR", "EXPIRED"):
        queue.update_item(item["content_id"], creation_id=None, publishing_status="pending")
    return None


def record_publish_tags(item: dict[str, Any], media_id: str | None,
                        published_at: str | None = None) -> None:
    """Persist hook/archetype/layout tags for analytics merge. Never raises."""
    if not media_id:
        return
    tags = dict(item.get("publish_tags") or item.get("guides_lesson") or {})
    tags.setdefault("format", item.get("format", "reel"))
    tags.update({"content_id": item.get("content_id"),
                 "keyword": item.get("keyword"), "published_at": published_at})
    root = Path(os.environ.get("ANALYTICS_REGISTRY_DIR", "data/registry"))
    try:
        root.mkdir(parents=True, exist_ok=True)
        tags_path = root / "publish_tags.json"
        existing = json.loads(tags_path.read_text()) if tags_path.exists() else {}
        existing[str(media_id)] = tags
        tags_path.write_text(json.dumps(existing, indent=2))
        hist_path = root / "analytics_history.json"
        hist = json.loads(hist_path.read_text()) if hist_path.exists() else {"version": "1.0", "records": []}
        records = hist.setdefault("records", [])
        if not any(str(r.get("media_id")) == str(media_id) for r in records if isinstance(r, dict)):
            records.append({"media_id": str(media_id), **tags})
        hist_path.write_text(json.dumps(hist, indent=2))
    except Exception:
        pass  # publish already confirmed; analytics persistence is best-effort


def execute_single_publish(
    content_id: str,
    publication_mode: str,
    queue: PublishingQueue,
    history: PublicationHistory,
    events: EventManager,
    lock_manager: ContentLockManager,
    meta_adapter: MetaPublishingAdapter | None = None,
    zapier_adapter: ZapierPublishingAdapter | None = None,
    default_provider: str = "meta",
    auto_publish: bool = False,
    exec_time: datetime | None = None,
    extra_updates: dict[str, Any] | None = None,
    source_content_id: str | None = None,
    registry: ContentRegistry | None = None,
) -> dict[str, Any]:
    """Execute publication for a single content_id under per-content lock."""
    now_dt = exec_time or datetime.now(timezone.utc)
    exec_iso = now_dt.isoformat()
    active_provider = resolve_active_provider(default_provider)

    with lock_manager.acquire(content_id):
        item = queue.get_item(content_id)
        if item is None:
            raise KeyError(f"Queue item not found: {content_id}")

        assert_publishing_allowed(item, auto_publish_setting=auto_publish)
        if item.get("publishing_status") == "cancelled":
            raise RuntimeError(f"Content '{content_id}' is cancelled.")

        provider = item.get("provider") or active_provider
        scheduled_ts = item.get("scheduled_at") or item.get("scheduled_date")
        reconciliation_log: list[dict[str, Any]] = []
        was_uncertain = item.get("publishing_status") == "uncertain"

        # Update only this content item
        queue.update_item(content_id, publishing_status="processing")
        try:
            pub_res: dict[str, Any] | None = None
            if provider == "meta":
                if meta_adapter is None:
                    raise RuntimeError("MetaPublishingAdapter is not configured.")
                if was_uncertain and item.get("creation_id"):
                    pub_res = _reconcile_uncertain_meta(item, queue, meta_adapter, reconciliation_log)
                if pub_res is None:
                    pub_res = meta_adapter.publish(
                        item,
                        auto_publish=True,
                        on_container_created=lambda cr_id, _cid=content_id: queue.update_item(
                            _cid, creation_id=cr_id, publishing_status="container_created"
                        ),
                    )
                updates: dict[str, Any] = {
                    "publishing_status": "published",
                    "creation_id": pub_res.get("creation_id"),
                    "instagram_media_id": pub_res.get("instagram_media_id"),
                    "permalink": pub_res.get("permalink"),
                    "published_at": pub_res.get("published_at") or exec_iso,
                    "last_error": None,
                }
                if extra_updates:
                    updates.update(extra_updates)
                queue.update_item(content_id, **updates)
                record_publish_tags(item, pub_res.get("instagram_media_id"),
                                    updates.get("published_at"))
                if registry is not None and pub_res.get("instagram_media_id"):
                    try:
                        registry.set_instagram_media_id(
                            content_id,
                            pub_res["instagram_media_id"],
                            published_at=updates["published_at"],
                        )
                    except KeyError:
                        pass
                final_status = "published"
            elif provider == "zapier":
                if zapier_adapter is None:
                    raise RuntimeError("ZapierPublishingAdapter is not configured.")
                pub_res = zapier_adapter.publish(item, auto_publish=True)
                updates = {
                    "publishing_status": "webhook_delivered",
                    "webhook_delivery_status": pub_res.get("webhook_delivery_status"),
                    "last_error": None,
                }
                if extra_updates:
                    updates.update(extra_updates)
                queue.update_item(content_id, **updates)
                final_status = "webhook_delivered"
            else:
                raise RuntimeError(f"Unsupported provider: {provider}")

            try:
                event_rec = history.record_event(
                    content_id=content_id,
                content_format=item.get("format", "reel"),
                publication_mode=publication_mode,
                provider=provider,
                final_status=final_status,
                scheduled_timestamp=scheduled_ts,
                actual_execution_timestamp=exec_iso,
                creation_id=pub_res.get("creation_id"),
                instagram_media_id=pub_res.get("instagram_media_id"),
                permalink=pub_res.get("permalink"),
                retry_reconciliation_history=reconciliation_log,
                    source_content_id=source_content_id or item.get("source_content_id"),
                )
            except Exception as history_exc:
                # Meta has already confirmed publication and the queue is durably marked published.
                # History persistence must never turn a successful post into a retryable failure.
                return {
                    "content_id": content_id,
                    "status": "ok",
                    "publication_mode": publication_mode,
                    "provider": provider,
                    "history_warning": redact_secrets(str(history_exc)),
                    **pub_res,
                }
            events.emit(
                "publishing_succeeded",
                publication_mode,
                {"content_id": content_id, "provider": provider, "event_id": event_rec["publication_event_id"]},
            )
            return {
                "content_id": content_id,
                "status": "ok",
                "publication_mode": publication_mode,
                "provider": provider,
                "publication_event_id": event_rec["publication_event_id"],
                **pub_res,
            }
        except Exception as exc:
            err_msg = redact_secrets(str(exc))
            transient = bool(getattr(exc, "transient", False))
            new_retries = int(item.get("retry_count", 0)) + 1
            max_retries = int(item.get("max_retries", 3))
            latest = queue.get_item(content_id) or item
            # A post may have reached Instagram before a later local persistence step failed.
            # Never downgrade a confirmed published item or make it eligible for duplicate retry.
            if latest.get("publishing_status") == "published" and latest.get("instagram_media_id"):
                return {
                    "content_id": content_id,
                    "status": "ok",
                    "publication_mode": publication_mode,
                    "provider": provider,
                    "instagram_media_id": latest.get("instagram_media_id"),
                    "permalink": latest.get("permalink"),
                    "history_warning": err_msg,
                }
            has_container = bool(latest.get("creation_id"))
            next_status = "uncertain" if (transient and has_container) else "failed"

            queue.update_item(
                content_id,
                publishing_status=next_status,
                retry_count=new_retries,
                last_error=err_msg,
                error_details=err_msg,
            )
            reconciliation_log.append(
                {
                    "action": "attempt_failed",
                    "attempt": new_retries,
                    "transient": transient,
                    "error": err_msg,
                    "at": exec_iso,
                }
            )
            try:
                history.record_event(
                    content_id=content_id,
                content_format=item.get("format", "reel"),
                publication_mode=publication_mode,
                provider=provider,
                final_status=next_status,
                scheduled_timestamp=scheduled_ts,
                actual_execution_timestamp=exec_iso,
                creation_id=latest.get("creation_id"),
                error_details=err_msg,
                retry_reconciliation_history=reconciliation_log,
                    source_content_id=source_content_id or item.get("source_content_id"),
                )
            except Exception:
                # Preserve the original publication error; history is a secondary audit sink.
                pass
            if not transient or new_retries >= max_retries:
                events.emit(
                    "publishing_permanent_failure",
                    publication_mode,
                    {"content_id": content_id, "provider": provider, "error": err_msg, "retries": new_retries},
                )
            return {
                "content_id": content_id,
                "status": next_status,
                "publication_mode": publication_mode,
                "error": err_msg,
            }
