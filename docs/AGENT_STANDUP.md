# Agent standup + poster MCP + autonomous company

Content-platform only. Guides untouched. Free/open-source only, no Muse
inference at runtime.

## Daily standup (CEO chairs)
- **When:** daily 16:00–16:30 IST from 2026-12-24.
- **Meet:** https://meet.google.com/hsx-pwio-jyo (`MEET_LINK` env overrides;
  default in `config/standup.json`).
- Every one of the 20 agents speaks a named turn: target / done / blocker /
  need. Management agents (fact_check, palette_agent, community_agent,
  analytics_feedback) monitor, route blockers, assign owners+deadlines.
- CEO speech/chat directives override agent plans:
  `autonomy/ceo.py` parses → channel task (priority=ceo) → owner executes
  via pipeline/tools → verifies → reports completion/blocker in channel +
  next standup.
- Common channel: `data/agent_channel/channel.jsonl` (append-only, threads,
  @mentions, task/blocker/decision types). MCP tools: `channel_post`,
  `channel_read`, `standup_generate`, `ceo_directive`, `autonomy_cycle`,
  `poster_tool`, `meet_tool` on `python-agent-mcp`.

## Meet facilitator bot (open-source, self-hosted)
One bot participant ("Data AI Mentor Agents") speaks as named agents in
turn (distinct Kokoro voices) and posts `[Agent] update:` chat lines.
20 separate participants would need 20 browsers/accounts — not feasible.
Live mode: Playwright Chromium guest join, host admits, virtual mic via
PulseAudio/FFmpeg, Whisper STT for CEO speech, Meet chat DOM read/post,
present standup board, interruption queue (CEO/blocker priority).
Dry-run default generates audio+chat script. See
`docs/AUTONOMOUS_COMPANY.md` for setup + honest limitations.
No paid MeetStream/MeetingBaaS.

## Poster design MCP
Tools: `render_poster` (Pillow 1080×1920, 1s poster, 5 cover styles),
`palette_contrast`, `suggest_palette`, `font_catalog` (OFL),
`icon_catalog` (Lucide/Tabler-style SVG), `thumbnail_score`, `ocr_check`
(Tesseract optional), `asset_search` (Openverse CC0/CC-BY),
`remove_background` (rembg optional), `design_poster` maker+critic loop.
Skills: `skills/poster-design`, `skills/poster-critique`;
prompts: `prompts/poster_maker.md`, `prompts/poster_critic.md`.
Structure: 1s poster → content → last 1s logo + Follow + Comment KEYWORD.

## Workflow YAML (add via GitHub UI — App cannot edit workflows)
`.github/workflows/agent-standup.yml`:
```yaml
name: Agent standup
on:
  schedule:
    - cron: "30 10 * * *"   # 16:00 IST
  workflow_dispatch:
jobs:
  standup:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: {python-version: "3.12"}
      - run: pip install Pillow pytest
      - run: PYTHONPATH=src python scripts/agent_standup.py --out data/agent_channel/standups
        env: {MEET_LINK: "https://meet.google.com/hsx-pwio-jyo"}
      - run: PYTHONPATH=src python scripts/autonomy_loop.py --dry-run
      - run: PYTHONPATH=src python scripts/meet_facilitator.py --dry-run
```

## Channel visibility + automatic daily update
- Channel UI (`dashboard/channel.html`) shows full roster: 20 agents
  (16 maker/critic + 4 top managers fact_check/palette_agent/
  community_agent/analytics_feedback) + CEO, per-agent + per-department
  message counts, department/author/type filters, latest first.
- Daily seed: `scripts/channel_standup_seed.py --date YYYY-MM-DD`
  appends every agent + manager standup turn (target/done/blocker/need)
  + management routing/decision/strategy to
  `data/agent_channel/channel.jsonl`. Idempotent per date.
- Add to `agent-standup.yml` (GitHub UI) before Pages deploy:
```yaml
      - run: PYTHONPATH=src python scripts/channel_standup_seed.py --date "$(date -u +%F)"
      - run: |
          git config user.name "dataaimentor-agents"
          git config user.email "agents@dataaimentor.local"
          git add data/agent_channel/channel.jsonl
          git diff --cached --quiet || git commit -m "standup: agent channel $(date -u +%F)"
          git push
        # needs permissions: contents: write on the workflow
```
  Pages then serves updated channel.html; UI reads raw channel.jsonl
  from main, so committed seed appears without a server.
