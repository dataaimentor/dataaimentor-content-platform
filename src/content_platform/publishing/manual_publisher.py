"""Additive manual publisher that never disturbs unrelated scheduled posts."""

from __future__ import annotations

import os
from datetime import datetime
from typing import Any

from content_platform.core.event_manager import EventManager
from content_platform.intelligence.content_registry import ContentRegistry
from content_platform.publishing.content_lock import ContentLockManager
from content_platform.publishing.executor import execute_single_publish
from content_platform.publishing.meta_adapter import MetaPublishingAdapter
from content_platform.publishing.publication_history import PublicationHistory
from content_platform.publishing.publishing_queue import PublishingQueue
from content_platform.publishing.publishing_safety import PublishingBlockedError
from content_platform.publishing.zapier_adapter import ZapierPublishingAdapter


class ScheduledConflictError(RuntimeError):
    """Raised when publish_now is called on an already-scheduled item without choosing early vs duplicate."""


class ManualPublisher:
    """Executes additive manual publications without altering other scheduled items."""

    def __init__(
        self,
        queue: PublishingQueue,
        history: PublicationHistory,
        events: EventManager,
        lock_manager: ContentLockManager,
        meta_adapter: MetaPublishingAdapter | None = None,
        zapier_adapter: ZapierPublishingAdapter | None = None,
        default_provider: str = "meta",
        registry: ContentRegistry | None = None,
    ) -> None:
        self.queue = queue
        self.history = history
        self.events = events
        self.lock_manager = lock_manager
        self.meta_adapter = meta_adapter
        self.zapier_adapter = zapier_adapter
        self.default_provider = default_provider
        self.registry = registry or ContentRegistry(queue.state)

    @staticmethod
    def _effective_auto(auto_publish: bool) -> bool:
        # An explicit environment value is authoritative. In particular,
        # AUTO_PUBLISH=false must override caller-supplied True at every entry point.
        env_value = os.environ.get("AUTO_PUBLISH")
        if env_value is not None:
            return env_value.strip().lower() == "true"
        return auto_publish

    def publish_now(
        self,
        content_id: str,
        auto_publish: bool = False,
        now_ist: datetime | None = None,
    ) -> dict[str, Any]:
        """Publish an unscheduled approved item immediately without touching scheduled items."""
        if not self._effective_auto(auto_publish):
            raise PublishingBlockedError("Manual publishing blocked: AUTO_PUBLISH=false.")

        item = self.queue.get_item(content_id)
        if item is None:
            raise KeyError(f"Queue item not found: {content_id}")

        if item.get("scheduled_at") and item.get("publishing_status") in ("pending", "uncertain", "failed"):
            raise ScheduledConflictError(
                f"Content '{content_id}' is already scheduled for {item['scheduled_at']}. "
                "Explicitly choose publish_scheduled_early() (Option A) or "
                "duplicate_and_publish_now() (Option B)."
            )

        return execute_single_publish(
            content_id=content_id,
            publication_mode="manual",
            queue=self.queue,
            history=self.history,
            events=self.events,
            lock_manager=self.lock_manager,
            meta_adapter=self.meta_adapter,
            zapier_adapter=self.zapier_adapter,
            default_provider=self.default_provider,
            auto_publish=True,
            exec_time=now_ist,
            registry=self.registry,
        )

    def publish_scheduled_early(
        self,
        content_id: str,
        auto_publish: bool = False,
        now_ist: datetime | None = None,
    ) -> dict[str, Any]:
        """Option A: Publish an already-scheduled item early, preserving scheduled_at in audit history."""
        if not self._effective_auto(auto_publish):
            raise PublishingBlockedError("Manual publishing blocked: AUTO_PUBLISH=false.")

        return execute_single_publish(
            content_id=content_id,
            publication_mode="manual",
            queue=self.queue,
            history=self.history,
            events=self.events,
            lock_manager=self.lock_manager,
            meta_adapter=self.meta_adapter,
            zapier_adapter=self.zapier_adapter,
            default_provider=self.default_provider,
            auto_publish=True,
            exec_time=now_ist,
            extra_updates={"published_early": True},
            registry=self.registry,
        )

    def duplicate_and_publish_now(
        self,
        source_content_id: str,
        auto_publish: bool = False,
        now_ist: datetime | None = None,
        new_content_id: str | None = None,
    ) -> dict[str, Any]:
        """Option B: Duplicate a scheduled item to a new content_id and publish the copy now."""
        if not self._effective_auto(auto_publish):
            raise PublishingBlockedError("Manual publishing blocked: AUTO_PUBLISH=false.")

        copy_item = self.queue.duplicate_for_immediate_publish(
            source_content_id=source_content_id,
            new_content_id=new_content_id,
        )
        return execute_single_publish(
            content_id=copy_item["content_id"],
            publication_mode="manual",
            queue=self.queue,
            history=self.history,
            events=self.events,
            lock_manager=self.lock_manager,
            meta_adapter=self.meta_adapter,
            zapier_adapter=self.zapier_adapter,
            default_provider=self.default_provider,
            auto_publish=True,
            exec_time=now_ist,
            source_content_id=source_content_id,
            registry=self.registry,
        )
