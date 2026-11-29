"""Instagram publishing adapter interface (disabled by default)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from content_platform.publishing.publishing_safety import assert_publishing_allowed


class BasePublishingAdapter(ABC):
    """Abstract adapter for social media publishing."""

    @abstractmethod
    def publish(self, queue_item: dict[str, Any], auto_publish: bool = False) -> dict[str, Any]:
        """Publish an approved queue item."""


class InstagramAdapter(BasePublishingAdapter):
    """Future Instagram Graph API adapter, strictly guarded by publishing safety."""

    def publish(self, queue_item: dict[str, Any], auto_publish: bool = False) -> dict[str, Any]:
        assert_publishing_allowed(queue_item, auto_publish_setting=auto_publish)
        raise NotImplementedError(
            "Live Instagram Graph API publishing is intentionally not connected yet."
        )
