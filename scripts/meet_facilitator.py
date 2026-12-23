#!/usr/bin/env python3
"""Meet facilitator CLI (dry-run by default).

Generates the daily 16:00-16:30 IST standup script: one facilitator
bot ("Data AI Mentor Agents") speaks as the 20 named agents in turn
(distinct Kokoro voices) and posts "[AgentName] update: ..." chat
lines. Default Meet link https://meet.google.com/hsx-pwio-jyo
(override with --meet-link or MEET_LINK).

Dry-run (default) joins nothing and speaks nothing; it prints the
script/chat lines and can write them to --out. --live guest-joins via
Playwright Chromium (host must admit the bot), posts chat, and can
speak Kokoro WAVs through a PulseAudio virtual mic. Free/open-source
only; see docs/AUTONOMOUS_COMPANY.md for setup and honest limits.

Examples:
  python scripts/meet_facilitator.py
  python scripts/meet_facilitator.py --standup data/agent_channel/standups/standup-2026-12-24.json --out /tmp/script.json
  python scripts/meet_facilitator.py --tool meet_speak --agent hook_agent --text "Hook locked"
  python scripts/meet_facilitator.py --live
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from content_platform.autonomy.meet_bot import (  # noqa: E402
    DEFAULT_MEET_LINK,
    TOOLS,
    MeetFacilitator,
    MeetSession,
    build_standup_script,
    call_tool,
    synthesize_script,
    transcribe_audio,
    virtual_mic_commands,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true",
                      help="generate script only (default)")
    mode.add_argument("--live", action="store_true",
                      help="guest-join the Meet via Playwright "
                           "(host must admit the bot)")
    parser.add_argument("--meet-link",
                        default=os.environ.get("MEET_LINK",
                                               DEFAULT_MEET_LINK))
    parser.add_argument("--standup", default=None,
                        help="standup JSON to build turns from")
    parser.add_argument("--date", default=None, help="YYYY-MM-DD")
    parser.add_argument("--out", default=None,
                        help="write the dry-run script JSON here")
    parser.add_argument("--tts-dir", default=None,
                        help="render Kokoro WAVs here if Kokoro is "
                             "installed locally (graceful otherwise)")
    parser.add_argument("--stt", default=None,
                        help="transcribe this audio file with local "
                             "Whisper (graceful if unavailable)")
    parser.add_argument("--virtual-mic", action="store_true",
                        help="print PulseAudio/FFmpeg virtual-mic commands")
    parser.add_argument("--tool", choices=sorted(TOOLS), default=None,
                        help="call one MCP tool in a fresh session")
    parser.add_argument("--agent", default=None)
    parser.add_argument("--text", default=None)
    parser.add_argument("--board-file", default=None)
    args = parser.parse_args(argv)

    if args.virtual_mic:
        for command in virtual_mic_commands("turn.wav"):
            print(" ".join(command))
        return 0
    if args.stt:
        print(json.dumps(transcribe_audio(args.stt), indent=2))
        return 0
    if args.tool:
        session = MeetSession(live=args.live, link=args.meet_link)
        tool_args: dict = {}
        if args.tool == "meet_speak":
            tool_args = {"agent": args.agent or "hook_agent",
                         "text": args.text or "Update from the standup."}
        elif args.tool == "meet_chat_post":
            tool_args = {"agent": args.agent, "text": args.text,
                         "message": None if args.agent else args.text}
        elif args.tool == "meet_present":
            tool_args = {"board_file": args.board_file,
                         "board_html": None if args.board_file
                         else "<title>Standup board</title>"}
        elif args.tool == "meet_listen_transcript":
            tool_args = {"text": args.text, "speaker": args.agent}
        if args.tool != "meet_join":
            print(json.dumps(call_tool("meet_join", {}, session=session),
                             indent=2, default=str))
        print(json.dumps(call_tool(args.tool, tool_args, session=session),
                         indent=2, default=str))
        return 0

    standup = args.standup
    facilitator = MeetFacilitator(link=args.meet_link, live=args.live)
    script = build_standup_script(standup, date=args.date,
                                  link=args.meet_link)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(
            json.dumps(script, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8")
        print(f"script written: {args.out}", file=sys.stderr)
    if args.tts_dir:
        print(json.dumps(synthesize_script(script, args.tts_dir),
                         indent=2), file=sys.stderr)
    result = facilitator.run(script, audio_dir=args.tts_dir)
    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
    if not args.live:
        print("\nDry-run: nothing joined the call. --live guest-joins "
              "(host admits 'Data AI Mentor Agents').", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
