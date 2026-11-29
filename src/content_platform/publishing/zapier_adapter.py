"""Optional Zapier webhook publishing adapter (alternative to Meta API)."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any, Callable

from content_platform.publishing.instagram_adapter import BasePublishingAdapter
from content_platform.publishing.publishing_safety import assert_publishing_allowed
from content_platform.storage.media_url_resolver import MediaURLResolver, validate_public_https_url
from content_platform.utils.logging import redact_secrets

WebhookTransport = Callable[[str, dict[str, Any], int], tuple[int, str]]


class ZapierWebhookError(RuntimeError):
    """Raised when Zapier webhook configuration or delivery fails."""

    def __init__(self, message: str, transient: bool = False) -> None:
        super().__init__(redact_secrets(message))
        self.transient = transient


def default_webhook_transport(url: str, payload: dict[str, Any], timeout: int) -> tuple[int, str]:
    """Send JSON POST to Zapier webhook via stdlib urllib."""
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, TimeoutError) as exc:
        raise ZapierWebhookError(f"Zapier network/timeout error: {exc}", transient=True) from exc


class ZapierPublishingAdapter(BasePublishingAdapter):
    """Optional alternative provider sending validated payloads to ZAPIER_PUBLISH_WEBHOOK_URL."""

    def __init__(
        self,
        webhook_url: str | None = None,
        media_url_resolver: MediaURLResolver | None = None,
        transport: WebhookTransport | None = None,
        timeout_seconds: int = 20,
    ) -> None:
        self._webhook_url = (
            webhook_url if webhook_url is not None else os.environ.get("ZAPIER_PUBLISH_WEBHOOK_URL", "")
        ).strip()
        self.media_url_resolver = media_url_resolver
        self.transport = transport or default_webhook_transport
        self.timeout_seconds = timeout_seconds

    def _validate_webhook_url(self) -> str:
        if not self._webhook_url:
            raise ZapierWebhookError("ZAPIER_PUBLISH_WEBHOOK_URL is not configured.")
        return validate_public_https_url(self._webhook_url)

    def build_payload(self, queue_item: dict[str, Any]) -> dict[str, Any]:
        """Build and validate the Zapier webhook payload."""
        fmt = queue_item.get("format", "reel")
        explicit_urls = queue_item.get("media_urls") or []
        if explicit_urls:
            media_url = validate_public_https_url(explicit_urls[0])
        else:
            paths = queue_item.get("media_paths") or []
            if not paths:
                raise ZapierWebhookError("No media_paths or media_urls available for Zapier payload.")
            target = next((p for p in paths if p.lower().endswith((".mp4", ".mov"))), paths[0])
            media_url = (
                self.media_url_resolver.resolve(target)
                if self.media_url_resolver
                else validate_public_https_url(target)
            )

        return {
            "content_id": queue_item["content_id"],
            "media_url": media_url,
            "caption": queue_item.get("caption", ""),
            "scheduled_time": queue_item.get("scheduled_at") or queue_item.get("scheduled_date") or "",
            "format": fmt,
            "idempotency_key": queue_item.get("idempotency_key", queue_item["content_id"]),
        }

    def publish(self, queue_item: dict[str, Any], auto_publish: bool = False) -> dict[str, Any]:
        """Send validated payload to Zapier; records webhook delivery separately from IG publish."""
        assert_publishing_allowed(queue_item, auto_publish_setting=auto_publish, expected_provider="zapier")
        url = self._validate_webhook_url()
        payload = self.build_payload(queue_item)

        status, body = self.transport(url, payload, self.timeout_seconds)
        if status >= 400:
            transient = status == 429 or status >= 500
            raise ZapierWebhookError(
                f"Zapier webhook failed (HTTP {status}): {body[:200]}",
                transient=transient,
            )

        return {
            "provider": "zapier",
            "webhook_delivery_status": "delivered",
            "publishing_status": "webhook_delivered",
            "instagram_media_id": None,
            "response_status": status,
        }
