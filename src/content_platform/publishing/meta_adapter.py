"""Meta Instagram Content Publishing adapter (Instagram, Facebook, and Unified Login)."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

from content_platform.publishing.instagram_adapter import BasePublishingAdapter
from content_platform.publishing.publishing_safety import assert_publishing_allowed
from content_platform.storage.media_url_resolver import MediaURLResolver, validate_public_https_url
from content_platform.utils.logging import get_logger, redact_secrets

logger = get_logger(__name__)

# Transport signature: (method, url, headers, form_data_dict_or_none, timeout) -> (status_code, response_dict)
HttpTransport = Callable[[str, str, dict[str, str], dict[str, Any] | None, int], tuple[int, dict[str, Any]]]

LOGIN_FLOW_HOSTS = {
    "instagram_login": "https://graph.instagram.com",
    "facebook_login": "https://graph.facebook.com",
    # Unified Login uses a Business Integration System User token on Facebook Graph.
    "unified_login": "https://graph.facebook.com",
}

RATE_LIMIT_ERROR_CODES = {4, 17, 32, 613}
AUTH_ERROR_CODES = {10, 102, 190, 200}


class MetaPublishError(RuntimeError):
    """Base error for Meta Instagram API failures."""

    def __init__(self, message: str, transient: bool = False, error_code: int | None = None) -> None:
        super().__init__(redact_secrets(message))
        self.transient = transient
        self.error_code = error_code


class MetaAuthError(MetaPublishError):
    """Raised on missing, invalid, or expired Meta access tokens."""


class MetaRateLimitError(MetaPublishError):
    """Raised when Meta Graph API rate limits are hit."""

    def __init__(self, message: str, error_code: int | None = None) -> None:
        super().__init__(message, transient=True, error_code=error_code)


class MetaMediaProcessingError(MetaPublishError):
    """Raised when container processing fails, expires, or times out."""


def default_http_transport(
    method: str,
    url: str,
    headers: dict[str, str],
    data: dict[str, Any] | None,
    timeout: int,
) -> tuple[int, dict[str, Any]]:
    """Standard-library HTTP transport using urllib.request."""
    encoded = urllib.parse.urlencode(data).encode("utf-8") if data is not None else None
    req = urllib.request.Request(url, data=encoded, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            return resp.status, body
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            body = json.loads(raw)
        except json.JSONDecodeError:
            body = {"error": {"message": raw}}
        return exc.code, body
    except (urllib.error.URLError, TimeoutError) as exc:
        raise MetaPublishError(f"Network/timeout error calling Meta API: {exc}", transient=True) from exc


class MetaPublishingAdapter(BasePublishingAdapter):
    """Real Meta Instagram Content Publishing API adapter for Business/Professional accounts."""

    def __init__(
        self,
        ig_user_id: str | None = None,
        access_token: str | None = None,
        login_flow: str | None = None,
        api_version: str | None = None,
        poll_interval_seconds: float = 5.0,
        poll_timeout_seconds: float = 180.0,
        share_to_feed: bool = True,
        media_url_resolver: MediaURLResolver | None = None,
        transport: HttpTransport | None = None,
        sleep_fn: Callable[[float], None] | None = None,
    ) -> None:
        self.ig_user_id = (ig_user_id if ig_user_id is not None else os.environ.get("META_IG_USER_ID", "")).strip()
        raw_access_token = (access_token if access_token is not None else os.environ.get("META_ACCESS_TOKEN", "")).strip()
        # GitHub secrets are sometimes pasted with an HTTP auth scheme prefix.
        # Meta expects the raw token value, not the literal "Bearer " prefix.
        if raw_access_token.lower().startswith("bearer "):
            raw_access_token = raw_access_token[7:].strip()
        self._access_token = raw_access_token
        self.login_flow = (login_flow or os.environ.get("META_LOGIN_FLOW", "unified_login")).strip().lower()
        if self.login_flow not in LOGIN_FLOW_HOSTS:
            raise ValueError(f"Unsupported META_LOGIN_FLOW '{self.login_flow}'. Must be one of {list(LOGIN_FLOW_HOSTS)}")
        self.api_version = (api_version or os.environ.get("META_API_VERSION", "v27.0")).strip()
        self.base_url = f"{LOGIN_FLOW_HOSTS[self.login_flow]}/{self.api_version}"
        self.poll_interval = poll_interval_seconds
        self.poll_timeout = poll_timeout_seconds
        self.share_to_feed = share_to_feed
        self.media_url_resolver = media_url_resolver
        self.transport = transport or default_http_transport
        self.sleep_fn = sleep_fn or time.sleep

    def _require_credentials(self) -> None:
        if not self.ig_user_id:
            raise MetaAuthError("META_IG_USER_ID is not configured.")
        if not self._access_token:
            raise MetaAuthError("META_ACCESS_TOKEN is not configured.")

    def _request(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
        timeout: int = 30,
    ) -> dict[str, Any]:
        self._require_credentials()
        url = f"{self.base_url}/{path.lstrip('/')}"
        if params:
            url = f"{url}?{urllib.parse.urlencode(params)}"
        headers = {"Authorization": f"Bearer {self._access_token}"}
        status, body = self.transport(method, url, headers, data, timeout)

        if status >= 400 or "error" in body:
            err = body.get("error", {})
            code = err.get("code")
            subcode = err.get("error_subcode")
            msg = redact_secrets(str(err.get("message", f"Meta API HTTP {status}")))
            if status == 429 or code in RATE_LIMIT_ERROR_CODES:
                raise MetaRateLimitError(f"Meta rate limit ({code}): {msg}", error_code=code)
            if status in (401, 403) or code in AUTH_ERROR_CODES:
                raise MetaAuthError(
                    f"Meta authentication/token error (code={code}, subcode={subcode}): {msg}",
                    error_code=code,
                )
            transient = status >= 500 or code in {1, 2, 9007}
            raise MetaPublishError(f"Meta API error (HTTP {status}, code={code}): {msg}", transient=transient, error_code=code)
        return body

    def validate_credentials(self) -> dict[str, Any]:
        """Validate the login and its access to the configured Instagram account."""
        if self.login_flow != "unified_login":
            resp = self._request("GET", self.ig_user_id, params={"fields": "id,username"})
            if not resp.get("id"):
                raise MetaAuthError("Credential check did not return an Instagram account ID.")
            return resp

        # Unified Login tokens represent a Business Integration System User, not an IG user.
        system_user = self._request("GET", "me", params={"fields": "id"})
        system_user_id = system_user.get("id")
        if not system_user_id:
            raise MetaAuthError("Unified Login token did not resolve to a Business Integration System User.")

        assigned = self._request("GET", "me/assigned_instagram_accounts")
        accounts = assigned.get("data") or []
        target = next((account for account in accounts if str(account.get("id", "")) == self.ig_user_id), None)
        if target is None:
            available_ids = [str(account.get("id")) for account in accounts if account.get("id")]
            raise MetaAuthError(
                "Unified Login token is valid, but META_IG_USER_ID is not among the Instagram accounts assigned "
                "to this integration. Assigned IDs: " + (", ".join(available_ids) if available_ids else "(none returned)") + ". "
                "Check the Unified Login configuration assets and instagram_basic permission."
            )
        return {"id": str(target.get("id")), "username": target.get("username"),
                "system_user_id": str(system_user_id), "login_flow": "unified_login"}

    def create_container(self, payload: dict[str, Any]) -> str:
        """Create a media container and return its creation_id."""
        resp = self._request("POST", f"{self.ig_user_id}/media", data=payload)
        creation_id = resp.get("id")
        if not creation_id:
            raise MetaPublishError("Meta /media did not return a container id.", transient=False)
        return str(creation_id)

    def get_container_status(self, creation_id: str) -> dict[str, Any]:
        """Query container processing status_code."""
        return self._request("GET", creation_id, params={"fields": "status_code,status"})

    def wait_for_container(self, creation_id: str) -> str:
        """Poll container status until FINISHED, or raise on ERROR/EXPIRED/timeout."""
        deadline = time.monotonic() + self.poll_timeout
        while True:
            status_obj = self.get_container_status(creation_id)
            code = str(status_obj.get("status_code", "")).upper()
            if code == "FINISHED":
                return code
            if code in ("ERROR", "EXPIRED"):
                raise MetaMediaProcessingError(
                    f"Container {creation_id} ended with status_code={code}: {status_obj.get('status', '')}",
                    transient=(code == "EXPIRED"),
                )
            if time.monotonic() >= deadline:
                raise MetaMediaProcessingError(
                    f"Timed out waiting for container {creation_id} (last status_code={code})",
                    transient=True,
                )
            self.sleep_fn(self.poll_interval)

    def publish_container(self, creation_id: str) -> str:
        """Publish a FINISHED container and return the published Instagram media ID."""
        resp = self._request("POST", f"{self.ig_user_id}/media_publish", data={"creation_id": creation_id})
        media_id = resp.get("id")
        if not media_id:
            raise MetaPublishError("Meta /media_publish did not return a media id.")
        return str(media_id)

    def get_publication_details(self, media_id: str) -> dict[str, Any]:
        """Retrieve permalink and timestamp for a published media object."""
        return self._request("GET", media_id, params={"fields": "id,permalink,timestamp"})

    def publish_reel(
        self,
        video_url: str,
        caption: str,
        share_to_feed: bool | None = None,
        cover_url: str | None = None,
        thumb_offset_ms: int | None = 250,
        on_container_created: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        """Execute full Reel container creation, status polling, publish, and permalink lookup."""
        clean_url = validate_public_https_url(video_url)
        stf = self.share_to_feed if share_to_feed is None else share_to_feed
        params: dict[str, Any] = {
            "media_type": "REELS",
            "video_url": clean_url,
            "caption": caption,
            "share_to_feed": "true" if stf else "false",
        }
        if cover_url:
            params["cover_url"] = validate_public_https_url(cover_url)
        elif thumb_offset_ms is not None:
            params["thumb_offset"] = str(int(thumb_offset_ms))
        creation_id = self.create_container(params)
        if on_container_created:
            on_container_created(creation_id)
        self.wait_for_container(creation_id)
        media_id = self.publish_container(creation_id)
        details = self.get_publication_details(media_id)
        return {
            "provider": "meta",
            "creation_id": creation_id,
            "instagram_media_id": media_id,
            "permalink": details.get("permalink"),
            "published_at": details.get("timestamp"),
        }

    def publish_image(
        self,
        image_url: str,
        caption: str,
        on_container_created: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        """Publish a single image post."""
        clean_url = validate_public_https_url(image_url)
        creation_id = self.create_container({"image_url": clean_url, "caption": caption})
        if on_container_created:
            on_container_created(creation_id)
        self.wait_for_container(creation_id)
        media_id = self.publish_container(creation_id)
        details = self.get_publication_details(media_id)
        return {
            "provider": "meta",
            "creation_id": creation_id,
            "instagram_media_id": media_id,
            "permalink": details.get("permalink"),
            "published_at": details.get("timestamp"),
        }

    def publish_carousel(
        self,
        image_urls: list[str],
        caption: str,
        on_container_created: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        """Publish a carousel using child containers (is_carousel_item=true) + parent CAROUSEL container."""
        if len(image_urls) < 2 or len(image_urls) > 10:
            raise ValueError(f"Carousel requires 2-10 images, got {len(image_urls)}.")

        child_ids: list[str] = []
        for url in image_urls:
            clean_url = validate_public_https_url(url)
            child_id = self.create_container({"image_url": clean_url, "is_carousel_item": "true"})
            self.wait_for_container(child_id)
            child_ids.append(child_id)

        parent_id = self.create_container(
            {
                "media_type": "CAROUSEL",
                "children": ",".join(child_ids),
                "caption": caption,
            }
        )
        if on_container_created:
            on_container_created(parent_id)
        self.wait_for_container(parent_id)
        media_id = self.publish_container(parent_id)
        details = self.get_publication_details(media_id)
        return {
            "provider": "meta",
            "creation_id": parent_id,
            "child_container_ids": child_ids,
            "instagram_media_id": media_id,
            "permalink": details.get("permalink"),
            "published_at": details.get("timestamp"),
        }

    def _resolve_urls(self, queue_item: dict[str, Any], fmt: str) -> list[str]:
        explicit_urls = queue_item.get("media_urls") or []
        if explicit_urls:
            return [validate_public_https_url(u) for u in explicit_urls]

        media_paths = queue_item.get("media_paths") or []
        if fmt == "reel":
            video_candidates = [p for p in media_paths if p.lower().endswith((".mp4", ".mov"))]
            if not video_candidates:
                raise MetaPublishError("No .mp4/.mov video found in queue_item.media_paths for reel.")
            targets = [video_candidates[0]]
        elif fmt == "carousel":
            targets = [p for p in media_paths if p.lower().endswith((".png", ".jpg", ".jpeg"))]
            if len(targets) < 2:
                raise MetaPublishError("Carousel requires at least 2 image assets.")
        else:
            targets = media_paths[:1]

        if self.media_url_resolver is None:
            return [validate_public_https_url(t) for t in targets]
        return [self.media_url_resolver.resolve(t) for t in targets]

    def publish(
        self,
        queue_item: dict[str, Any],
        auto_publish: bool = False,
        on_container_created: Callable[[str], None] | None = None,
    ) -> dict[str, Any]:
        """Publish an approved queue item via Meta Content Publishing API."""
        assert_publishing_allowed(queue_item, auto_publish_setting=auto_publish, expected_provider="meta")
        fmt = queue_item.get("format", "reel")
        caption = queue_item.get("caption", "")

        # Validate local files exist if local paths are present
        for p in queue_item.get("media_paths") or []:
            if not p.startswith("https://") and not Path(p).exists():
                raise FileNotFoundError(f"Media asset missing before publish: {p}")

        urls = self._resolve_urls(queue_item, fmt)
        if fmt == "reel":
            cover_url = queue_item.get("cover_url")
            if not cover_url:
                covers = [p for p in (queue_item.get("media_paths") or [])
                          if p.lower().endswith((".jpg", ".jpeg", ".png"))]
                if covers:
                    cover_url = (covers[0] if covers[0].startswith("https://")
                                 else self.media_url_resolver.resolve(covers[0])
                                 if self.media_url_resolver else None)
            return self.publish_reel(
                urls[0], caption, share_to_feed=True, cover_url=cover_url,
                thumb_offset_ms=int(queue_item.get("thumb_offset_ms") or 250),
                on_container_created=on_container_created)
        if fmt == "carousel":
            return self.publish_carousel(urls, caption, on_container_created=on_container_created)
        if fmt == "image":
            return self.publish_image(urls[0], caption, on_container_created=on_container_created)
        raise MetaPublishError(f"Unsupported format for Meta Instagram publishing: {fmt}")
