"""Safely union JSON registry/archive state during a Git rebase conflict."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

IDENTITY_KEYS = (
    "content_id", "publication_event_id", "delivery_id", "task_id",
    "agent_execution_id", "event_id", "idempotency_key",
)


def identity(value: Any) -> str | None:
    if not isinstance(value, dict):
        return None
    for key in IDENTITY_KEYS:
        if value.get(key) is not None:
            return f"{key}:{value[key]}"
    return None


def merge_values(left: Any, right: Any) -> Any:
    if isinstance(left, dict) and isinstance(right, dict):
        merged = dict(left)
        for key, value in right.items():
            merged[key] = merge_values(merged[key], value) if key in merged else value
        return merged
    if isinstance(left, list) and isinstance(right, list):
        merged = list(left)
        positions = {identity(v): i for i, v in enumerate(merged) if identity(v)}
        fingerprints = {json.dumps(v, sort_keys=True, ensure_ascii=False) for v in merged}
        for value in right:
            key = identity(value)
            if key and key in positions:
                i = positions[key]
                merged[i] = merge_values(merged[i], value)
            else:
                fingerprint = json.dumps(value, sort_keys=True, ensure_ascii=False)
                if fingerprint not in fingerprints:
                    merged.append(value)
                    fingerprints.add(fingerprint)
                    if key:
                        positions[key] = len(merged) - 1
        return merged
    # During rebase, prefer the replayed commit's scalar for a genuine same-key edit.
    return right


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], text=True).strip()


def main() -> int:
    conflicted = [p for p in git("diff", "--name-only", "--diff-filter=U").splitlines() if p]
    if not conflicted:
        return 0
    for name in conflicted:
        path = Path(name)
        if path.suffix.lower() != ".json" or not (name.startswith("archive/") or name.startswith("data/registry/")):
            print(f"Unresolved non-state conflict: {name}", file=sys.stderr)
            return 2
        try:
            ours = json.loads(git("show", f":2:{name}"))
            theirs = json.loads(git("show", f":3:{name}"))
            merged = merge_values(ours, theirs)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(merged, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            subprocess.check_call(["git", "add", "--", name])
            print(f"Merged JSON state conflict: {name}")
        except Exception as exc:
            print(f"Could not merge {name}: {exc}", file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
