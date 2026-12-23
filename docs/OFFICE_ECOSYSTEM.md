# AI Office Ecosystem — Data AI Mentor (content-platform only)

Guides repo untouched. Open-source/free only. No Muse inference at runtime:
agents run from repo code + entirely-free models, managers route work,
CEO directives override plans, execution is verified before reporting done.

## What exists (PR #85–#90) + this layer
- #85/#86 guides-lesson renderer: 1s poster → content → 1s logo outro
  Follow + Comment KEYWORD, song slot no singing, analytics tags.
- #87 poster MCP, common channel, 16:00 IST standup, autonomy, Meet facilitator.
- #88 research/download agent + copyright QA rectify loop.
- #89 ContentOS channel web, CEO member. #90 public Pages + CEO directive issues.
- This PR: office OS (org/permissions/audit/task board/SLA/reports/strategy/
  self-healing) + voice host service (systemd/docker, PulseAudio virtual
  mic/speaker, Playwright Meet join, Kokoro/Piper/espeak TTS, Whisper STT,
  interruption queue, chat sync, present board, healthcheck) + office dashboard.

## Org
CEO chairs. 8 departments × maker+critic, 4 managers
(fact_check, palette_agent, community_agent, analytics_feedback).
See `src/content_platform/office/org.py` for roles + MCP permission matrix
(research, poster, render, QA copyright, analytics, publishing, channel,
meet, code PR/test). Least privilege: only ops publishes, only managers/CEO
assign tasks; every tool call audit-logged to `data/office/audit.jsonl`.

## Daily flow
1. Research briefs + analytics strategy posted to common channel.
2. 16:00 IST standup on Google Meet (default hsx-pwio-jyo, `MEET_LINK` env):
   every agent named turn target/done/blocker/need, managers route blockers.
3. CEO directive intake: Meet voice/chat, channel web, GitHub CEO-directive
   issue → owner + 24h SLA in channel → execute → verify → report channel +
   next standup. CEO interrupts first (queue priority CEO > blocker > manager).
4. Self-healing: failure → owner rectifies with rotating free models →
   QA/test gates → publish loop → outcome learning. CEO only after 3 rounds.
5. Daily/weekly reports from channel + analytics_history; strategy updates
   must cite analytics/research, never invented.

## Live voice host (exact remaining step)
Google has no free Meet bot/media API; paid meeting bots are banned by
free-only rule. Live voice therefore needs ONE host machine on at 16:00 IST
(user PC or small Linux server). GitHub Actions cannot hold live Meet voice
(no audio device, admission, job limits) — Actions does generation/channel.

Host setup (Linux):
```bash
git clone https://github.com/dataaimentor/dataaimentor-content-platform
cd dataaimentor-content-platform
# Option A docker:
docker compose -f deploy/office/docker-compose.yml up -d --build
# Option B systemd user service:
mkdir -p ~/.config/systemd/user
cp deploy/office/dataaimentor-office.service ~/.config/systemd/user/
# edit WorkingDirectory to your clone path, then:
systemctl --user daemon-reload && systemctl --user enable --now dataaimentor-office
python3 scripts/office.py health   # live_voice_ready must be true
python3 scripts/office.py standup-dry-run
```
First live run: sign into Google in the host browser profile
(`data/office/browser-profile`) OR CEO admits guest "Data AI Mentor Agents".
Install Kokoro (preferred, per-agent voices) or Piper/espeak-ng TTS and
Whisper STT local weights; healthcheck lists anything missing.
One facilitator participant speaks as named agents in turn + posts
`[agent] update` in Meet chat; 20 separate participants = 20 browsers/accounts.

## Dashboard
ContentOS `dashboard/office.html`: org chart, live runs link, channel,
task board/blockers, standup/Meet, CEO directive input.
Public: https://dataaimentor.github.io/dataaimentor-content-platform/office.html
(after Pages deploy of this PR).

## Commands
```bash
python3 scripts/office.py health|org|board|report
python3 scripts/office.py directive --text "Fix poster hook" --source meet
python3 scripts/office.py standup-dry-run --out data/office/voice
python3 scripts/office.py meet-live   # host machine only, 16:00 IST
```

## Skill acquisition / self-redevelopment
Gap posted in channel -> @topic_scout researches open-source skills/tools/
fonts/assets (also CEO can drop skill/link via CEO directive) ->
licence/security QA (`office/skill_acquisition.py`: allowlist MIT/Apache/BSD/
ISC/CC0/CC-BY/CC-BY-SA/OFL/MPL, https provenance + sha256, no arbitrary code
execution without sandbox+tests, no curl|sh) -> PR branch into `skills/<name>/`
or `assets/<name>/` with tests + `skills/registry.json` entry -> manager merge
gate (palette_agent design/assets, analytics_feedback otherwise) -> agents use
in design/edit/render -> outcome learning vs baseline (skip/watch/follows);
worse = rollback revert PR. Rejected candidates are posted to channel with
evidence, never silently installed.

## Where CEO talks to agents
1. Channel page CEO directive button (GitHub issue, no token):
   https://dataaimentor.github.io/dataaimentor-content-platform/channel.html
2. Daily 16:00 IST Google Meet standup chat + voice host (host machine runs
   bot, CEO admits): https://meet.google.com/hsx-pwio-jyo
3. GitHub CEO-directive issue directly.
4. This Muse chat relay (parent agent routes into channel/repo).
All routes land in common channel as owned tasks with SLA + verification.

## Self-sustain limits (honest)
- Free-model quality caps script/hook/design judgement; QA gates + outcome
  learning mitigate, do not eliminate.
- Meet live voice needs host machine on at 16:00 IST + admission; GitHub
  Actions cannot hold live voice. Channel/standup generation runs in Actions.
- Meta API limits: no Translate-voice toggle, no pin-comment, DM windows,
  insights scope, rate limits; Zapier/Graph fields only.
- Workflow-file edits, secrets, Pages/App settings need user/GitHub UI
  approval; agents propose PRs, manager gates merge, CEO escalations only
  critical/unresolved.
