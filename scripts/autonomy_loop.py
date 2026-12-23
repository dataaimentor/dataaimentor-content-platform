#!/usr/bin/env python3
"""Autonomous-company loop CLI (dry-run by default).

Managers detect failures / analytics drops from state files, assign
owned tasks in the common agent channel, drive gated fixes
(proposed -> tested -> pr_open -> merged -> verified; a red test
blocks merge), auto-execute standup action items, verify yesterday's
actions, and learn playbook weights into data/autonomy/.

Dry-run (default) only detects and reports: no channel writes, no
tests, no PR step, no GitHub write ever from this CLI (the default
PR gate is a dry proposal; real merges need an injected pr_fn with
an operator credential). Free/open-source only, no Muse inference.

Examples:
  python scripts/autonomy_loop.py
  python scripts/autonomy_loop.py --apply
  python scripts/autonomy_loop.py --apply --standup data/agent_channel/standups/standup-2026-12-24.json
  python scripts/autonomy_loop.py --apply --verify-standup <yesterday.json>
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from content_platform.autonomy.loop import (  # noqa: E402
    DEFAULT_OUTCOMES_PATH,
    DEFAULT_TEST_COMMAND,
    default_test_runner,
    open_channel,
    run_autonomy_cycle,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true",
                      help="detect and report only (default)")
    mode.add_argument("--apply", action="store_true",
                      help="create/claim tasks and run the gated fix loop")
    parser.add_argument("--channel", default=None,
                        help="agent channel JSONL (default: "
                             "data/agent_channel/channel.jsonl)")
    parser.add_argument("--analytics-history",
                        default="data/analytics_history.json",
                        help="analytics_history records (skip/follows)")
    parser.add_argument("--ops-alerts", default="data/ops/alerts.jsonl",
                        help="ops alerts JSONL")
    parser.add_argument("--standup", default=None,
                        help="standup JSON whose action items to execute")
    parser.add_argument("--verify-standup", default=None,
                        help="yesterday's standup JSON to verify actions")
    parser.add_argument("--outcomes", default=str(DEFAULT_OUTCOMES_PATH),
                        help="outcomes JSONL (learning record)")
    parser.add_argument("--max-iterations", type=int, default=3,
                        help="fix-loop iterations per failure")
    parser.add_argument("--test-command", default=DEFAULT_TEST_COMMAND,
                        help="gate test command (apply mode)")
    parser.add_argument("--no-fixes", action="store_true",
                        help="apply mode: assign tasks but skip fix loop")
    args = parser.parse_args(argv)

    dry_run = not args.apply
    channel = open_channel(args.channel)
    analytics = args.analytics_history \
        if Path(args.analytics_history).exists() else None
    alerts = args.ops_alerts if Path(args.ops_alerts).exists() else None

    def test_runner(proposal, failure=None):
        return default_test_runner(proposal, failure,
                                   command=args.test_command)

    report = run_autonomy_cycle(
        channel=channel,
        analytics_history=analytics,
        ops_alerts=alerts,
        standup=args.standup,
        verify_previous=args.verify_standup,
        test_runner=test_runner,
        max_iterations=args.max_iterations,
        outcomes_path=args.outcomes,
        dry_run=dry_run,
        run_fixes=not args.no_fixes,
    )
    print(json.dumps(report, indent=2, ensure_ascii=False, default=str))
    if dry_run:
        print("\nDry-run: nothing written. Re-run with --apply to "
              "create/claim tasks and run gated fixes.",
              file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
