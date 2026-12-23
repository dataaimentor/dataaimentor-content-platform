#!/usr/bin/env python3
"""Daily analytics ingestion CLI (see docs/GUIDES_REDO.md workflow patch)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from content_platform.guides_lesson.analytics import (  # noqa: E402
    archetype_scores, fetch_insights, killed, merge_history, pattern_weights)


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    history = root / "data/registry/analytics_history.json"
    tags_path = root / "data/registry/publish_tags.json"
    tags = json.loads(tags_path.read_text()) if tags_path.exists() else {}
    fresh = fetch_insights()
    records = merge_history(history, fresh, tags)
    print(json.dumps({"records": len(records),
                      "killed_formats": sorted(killed(records, "format")),
                      "killed_hooks": sorted(killed(records, "hook_pattern")),
                      "pattern_weights": pattern_weights(records),
                      "archetype_scores": archetype_scores(records)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
