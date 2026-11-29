"""Separate lead magnet DM delivery history with comment_id idempotency."""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timezone
from typing import Any

from content_platform.core.state_manager import StateManager


class LeadMagnetDeliveryHistory:
    """Stores comment-to-DM delivery attempts separately from publication history."""

    DELIVERY_FILE = "registry/lead_magnet_deliveries.json"

    def __init__(self, state_manager: StateManager) -> None:
        self.state = state_manager
        self._lock = threading.RLock()

    def _load(self) -> dict[str, Any]:
        return self.state.read_json(self.DELIVERY_FILE, default={"version": "1.0", "deliveries": []})

    def has_successful_delivery(self, comment_id: str) -> bool:
        """Return True if a DM has already been sent for this comment_id."""
        with self._lock:
            for item in self._load().get("deliveries", []):
                if item.get("comment_id") == comment_id and item.get("status") == "sent":
                    return True
        return False

    def record_delivery(
        self,
        comment_id: str,
        instagram_media_id: str,
        reel_content_id: str | None,
        guide_id: str | None,
        pdf_url: str | None,
        commenter_username: str | None,
        status: str,
        attempts: int = 1,
        message_id: str | None = None,
        error_details: str | None = None,
    ) -> dict[str, Any]:
        """Append a delivery record atomically."""
        now = datetime.now(timezone.utc).isoformat()
        record = {
            "delivery_id": f"dm-{uuid.uuid4().hex[:12]}",
            "comment_id": comment_id,
            "instagram_media_id": instagram_media_id,
            "reel_content_id": reel_content_id,
            "guide_id": guide_id,
            "pdf_url": pdf_url,
            "commenter_username": commenter_username,
            "status": status,  # sent | failed | skipped_disabled | skipped_duplicate | rejected
            "attempts": attempts,
            "meta_message_id": message_id,
            "error_details": error_details,
            "created_at": now,
            "updated_at": now,
        }
        with self._lock:
            data = self._load()
            data.setdefault("deliveries", []).append(record)
            self.state.write_json_atomic(self.DELIVERY_FILE, data)
        return record

    def list_deliveries(
        self,
        reel_content_id: str | None = None,
        status: str | None = None,
    ) -> list[dict[str, Any]]:
        """List delivery records with optional filters."""
        with self._lock:
            items = list(self._load().get("deliveries", []))
        if reel_content_id:
            items = [d for d in items if d.get("reel_content_id") == reel_content_id]
        if status:
            items = [d for d in items if d.get("status") == status]
        return items
