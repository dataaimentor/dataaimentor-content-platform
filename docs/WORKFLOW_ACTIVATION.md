# Workflow activation (user-only steps) — audited 2026-12-24

Repo: `dataaimentor/dataaimentor-content-platform` only. Guides repo is
read-only/untouched. The Muse GitHub App cannot create/edit
`.github/workflows/*`, so each YAML below is pasted once via the direct
GitHub UI link. Nothing here publishes until the checklist says so:
cross-post + FB DM stay dry-run unless `CROSSPOST_ENABLED=true` **and**
the platform secrets exist.

## Audit result

Present on `main`: `ci.yml`, `comment_to_pdf.yml`, `content_generation.yml`,
`daily_carousels.yml`, `daily_deep_reels.yml`, `daily_reels.yml`,
`daily_research.yml`, `daily_song_reels.yml`, `deploy-content-os.yml`,
`youtube_publish.yml`.
Missing (paste from this doc): `guides_crosspost.yml`, `fb_comment_dm.yml`,
`analytics_ingest.yml`, `agent-standup.yml`.
Code entries already on main: `scripts/crosspost_guides.py`,
`scripts/ingest_analytics.py`, `scripts/agent_standup.py`,
`scripts/channel_standup_seed.py`; FB DM entry
`scripts/fb_comment_dm_poll.py` added with this doc.
Registry `data/crosspost/registry.json` is seeded with the proof
OPTIMIZING cross-post (FB reel 1184682484270894, Threads DhTI1sOzpNB,
keyword OPTIMIZING) so the watcher can never re-post it. Dry-run before
seeding would have re-posted OPTIMIZING plus backfilled the previous
guides Reel (MIGRATING): the watcher checks the newest 2 guides Reels.
**First live run timing:** enable after the next guides slot, or accept
one MIGRATING backfill post on FB+Threads.

## Secrets / variables (names only — never paste values in chat)

Create each at
https://github.com/dataaimentor/dataaimentor-content-platform/settings/secrets/actions/new
(list: https://github.com/dataaimentor/dataaimentor-content-platform/settings/secrets/actions)

| Name | Kind | Used by |
|---|---|---|
| `FB_PAGE_ID` | secret | crosspost, FB DM (same Page as existing `META_PAGE_ID` var) |
| `FB_PAGE_ACCESS_TOKEN` | secret | crosspost, FB DM (needs pages_manage_posts + pages_messaging) |
| `THREADS_USER_ID` | secret | crosspost |
| `THREADS_ACCESS_TOKEN` | secret | crosspost (threads_basic + threads_content_publish) |
| `META_IG_USER_ID` | secret (exists for comment_to_pdf) | analytics |
| `META_ACCESS_TOKEN` | secret (exists; needs instagram_manage_insights) | analytics |
| `CROSSPOST_ENABLED` | variable `true`/`false` — create LAST: https://github.com/dataaimentor/dataaimentor-content-platform/settings/variables/actions/new | crosspost, FB DM gate |

## 1. `.github/workflows/guides_crosspost.yml`

Create: https://github.com/dataaimentor/dataaimentor-content-platform/new/main/.github/workflows?filename=guides_crosspost.yml

```yaml
name: Guides cross-post to Facebook + Threads
on:
  schedule:
    - cron: "25 9 * * *"   # 14:55 IST, after guides 14:30 slot
    - cron: "25 14 * * *"  # 19:55 IST, after guides 19:30 slot
  workflow_dispatch: {}
permissions: {contents: write}
concurrency: {group: guides-crosspost, cancel-in-progress: false}
jobs:
  crosspost:
    runs-on: ubuntu-latest
    timeout-minutes: 15
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: {python-version: "3.11"}
      - env:
          PYTHONPATH: src
          CROSSPOST_ENABLED: ${{ vars.CROSSPOST_ENABLED }}
          FB_PAGE_ID: ${{ secrets.FB_PAGE_ID }}
          FB_PAGE_ACCESS_TOKEN: ${{ secrets.FB_PAGE_ACCESS_TOKEN }}
          THREADS_USER_ID: ${{ secrets.THREADS_USER_ID }}
          THREADS_ACCESS_TOKEN: ${{ secrets.THREADS_ACCESS_TOKEN }}
        run: python scripts/crosspost_guides.py
      - if: always()
        run: |
          git config user.name "dataaimentor-bot"
          git config user.email "dataaimentor-bot@users.noreply.github.com"
          git add data/crosspost/registry.json
          git diff --cached --quiet && exit 0
          git commit -m "chore: crosspost registry [skip ci]"
          for i in 1 2 3; do git pull --rebase origin main && git push && exit 0; sleep 5; done
          exit 1
```

## 2. `.github/workflows/fb_comment_dm.yml`

Create: https://github.com/dataaimentor/dataaimentor-content-platform/new/main/.github/workflows?filename=fb_comment_dm.yml

```yaml
name: Facebook comment keyword -> Messenger PDF
on:
  schedule: [{cron: "*/15 * * * *"}]
  workflow_dispatch: {}
permissions: {contents: write}
concurrency: {group: fb-comment-dm, cancel-in-progress: false}
jobs:
  poll:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: {python-version: "3.11"}
      - env:
          PYTHONPATH: src
          CROSSPOST_ENABLED: ${{ vars.CROSSPOST_ENABLED }}
          FB_PAGE_ID: ${{ secrets.FB_PAGE_ID }}
          FB_PAGE_ACCESS_TOKEN: ${{ secrets.FB_PAGE_ACCESS_TOKEN }}
        run: python scripts/fb_comment_dm_poll.py
      - if: always()
        run: |
          git config user.name "dataaimentor-bot"
          git config user.email "dataaimentor-bot@users.noreply.github.com"
          git add data/crosspost/fb_dm_state.json
          git diff --cached --quiet && exit 0
          git commit -m "chore: fb dm state [skip ci]"
          for i in 1 2 3; do git pull --rebase origin main && git push && exit 0; sleep 5; done
          exit 1
```

Flow: keyword comment → ONE Messenger private reply (no PDF) asking
follow @dataaimentor on Instagram/Facebook/Threads + reply
"I'm following ✅" → PDF + Gumroad line in-window. No per-user Page-follow
API exists, so re-ask once then deliver. Messaging non-role users may
need Meta App Review (`pages_messaging` Advanced Access).
**Threads has no DM API** — Threads captions drive the keyword comment
to Instagram/Facebook; never promise Threads DMs. Gumroad first comment
is auto-posted; pinning has no Meta API, pin manually in-app.

## 3. `.github/workflows/analytics_ingest.yml`

Create: https://github.com/dataaimentor/dataaimentor-content-platform/new/main/.github/workflows?filename=analytics_ingest.yml

```yaml
name: Analytics Ingest (daily)
on:
  schedule: [{cron: "45 3 * * *"}]  # 09:15 IST
  workflow_dispatch: {}
permissions: {contents: write}
concurrency: {group: analytics-ingest, cancel-in-progress: false}
jobs:
  ingest:
    runs-on: ubuntu-latest
    timeout-minutes: 15
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: {python-version: "3.11"}
      - run: pip install -r requirements.txt
      - env:
          PYTHONPATH: src
          META_LOGIN_FLOW: unified_login
          META_API_VERSION: v27.0
          META_IG_USER_ID: ${{ secrets.META_IG_USER_ID }}
          META_ACCESS_TOKEN: ${{ secrets.META_ACCESS_TOKEN }}
        run: python scripts/ingest_analytics.py
      - if: always()
        run: |
          git config user.name "dataaimentor-bot"
          git config user.email "dataaimentor-bot@users.noreply.github.com"
          git add data/registry/analytics_history.json data/agent_channel/channel.jsonl
          git diff --cached --quiet && exit 0
          git commit -m "chore: analytics ingest [skip ci]"
          for i in 1 2 3; do git pull --rebase origin main && git push && exit 0; sleep 5; done
          exit 1
```

## 4. `.github/workflows/agent-standup.yml`

Create: https://github.com/dataaimentor/dataaimentor-content-platform/new/main/.github/workflows?filename=agent-standup.yml

```yaml
name: Agent standup
on:
  schedule: [{cron: "30 10 * * *"}]  # 16:00 IST
  workflow_dispatch: {}
permissions: {contents: write}
concurrency: {group: agent-standup, cancel-in-progress: false}
jobs:
  standup:
    runs-on: ubuntu-latest
    timeout-minutes: 20
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: {python-version: "3.12"}
      - run: pip install Pillow pytest
      - env: {PYTHONPATH: src, MEET_LINK: "https://meet.google.com/hsx-pwio-jyo"}
        run: |
          python scripts/channel_standup_seed.py --date "$(date -u +%F)"
          python scripts/agent_standup.py --out data/agent_channel/standups
          python scripts/autonomy_loop.py --dry-run
          python scripts/meet_facilitator.py --dry-run
      - if: always()
        run: |
          git config user.name "dataaimentor-bot"
          git config user.email "dataaimentor-bot@users.noreply.github.com"
          git add data/agent_channel/channel.jsonl data/agent_channel/standups
          git diff --cached --quiet && exit 0
          git commit -m "standup: agent channel $(date -u +%F) [skip ci]"
          for i in 1 2 3; do git pull --rebase origin main && git push && exit 0; sleep 5; done
          exit 1
```

## Activation checklist (in order)

1. Merge the PR carrying this doc + seeded registry first (dedupe!).
2. Create secrets `FB_PAGE_ID`, `FB_PAGE_ACCESS_TOKEN`,
   `THREADS_USER_ID`, `THREADS_ACCESS_TOKEN` (link above). Do NOT set
   `CROSSPOST_ENABLED` yet.
3. Paste the 4 YAMLs via their create links, commit each to `main`.
4. Actions tab → run `Guides cross-post` + `Facebook comment keyword`
   manually (workflow_dispatch): both must log `dry-run/no-secrets` or
   `already-done` for OPTIMIZING and publish nothing. This verifies
   wiring without posting.
5. Run `Analytics Ingest` + `Agent standup` manually once; check the
   bot commits land (analytics_history/channel). Analytics failing
   loudly = token lacks `instagram_manage_insights`.
6. Only then create variable `CROSSPOST_ENABLED=true`
   (https://github.com/dataaimentor/dataaimentor-content-platform/settings/variables/actions/new).
   Mind the MIGRATING backfill timing note above.
7. Watch the first scheduled cross-post run (14:55/19:55 IST): verify
   FB + Threads posts live, registry commit landed, pin the Gumroad
   comment manually. Test FB DM with your own keyword comment.
8. Kill switch: set `CROSSPOST_ENABLED=false` (variable) — watcher and
   FB poller return to dry-run immediately.
