#!/usr/bin/env python3
"""CLI: copyright-check/rectify a reel metadata JSON. Never kills reel."""
import argparse, json, sys
sys.path.insert(0, "src")
from content_platform.copyright_qa.rectify import rectify_loop

p = argparse.ArgumentParser(); p.add_argument("reel_json")
p.add_argument("--channel", default=None)
a = p.parse_args()
reel = json.load(open(a.reel_json))
channel = None
if a.channel:
    from content_platform.agent_channel.channel import AgentChannel
    channel = AgentChannel(a.channel)
print(json.dumps(rectify_loop(reel, channel=channel), indent=2, default=str)[:8000])
