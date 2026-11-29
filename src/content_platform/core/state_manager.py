"""Atomic JSON state persistence and JSON Schema validation."""

from __future__ import annotations

import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any

import jsonschema


class StateManager:
    """Thread-safe, atomic JSON file state manager with schema validation."""

    def __init__(self, data_dir: Path, schemas_dir: Path) -> None:
        self.data_dir = Path(data_dir)
        self.schemas_dir = Path(schemas_dir)
        self._lock = threading.RLock()
        self._schema_cache: dict[str, dict[str, Any]] = {}

    def load_schema(self, schema_name: str) -> dict[str, Any]:
        """Load and cache a JSON schema from schemas_dir."""
        if schema_name not in self._schema_cache:
            schema_path = self.schemas_dir / schema_name
            with schema_path.open("r", encoding="utf-8") as fh:
                self._schema_cache[schema_name] = json.load(fh)
        return self._schema_cache[schema_name]

    def validate(self, data: Any, schema_name: str) -> None:
        """Validate data against a named JSON schema, raising ValidationError on failure."""
        schema = self.load_schema(schema_name)
        jsonschema.validate(instance=data, schema=schema)

    def read_json(self, relative_path: str, default: dict[str, Any] | None = None) -> dict[str, Any]:
        """Read a JSON state file relative to data_dir."""
        target = self.data_dir / relative_path
        with self._lock:
            if not target.exists():
                return dict(default) if default is not None else {}
            with target.open("r", encoding="utf-8") as fh:
                return json.load(fh)

    def write_json_atomic(self, relative_path: str, data: dict[str, Any]) -> Path:
        """Atomically write JSON data using a same-directory temp file and os.replace."""
        target = self.data_dir / relative_path
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(data, indent=2, ensure_ascii=False) + "\n"

        with self._lock:
            fd, tmp_name = tempfile.mkstemp(
                prefix=f".{target.name}.",
                suffix=".tmp",
                dir=str(target.parent),
            )
            tmp_path = Path(tmp_name)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as tmp_fh:
                    tmp_fh.write(payload)
                    tmp_fh.flush()
                    os.fsync(tmp_fh.fileno())
                os.replace(tmp_path, target)
            except BaseException:
                if tmp_path.exists():
                    tmp_path.unlink(missing_ok=True)
                raise
        return target
