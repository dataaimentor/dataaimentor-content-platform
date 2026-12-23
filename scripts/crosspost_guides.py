#!/usr/bin/env python3
"""Watcher entry: dry-run unless CROSSPOST_ENABLED=true. No guides writes."""
import os, sys
sys.path.insert(0, "src")
from content_platform.crosspost.guides_crosspost import run
if __name__ == "__main__":
    dry = os.getenv("CROSSPOST_ENABLED") != "true"
    for tag, platform, res in run(dry_run=dry):
        print(tag, platform, res)
