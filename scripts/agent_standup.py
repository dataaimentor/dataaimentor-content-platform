#!/usr/bin/env python3
"""Daily 16:00 IST agent standup CLI.

Reads the agent channel (routing unowned blockers first), writes the
minutes Markdown + JSON + TTS script, and prints the paths. The Meet
link comes from --meet-link or the MEET_LINK env var; without either,
the minutes carry an honest placeholder. No paid services.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from content_platform.agent_channel import AgentChannel, generate_standup, write_minutes  # noqa: E402
from content_platform.agent_channel.channel import DEFAULT_CHANNEL_PATH  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", default=None,
                        help="standup date YYYY-MM-DD (default: today IST)")
    parser.add_argument("--channel", default=str(DEFAULT_CHANNEL_PATH),
                        help="agent channel JSONL path")
    parser.add_argument("--out", default="data/agent_channel/standups",
                        help="output directory for minutes")
    parser.add_argument("--meet-link", default=os.environ.get("MEET_LINK"),
                        help="Meet link (default: MEET_LINK env var)")
    parser.add_argument("--analytics-history", default=None,
                        help="optional analytics_history.json path")
    parser.add_argument("--ops-alerts", default=None,
                        help="optional ops alerts JSON/JSONL path")
    args = parser.parse_args(argv)

    standup = generate_standup(
        args.date,
        AgentChannel(args.channel),
        analytics_history=args.analytics_history,
        ops_alerts=args.ops_alerts,
        meet_link=args.meet_link,
    )
    paths = write_minutes(args.out, standup)
    for path in paths.values():
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
