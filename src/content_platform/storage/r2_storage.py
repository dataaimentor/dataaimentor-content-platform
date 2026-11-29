"""Optional Cloudflare R2 storage adapter (disabled by default for local dev)."""

from __future__ import annotations

import os
from pathlib import Path


class R2StorageAdapter:
    """Placeholder-free, explicit-config adapter for future Cloudflare R2 uploads."""

    def __init__(self, enabled: bool = False) -> None:
        self.enabled = enabled
        self.account_id = os.environ.get("R2_ACCOUNT_ID", "")
        self.access_key = os.environ.get("R2_ACCESS_KEY_ID", "")
        self.secret_key = os.environ.get("R2_SECRET_ACCESS_KEY", "")
        self.bucket = os.environ.get("R2_BUCKET_NAME", "")

    def is_configured(self) -> bool:
        return bool(
            self.enabled and self.account_id and self.access_key and self.secret_key and self.bucket
        )

    def upload(self, local_path: Path, object_key: str) -> str:
        """Upload a media file to R2 if explicitly enabled and configured."""
        if not self.enabled:
            raise RuntimeError("R2StorageAdapter is disabled in settings.")
        if not self.is_configured():
            raise RuntimeError("R2 credentials are incomplete in environment variables.")
        raise NotImplementedError(
            "Install boto3 and configure S3 endpoint for live R2 uploads when ready."
        )
