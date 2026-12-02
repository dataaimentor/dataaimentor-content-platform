"""Automated publishing queue: only QA-approved items enter as publishable."""
from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone
from typing import Any

from content_platform.core.state_manager import StateManager
from content_platform.utils.hashing import hash_text


class PublishingQueue:
    """Manages QA-approved packages; no manual approval state is used."""

    QUEUE_FILE = "registry/publishing_queue.json"

    def __init__(self, state_manager: StateManager) -> None:
        self.state = state_manager
        self._queue_lock = threading.RLock()

    def _load(self) -> dict[str, Any]:
        return self.state.read_json(self.QUEUE_FILE, default={"version": "1.0", "queue": []})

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
        qa_score: float | None = None,
        priority: int = 50,
    ) -> dict[str, Any]:
        """Enqueue content only after the pipeline has passed the strict QA threshold."""
        if qa_score is None or float(qa_score) <= 7.5:
            raise ValueError("Automatic publishing requires an overall QA score strictly greater than 7.5/10.")
        with self._queue_lock:
            data = self._load()
            queue = data.setdefault("queue", [])
            for existing in queue:
                if existing["content_id"] == content_id:
                    return existing
            now = datetime.now(timezone.utc).isoformat()
            entry: dict[str, Any] = {
                "content_id": content_id,
                "idempotency_key": f"pub-{content_id}-{hash_text(content_id)[:8]}",
                "format": content_format,
                "provider": provider,
                "caption": caption,
                "hashtags": hashtags,
                "media_paths": media_paths,
                "media_urls": [],
                "scheduled_date": scheduled_date,
                "scheduled_at": scheduled_date,
                "approval_status": "approved",
                "approval_mode": "automatic_qa",
                "approved_by": "technical_qa_agent",
                "approved_at": now,
                "qa_score": float(qa_score),
                "priority": int(priority),
                "publishing_status": "pending",
                "creation_id": None,
                "instagram_media_id": None,
                "permalink": None,
                "published_at": None,
                "webhook_delivery_status": None,
                "retry_count": 0,
                "max_retries": max_retries,
                "last_error": None,
                "error_details": None,
                "created_at": now,
                "updated_at": now,
            }
            queue.append(entry)
            self._save(data)
            return entry

    def get_item(self, content_id: str) -> dict[str, Any] | None:
        for entry in self._load().get("queue", []):
            if entry["content_id"] == content_id:
                return entry
        return None

    def approve(self, content_id: str, reviewer: str = "human", provider: str | None = None) -> dict[str, Any]:
        """Compatibility method: approval is already conferred by QA at enqueue time."""
        with self._queue_lock:
            data = self._load()
            for entry in data.get("queue", []):
                if entry["content_id"] == content_id:
                    if float(entry.get("qa_score", 0)) <= 7.5:
                        raise ValueError("Content does not meet the strict automatic QA threshold.")
                    entry["approval_status"] = "approved"
                    entry["approval_mode"] = "automatic_qa"
                    if provider is not None:
                        entry["provider"] = provider
                    self._save(data)
                    return entry
        raise KeyError(f"Queue item not found: {content_id}")

    def update_item(self, content_id: str, **updates: Any) -> dict[str, Any]:
        with self._queue_lock:
            data = self._load()
            for entry in data.get("queue", []):
                if entry["content_id"] == content_id:
                    entry.update(updates)
                    entry["updated_at"] = datetime.now(timezone.utc).isoformat()
                    self._save(data)
                    return dict(entry)
        raise KeyError(f"Queue item not found: {content_id}")

    def duplicate_for_immediate_publish(self, source_content_id: str, new_content_id: str | None = None) -> dict[str, Any]:
        with self._queue_lock:
            data = self._load()
            queue = data.setdefault("queue", [])
            source = next((i for i in queue if i["content_id"] == source_content_id), None)
            if source is None:
                raise KeyError(f"Source content not found: {source_content_id}")
            if float(source.get("qa_score", 0)) <= 7.5:
                raise ValueError("Source content does not meet the automatic QA threshold.")
            copy_id = new_content_id or f"{source_content_id}-manual-{uuid.uuid4().hex[:6]}"
            now = datetime.now(timezone.utc).isoformat()
            copy_entry = {
                **dict(source), "content_id": copy_id, "source_content_id": source_content_id,
                "idempotency_key": f"pub-{copy_id}-{hash_text(copy_id)[:8]}",
                "publication_mode": "manual", "scheduled_date": None, "scheduled_at": None,
                "publishing_status": "pending", "creation_id": None, "instagram_media_id": None,
                "permalink": None, "published_at": None, "webhook_delivery_status": None,
                "retry_count": 0, "last_error": None, "error_details": None,
                "created_at": now, "updated_at": now,
            }
            queue.append(copy_entry)
            self._save(data)
            return dict(copy_entry)

    def cancel_item(self, content_id: str) -> dict[str, Any]:
        return self.update_item(content_id, publishing_status="cancelled")

    def list_queue(self, approval_status: str | None = None) -> list[dict[str, Any]]:
        items = self._load().get("queue", [])
        if approval_status:
            items = [i for i in items if i.get("approval_status") == approval_status]
        return sorted(items, key=lambda i: (-int(i.get("priority", 50)), i.get("created_at", "")))
