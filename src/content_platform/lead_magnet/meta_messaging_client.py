"""Official Meta Instagram Messaging API client for comment Private Replies."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any, Callable

from content_platform.utils.logging import redact_secrets

# Transport: (method, url, headers, json_body_dict, timeout) -> (status_code, response_dict)
MessagingTransport = Callable[[str, str, dict[str, str], dict[str, Any], int], tuple[int, dict[str, Any]]]

RATE_LIMIT_CODES = {4, 17, 32, 613}
AUTH_ERROR_CODES = {10, 102, 190, 200}


class MetaMessagingError(RuntimeError):
    """Base error for Meta Private Reply API failures."""

    def __init__(self, message: str, transient: bool = False, error_code: int | None = None) -> None:
        super().__init__(redact_secrets(message))
        self.transient = transient
        self.error_code = error_code


def default_messaging_transport(
    method: str,
    url: str,
    headers: dict[str, str],
    body: dict[str, Any],
    timeout: int,
) -> tuple[int, dict[str, Any]]:
    """Send JSON request using stdlib urllib.request."""
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8") if body else None,
        headers=headers,
        method=method,
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            parsed = {"error": {"message": raw}}
        return exc.code, parsed
    except (urllib.error.URLError, TimeoutError) as exc:
        raise MetaMessagingError(f"Network/timeout error calling Meta Messaging API: {exc}", transient=True) from exc


class MetaMessagingClient:
    """Sends Instagram Private Replies (comment_id -> DM) via official Meta Messaging API."""

    def __init__(
        self,
        access_token: str | None = None,
        login_flow: str | None = None,
        api_version: str | None = None,
        page_id: str | None = None,
        ig_user_id: str | None = None,
        transport: MessagingTransport | None = None,
        max_retries: int = 2,
        sleep_fn: Callable[[float], None] | None = None,
    ) -> None:
        self._access_token = (
            access_token if access_token is not None else os.environ.get("META_ACCESS_TOKEN", "")
        ).strip()
        self.login_flow = (login_flow or os.environ.get("META_LOGIN_FLOW", "instagram_login")).strip().lower()
        self.api_version = (api_version or os.environ.get("META_API_VERSION", "v21.0")).strip()
        self.page_id = (page_id if page_id is not None else os.environ.get("META_PAGE_ID", "")).strip()
        self.ig_user_id = (ig_user_id if ig_user_id is not None else os.environ.get("META_IG_USER_ID", "")).strip()
        self.transport = transport or default_messaging_transport
        self.max_retries = max_retries
        self.sleep_fn = sleep_fn or time.sleep

    def _endpoint_url(self) -> str:
        if self.login_flow == "unified_login":
            # Facebook Login for Business token: Page endpoint when a Page is configured,
            # otherwise the Instagram professional account's own messages edge.
            if self.page_id:
                return f"https://graph.facebook.com/{self.api_version}/{self.page_id}/messages"
            if not self.ig_user_id:
                raise MetaMessagingError("META_IG_USER_ID or META_PAGE_ID is required when META_LOGIN_FLOW=unified_login.")
            return f"https://graph.facebook.com/{self.api_version}/{self.ig_user_id}/messages"
        if self.login_flow == "facebook_login":
            if not self.page_id:
                raise MetaMessagingError("META_PAGE_ID is required when META_LOGIN_FLOW=facebook_login.")
            return f"https://graph.facebook.com/{self.api_version}/{self.page_id}/messages"
        return f"https://graph.instagram.com/{self.api_version}/me/messages"

    def _send(self, recipient: dict[str, Any], message_text: str,
              quick_replies: list[dict[str, str]] | None, timeout: int) -> dict[str, Any]:
        if not self._access_token:
            raise MetaMessagingError("META_ACCESS_TOKEN is not configured.")
        message: dict[str, Any] = {"text": message_text}
        if quick_replies:
            # Meta caps quick replies at 13 entries, titles at 20 characters.
            message["quick_replies"] = [
                {"content_type": "text", "title": str(q["title"])[:20], "payload": str(q["payload"])}
                for q in quick_replies[:13]
            ]
        payload = {"recipient": recipient, "message": message}
        headers = {"Content-Type": "application/json",
                   "Authorization": f"Bearer {self._access_token}"}
        last_exc: MetaMessagingError | None = None
        for attempt in range(self.max_retries + 1):
            try:
                status, body = self.transport("POST", self._endpoint_url(), headers, payload, timeout)
                if status >= 400 or "error" in body:
                    err = body.get("error", {})
                    code = err.get("code")
                    msg = redact_secrets(str(err.get("message", f"HTTP {status}")))
                    transient = status == 429 or status >= 500 or code in RATE_LIMIT_CODES
                    raise MetaMessagingError(
                        f"Meta Messaging error (HTTP {status}, code={code}): {msg}",
                        transient=transient, error_code=code)
                return {"message_id": body.get("message_id"),
                        "recipient_id": body.get("recipient_id"), "attempts": attempt + 1}
            except MetaMessagingError as exc:
                last_exc = exc
                if not exc.transient or attempt >= self.max_retries:
                    raise
                self.sleep_fn(0.5 * (attempt + 1))
        raise last_exc or MetaMessagingError("Unknown Meta Messaging failure")

    def send_message(self, recipient_id: str, message_text: str,
                     quick_replies: list[dict[str, str]] | None = None,
                     timeout: int = 20) -> dict[str, Any]:
        """Follow-up DM to an Instagram-scoped id. Only legal inside the 24-hour
        window opened by that user's last message/quick-reply tap."""
        if not recipient_id:
            raise MetaMessagingError("recipient_id is required for a follow-up message.")
        return self._send({"id": recipient_id}, message_text, quick_replies, timeout)

    def get_user_profile(self, igsid: str, timeout: int = 20) -> dict[str, Any]:
        """User Profile API. Consent-gated: only works after the user has
        messaged the account (a comment alone does not grant it)."""
        if not self._access_token:
            raise MetaMessagingError("META_ACCESS_TOKEN is not configured.")
        host = ("https://graph.instagram.com" if self.login_flow == "instagram_login"
                else "https://graph.facebook.com")
        fields = "name,username,profile_pic,follower_count,is_user_follow_business,is_business_follow_user,is_verified_user"
        url = f"{host}/{self.api_version}/{igsid}?fields={fields}"
        headers = {"Authorization": f"Bearer {self._access_token}"}
        status, body = self.transport("GET", url, headers, {}, timeout)
        if status >= 400 or "error" in body:
            err = body.get("error", {})
            raise MetaMessagingError(
                f"Meta profile error (HTTP {status}, code={err.get('code')}): "
                f"{redact_secrets(str(err.get('message', '')))}",
                transient=status == 429 or status >= 500, error_code=err.get("code"))
        return body

    def is_following(self, igsid: str) -> bool | None:
        """True/False from is_user_follow_business; None when unavailable
        (field missing or API/permission error) so callers can fall back."""
        try:
            profile = self.get_user_profile(igsid)
        except MetaMessagingError:
            return None
        value = profile.get("is_user_follow_business")
        return value if isinstance(value, bool) else None

    def send_private_reply(self, comment_id: str, message_text: str, timeout: int = 20,
                           quick_replies: list[dict[str, str]] | None = None) -> dict[str, Any]:
        """Send a Private Reply DM to the author of comment_id with transient retry handling."""
        if not self._access_token:
            raise MetaMessagingError("META_ACCESS_TOKEN is not configured.")
        if not comment_id:
            raise MetaMessagingError("comment_id is required for private reply.")

        return self._send({"comment_id": comment_id}, message_text, quick_replies, timeout)
