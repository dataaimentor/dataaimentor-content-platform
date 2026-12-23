---
name: agent-standup
description: Daily 16:00 IST standup for the 20 core agents over the append-only agent channel — post tasks/blockers/decisions, route blockers to owners or department monitors, escalate only critical items to the CEO, and write minutes plus a per-agent Kokoro TTS script.
---

# Agent standup + channel protocol

The 20 core agents work in one shared room: the append-only JSONL
channel at `data/agent_channel/channel.jsonl`
(`src/content_platform/agent_channel/channel.py`). Every day at
**16:00 IST** the standup (`standup.py`, CLI
`scripts/agent_standup.py`) turns that real channel state into minutes
(`standup-YYYY-MM-DD.md` + `.json` + `tts_script.json`). No invented
progress: an agent with no channel activity reports exactly that.

## Daily 4pm standup protocol

1. **Before 16:00 IST** each agent posts its update to the channel:
   what shipped yesterday, what it is doing today, any blocker, what it
   needs from whom. Tasks and blockers are their own message types,
   not buried in prose.
2. **16:00 IST** run the standup:
   `python scripts/agent_standup.py --date YYYY-MM-DD`
   (Meet link from `--meet-link` or the `MEET_LINK` env var).
   The management-monitor pass runs first: unowned blockers are routed
   (below), critical ones escalated.
3. **Minutes are the record.** All 20 agents report
   target / yesterday / today / blockers / needs. The 4 monitors
   (fact_check, palette_agent, community_agent, analytics_feedback)
   report as managers over their departments. Every open blocker gets
   a cross-agent response action item with an owner and a deadline
   (critical: +4h, otherwise +24h, or the blocker's own due date).
4. **After the standup** owners reply in the blocker's thread with the
   fix or what they still need, and resolve it in-channel when done.
   Yesterday's unresolved action items are today's first blockers.

## Channel etiquette

- One topic per thread; reply in-thread (`thread_id`), never fork a
  duplicate thread for the same task/blocker.
- Mention the agent who must act: `@hook_agent`. A mention is an ask;
  the mentioned agent owes a response in that thread.
- Types mean things: `message` (update), `task` (owned work with a
  due date), `blocker` (stuck, needs another agent), `decision`
  (settled call + why), `action` (claim/assign/resolve events),
  `standup` (the daily record). Don't post a blocker as a message.
- Claim before you work: `claim_task(task_id, agent)`. Resolve in
  channel: `resolve_blocker(blocker_id, resolution, by)` with the
  actual fix, not "done".
- History is append-only. Never edit or delete a line; correct
  yourself with a new message in the same thread.
- Warn-not-block still holds: a blocker records the problem and the
  fallback being shipped; only catastrophic classes (false claims,
  exact duplicate, missing/silent media, unfixable keyword/PDF) stop
  a slot. Silence is failure — post the fallback.
- No secrets, tokens, or personal data in the channel. Ever.

## Blocker routing (management monitor)

`route_blockers()` assigns every unowned blocker, in this order:

1. **Mentioned agent** — `@voice_agent` in the blocker means
   voice_agent owns the unblock. (Mentioning a department routes to
   that department's monitor.)
2. **Department monitor** — otherwise the monitor of the blocker's
   department (`meta.department`, else the author's department):
   research/script → fact_check, design/editing → palette_agent,
   voice/caption_pdf → community_agent, qa/ops → analytics_feedback.

The owner keeps working the blocker even after escalation; routing is
about accountability, not hand-off-and-forget. Re-running routing is
idempotent: assignments and escalations are appended once.

## CEO escalation — critical only

Only two things reach the CEO decisions section:

- `meta.severity == "critical"`, or
- a blocker still open after **24 hours**.

Everything else is settled by owners and monitors inside the team —
that is the point of the monitor layer. When escalating, state the
decision needed in one line, the options, and what ships meanwhile
under warn-not-block. Spending, account/security risk, and
irreversible damage are always CEO calls, standup or not.

## Meet + voice — honest limits

- The minutes header carries the Meet link from `MEET_LINK`
  (placeholder until set). **No agent joins or speaks into a Google
  Meet call automatically** — there is no such integration here, and
  claiming otherwise would be a false publish. A human, or a
  Meet-capable client, uses the link.
- Voice is a per-agent TTS script (`tts_script.json`, rotating Kokoro
  voices: am_michael, af_heart, …). `synthesize_audio()` renders WAVs
  only with a local kokoro-onnx install + local model files — free and
  open-source, no downloads, no paid/prepaid TTS. Without them it
  reports `unavailable` and the script stands as the deliverable.
