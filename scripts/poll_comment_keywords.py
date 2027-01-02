"""Send the 20-page PDF to people who commented a post's keyword (see lead_magnet/comment_poller.py)."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from content_platform.lead_magnet.comment_poller import GraphReadError, build_from_env
from content_platform.lead_magnet.datatrap import ensure_datatrap_from_env

STATE = Path(__file__).resolve().parents[1] / "data" / "lead_magnet" / "private_replies.json"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--send", action="store_true", help="Send private replies (default: dry run, read only)")
    parser.add_argument("--state", default=str(STATE))
    args = parser.parse_args()
    ensure_datatrap_from_env()  # DATATRAP backfill: register + self-host PDF in Actions
    poller = build_from_env(Path(args.state), send=args.send)
    try:
        result = poller.run(send=args.send)
    except GraphReadError as exc:
        print(f"Could not read posts or comments: {exc}", file=sys.stderr)
        print("The token needs instagram_basic and instagram_manage_comments "
              "(or instagram_business_manage_comments).", file=sys.stderr)
        return 2
    poller.state.save()
    summary = {"mode": "send" if args.send else "dry-run", **result.as_dict()}
    print(json.dumps(summary, indent=2))
    out = os.environ.get("GITHUB_STEP_SUMMARY")
    if out:
        with open(out, "a", encoding="utf-8") as fh:
            fh.write("### Comment keyword PDFs\n\n```json\n" + json.dumps(summary, indent=2) + "\n```\n")
    return 3 if result.stopped_reason.startswith("Instagram refused") else 0


if __name__ == "__main__":
    sys.exit(main())
