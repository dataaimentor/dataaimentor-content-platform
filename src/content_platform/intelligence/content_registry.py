"""Central JSON-backed content registry and topic history manager."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from content_platform.core.state_manager import StateManager
from content_platform.intelligence.topic_deduplication import concept_fingerprint


class ContentRegistry:
    """Manages content_registry.json and topic_history.json with schema validation."""

    REGISTRY_FILE = "registry/content_registry.json"
    TOPIC_HISTORY_FILE = "registry/topic_history.json"
    SCHEMA_FILE = "content.schema.json"

    def __init__(self, state_manager: StateManager) -> None:
        self.state = state_manager

    def list_items(
        self,
        status: str | None = None,
        content_format: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return registered content items with optional filters."""
        items = self.state.read_json(self.REGISTRY_FILE, default={"version": "1.0", "items": []}).get("items", [])
        if status:
            items = [i for i in items if i.get("status") == status]
        if content_format:
            items = [i for i in items if i.get("format") == content_format]
        return items

    def get_item(self, content_id: str) -> dict[str, Any] | None:
        """Fetch a single content item by ID."""
        for item in self.list_items():
            if item["content_id"] == content_id:
                return item
        return None

    def register_item(
        self,
        topic: str,
        category: str,
        pillar: str,
        content_format: str,
        difficulty: str,
        learning_objective: str,
        sources: list[dict[str, Any]] | None = None,
        status: str = "planned",
        content_id: str | None = None,
    ) -> dict[str, Any]:
        """Create, validate, and persist a new content registry item."""
        now = datetime.now(timezone.utc).isoformat()
        cid = content_id or f"cnt-{uuid.uuid4().hex[:10]}"
        item: dict[str, Any] = {
            "content_id": cid,
            "content_title": topic,
            "topic": topic,
            "category": category,
            "pillar": pillar,
            "format": content_format,
            "content_format": content_format,
            "difficulty": difficulty,
            "learning_objective": learning_objective,
            "concept_fingerprint": concept_fingerprint(topic, learning_objective),
            "status": status,
            "sources": sources or [],
            "qa_score": None,
            "qa_history": [],
            "assets": {},
            "instagram_media_id": None,
            "associated_guide_id": None,
            "associated_pdf_filename": None,
            "associated_pdf_path": None,
            "associated_pdf_url": None,
            "lead_magnet_enabled": False,
            "comment_trigger_enabled": False,
            "created_at": now,
            "updated_at": now,
            "published_at": None,
        }
        self.state.validate(item, self.SCHEMA_FILE)

        reg = self.state.read_json(self.REGISTRY_FILE, default={"version": "1.0", "items": []})
        reg.setdefault("items", []).append(item)
        self.state.write_json_atomic(self.REGISTRY_FILE, reg)

        hist = self.state.read_json(self.TOPIC_HISTORY_FILE, default={"version": "1.0", "topics": []})
        hist.setdefault("topics", []).append(
            {
                "content_id": cid,
                "topic": topic,
                "category": category,
                "learning_objective": learning_objective,
                "concept_fingerprint": item["concept_fingerprint"],
                "recorded_at": now,
            }
        )
        self.state.write_json_atomic(self.TOPIC_HISTORY_FILE, hist)
        return item

    def update_item(self, content_id: str, **updates: Any) -> dict[str, Any]:
        """Update fields on an existing content item and validate."""
        reg = self.state.read_json(self.REGISTRY_FILE, default={"version": "1.0", "items": []})
        for item in reg.get("items", []):
            if item["content_id"] == content_id:
                item.update(updates)
                item["updated_at"] = datetime.now(timezone.utc).isoformat()
                self.state.validate(item, self.SCHEMA_FILE)
                self.state.write_json_atomic(self.REGISTRY_FILE, reg)
                return item
        raise KeyError(f"Content item not found: {content_id}")

    def associate_pdf(
        self,
        reel_content_id: str,
        guide_id: str,
        pdf_filename: str,
        pdf_path: str,
        pdf_url: str,
        lead_magnet_enabled: bool = True,
        comment_trigger_enabled: bool = True,
    ) -> dict[str, Any]:
        """Explicitly associate a PDF guide with a Reel content_id."""
        if not pdf_url.startswith("https://") or pdf_url.rstrip("/").endswith("/guides"):
            raise ValueError(f"Direct HTTPS PDF file URL required, got: {pdf_url!r}")
        return self.update_item(
            reel_content_id,
            associated_guide_id=guide_id,
            associated_pdf_filename=pdf_filename,
            associated_pdf_path=pdf_path,
            associated_pdf_url=pdf_url,
            lead_magnet_enabled=lead_magnet_enabled,
            comment_trigger_enabled=comment_trigger_enabled,
        )

    def set_instagram_media_id(
        self,
        content_id: str,
        instagram_media_id: str,
        published_at: str | None = None,
    ) -> dict[str, Any]:
        """Record instagram_media_id on an existing content record without overwriting PDF fields."""
        updates: dict[str, Any] = {"instagram_media_id": instagram_media_id, "status": "published"}
        if published_at:
            updates["published_at"] = published_at
        return self.update_item(content_id, **updates)

    def get_by_instagram_media_id(self, instagram_media_id: str) -> dict[str, Any] | None:
        """Lookup a content record by its published Instagram media ID."""
        if not instagram_media_id:
            return None
        for item in self.list_items():
            if item.get("instagram_media_id") == instagram_media_id:
                return item
        return None
