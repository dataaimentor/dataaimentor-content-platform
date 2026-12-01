"""Publication monitoring report generator."""

from __future__ import annotations

from typing import Any

from content_platform.publishing.publishing_queue import PublishingQueue
from content_platform.publishing.publishing_safety import resolve_active_provider


def build_publication_report(
    queue: PublishingQueue,
    default_provider: str = "meta",
    daily_posts_target: int = 2,
    target_buffer_days: int = 7,
) -> dict[str, Any]:
    """Build a complete publication status and buffer monitoring report."""
    items = queue.list_queue()
    active_provider = resolve_active_provider(default_provider)

    # Legacy metric retained for dashboards; new items are approved automatically after QA.
    pending_approvals = [i for i in items if i.get("approval_status") == "awaiting_approval"]
    published_posts = [i for i in items if i.get("publishing_status") in ("published", "webhook_delivered")]
    failed_posts = [i for i in items if i.get("publishing_status") in ("failed", "uncertain")]
    upcoming_posts = sorted(
        [
            i
            for i in items
            if i.get("approval_status") == "approved"
            and i.get("publishing_status") in ("pending", "container_created", "processing")
        ],
        key=lambda x: x.get("scheduled_at") or "9999",
    )

    next_scheduled = upcoming_posts[0] if upcoming_posts else None
    total_retries = sum(int(i.get("retry_count", 0)) for i in items)
    errors = [i.get("last_error") for i in items if i.get("last_error")]
    last_error = errors[-1] if errors else None

    buffer_count = len(upcoming_posts)
    buffer_days = round(buffer_count / max(1, daily_posts_target), 2)

    return {
        "active_provider": active_provider,
        "next_scheduled_post": next_scheduled,
        "pending_approvals": len(pending_approvals),
        "upcoming_posts": len(upcoming_posts),
        "published_posts": len(published_posts),
        "failed_posts": len(failed_posts),
        "retry_count": total_retries,
        "last_publishing_error": last_error,
        "remaining_approved_buffer": {
            "approved_upcoming_count": buffer_count,
            "buffer_days": buffer_days,
            "target_buffer_days": target_buffer_days,
            "buffer_healthy": buffer_days >= target_buffer_days,
        },
    }
