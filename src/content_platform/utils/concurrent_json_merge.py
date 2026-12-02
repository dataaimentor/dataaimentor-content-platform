"""Merge concurrently updated JSON state files during GitHub Actions rebases."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any


_ID_KEYS = ("content_id", "task_id", "event_id", "execution_id", "plan_id", "brief_id", "id", "key")


def _timestamp(value: dict[str, Any]) -> str:
    return str(value.get("updated_at") or value.get("published_at") or value.get("created_at") or "")


def _identity(value: dict[str, Any]) -> tuple[str, str] | None:
    for key in _ID_KEYS:
        if value.get(key) is not None:
            return key, str(value[key])
    return None


def merge_json_values(left: Any, right: Any, prefer: str = "right") -> Any:
    """Recursively merge JSON objects and union record arrays without dropping unique records."""
    if isinstance(left, dict) and isinstance(right, dict):
        left_ts, right_ts = _timestamp(left), _timestamp(right)
        preferred = "left" if left_ts and right_ts and left_ts > right_ts else prefer
        result: dict[str, Any] = {}
        for key in left.keys() | right.keys():
            if key in left and key in right:
                result[key] = merge_json_values(left[key], right[key], preferred)
            elif key in left:
                result[key] = left[key]
            else:
                result[key] = right[key]
        return result

    if isinstance(left, list) and isinstance(right, list):
        result = list(left)
        positions: dict[tuple[str, str], int] = {}
        for index, item in enumerate(result):
            if isinstance(item, dict):
                ident = _identity(item)
                if ident:
                    positions[ident] = index
        seen = {json.dumps(item, sort_keys=True, default=str) for item in result}
        for item in right:
            ident = _identity(item) if isinstance(item, dict) else None
            if ident and ident in positions:
                index = positions[ident]
                result[index] = merge_json_values(result[index], item, prefer)
            else:
                encoded = json.dumps(item, sort_keys=True, default=str)
                if encoded not in seen:
                    result.append(item)
                    seen.add(encoded)
                    if ident:
                        positions[ident] = len(result) - 1
        return result

    if left == right:
        return left
    return left if prefer == "left" else right


def merge_rebase_conflicts(paths: list[str]) -> None:
    """Resolve conflicted JSON files using the index stages created by a failed rebase."""
    for raw_path in paths:
        path = Path(raw_path)
        if path.suffix.lower() != ".json":
            raise RuntimeError(f"Refusing to auto-merge non-JSON conflict: {raw_path}")
        left = subprocess.check_output(["git", "show", f":2:{raw_path}"], text=True)
        right = subprocess.check_output(["git", "show", f":3:{raw_path}"], text=True)
        merged = merge_json_values(json.loads(left), json.loads(right))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(merged, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    merge_rebase_conflicts(sys.argv[1:])
