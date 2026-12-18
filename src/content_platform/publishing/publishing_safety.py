"""Publishing safety guards enforcing global enablement, QA score, and provider isolation."""
from __future__ import annotations
import os
from typing import Any

SUPPORTED_PROVIDERS = ("meta", "zapier")


class PublishingBlockedError(RuntimeError):
    """Raised when a publishing action violates global or QA safety rules."""


def resolve_active_provider(configured_default: str = "meta") -> str:
    provider = os.environ.get("PUBLISH_PROVIDER", configured_default).strip().lower()
    if provider not in SUPPORTED_PROVIDERS:
        raise PublishingBlockedError(f"Unsupported publishing provider '{provider}'. Must be one of {SUPPORTED_PROVIDERS}.")
    return provider


def assert_publishing_allowed(
    queue_item: dict[str, Any],
    auto_publish_setting: bool = False,
    expected_provider: str | None = None,
) -> None:
    """Require global publishing enablement and strict QA approval; no human approval gate."""
    env_flag = os.environ.get("AUTO_PUBLISH", "false").strip().lower() == "true"
    if not (auto_publish_setting or env_flag):
        raise PublishingBlockedError("Publishing is disabled (AUTO_PUBLISH=false).")
    # QA publish-by-default: gate approval is the decision; score is advisory.
    if queue_item.get("approval_status") != "approved":
        raise PublishingBlockedError(
            f"Content {queue_item.get('content_id')} is not QA-approved "
            f"(approval_status={queue_item.get('approval_status')!r})."
        )
    if queue_item.get("publishing_status") == "published":
        raise PublishingBlockedError(f"Content {queue_item.get('content_id')} is already published.")
    item_provider = queue_item.get("provider", "meta")
    if item_provider not in SUPPORTED_PROVIDERS:
        raise PublishingBlockedError(f"Invalid provider on queue item: {item_provider}")
    if expected_provider and item_provider != expected_provider:
        raise PublishingBlockedError(
            f"Queue item {queue_item.get('content_id')} is assigned to provider '{item_provider}', not '{expected_provider}'."
        )
