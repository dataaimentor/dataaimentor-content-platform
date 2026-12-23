#!/usr/bin/env python3
"""Run the private CEO-only agent channel server.

Set GITHUB_OAUTH_CLIENT_ID/SECRET, CHANNEL_SESSION_SECRET and
GITHUB_TOKEN in the environment (docs/CHANNEL_WEB.md), then:
    PYTHONPATH=src python3 scripts/channel_web.py
Open http://127.0.0.1:8765/channel.html and sign in with GitHub.
Only CHANNEL_ALLOWED_GITHUB_USERS (default: dataaimentor) can access.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from content_platform.channel_web.server import serve  # noqa: E402

if __name__ == "__main__":
    serve(os.environ.get("CHANNEL_WEB_HOST", "127.0.0.1"),
          int(os.environ.get("CHANNEL_WEB_PORT", "8765")))
