#!/usr/bin/env python3
"""FB Messenger comment-to-DM poller entry. Dry-run unless
CROSSPOST_ENABLED=true AND FB_PAGE_ID/FB_PAGE_ACCESS_TOKEN are set.
Threads has no DM API; this never sends Threads DMs. Guides untouched."""
import os, sys
sys.path.insert(0, "src")
from content_platform.crosspost.fb_comment_dm import run
if __name__ == "__main__":
    dry = os.getenv("CROSSPOST_ENABLED") != "true"
    for row in run(dry_run=dry):
        print(row)
