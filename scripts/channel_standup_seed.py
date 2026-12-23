#!/usr/bin/env python3
"""Seed daily standup turns (all agents+managers) into common channel.
Idempotent per date. Run by agent-standup workflow before Pages deploy."""
import argparse, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from content_platform.office.channel_standup import seed_standup

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--channel", default="data/agent_channel/channel.jsonl")
    ap.add_argument("--date", default="2026-12-24")
    a = ap.parse_args()
    print(json.dumps(seed_standup(a.channel, a.date), indent=2))
