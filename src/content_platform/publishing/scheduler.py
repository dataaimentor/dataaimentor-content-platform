"""Deterministic Asia/Kolkata (IST) publishing scheduler with per-content isolation."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone, tzinfo
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from content_platform.core.event_manager import EventManager
from content_platform.intelligence.content_registry import ContentRegistry
from content_platform.publishing.content_lock import ContentLockError, ContentLockManager
from content_platform.publishing.executor import execute_single_publish
from content_platform.publishing.meta_adapter import MetaPublishingAdapter
from content_platform.publishing.publication_history import PublicationHistory
from content_platform.publishing.publishing_queue import PublishingQueue
from content_platform.publishing.publishing_safety import resolve_active_provider
from content_platform.publishing.zapier_adapter import ZapierPublishingAdapter
from content_platform.utils.logging import get_logger

logger = get_logger(__name__)
try:
    IST: tzinfo = ZoneInfo("Asia/Kolkata")
except ZoneInfoNotFoundError:
    IST = timezone(timedelta(hours=5, minutes=30), name="Asia/Kolkata")


class PublishingScheduler:
    """Schedules and executes approved posts at 08:00 and 19:00 IST independently per content_id."""

    def __init__(
        self,
        queue: PublishingQueue,
        events: EventManager,
        meta_adapter: MetaPublishingAdapter | None = None,
        zapier_adapter: ZapierPublishingAdapter | None = None,
        default_provider: str = "meta",
        slots_ist: tuple[str, ...] = ("08:00", "19:00"),
        history: PublicationHistory | None = None,
        lock_manager: ContentLockManager | None = None,
        registry: ContentRegistry | None = None,
    ) -> None:
        self.queue = queue
        self.events = events
        self.meta_adapter = meta_adapter
        self.zapier_adapter = zapier_adapter
        self.default_provider = default_provider
        self.slots_ist = slots_ist
        self.history = history or PublicationHistory(queue.state)
        self.lock_manager = lock_manager or ContentLockManager(queue.state.data_dir / "locks")
        self.registry = registry or ContentRegistry(queue.state)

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
        """Assign 08:00 / 19:00 IST slots to approved unscheduled non-manual items."""
        ref = now_ist or self.now_ist()
        items = self.queue.list_queue()
        taken = {
            i["scheduled_at"]
            for i in items
            if i.get("scheduled_at") and i.get("publishing_status") not in ("failed", "cancelled")
        }
        unscheduled = [
            i
            for i in items
            if i.get("approval_status") == "approved"
            and float(i.get("qa_score", 0)) > 7.5
            and not i.get("scheduled_at")
            and i.get("publication_mode") != "manual"
            and i.get("publishing_status") not in ("published", "webhook_delivered", "cancelled")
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
        """Return approved, eligible, unpublished items whose scheduled_at <= now_ist."""
        ref = now_ist or self.now_ist()
        due: list[dict[str, Any]] = []
        for item in self.queue.list_queue(approval_status="approved"):
            if float(item.get("qa_score", 0)) <= 7.5:
                continue
            status = item.get("publishing_status", "pending")
            if status in ("published", "webhook_delivered", "processing", "cancelled"):
                continue
            if item.get("published_early"):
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

    def drain_queue(self, auto_publish: bool = False) -> dict[str, Any]:
        """Publish every eligible queued item in priority order; never discard pending work."""
        env_auto = os.environ.get("AUTO_PUBLISH", "false").strip().lower() == "true"
        if not (auto_publish or env_auto):
            return {"executed": False, "reason": "AUTO_PUBLISH is false", "results": []}

        candidates = []
        for item in self.queue.list_queue(approval_status="approved"):
            if float(item.get("qa_score", 0)) <= 7.5:
                continue
            status = item.get("publishing_status", "pending")
            if status not in ("pending", "failed", "uncertain", "container_created"):
                continue
            if int(item.get("retry_count", 0)) >= int(item.get("max_retries", 3)):
                continue
            # Immediate workflow-generated items have no scheduled_at. Preserve
            # future-dated legacy queue entries until their scheduled time.
            scheduled_raw = item.get("scheduled_at") or item.get("scheduled_date")
            if scheduled_raw:
                scheduled_dt = datetime.fromisoformat(scheduled_raw)
                if scheduled_dt.tzinfo is None:
                    scheduled_dt = scheduled_dt.replace(tzinfo=IST)
                if scheduled_dt > self.now_ist():
                    continue
            candidates.append(item)

        candidates.sort(key=lambda item: (
            -int(item.get("priority", 50)),
            item.get("created_at", ""),
            item.get("content_id", ""),
        ))
        results: list[dict[str, Any]] = []
        for item in candidates:
            try:
                result = execute_single_publish(
                    content_id=item["content_id"],
                    publication_mode="queued",
                    queue=self.queue,
                    history=self.history,
                    events=self.events,
                    lock_manager=self.lock_manager,
                    meta_adapter=self.meta_adapter,
                    zapier_adapter=self.zapier_adapter,
                    default_provider=self.default_provider,
                    auto_publish=True,
                    exec_time=self.now_ist(),
                    registry=self.registry,
                )
                results.append(result)
            except ContentLockError as exc:
                results.append({"content_id": item["content_id"], "status": "skipped_locked", "reason": str(exc)})
        return {
            "executed": True,
            "queued_count": len(candidates),
            "results": results,
        }

    def run_once(
        self,
        now_ist: datetime | None = None,
        auto_publish: bool = False,
        assign_slots: bool = True,
    ) -> dict[str, Any]:
        """Execute one deterministic scheduling pass with per-content locking."""
        env_auto = os.environ.get("AUTO_PUBLISH", "false").strip().lower() == "true"
        effective_auto = auto_publish or env_auto
        ref = now_ist or self.now_ist()
        active_provider = resolve_active_provider(self.default_provider)

        if assign_slots:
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
            try:
                res = execute_single_publish(
                    content_id=cid,
                    publication_mode="scheduled",
                    queue=self.queue,
                    history=self.history,
                    events=self.events,
                    lock_manager=self.lock_manager,
                    meta_adapter=self.meta_adapter,
                    zapier_adapter=self.zapier_adapter,
                    default_provider=self.default_provider,
                    auto_publish=True,
                    exec_time=ref,
                    registry=self.registry,
                )
                results.append(res)
            except ContentLockError as exc:
                logger.info("Skipping locked content %s in scheduler: %s", cid, exc)
                results.append({"content_id": cid, "status": "skipped_locked", "reason": str(exc)})

        return {
            "executed": True,
            "due_count": len(due),
            "active_provider": active_provider,
            "results": results,
        }
