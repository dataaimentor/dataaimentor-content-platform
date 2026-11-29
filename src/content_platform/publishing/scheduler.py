"""Deterministic Asia/Kolkata (IST) publishing scheduler with reconciliation and retry safety."""

from __future__ import annotations

import os
import threading
from datetime import datetime, timedelta, timezone, tzinfo
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from content_platform.core.event_manager import EventManager
from content_platform.publishing.meta_adapter import MetaPublishingAdapter
from content_platform.publishing.publishing_queue import PublishingQueue
from content_platform.publishing.publishing_safety import resolve_active_provider
from content_platform.publishing.zapier_adapter import ZapierPublishingAdapter
from content_platform.utils.logging import get_logger, redact_secrets

logger = get_logger(__name__)
try:
    IST: tzinfo = ZoneInfo("Asia/Kolkata")
except ZoneInfoNotFoundError:
    IST = timezone(timedelta(hours=5, minutes=30), name="Asia/Kolkata")


class PublishingScheduler:
    """Schedules and executes approved posts at 08:00 and 19:00 IST."""

    def __init__(
        self,
        queue: PublishingQueue,
        events: EventManager,
        meta_adapter: MetaPublishingAdapter | None = None,
        zapier_adapter: ZapierPublishingAdapter | None = None,
        default_provider: str = "meta",
        slots_ist: tuple[str, ...] = ("08:00", "19:00"),
    ) -> None:
        self.queue = queue
        self.events = events
        self.meta_adapter = meta_adapter
        self.zapier_adapter = zapier_adapter
        self.default_provider = default_provider
        self.slots_ist = slots_ist
        self._lock = threading.Lock()

    @staticmethod
    def now_ist() -> datetime:
        return datetime.now(IST)

    def _next_available_slots(self, start_ist: datetime, taken_isos: set[str], count: int) -> list[str]:
        slots: list[str] = []
        day_offset = 0
        while len(slots) < count and day_offset < 90:
            day = (start_ist + timedelta(days=day_offset)).date()
            for hm in self.slots_ist:
                hour, minute = (int(x) for x in hm.split(":"))
                candidate = datetime(day.year, day.month, day.day, hour, minute, tzinfo=IST)
                if candidate <= start_ist:
                    continue
                iso = candidate.isoformat()
                if iso not in taken_isos:
                    slots.append(iso)
                    taken_isos.add(iso)
                    if len(slots) == count:
                        break
            day_offset += 1
        return slots

    def assign_schedule_slots(self, now_ist: datetime | None = None) -> list[dict[str, Any]]:
        """Assign 08:00 / 19:00 IST slots to approved items that lack a scheduled_at timestamp."""
        ref = now_ist or self.now_ist()
        items = self.queue.list_queue()
        taken = {
            i["scheduled_at"]
            for i in items
            if i.get("scheduled_at") and i.get("publishing_status") not in ("failed",)
        }
        unscheduled = [
            i
            for i in items
            if i.get("approval_status") == "approved" and not i.get("scheduled_at")
        ]
        if not unscheduled:
            return []

        new_slots = self._next_available_slots(ref, taken, len(unscheduled))
        updated: list[dict[str, Any]] = []
        for item, slot_iso in zip(unscheduled, new_slots):
            updated.append(
                self.queue.update_item(
                    item["content_id"],
                    scheduled_at=slot_iso,
                    scheduled_date=slot_iso[:10],
                )
            )
        return updated

    def find_due_posts(self, now_ist: datetime | None = None) -> list[dict[str, Any]]:
        """Return approved, unpublished items whose scheduled_at <= now_ist."""
        ref = now_ist or self.now_ist()
        due: list[dict[str, Any]] = []
        for item in self.queue.list_queue(approval_status="approved"):
            status = item.get("publishing_status", "pending")
            if status in ("published", "webhook_delivered", "processing"):
                continue
            retries = int(item.get("retry_count", 0))
            max_retries = int(item.get("max_retries", 3))
            if retries >= max_retries:
                continue
            sched_raw = item.get("scheduled_at") or item.get("scheduled_date")
            if not sched_raw:
                continue
            sched_dt = datetime.fromisoformat(sched_raw)
            if sched_dt.tzinfo is None:
                sched_dt = sched_dt.replace(tzinfo=IST)
            if sched_dt <= ref:
                due.append(item)
        return sorted(due, key=lambda x: x.get("scheduled_at") or "")

    def _reconcile_uncertain_meta(self, item: dict[str, Any]) -> dict[str, Any] | None:
        """Check existing Meta container before creating a new one."""
        creation_id = item.get("creation_id")
        if not creation_id or self.meta_adapter is None:
            return None
        status_obj = self.meta_adapter.get_container_status(creation_id)
        code = str(status_obj.get("status_code", "")).upper()
        if code == "FINISHED":
            media_id = self.meta_adapter.publish_container(creation_id)
            details = self.meta_adapter.get_publication_details(media_id)
            return {
                "provider": "meta",
                "creation_id": creation_id,
                "instagram_media_id": media_id,
                "permalink": details.get("permalink"),
                "published_at": details.get("timestamp"),
            }
        if code in ("ERROR", "EXPIRED"):
            self.queue.update_item(item["content_id"], creation_id=None, publishing_status="pending")
        return None

    def run_once(
        self,
        now_ist: datetime | None = None,
        auto_publish: bool = False,
    ) -> dict[str, Any]:
        """Execute one deterministic scheduling pass under lock."""
        env_auto = os.environ.get("AUTO_PUBLISH", "false").strip().lower() == "true"
        effective_auto = auto_publish or env_auto
        ref = now_ist or self.now_ist()
        active_provider = resolve_active_provider(self.default_provider)

        with self._lock:
            self.assign_schedule_slots(ref)
            due = self.find_due_posts(ref)
            if not effective_auto:
                return {
                    "executed": False,
                    "reason": "AUTO_PUBLISH is false",
                    "due_count": len(due),
                    "active_provider": active_provider,
                    "results": [],
                }

            results: list[dict[str, Any]] = []
            for item in due:
                cid = item["content_id"]
                provider = item.get("provider") or active_provider
                # Mark processing immediately to prevent duplicate submissions
                self.queue.update_item(cid, publishing_status="processing")
                try:
                    pub_res: dict[str, Any] | None = None
                    if provider == "meta":
                        if self.meta_adapter is None:
                            raise RuntimeError("MetaPublishingAdapter is not configured.")
                        if item.get("publishing_status") == "uncertain" and item.get("creation_id"):
                            pub_res = self._reconcile_uncertain_meta(item)
                        if pub_res is None:
                            pub_res = self.meta_adapter.publish(
                                item,
                                auto_publish=True,
                                on_container_created=lambda cr_id, _cid=cid: self.queue.update_item(
                                    _cid, creation_id=cr_id, publishing_status="container_created"
                                ),
                            )
                        self.queue.update_item(
                            cid,
                            publishing_status="published",
                            creation_id=pub_res.get("creation_id"),
                            instagram_media_id=pub_res.get("instagram_media_id"),
                            permalink=pub_res.get("permalink"),
                            published_at=pub_res.get("published_at") or ref.isoformat(),
                            last_error=None,
                        )
                    elif provider == "zapier":
                        if self.zapier_adapter is None:
                            raise RuntimeError("ZapierPublishingAdapter is not configured.")
                        pub_res = self.zapier_adapter.publish(item, auto_publish=True)
                        self.queue.update_item(
                            cid,
                            publishing_status="webhook_delivered",
                            webhook_delivery_status=pub_res.get("webhook_delivery_status"),
                            last_error=None,
                        )
                    else:
                        raise RuntimeError(f"Unsupported provider: {provider}")

                    self.events.emit("publishing_succeeded", "scheduler", {"content_id": cid, "provider": provider})
                    results.append({"content_id": cid, "status": "ok", "provider": provider, **pub_res})
                except Exception as exc:
                    err_msg = redact_secrets(str(exc))
                    transient = bool(getattr(exc, "transient", False))
                    new_retries = int(item.get("retry_count", 0)) + 1
                    max_retries = int(item.get("max_retries", 3))
                    latest = self.queue.get_item(cid) or item
                    has_container = bool(latest.get("creation_id"))
                    next_status = "uncertain" if (transient and has_container) else "failed"

                    self.queue.update_item(
                        cid,
                        publishing_status=next_status,
                        retry_count=new_retries,
                        last_error=err_msg,
                        error_details=err_msg,
                    )
                    if not transient or new_retries >= max_retries:
                        self.events.emit(
                            "publishing_permanent_failure",
                            "scheduler",
                            {"content_id": cid, "provider": provider, "error": err_msg, "retries": new_retries},
                        )
                    results.append({"content_id": cid, "status": next_status, "error": err_msg})

            return {
                "executed": True,
                "due_count": len(due),
                "active_provider": active_provider,
                "results": results,
            }
