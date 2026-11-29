"""Resolve and validate publicly accessible HTTPS media URLs for publishing."""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import urlparse


class MediaURLUnavailableError(RuntimeError):
    """Raised when a media asset cannot be mapped to a valid public HTTPS URL."""


def validate_public_https_url(url: str) -> str:
    """Ensure a media URL is a valid public HTTPS URL."""
    parsed = urlparse(url.strip())
    if parsed.scheme != "https" or not parsed.netloc:
        raise MediaURLUnavailableError(
            f"Media URL must be a valid public https:// URL, got: {url!r}"
        )
    if parsed.hostname in ("localhost", "127.0.0.1", "0.0.0.0"):
        raise MediaURLUnavailableError(
            f"Media URL cannot point to localhost/loopback for Meta API: {url!r}"
        )
    return url.strip()


class MediaURLResolver:
    """Maps local storage paths or explicit URLs to validated public HTTPS URLs."""

    def __init__(
        self,
        storage_root: Path,
        public_base_url: str | None = None,
    ) -> None:
        self.storage_root = Path(storage_root).resolve()
        env_base = os.environ.get("PUBLIC_MEDIA_BASE_URL") or os.environ.get("R2_PUBLIC_BASE_URL") or ""
        self.public_base_url = (public_base_url if public_base_url is not None else env_base).strip().rstrip("/")

    def resolve(self, path_or_url: str) -> str:
        """Return a validated https:// URL for a media asset."""
        if path_or_url.startswith("https://") or path_or_url.startswith("http://"):
            return validate_public_https_url(path_or_url)

        local_path = Path(path_or_url)
        if not local_path.exists():
            raise FileNotFoundError(f"Media file does not exist: {local_path}")

        if not self.public_base_url:
            raise MediaURLUnavailableError(
                "PUBLIC_MEDIA_BASE_URL (or R2_PUBLIC_BASE_URL) is not configured. "
                "Meta Content Publishing API requires a publicly accessible HTTPS URL."
            )

        validate_public_https_url(self.public_base_url)
        try:
            rel = local_path.resolve().relative_to(self.storage_root).as_posix()
        except ValueError:
            rel = local_path.name
        return validate_public_https_url(f"{self.public_base_url}/{rel}")
