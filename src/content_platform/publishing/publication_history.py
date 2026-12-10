"""Auditable publication event history (separate from scheduled queue state)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from content_platform.core.state_manager import StateManager


class PublicationHistory:
    """Stores independent immediate, queued, manual, and scheduled publication event records."""

    HISTORY_FILE = "registry/publication_history.json"

    def __init__(self, state_manager: StateManager) -> None:
        self.state = state_manager

    def _load(self) -> dict[str, Any]:
        return self.state.read_json(self.HISTORY_FILE, default={"version": "1.0", "events": []})

    def record_event(
        self,
        content_id: str,
        content_format: str,
        publication_mode: str,
        provider: str,
        final_status: str,
        scheduled_timestamp: str | None = None,
        actual_execution_timestamp: str | None = None,
        creation_id: str | None = None,
        instagram_media_id: str | None = None,
        permalink: str | None = None,
        error_details: str | None = None,
        retry_reconciliation_history: list[dict[str, Any]] | None = None,
        source_content_id: str | None = None,
    ) -> dict[str, Any]:
        """Append an independent publication event record."""
        if publication_mode not in ("manual", "scheduled", "queued", "immediate"):
            raise ValueError(f"Invalid publication_mode: {publication_mode}")

        data = self._load()
        event = {
            "publication_event_id": f"pub-ev-{uuid.uuid4().hex[:12]}",
            "content_id": content_id,
            "source_content_id": source_content_id,
            "format": content_format,
            "publication_mode": publication_mode,
            "scheduled_timestamp": scheduled_timestamp,
            "actual_execution_timestamp": actual_execution_timestamp or datetime.now(timezone.utc).isoformat(),
            "provider": provider,
            "creation_id": creation_id,
            "instagram_media_id": instagram_media_id,
            "permalink": permalink,
            "final_status": final_status,
            "error_details": error_details,
            "retry_reconciliation_history": retry_reconciliation_history or [],
        }
        data.setdefault("events", []).append(event)
        self.state.write_json_atomic(self.HISTORY_FILE, data)
        return event

    def list_events(
        self,
        content_id: str | None = None,
        publication_mode: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return recorded publication events, optionally filtered."""
        events = self._load().get("events", [])
        if content_id:
            events = [e for e in events if e.get("content_id") == content_id]
        if publication_mode:
            events = [e for e in events if e.get("publication_mode") == publication_mode]
        return events
