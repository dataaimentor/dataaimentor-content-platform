"""Publishing safety guards enforcing AUTO_PUBLISH=false, human approval, and single provider."""

from __future__ import annotations

import os
from typing import Any

SUPPORTED_PROVIDERS = ("meta", "zapier")


class PublishingBlockedError(RuntimeError):
    """Raised when a publishing action violates safety, approval, or provider rules."""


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
    """Enforce AUTO_PUBLISH=true, explicit human approval, and single-provider isolation."""
    env_flag = os.environ.get("AUTO_PUBLISH", "false").strip().lower() == "true"
    if not (auto_publish_setting or env_flag):
        raise PublishingBlockedError(
            "Publishing is disabled (AUTO_PUBLISH=false). Content remains in preparation queue."
        )

    if queue_item.get("approval_status") != "approved":
        raise PublishingBlockedError(
            f"Content {queue_item.get('content_id')} has approval_status={queue_item.get('approval_status')}; "
            "explicit human approval is required."
        )

    if queue_item.get("publishing_status") == "published":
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
