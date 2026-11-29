"""Publishing safety guards enforcing AUTO_PUBLISH=false and human approval."""

from __future__ import annotations

import os
from typing import Any


class PublishingBlockedError(RuntimeError):
    """Raised when a publishing action violates safety or approval rules."""


def assert_publishing_allowed(queue_item: dict[str, Any], auto_publish_setting: bool = False) -> None:
    """Enforce that auto-publish is enabled AND human approval has been granted."""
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
