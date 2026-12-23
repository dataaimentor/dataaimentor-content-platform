#!/usr/bin/env python3
"""Run the agent channel website.

  CEO_CHANNEL_TOKEN=<secret> CHANNEL_PUBLIC_READONLY=1 \
    PYTHONPATH=src python3 scripts/channel_web.py
Then open http://127.0.0.1:8765/channel.html
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from content_platform.channel_web.server import serve  # noqa: E402

if __name__ == "__main__":
    serve(os.environ.get("CHANNEL_WEB_HOST", "127.0.0.1"),
          int(os.environ.get("CHANNEL_WEB_PORT", "8765")))
