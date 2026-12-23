#!/usr/bin/env python3
"""Office CLI: health | org | board | report | directive | standup-dry-run | meet-live"""
import argparse, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from content_platform.office import (MeetHost, ceo_intake, healthcheck, org_chart,
                                     report, standup_turns, standup_voice_dry_run, task_board)

def main() -> int:
    ap = argparse.ArgumentParser(); ap.add_argument("cmd")
    ap.add_argument("--channel", default="data/agent_channel/channel.jsonl")
    ap.add_argument("--text", default=""); ap.add_argument("--source", default="meet")
    ap.add_argument("--out", default="data/office/voice")
    a = ap.parse_args()
    if a.cmd == "health": print(json.dumps(healthcheck(), indent=2))
    elif a.cmd == "org": print(json.dumps(org_chart(), indent=2))
    elif a.cmd == "board": print(json.dumps(task_board(a.channel), indent=2))
    elif a.cmd == "report": print(report(a.channel))
    elif a.cmd == "directive": print(json.dumps(ceo_intake(a.channel, a.text, a.source), indent=2))
    elif a.cmd == "standup-dry-run":
        turns = standup_turns(a.channel)
        host = MeetHost(dry_run=True, out_dir=a.out); print(host.join())
        for t in turns: host.speak(t["agent"], t["text"], t.get("kind", "agent"))
        res = host.run_turns()
        print(json.dumps({"turns": len(res), "chat": host.chat_log[:3],
                          "voice": standup_voice_dry_run(turns, a.out)["engine"]}, indent=2))
    elif a.cmd == "meet-live":
        host = MeetHost(dry_run=False, out_dir=a.out); print(host.join())
        for t in standup_turns(a.channel): host.speak(t["agent"], t["text"], t.get("kind", "agent"))
        print(json.dumps(host.run_turns(), indent=2, default=str))
    else: ap.error(f"unknown cmd {a.cmd}")
    return 0
if __name__ == "__main__": raise SystemExit(main())
