"""Publishing safety guards enforcing the global kill switch and provider isolation."""

from __future__ import annotations

import os
from typing import Any

SUPPORTED_PROVIDERS = ("meta", "zapier")


class PublishingBlockedError(RuntimeError):
    """Raised when a publishing action violates global safety or provider rules."""


def resolve_active_provider(configured_default: str = "meta") -> str:
    """Resolve active publishing provider from PUBLISH_PROVIDER env or config."""
    provider = os.environ.get("PUBLISH_PROVIDER", configured_default).strip().lower()
    if provider not in SUPPORTED_PROVIDERS:
        raise PublishingBlockedError(
            f"Unsupported publishing provider '{provider}'. Must be one of {SUPPORTED_PROVIDERS}."
        )
    return provider


def assert_publishing_allowed(
    queue_item: dict[str, Any],
    auto_publish_setting: bool = False,
    expected_provider: str | None = None,
) -> None:
    """Require the runtime master switch; QA-approved queue items need no manual approval."""
    env_value = os.environ.get("AUTO_PUBLISH")
    # An explicitly configured false is an unconditional kill switch and cannot be
    # overridden by a caller passing auto_publish=True.
    enabled = auto_publish_setting if env_value is None else env_value.strip().lower() == "true"
    if not enabled:
        raise PublishingBlockedError(
            "Publishing is disabled (AUTO_PUBLISH=false). All content remains queued."
        )

    if queue_item.get("qa_status") != "passed":
        raise PublishingBlockedError(
            f"Content {queue_item.get('content_id')} has not passed the automated quality gate."
        )

    if queue_item.get("publishing_status") == "published" or queue_item.get("instagram_media_id"):
        raise PublishingBlockedError(
            f"Content {queue_item.get('content_id')} is already published "
            f"(instagram_media_id={queue_item.get('instagram_media_id')})."
        )

    item_provider = queue_item.get("provider", "meta")
    if item_provider not in SUPPORTED_PROVIDERS:
        raise PublishingBlockedError(f"Invalid provider on queue item: {item_provider}")
    if expected_provider and item_provider != expected_provider:
        raise PublishingBlockedError(
            f"Queue item {queue_item.get('content_id')} is assigned to provider '{item_provider}', "
            f"not '{expected_provider}'. Exactly one provider may publish a given item."
        )
