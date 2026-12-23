# Autonomous company — self-rectifying agents + Meet standup

The 20 named agents build, rectify, and develop this platform
**without Muse inference at runtime**. Managers detect failures,
assign owners in the common channel, drive gated fixes, verify, and
learn. Free/open-source only; entirely-free models only (OpenRouter
`:free`, Groq free, GitHub Models free, mock last loud — never paid,
prepaid, or Hugging Face credits). The `guides` repo is never touched.

## Pieces

| Piece | File |
|---|---|
| Autonomy loop (detect → assign → fix → gate → learn) | `src/content_platform/autonomy/loop.py` |
| Meet facilitator + MCP tools | `src/content_platform/autonomy/meet_bot.py` |
| Loop CLI (dry-run default) | `scripts/autonomy_loop.py` |
| Facilitator CLI (dry-run default) | `scripts/meet_facilitator.py` |
| Skill | `skills/autonomous-company/SKILL.md` |
| Tests | `tests/unit/test_autonomy.py` |

Sibling builds are consumed defensively: `agent_channel.AgentChannel`
(common room) and the standup generator are used when importable,
with an own append-only JSONL channel fallback otherwise;
`poster_design/` is referenced by playbook, never edited here.

## The loop

1. **Detect (managers).** The four monitors (`fact_check`,
   `palette_agent`, `community_agent`, `analytics_feedback`) scan:
   - `analytics_history` records — median skip rate ≥ 85% over the
     recent window ⇒ `hook_skip_high` (critical ≥ 92%); rising skip
     or halved follows ⇒ `analytics_drop`; 0 follows from real views
     ⇒ `follows_flat`.
   - ops alerts JSONL (`data/ops/alerts.jsonl`) — unresolved alerts,
     classified by category/text (render, TTS, publish, QA, model,
     font, disk, PDF, caption, poster…).
   - open blockers in the common agent channel.
2. **Assign.** One owned task per failure in the common channel,
   deduped by fingerprint, owner from the failure-class map
   (e.g. hook → `hook_agent`, render → `motion_agent`,
   publish → `publisher_agent`, poster → `visual_director`),
   manager as author/verifier.
3. **Propose.** The owner agent asks the existing free-model chain
   (`InferenceGateway` + per-agent rotated chain) for one concrete
   fix — only when a free credential is present and the answer is not
   mock. Otherwise the deterministic playbook fix for that class is
   used, highest learned weight first. No silent mock proposals.
4. **Gate.** `proposed → tested → pr_open → merged → verified`.
   The test command runs first; **a red suite blocks the merge step
   entirely** (`pr_fn` is never called) and its output feeds the next
   proposal. The loop repeats until verification (QA/publish flags)
   passes or `max_iterations` (default 3) runs out.
5. **Learn.** Every outcome is appended to
   `data/autonomy/outcomes.jsonl`; the playbook weight moves ±0.10
   (clamped 0.10–2.00) in `data/autonomy/playbook_weights.json`, so
   strategies that verified are preferred next time.
6. **Standup actions auto-execute.** Action items from the daily
   standup become created + claimed channel tasks; the next day they
   are verified against channel state (done ⇒ verified, still
   open/claimed ⇒ failed) and the verdict is posted to the channel.

### Honest gate limit

The default PR step performs **no GitHub write** — it records a dry
`pr_open` proposal (branch/title) and stops, because merging needs a
credential the operator supplies. A real open/merge is an injected
`pr_fn` (tests inject fakes; production wiring can inject a
`gh`-backed function). Nothing here publishes to Instagram either;
verification checks QA/publish flags from the injected verifier.

```bash
python scripts/autonomy_loop.py            # dry-run: detect + report
python scripts/autonomy_loop.py --apply    # tasks + gated fix loop
python scripts/autonomy_loop.py --apply \
  --standup data/agent_channel/standups/standup-2026-12-24.json \
  --verify-standup data/agent_channel/standups/standup-2026-12-23.json
```

## Meet facilitator

Daily standup **16:00–16:30 IST from 2026-12-24** at
https://meet.google.com/hsx-pwio-jyo (override: `MEET_LINK` env or
`--meet-link`). The CEO chairs; management agents monitor.

**One bot, twenty voices.** A single participant named
`Data AI Mentor Agents` speaks as each named agent in turn (distinct
Kokoro voice per agent) and posts `[AgentName] update: …` chat
lines. Twenty real participants would need twenty browsers and
twenty Google accounts — not feasible, and against the spirit of
Meet's guest rules. Turn-taking is a queue: blocker turns jump ahead
of normal turns; a CEO interrupt pauses the queue and speaks next.

**Dry-run is the default everywhere.** It generates the audio script
+ chat script and joins nothing. Live mode is explicit (`--live` /
`live=True`): Playwright Chromium guest-joins, sets the bot name,
keeps mic/camera off, clicks *Ask to join*, and **waits for the host
to admit it** (default 300s) before posting chat via DOM selectors
with fallbacks. If nobody admits the bot, it reports `not_admitted`
and posts nothing.

### MCP tools

`meet_bot.TOOLS` + `call_tool(name, args, session=…)` expose the
facilitator to MCP clients (the repo's Python MCP server can register
`list_tools()` directly):

| Tool | Does |
|---|---|
| `meet_join` | Join (dry-run simulated; live guest-join + host admission) |
| `meet_speak` | Speak a turn as a named agent (Kokoro voice) + chat line |
| `meet_chat_post` / `meet_chat_read` | Post/read Meet chat (session log) |
| `meet_listen_transcript` | Local Whisper STT or caption segment → transcript |
| `meet_present` | Share standup board HTML/file (live: Present now) |
| `meet_leave` | Leave + close browser |
| `meet_events` | Participant/speaker/chat event log + admission state |
| `meet_minutes` | Extract minutes/actions from transcript → agent channel |

Minutes extraction is pure parsing (`[Agent] update:`, `Action:
@owner …`, `Decision:`, `Blocker:`) — no model call, nothing
invented — and posts minutes + owned, claimed action tasks into the
common channel when `agent_channel` is importable.

### Live setup (self-hosted, open-source)

```bash
pip install playwright kokoro-onnx soundfile faster-whisper
playwright install chromium
# Kokoro local weights (free download by the operator, never auto):
export KOKORO_MODEL=/path/kokoro-v1.0.onnx
export KOKORO_VOICES=/path/voices-v1.0.bin
```

Virtual microphone (Linux/PulseAudio) so Meet hears the Kokoro WAVs:

```bash
pactl load-module module-null-sink sink_name=meet_agents \
  sink_properties=device.description=MeetAgents
pactl set-default-source meet_agents.monitor   # Chromium mic = sink monitor
ffmpeg -re -i turn.wav -f pulse -device meet_agents MeetAgents
pactl unload-module module-null-sink           # when done
```

`python scripts/meet_facilitator.py --virtual-mic` prints these.
STT is local faster-whisper (or openai-whisper) when installed;
without it, `meet_listen_transcript` reports `unavailable` honestly.
TTS likewise: no Kokoro install/weights ⇒ chat-only, script stands.

### Honest limits

- **Host admission is human.** A guest bot can sit in the lobby
  forever; that is Meet working as intended. The host admits
  `Data AI Mentor Agents`, or nothing happens.
- **Meet DOM selectors drift.** Join/chat/present use selector
  fallbacks and report the step reached; a Meet UI change can break
  live mode until selectors are updated. Dry-run is unaffected.
- **Presenting** clicks *Present now*, but Chromium's tab/file
  picker is OS-level: completing a share needs a headed browser with
  the board tab open. Headless live mode reports `present_clicked`.
- **Chat read** returns the session chat log; scraping other
  participants' live chat from the DOM is best-effort and not
  claimed.
- **Recording/consent:** the bot announces itself by name; do not
  record or transcribe people without telling them and following
  your organisation's consent policy and local law. Transcript
  minutes go to the internal agent channel only.
- **No Muse, no paid models** anywhere in this runtime. If no free
  model credential is present, fixes are deterministic playbooks —
  labelled as such, never dressed up as model output.
