"""Cloudflare R2 object storage adapter for durable, public publishing media."""

from __future__ import annotations

import mimetypes
import os
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote


class R2StorageAdapter:
    """Uploads media to an S3-compatible Cloudflare R2 bucket."""

    def __init__(self, enabled: bool = False) -> None:
        self.enabled = enabled
        self.account_id = os.environ.get("R2_ACCOUNT_ID", "").strip()
        self.access_key = os.environ.get("R2_ACCESS_KEY_ID", "").strip()
        self.secret_key = os.environ.get("R2_SECRET_ACCESS_KEY", "").strip()
        self.bucket = os.environ.get("R2_BUCKET_NAME", "").strip()
        self.public_base_url = (
            os.environ.get("R2_PUBLIC_BASE_URL")
            or os.environ.get("PUBLIC_MEDIA_BASE_URL")
            or ""
        ).strip().rstrip("/")

    def is_configured(self) -> bool:
        return bool(
            self.enabled
            and self.account_id
            and self.access_key
            and self.secret_key
            and self.bucket
            and self.public_base_url.startswith("https://")
        )

    def upload(self, local_path: Path, object_key: str) -> str:
        """Upload a file and return its public HTTPS URL."""
        if not self.enabled:
            raise RuntimeError("R2 storage is disabled in settings.")
        if not self.is_configured():
            raise RuntimeError(
                "R2 storage is enabled but credentials or R2_PUBLIC_BASE_URL are missing. "
                "Configure R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, "
                "R2_BUCKET_NAME and R2_PUBLIC_BASE_URL."
            )
        path = Path(local_path)
        if not path.is_file():
            raise FileNotFoundError(f"R2 upload source does not exist: {path}")
        try:
            import boto3
        except ImportError as exc:
            raise RuntimeError("R2 upload requires boto3; install the project requirements.") from exc

        endpoint = f"https://{self.account_id}.r2.cloudflarestorage.com"
        client = boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=self.access_key,
            aws_secret_access_key=self.secret_key,
            region_name="auto",
        )
        key = object_key.lstrip("/")
        content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        with path.open("rb") as handle:
            client.put_object(
                Bucket=self.bucket,
                Key=key,
                Body=handle,
                ContentType=content_type,
            )
        public_url = f"{self.public_base_url}/{quote(key, safe='/')}"
        # Verify anonymous public reachability before recording the URL in the queue.
        request = urllib.request.Request(public_url, method="HEAD")
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                if response.status < 200 or response.status >= 300:
                    raise RuntimeError(f"R2 media URL is not publicly reachable (HTTP {response.status}).")
        except (urllib.error.URLError, TimeoutError) as exc:
            raise RuntimeError(
                "R2 upload succeeded but the public media URL could not be verified. "
                "Check the bucket public-access/custom-domain configuration."
            ) from exc
        return public_url
