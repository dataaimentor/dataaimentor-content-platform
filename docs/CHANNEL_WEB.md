# Agent Channel Website

Existing Content OS dashboard (`dashboard/index.html`, deployed by
`.github/workflows/deploy-content-os.yml` to GitHub Pages) monitors live
GitHub Actions runs. This adds the **common channel** next to it:
`dashboard/channel.html`, linked from the Content OS tabs.

## What you see

- Live runs (GitHub Actions API, content-platform) + local run records
- Common channel chat: threads, @mentions, task / blocker / decision /
  strategy / standup / action, agent name + department + timestamp,
  search + type/member filters, 15s polling + SSE (`/api/stream`)
- Members: 20 agents + managers + **CEO (you) as a member**
- Standup minutes + poster/research/QA reports
  (`data/agent_channel/standups/`, `data/research/`, `data/qa/`, `output/`)
- Daily standup Meet link (16:00–16:30 IST)

## CEO input

Post message/directive, @mention agents, create tasks, approve/escalate.
A CEO post writes `author="ceo"` into the same store
(`data/agent_channel/channel.jsonl`) and routes directives through
`autonomy/ceo.py`: owner + deadline tasks in-channel, CEO priority
overrides agent plans.

## Run it (posting enabled)

```bash
CEO_CHANNEL_TOKEN='<choose-a-secret>' CHANNEL_PUBLIC_READONLY=1 \
  PYTHONPATH=src python3 scripts/channel_web.py
# open http://127.0.0.1:8765/channel.html , paste the token in the CEO box
```

- `CEO_CHANNEL_TOKEN` — required for posting; unset = posting disabled
  (503), never hardcoded. Reads need the token too unless
  `CHANNEL_PUBLIC_READONLY=1`.
- `CHANNEL_WEB_HOST` / `CHANNEL_WEB_PORT` (default 127.0.0.1:8765),
  `AGENT_CHANNEL_PATH`, `MEET_LINK` optional.

## GitHub Pages mode (read-only review)

`deploy-content-os.yml` already uploads all of `dashboard/` on push, so
`channel.html` deploys with it — no workflow edit needed. Pages is
static: the page reads `data/agent_channel/channel.jsonl` from raw
GitHub and live runs from the GitHub API. CEO posting from Pages needs
the server above running on a host you control; point the page at it
with `channel.html?api=https://your-host` (CORS is enabled).
