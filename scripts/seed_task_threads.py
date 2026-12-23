#!/usr/bin/env python3
"""Seed pending tasks as agent threads (idempotent) + sync Pages copy."""
import shutil, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from content_platform.agent_channel.channel import AgentChannel
from content_platform.agent_channel.threads import list_threads, seed_pending_threads

if __name__ == "__main__":
    ch = AgentChannel()
    created = seed_pending_threads(ch)
    # same-origin fallback copy deployed with Pages (dashboard/ only)
    shutil.copyfile(ch.path, "dashboard/channel.jsonl")
    print(f"created {len(created)} thread(s); total threads {len(list_threads(ch))}")
