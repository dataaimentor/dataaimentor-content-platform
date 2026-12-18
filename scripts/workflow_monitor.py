"""Ops workflow monitor CLI: poll Actions, classify, self-heal, alert.

Usage:
  GITHUB_TOKEN=... python scripts/workflow_monitor.py [--dry-run]
  OPS_REPO=owner/repo OPS_LOOKBACK_HOURS=48 python scripts/workflow_monitor.py

Exit code is always 0 unless arguments are invalid: the monitor must
never become the thing that breaks the daily pipeline (warn-not-block).
Alerts append to data/ops/alerts.jsonl. See config/ops_playbooks.json.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from content_platform.ops.monitor import monitor_from_env  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true",
                        help="Classify and decide only; no rerun/issue/alert writes")
    args = parser.parse_args()
    try:
        report = monitor_from_env(dry_run=args.dry_run)
    except Exception as exc:  # noqa: BLE001 - warn-not-block
        print(json.dumps({"warning": f"ops monitor failed: {exc}", "actions": []}))
        return 0
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
