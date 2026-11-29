"""Local media storage with SHA-256 deduplication and separate metadata."""

from __future__ import annotations

import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from content_platform.core.state_manager import StateManager
from content_platform.utils.hashing import hash_file


class LocalStorage:
    """Stores media files locally and tracks content-hashed metadata."""

    METADATA_FILE = "registry/media_assets.json"

    def __init__(self, storage_dir: Path, state_manager: StateManager) -> None:
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.state = state_manager

    def store_asset(self, content_id: str, asset_role: str, source_path: Path) -> dict[str, Any]:
        """Copy asset into content-addressed local storage and record metadata."""
        src = Path(source_path)
        if not src.exists():
            raise FileNotFoundError(f"Asset not found: {src}")

        digest = hash_file(src)
        dest_dir = self.storage_dir / content_id
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest_path = dest_dir / f"{asset_role}_{digest[:10]}{src.suffix}"
        if not dest_path.exists():
            shutil.copy2(src, dest_path)

        record = {
            "content_id": content_id,
            "role": asset_role,
            "sha256": digest,
            "size_bytes": dest_path.stat().st_size,
            "path": str(dest_path),
            "stored_at": datetime.now(timezone.utc).isoformat(),
        }

        index = self.state.read_json(self.METADATA_FILE, default={"version": "1.0", "assets": []})
        assets = index.setdefault("assets", [])
        if not any(a["sha256"] == digest and a["content_id"] == content_id for a in assets):
            assets.append(record)
            self.state.write_json_atomic(self.METADATA_FILE, index)
        return record
