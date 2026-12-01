"""Validate only assets created by the current run; never rewrite historical archives."""

from __future__ import annotations

import json
import sys
from pathlib import Path


def main() -> int:
    result_path = Path(sys.argv[1] if len(sys.argv) > 1 else "pipeline_result.json")
    if not result_path.is_file():
        raise SystemExit(f"Pipeline result file is missing: {result_path}")
    result = json.loads(result_path.read_text(encoding="utf-8"))
    items = result.get("items", [])
    if not items:
        raise SystemExit("Pipeline produced no content items.")
    errors: list[str] = []
    for item in items:
        content_id = item.get("content_id", "<missing-content-id>")
        archive_dir = Path(item.get("archive_dir", ""))
        if not item.get("content_id") or not archive_dir.is_dir():
            errors.append(f"{content_id}: archive directory is missing ({archive_dir}).")
            continue
        metadata = archive_dir / "metadata.json"
        if not metadata.is_file():
            errors.append(f"{content_id}: metadata.json is missing.")
            continue
        try:
            saved = json.loads(metadata.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"{content_id}: metadata.json is unreadable: {exc}")
            continue
        if saved.get("content_id") != content_id:
            errors.append(f"{content_id}: archive metadata content_id does not match.")
        fmt = item.get("format")
        expected = {"reel": ["video.mp4"], "guide": ["guide.pdf"]}.get(fmt, [])
        if fmt == "carousel":
            if not list(archive_dir.glob("slide_*.png")):
                errors.append(f"{content_id}: no archived carousel slides found.")
        else:
            for filename in expected:
                if not (archive_dir / filename).is_file():
                    errors.append(f"{content_id}: expected asset {filename} is missing.")
    if errors:
        raise SystemExit("Generated archive validation failed:\n- " + "\n- ".join(errors))
    print(f"Validated {len(items)} current-run archive item(s). Historical archive folders were not modified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
