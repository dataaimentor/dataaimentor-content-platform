#!/usr/bin/env python3
"""Cross-post our own Instagram reels to Facebook and Threads."""
import os, sys
sys.path.insert(0, "src")
from content_platform.crosspost.own_reels import run
dry = os.getenv("CROSSPOST_ENABLED") != "true" or "--dry-run" in sys.argv
for row in run(dry_run=dry):
    print(row)
