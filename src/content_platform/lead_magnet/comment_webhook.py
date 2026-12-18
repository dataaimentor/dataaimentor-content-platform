"""Instagram comment webhook verification, parsing, and Reel-specific DM dispatch."""

from __future__ import annotations

import hashlib
import hmac
import os
import threading
from dataclasses import dataclass
from typing import Any

from content_platform.intelligence.content_registry import ContentRegistry
from content_platform.lead_magnet.delivery_history import LeadMagnetDeliveryHistory
from content_platform.lead_magnet.dm_template import (
    DMTemplateRenderer,
    InvalidPDFURLError,
    validate_direct_pdf_url,
)
from content_platform.lead_magnet.follow_gate import extract_message_events
from content_platform.lead_magnet.meta_messaging_client import MetaMessagingClient, MetaMessagingError
from content_platform.utils.logging import get_logger, redact_secrets

logger = get_logger(__name__)


@dataclass(frozen=True)
class CommentEvent:
    """Normalized Instagram comment webhook event."""

    comment_id: str
    instagram_media_id: str
    username: str | None
    text: str


def verify_webhook_challenge(
    mode: str | None,
    verify_token: str | None,
    challenge: str | None,
    expected_token: str | None = None,
) -> tuple[bool, str]:
    """Validate Meta GET /webhook verification challenge."""
    expected = (
        expected_token if expected_token is not None else os.environ.get("META_WEBHOOK_VERIFY_TOKEN", "")
    ).strip()
    if mode == "subscribe" and expected and verify_token == expected and challenge is not None:
        return True, challenge
    return False, "Forbidden"


def verify_webhook_signature(
    raw_body: bytes,
    signature_header: str | None,
    app_secret: str | None = None,
) -> bool:
    """Validate X-Hub-Signature-256 HMAC-SHA256 signature against raw request bytes."""
    secret = (app_secret if app_secret is not None else os.environ.get("META_APP_SECRET", "")).strip()
    if not secret or not signature_header or not signature_header.startswith("sha256="):
        return False
    provided_sig = signature_header.split("=", 1)[1].strip()
    expected_sig = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(provided_sig, expected_sig)


def extract_comment_events(payload: dict[str, Any]) -> list[CommentEvent]:
    """Extract CommentEvent objects from a Meta Instagram webhook POST payload."""
    events: list[CommentEvent] = []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            if change.get("field") != "comments":
                continue
            val = change.get("value", {})
            comment_id = str(val.get("id", "")).strip()
            media_id = str((val.get("media") or {}).get("id", "")).strip()
            username = (val.get("from") or {}).get("username")
            text = str(val.get("text", ""))
            if comment_id and media_id:
                events.append(
                    CommentEvent(
                        comment_id=comment_id,
                        instagram_media_id=media_id,
                        username=username,
                        text=text,
                    )
                )
    return events


class CommentToDMHandler:
    """Processes Instagram comment events and sends Reel-specific PDF Private Replies."""

    _comment_locks_guard = threading.Lock()
    _comment_locks: dict[str, threading.Lock] = {}

    def __init__(
        self,
        registry: ContentRegistry,
        delivery_history: LeadMagnetDeliveryHistory,
        messaging_client: MetaMessagingClient,
        template_renderer: DMTemplateRenderer | None = None,
        comment_automation_enabled: bool | None = None,
        lead_magnet_enabled: bool | None = None,
        gate_poller: Any | None = None,
    ) -> None:
        # Optional CommentKeywordPoller sharing the follow-gate state file;
        # when set, messages/messaging_postbacks webhooks advance the gate
        # instantly instead of waiting for the 15-minute conversation poll.
        self.gate_poller = gate_poller
        self.registry = registry
        self.history = delivery_history
        self.client = messaging_client
        self.renderer = template_renderer or DMTemplateRenderer()
        self._cfg_comment_enabled = comment_automation_enabled
        self._cfg_lead_magnet_enabled = lead_magnet_enabled

    @classmethod
    def _comment_lock(cls, comment_id: str) -> threading.Lock:
        with cls._comment_locks_guard:
            if comment_id not in cls._comment_locks:
                cls._comment_locks[comment_id] = threading.Lock()
            return cls._comment_locks[comment_id]

    def is_comment_automation_enabled(self) -> bool:
        env_val = os.environ.get("COMMENT_AUTOMATION_ENABLED")
        if env_val is not None:
            return env_val.strip().lower() == "true"
        return bool(self._cfg_comment_enabled) if self._cfg_comment_enabled is not None else False

    def is_lead_magnet_enabled(self) -> bool:
        env_val = os.environ.get("LEAD_MAGNET_ENABLED")
        if env_val is not None:
            return env_val.strip().lower() == "true"
        return bool(self._cfg_lead_magnet_enabled) if self._cfg_lead_magnet_enabled is not None else False

    def handle_comment(self, event: CommentEvent) -> dict[str, Any]:
        """Process a single CommentEvent safely with idempotency and exact Reel-to-PDF lookup."""
        if not self.is_comment_automation_enabled():
            rec = self.history.record_delivery(
                comment_id=event.comment_id,
                instagram_media_id=event.instagram_media_id,
                reel_content_id=None,
                guide_id=None,
                pdf_url=None,
                commenter_username=event.username,
                status="skipped_disabled",
                error_details="COMMENT_AUTOMATION_ENABLED is false.",
            )
            return {"status": "skipped_disabled", "delivery_id": rec["delivery_id"]}

        if not self.is_lead_magnet_enabled():
            rec = self.history.record_delivery(
                comment_id=event.comment_id,
                instagram_media_id=event.instagram_media_id,
                reel_content_id=None,
                guide_id=None,
                pdf_url=None,
                commenter_username=event.username,
                status="skipped_disabled",
                error_details="LEAD_MAGNET_ENABLED is false.",
            )
            return {"status": "skipped_disabled", "delivery_id": rec["delivery_id"]}

        with self._comment_lock(event.comment_id):
            if self.history.has_successful_delivery(event.comment_id):
                rec = self.history.record_delivery(
                    comment_id=event.comment_id,
                    instagram_media_id=event.instagram_media_id,
                    reel_content_id=None,
                    guide_id=None,
                    pdf_url=None,
                    commenter_username=event.username,
                    status="skipped_duplicate",
                    error_details="Duplicate comment_id; DM already sent.",
                )
                return {"status": "skipped_duplicate", "delivery_id": rec["delivery_id"]}

            item = self.registry.get_by_instagram_media_id(event.instagram_media_id)
            if item is None:
                rec = self.history.record_delivery(
                    comment_id=event.comment_id,
                    instagram_media_id=event.instagram_media_id,
                    reel_content_id=None,
                    guide_id=None,
                    pdf_url=None,
                    commenter_username=event.username,
                    status="rejected",
                    error_details=f"No content record found for instagram_media_id={event.instagram_media_id}.",
                )
                return {"status": "rejected", "reason": "unknown_media_id", "delivery_id": rec["delivery_id"]}

            fmt = item.get("content_format") or item.get("format")
            if fmt != "reel":
                rec = self.history.record_delivery(
                    comment_id=event.comment_id,
                    instagram_media_id=event.instagram_media_id,
                    reel_content_id=item["content_id"],
                    guide_id=None,
                    pdf_url=None,
                    commenter_username=event.username,
                    status="rejected",
                    error_details=f"Media {event.instagram_media_id} is format '{fmt}', not a Reel.",
                )
                return {"status": "rejected", "reason": "not_a_reel", "delivery_id": rec["delivery_id"]}

            if not item.get("lead_magnet_enabled") or not item.get("comment_trigger_enabled", True):
                rec = self.history.record_delivery(
                    comment_id=event.comment_id,
                    instagram_media_id=event.instagram_media_id,
                    reel_content_id=item["content_id"],
                    guide_id=item.get("associated_guide_id"),
                    pdf_url=item.get("associated_pdf_url"),
                    commenter_username=event.username,
                    status="skipped_disabled",
                    error_details="Lead magnet or comment trigger disabled on this Reel.",
                )
                return {"status": "skipped_disabled", "delivery_id": rec["delivery_id"]}

            raw_pdf_url = item.get("associated_pdf_url")
            try:
                direct_url = validate_direct_pdf_url(raw_pdf_url)
            except InvalidPDFURLError as exc:
                rec = self.history.record_delivery(
                    comment_id=event.comment_id,
                    instagram_media_id=event.instagram_media_id,
                    reel_content_id=item["content_id"],
                    guide_id=item.get("associated_guide_id"),
                    pdf_url=raw_pdf_url,
                    commenter_username=event.username,
                    status="failed",
                    error_details=str(exc),
                )
                return {"status": "failed", "reason": "invalid_pdf_url", "delivery_id": rec["delivery_id"]}

            guide_title = item.get("content_title") or item.get("topic") or "Data AI Mentor Study Guide"
            dm_text = self.renderer.render(
                guide_title=guide_title,
                direct_pdf_url=direct_url,
                username=event.username,
            )

            try:
                resp = self.client.send_private_reply(event.comment_id, dm_text)
                rec = self.history.record_delivery(
                    comment_id=event.comment_id,
                    instagram_media_id=event.instagram_media_id,
                    reel_content_id=item["content_id"],
                    guide_id=item.get("associated_guide_id"),
                    pdf_url=direct_url,
                    commenter_username=event.username,
                    status="sent",
                    attempts=resp.get("attempts", 1),
                    message_id=resp.get("message_id"),
                )
                return {
                    "status": "sent",
                    "delivery_id": rec["delivery_id"],
                    "reel_content_id": item["content_id"],
                    "guide_id": item.get("associated_guide_id"),
                    "pdf_url": direct_url,
                    "message_id": resp.get("message_id"),
                }
            except MetaMessagingError as exc:
                err = redact_secrets(str(exc))
                rec = self.history.record_delivery(
                    comment_id=event.comment_id,
                    instagram_media_id=event.instagram_media_id,
                    reel_content_id=item["content_id"],
                    guide_id=item.get("associated_guide_id"),
                    pdf_url=direct_url,
                    commenter_username=event.username,
                    status="failed",
                    error_details=err,
                )
                return {"status": "failed", "reason": "meta_api_error", "error": err, "delivery_id": rec["delivery_id"]}

    def process_message_webhook(self, payload: dict[str, Any]) -> list[dict[str, Any]]:
        """Advance follow-gate offers from messages/postbacks webhook events.

        Requires the app subscribed to the `messages` field (quick-reply taps
        arrive as messages) and `messaging_postbacks` (button taps), with
        instagram_business_manage_messages / pages_messaging permission.
        Without a hosted webhook the poller covers the same flow by reading
        conversations every run.
        """
        if self.gate_poller is None:
            return [{"status": "ignored", "reason": "no_gate_poller"}]
        results = [self.gate_poller.handle_message_event(ev)
                   for ev in extract_message_events(payload)]
        self.gate_poller.state.save()
        return results

    def process_webhook(self, payload: dict[str, Any]) -> list[dict[str, Any]]:
        """Extract and process all comment + message events from a webhook payload."""
        results = [self.handle_comment(ev) for ev in extract_comment_events(payload)]
        if extract_message_events(payload):
            results.extend(self.process_message_webhook(payload))
        return results
