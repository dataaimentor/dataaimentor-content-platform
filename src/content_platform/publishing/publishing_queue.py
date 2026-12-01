"""QA-approved publishing queue with durable media and reconciliation state."""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone
from typing import Any

from content_platform.core.state_manager import StateManager
from content_platform.utils.hashing import hash_text


class PublishingQueue:
    """Manages QA-approved publication packages and scheduling state."""

    QUEUE_FILE = "registry/publishing_queue.json"

    def __init__(self, state_manager: StateManager) -> None:
        self.state = state_manager
        self._queue_lock = threading.RLock()

    def _load(self) -> dict[str, Any]:
        data = self.state.read_json(self.QUEUE_FILE, default={"version": "1.0", "queue": []})
        # Legacy entries awaiting human review have no trustworthy record that
        # the current mandatory QA gate passed. Never manufacture QA approval
        # during migration: quarantine them and regenerate/re-QA them instead.
        changed = False
        for entry in data.get("queue", []):
            if entry.get("approval_status") == "awaiting_approval":
                entry["approval_status"] = "blocked_legacy_qa"
                entry["approval_mode"] = "legacy_quarantined_requires_regeneration"
                entry["qa_status"] = "not_revalidated"
                entry.pop("approved_by", None)
                entry.pop("approved_at", None)
                if entry.get("media_urls"):
                    entry["publishing_status"] = "blocked_legacy_qa"
                else:
                    entry["storage_status"] = "blocked"
                    entry["publishing_status"] = "blocked_storage"
                changed = True
        if changed:
            self.state.write_json_atomic(self.QUEUE_FILE, data)
        return data

    def _save(self, data: dict[str, Any]) -> None:
        self.state.write_json_atomic(self.QUEUE_FILE, data)

    def enqueue(
        self,
        content_id: str,
        content_format: str,
        caption: str,
        hashtags: list[str],
        media_paths: list[str],
        scheduled_date: str | None = None,
        provider: str = "meta",
        max_retries: int = 3,
        media_urls: list[str] | None = None,
        qa_score: float | None = None,
    ) -> dict[str, Any]:
        """Add a package that has already passed the pipeline mandatory QA gate."""
        with self._queue_lock:
            data = self._load()
            queue = data.setdefault("queue", [])
            for existing in queue:
                if existing["content_id"] == content_id:
                    return existing

            entry: dict[str, Any] = {
                "content_id": content_id,
                "idempotency_key": f"pub-{content_id}-{hash_text(content_id)[:8]}",
                "format": content_format,
                "provider": provider,
                "caption": caption,
                "hashtags": hashtags,
                "media_paths": media_paths,
                "media_urls": media_urls or [],
                "storage_status": "uploaded" if media_urls else "blocked",
                "qa_score": qa_score,
                "scheduled_date": scheduled_date,
                "scheduled_at": scheduled_date,
                "approval_status": "approved",
                "approval_mode": "automated_quality_gate",
                "qa_status": "passed",
                "approved_by": "automated_quality_gate",
                "approved_at": datetime.now(timezone.utc).isoformat(),
                "publishing_status": "pending" if media_urls else "blocked_storage",
                "creation_id": None,
                "instagram_media_id": None,
                "permalink": None,
                "published_at": None,
                "webhook_delivery_status": None,
                "retry_count": 0,
                "max_retries": max_retries,
                "last_error": None,
                "error_details": None,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
            queue.append(entry)
            self._save(data)
            return entry

    def get_item(self, content_id: str) -> dict[str, Any] | None:
        """Fetch a single queue item by content_id."""
        for entry in self._load().get("queue", []):
            if entry["content_id"] == content_id:
                return entry
        return None

    def approve(
        self,
        content_id: str,
        reviewer: str = "human",
        provider: str | None = None,
    ) -> dict[str, Any]:
        """Retain a compatibility approval method for existing queued records."""
        with self._queue_lock:
            data = self._load()
            for entry in data.get("queue", []):
                if entry["content_id"] == content_id:
                    entry["approval_status"] = "approved"
                    entry["approved_by"] = reviewer
                    entry["approved_at"] = datetime.now(timezone.utc).isoformat()
                    entry["updated_at"] = datetime.now(timezone.utc).isoformat()
                    if provider is not None:
                        entry["provider"] = provider
                    self._save(data)
                    return entry
        raise KeyError(f"Queue item not found: {content_id}")

    def update_item(self, content_id: str, **updates: Any) -> dict[str, Any]:
        """Update fields on a single existing queue item atomically without touching others."""
        with self._queue_lock:
            data = self._load()
            for entry in data.get("queue", []):
                if entry["content_id"] == content_id:
                    if "media_urls" in updates and "publishing_status" not in updates:
                        if updates["media_urls"]:
                            updates.setdefault("publishing_status", "pending")
                            updates.setdefault("storage_status", "uploaded")
                        else:
                            updates.setdefault("publishing_status", "blocked_storage")
                            updates.setdefault("storage_status", "blocked")
                    entry.update(updates)
                    entry["updated_at"] = datetime.now(timezone.utc).isoformat()
                    self._save(data)
                    return dict(entry)
        raise KeyError(f"Queue item not found: {content_id}")

    def duplicate_for_immediate_publish(
        self,
        source_content_id: str,
        new_content_id: str | None = None,
    ) -> dict[str, Any]:
        """Create an independent unscheduled copy of an existing item for manual Publish Now."""
        with self._queue_lock:
            data = self._load()
            queue = data.setdefault("queue", [])
            source = next((i for i in queue if i["content_id"] == source_content_id), None)
            if source is None:
                raise KeyError(f"Source queue item not found: {source_content_id}")

            copy_id = new_content_id or f"{source_content_id}-manual-{uuid.uuid4().hex[:6]}"
            now = datetime.now(timezone.utc).isoformat()
            copy_entry: dict[str, Any] = {
                **dict(source),
                "content_id": copy_id,
                "source_content_id": source_content_id,
                "idempotency_key": f"pub-{copy_id}-{hash_text(copy_id)[:8]}",
                "publication_mode": "manual",
                "scheduled_date": None,
                "scheduled_at": None,
                "publishing_status": "pending",
                "creation_id": None,
                "instagram_media_id": None,
                "permalink": None,
                "published_at": None,
                "webhook_delivery_status": None,
                "retry_count": 0,
                "last_error": None,
                "error_details": None,
                "created_at": now,
                "updated_at": now,
            }
            queue.append(copy_entry)
            self._save(data)
            return dict(copy_entry)

    def cancel_item(self, content_id: str) -> dict[str, Any]:
        """Mark a queue item as cancelled so the scheduler skips it."""
        return self.update_item(content_id, publishing_status="cancelled")

    def list_queue(self, approval_status: str | None = None) -> list[dict[str, Any]]:
        """List queued items, optionally filtered by approval_status."""
        items = self._load().get("queue", [])
        if approval_status:
            return [i for i in items if i.get("approval_status") == approval_status]
        return items
