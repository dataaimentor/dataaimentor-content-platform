"""Lightweight structured event logger backed by system_memory.json."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from content_platform.core.state_manager import StateManager


class EventManager:
    """Records platform lifecycle events in data/memory/system_memory.json."""

    MEMORY_FILE = "memory/system_memory.json"

    def __init__(self, state_manager: StateManager, max_events: int = 500) -> None:
        self.state = state_manager
        self.max_events = max_events

    def emit(self, event_type: str, source: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
        """Append a structured event and trim history if needed."""
        data = self.state.read_json(
            self.MEMORY_FILE,
            default={"version": "1.0", "model_telemetry": [], "events": []},
        )
        event = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event_type": event_type,
            "source": source,
            "details": details or {},
        }
        events = data.setdefault("events", [])
        events.append(event)
        if len(events) > self.max_events:
            data["events"] = events[-self.max_events :]
        self.state.write_json_atomic(self.MEMORY_FILE, data)
        return event
