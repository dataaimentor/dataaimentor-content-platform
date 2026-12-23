---
name: autonomous-company
description: Run the self-rectifying agent company without Muse inference — managers detect failures/analytics drops, assign owned tasks in the common channel, drive gated fixes (proposed→tested→pr_open→merged→verified), learn playbook weights, auto-execute and verify standup actions, and facilitate the daily 16:00 IST Meet standup as one bot speaking for the 20 agents via MCP tools.
---

# Autonomous company

The 20 agents build/rectify/develop the platform themselves. Runtime
is `src/content_platform/autonomy/` (`loop.py` + `meet_bot.py`), CLIs
`scripts/autonomy_loop.py` and `scripts/meet_facilitator.py`, full
reference `docs/AUTONOMOUS_COMPANY.md`. **Free/open-source only, no
Muse inference, no paid/prepaid models, guides repo untouched.**
Dry-run is the default in every CLI and tool; live/apply is explicit.

## Rectification loop (managers own it)

1. **Detect** — monitors scan analytics_history (median skip ≥85% ⇒
   hook failure; 0 follows from views ⇒ CTA failure; drops ⇒
   analytics), ops alerts JSONL, and open channel blockers.
2. **Assign** — one deduped, owned task per failure in the common
   agent channel (`agent_channel.AgentChannel`, JSONL fallback).
   Owner by failure class: hook→hook_agent, render→motion_agent,
   poster→visual_director, TTS→voice_agent, publish→publisher_agent,
   QA→qa_critic, PDF→pdf_agent, caption/CTA→caption_cta, model→
   analytics_feedback. Manager authors and verifies.
3. **Propose** — free-model chain first (only with a free credential
   present, never mock dressed as real), else the deterministic
   playbook fix, highest learned weight first.
4. **Gate** — `proposed → tested → pr_open → merged → verified`.
   Red tests block merge completely and feed the next proposal.
   Loop until QA/publish verification passes or max iterations.
   Default PR step is a dry proposal — no GitHub write without an
   injected `pr_fn` + operator credential. Never claim a merge or
   publish that state does not prove.
5. **Learn** — outcomes append to `data/autonomy/outcomes.jsonl`;
   playbook weights ±0.10 (clamped) in `playbook_weights.json`.
6. **Standup actions** — created + claimed automatically from the
   standup; verified next day against channel state
   (done=verified, open/claimed=failed) and reported in-channel.
   Only critical blockers (severity=critical or >24h) reach the CEO.

```bash
python scripts/autonomy_loop.py          # dry-run detect/report
python scripts/autonomy_loop.py --apply  # tasks + gated fixes
```

## Meet standup (16:00–16:30 IST daily, from 2026-12-24)

Meet: https://meet.google.com/hsx-pwio-jyo (`MEET_LINK` overrides).
CEO chairs, management agents monitor. **One bot participant**
(`Data AI Mentor Agents`) speaks as the 20 named agents in turn —
distinct Kokoro voice each — and posts `[AgentName] update: …` chat.
20 participants = 20 browsers/accounts: not feasible, never claim it.
Blocker turns jump the queue; a CEO interrupt pauses it and speaks
next. Live join is Playwright guest mode and **the host must admit
the bot**; unadmitted = nothing posted, reported honestly.

MCP tools (`meet_bot.TOOLS`, dispatch via `call_tool`):
`meet_join`, `meet_speak(agent, text)`, `meet_chat_post`,
`meet_chat_read`, `meet_listen_transcript` (local Whisper),
`meet_present` (standup board HTML/file), `meet_leave`,
`meet_events` (participant/speaker log), `meet_minutes` (extract
minutes/actions from transcript into the common channel as owned,
claimed tasks). All dry-run by default, structured results, never
raise into the transport.

```bash
python scripts/meet_facilitator.py                 # dry-run script
python scripts/meet_facilitator.py --live          # guest-join (host admits)
python scripts/meet_facilitator.py --tool meet_speak --agent hook_agent --text "Hook locked"
```

## Honesty rules

- No Kokoro/Whisper installed ⇒ TTS/STT report `unavailable`; the
  script/transcript stands. Never download weights silently, never
  call a paid API as a fallback.
- Virtual mic = PulseAudio null sink + FFmpeg (see docs); presenting
  beyond *Present now* needs a headed Chromium tab picker.
- Announce the bot by name; no recording/transcription of people
  without consent. Minutes stay in the internal channel.
- Silence is failure: every agent reports, including "fell back,
  reason X". Warn-not-block still holds — only catastrophic classes
  stop a slot.
