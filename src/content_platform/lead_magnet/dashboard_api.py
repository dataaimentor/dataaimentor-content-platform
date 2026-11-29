"""Clean backend interface for future Lead Magnet & Comment-to-DM dashboard."""

from __future__ import annotations

from typing import Any

from content_platform.intelligence.content_registry import ContentRegistry
from content_platform.lead_magnet.delivery_history import LeadMagnetDeliveryHistory


def get_lead_magnet_dashboard_rows(
    registry: ContentRegistry,
    delivery_history: LeadMagnetDeliveryHistory,
    comment_automation_enabled: bool = False,
) -> list[dict[str, Any]]:
    """Return per-Reel lead magnet status and DM delivery metrics for dashboard display."""
    deliveries = delivery_history.list_deliveries()
    rows: list[dict[str, Any]] = []

    for item in registry.list_items(content_format="reel"):
        cid = item["content_id"]
        item_deliveries = [
            d
            for d in deliveries
            if d.get("reel_content_id") == cid
            or (item.get("instagram_media_id") and d.get("instagram_media_id") == item.get("instagram_media_id"))
        ]
        sent = sum(1 for d in item_deliveries if d.get("status") == "sent")
        failed = sum(1 for d in item_deliveries if d.get("status") == "failed")
        last_status = item_deliveries[-1]["status"] if item_deliveries else None

        rows.append(
            {
                "content_id": cid,
                "reel_title": item.get("content_title") or item.get("topic"),
                "instagram_media_id": item.get("instagram_media_id"),
                "associated_guide_id": item.get("associated_guide_id"),
                "associated_pdf_filename": item.get("associated_pdf_filename"),
                "associated_pdf_url": item.get("associated_pdf_url"),
                "lead_magnet_enabled": bool(item.get("lead_magnet_enabled", False)),
                "comment_trigger_enabled": bool(item.get("comment_trigger_enabled", False)),
                "comment_automation_enabled": comment_automation_enabled,
                "comments_received": len(item_deliveries),
                "successful_deliveries": sent,
                "failed_deliveries": failed,
                "last_delivery_status": last_status,
            }
        )
    return rows
