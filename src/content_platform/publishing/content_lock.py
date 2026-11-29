"""Per-content execution locking using in-process locks and atomic OS lease files."""

from __future__ import annotations

import json
import os
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


class ContentLockError(RuntimeError):
    """Raised when a per-content execution lock cannot be acquired."""


class ContentLockManager:
    """Provides independent per-content locks so unrelated items never block each other."""

    _thread_locks_guard = threading.Lock()
    _thread_locks: dict[str, threading.Lock] = {}

    def __init__(self, locks_dir: Path, lease_ttl_seconds: float = 300.0) -> None:
        self.locks_dir = Path(locks_dir)
        self.locks_dir.mkdir(parents=True, exist_ok=True)
        self.lease_ttl_seconds = lease_ttl_seconds

    @classmethod
    def _get_thread_lock(cls, content_id: str) -> threading.Lock:
        with cls._thread_locks_guard:
            if content_id not in cls._thread_locks:
                cls._thread_locks[content_id] = threading.Lock()
            return cls._thread_locks[content_id]

    def _lock_path(self, content_id: str) -> Path:
        safe_id = "".join(c if c.isalnum() or c in "-_" else "_" for c in content_id)
        return self.locks_dir / f"{safe_id}.lock"

    @contextmanager
    def acquire(self, content_id: str) -> Iterator[str]:
        """Acquire both an in-process thread lock and an atomic O_EXCL file lease for content_id."""
        tlock = self._get_thread_lock(content_id)
        if not tlock.acquire(blocking=False):
            raise ContentLockError(f"Content '{content_id}' is already locked by another execution.")

        lock_path = self._lock_path(content_id)
        owner_token = f"lock-{uuid.uuid4().hex[:12]}"
        acquired_file = False

        try:
            now = time.time()
            # Reclaim expired stale lease if present
            if lock_path.exists():
                try:
                    existing = json.loads(lock_path.read_text(encoding="utf-8"))
                    if float(existing.get("expires_at", 0)) < now:
                        lock_path.unlink(missing_ok=True)
                except (json.JSONDecodeError, OSError, ValueError):
                    pass

            try:
                fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_RDWR)
            except FileExistsError as exc:
                raise ContentLockError(
                    f"Content '{content_id}' execution lock is held by another runner/process."
                ) from exc

            try:
                lease = {
                    "content_id": content_id,
                    "owner": owner_token,
                    "acquired_at": now,
                    "expires_at": now + self.lease_ttl_seconds,
                }
                os.write(fd, json.dumps(lease).encode("utf-8"))
                acquired_file = True
            finally:
                os.close(fd)

            yield owner_token
        finally:
            if acquired_file and lock_path.exists():
                try:
                    current = json.loads(lock_path.read_text(encoding="utf-8"))
                    if current.get("owner") == owner_token:
                        lock_path.unlink(missing_ok=True)
                except (json.JSONDecodeError, OSError):
                    pass
            tlock.release()
