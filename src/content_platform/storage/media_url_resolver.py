"""Resolve local media assets to public HTTPS URLs, including public GitHub repositories."""
from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import urlparse

class MediaURLUnavailableError(RuntimeError):
    """Raised when a media asset cannot be mapped to a public HTTPS URL."""


def validate_public_https_url(url: str) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme != "https" or not parsed.netloc:
        raise MediaURLUnavailableError(f"Media URL must be a valid public https:// URL, got: {url!r}")
    if parsed.hostname in ("localhost", "127.0.0.1", "0.0.0.0"):
        raise MediaURLUnavailableError(f"Media URL cannot point to localhost/loopback: {url!r}")
    return url.strip()


def normalize_public_media_base_url(value: str) -> str:
    """Accept either a raw-media base URL or a public GitHub repository homepage URL."""
    base = value.strip().rstrip("/")
    parsed = urlparse(base)
    if parsed.hostname == "github.com":
        parts = [part for part in parsed.path.split("/") if part]
        if len(parts) >= 2:
            owner, repo = parts[0], parts[1].removesuffix(".git")
            branch = "main"
            if len(parts) >= 4 and parts[2] in ("tree", "blob"):
                branch = parts[3]
            return f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/output/storage"
    return base


class MediaURLResolver:
    """Maps local storage paths or explicit URLs to validated public HTTPS URLs."""

    def __init__(self, storage_root: Path, public_base_url: str | None = None) -> None:
        self.storage_root = Path(storage_root).resolve()
        env_base = os.environ.get("PUBLIC_MEDIA_BASE_URL") or os.environ.get("R2_PUBLIC_BASE_URL") or ""
        configured = public_base_url if public_base_url is not None else env_base
        self.public_base_url = normalize_public_media_base_url(configured) if configured else ""

    def resolve(self, path_or_url: str) -> str:
        if path_or_url.startswith(("https://", "http://")):
            return validate_public_https_url(path_or_url)
        local_path = Path(path_or_url)
        if not local_path.exists():
            raise FileNotFoundError(f"Media file does not exist: {local_path}")
        if not self.public_base_url:
            raise MediaURLUnavailableError(
                "PUBLIC_MEDIA_BASE_URL (or R2_PUBLIC_BASE_URL) is not configured. "
                "Set it to the public GitHub repository URL or a public media base URL."
            )
        validate_public_https_url(self.public_base_url)
        try:
            rel = local_path.resolve().relative_to(self.storage_root).as_posix()
        except ValueError as exc:
            raise MediaURLUnavailableError(
                f"Media file {local_path} is outside configured storage root {self.storage_root}."
            ) from exc
        return validate_public_https_url(f"{self.public_base_url}/{rel}")
