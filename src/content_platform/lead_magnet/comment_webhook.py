"""Instagram comment webhook verification, parsing, and follow-gated DM dispatch.

No path here sends the PDF directly while FOLLOW_GATE is on (the default):
a keyword comment gets the same access-prompt private reply the poller
sends, state ``pending_access`` in the shared private_replies.json, and
taps advance through CommentKeywordPoller.handle_message_event (follow
check -> not-following loop -> PDF, fallback deliver). FOLLOW_GATE=false
is the only direct-PDF path, exactly as in comment_poller.py.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from content_platform.intelligence.content_registry import ContentRegistry
from content_platform.lead_magnet.delivery_history import LeadMagnetDeliveryHistory
from content_platform.lead_magnet.dm_template import (
    DMTemplateRenderer,
    InvalidPDFURLError,
    validate_direct_pdf_url,
)
from content_platform.lead_magnet import follow_gate as fg
from content_platform.lead_magnet.catalog import LeadMagnetCatalog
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
        follow_gate: bool | None = None,
        gate_state: Any | None = None,
        catalog: LeadMagnetCatalog | None = None,
    ) -> None:
        # Optional CommentKeywordPoller sharing the follow-gate state file;
        # when set, messages/messaging_postbacks webhooks advance the gate
        # instantly instead of waiting for the 15-minute conversation poll.
        self.gate_poller = gate_poller
        # FOLLOW_GATE env (default true) unless explicitly configured; the
        # gate state is the poller's private_replies.json so webhook and
        # polling runs advance one shared state machine, never two.
        self._cfg_follow_gate = follow_gate
        self._gate_state = gate_state
        self._catalog = catalog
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

    def is_follow_gate_enabled(self) -> bool:
        if "FOLLOW_GATE" in os.environ:
            return fg.follow_gate_enabled()
        if self._cfg_follow_gate is not None:
            return bool(self._cfg_follow_gate)
        if self.gate_poller is not None:
            return bool(getattr(self.gate_poller, "follow_gate", True))
        return fg.follow_gate_enabled()

    def _state(self) -> Any:
        """Shared follow-gate state (poller state > injected > default file)."""
        if self.gate_poller is not None:
            return self.gate_poller.state
        if self._gate_state is None:
            from content_platform.lead_magnet.comment_poller import StateFile

            default = (Path(__file__).resolve().parents[3]
                       / "data" / "lead_magnet" / "private_replies.json")
            self._gate_state = StateFile(
                Path(os.environ.get("FOLLOW_GATE_STATE_PATH") or default))
        return self._gate_state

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
            gate_rec = self._state().get(event.comment_id) if self.is_follow_gate_enabled() else {}
            already = (
                self.history.has_successful_delivery(event.comment_id)
                or gate_rec.get("status") in (*fg.GATE_STATUSES, fg.DELIVERED, fg.WINDOW_MISSED)
                or any(d.get("comment_id") == event.comment_id
                       and d.get("status") == fg.PENDING_ACCESS
                       for d in self.history.list_deliveries())
            )
            if already:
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
            if fmt not in ("reel", "carousel"):
                rec = self.history.record_delivery(
                    comment_id=event.comment_id,
                    instagram_media_id=event.instagram_media_id,
                    reel_content_id=item["content_id"],
                    guide_id=None,
                    pdf_url=None,
                    commenter_username=event.username,
                    status="rejected",
                    error_details=f"Media {event.instagram_media_id} is format '{fmt}', not a Reel/carousel.",
                )
                return {"status": "rejected", "reason": "unsupported_format", "delivery_id": rec["delivery_id"]}

            catalog_guide = None
            if fmt == "carousel" and not item.get("associated_pdf_url"):
                # Carousel captions offer the generic catalog guide (pipeline
                # per-Reel PDFs are Reel-only); resolve the same guide the
                # caption generator picked so webhook and poller agree.
                catalog = self._catalog or LeadMagnetCatalog.load()
                catalog_guide = catalog.for_topic(
                    str(item.get("topic") or ""), str(item.get("category") or ""))
                urls = catalog.pdf_urls(catalog_guide)
                item = {**item, "lead_magnet_enabled": True, "comment_trigger_enabled": True,
                        "associated_guide_id": catalog_guide.id,
                        "associated_pdf_url": urls[0] if urls else None}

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

            guide_title = (catalog_guide.title if catalog_guide else
                           item.get("content_title") or item.get("topic")
                           or "Data AI Mentor Study Guide")
            offer = {"keyword": catalog_guide.keyword if catalog_guide else None,
                     "id": item.get("associated_guide_id"), "title": guide_title,
                     "pages": 20 if catalog_guide else item.get("associated_pdf_pages"),
                     "url": direct_url}

            try:
                if self.is_follow_gate_enabled():
                    # Same first step as the poller: access prompt, NO PDF
                    # link, pending_access in the shared state file. Taps
                    # advance via gate_poller.handle_message_event (webhook)
                    # or the 15-min conversation poll; fallback deliver and
                    # the not-following loop live there, not duplicated here.
                    text, quick = fg.access_prompt(offer, event.comment_id)
                    resp = self.client.send_private_reply(
                        event.comment_id, text, quick_replies=quick)
                    state = self._state()
                    state.put(event.comment_id,
                              media_id=event.instagram_media_id,
                              guide=offer["id"], status=fg.PENDING_ACCESS,
                              keyword=offer["keyword"], title=guide_title,
                              pages=offer["pages"], pdf_url=direct_url,
                              recipient_id=resp.get("recipient_id"),
                              gate_started_at=datetime.now(timezone.utc).strftime(
                                  "%Y-%m-%dT%H:%M:%SZ"),
                              attempts=resp.get("attempts", 1),
                              message_id=resp.get("message_id"))
                    state.save()
                    rec = self.history.record_delivery(
                        comment_id=event.comment_id,
                        instagram_media_id=event.instagram_media_id,
                        reel_content_id=item["content_id"],
                        guide_id=item.get("associated_guide_id"),
                        pdf_url=direct_url,
                        commenter_username=event.username,
                        status=fg.PENDING_ACCESS,
                        attempts=resp.get("attempts", 1),
                        message_id=resp.get("message_id"),
                    )
                    return {"status": fg.PENDING_ACCESS, "follow_gate": True,
                            "delivery_id": rec["delivery_id"],
                            "reel_content_id": item["content_id"],
                            "guide_id": item.get("associated_guide_id"),
                            "message_id": resp.get("message_id")}
                # FOLLOW_GATE=false only: direct PDF, as before.
                dm_text = self.renderer.render(
                    guide_title=guide_title,
                    direct_pdf_url=direct_url,
                    username=event.username,
                )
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
