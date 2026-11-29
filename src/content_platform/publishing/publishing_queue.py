"""Local publishing preparation queue with explicit human approval workflow."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from content_platform.core.state_manager import StateManager


class PublishingQueue:
    """Manages publication-ready packages awaiting human approval."""

    QUEUE_FILE = "registry/publishing_queue.json"

    def __init__(self, state_manager: StateManager) -> None:
        self.state = state_manager

    def _load(self) -> dict[str, Any]:
        return self.state.read_json(self.QUEUE_FILE, default={"version": "1.0", "queue": []})

    def enqueue(
        self,
        content_id: str,
        content_format: str,
        caption: str,
        hashtags: list[str],
        media_paths: list[str],
        scheduled_date: str | None = None,
    ) -> dict[str, Any]:
        """Add a QA-approved content package to the local queue awaiting human approval."""
        data = self._load()
        queue = data.setdefault("queue", [])
        for existing in queue:
            if existing["content_id"] == content_id:
                return existing

        entry = {
            "content_id": content_id,
            "format": content_format,
            "caption": caption,
            "hashtags": hashtags,
            "media_paths": media_paths,
            "scheduled_date": scheduled_date,
            "approval_status": "awaiting_approval",
            "publishing_status": "pending",
            "external_post_id": None,
            "error_details": None,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        queue.append(entry)
        self.state.write_json_atomic(self.QUEUE_FILE, data)
        return entry

    def approve(self, content_id: str, reviewer: str = "human") -> dict[str, Any]:
        """Explicitly mark a queued item as approved by a human reviewer."""
        data = self._load()
        for entry in data.get("queue", []):
            if entry["content_id"] == content_id:
                entry["approval_status"] = "approved"
                entry["approved_by"] = reviewer
                entry["approved_at"] = datetime.now(timezone.utc).isoformat()
                self.state.write_json_atomic(self.QUEUE_FILE, data)
                return entry
        raise KeyError(f"Queue item not found: {content_id}")

    def list_queue(self, approval_status: str | None = None) -> list[dict[str, Any]]:
        """List queued items, optionally filtered by approval_status."""
        items = self._load().get("queue", [])
        if approval_status:
            return [i for i in items if i.get("approval_status") == approval_status]
        return items
