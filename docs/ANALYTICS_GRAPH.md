# Analytics: Meta Graph primary (Windsor NOT used)

User decision 2026-12-24: Windsor rejected/not required. Meta Graph only.
Open-source/free. Repo: `dataaimentor/dataaimentor-content-platform` only;
guides untouched.

## Status (honest, 2026-12-24)
- Code: PR #101 + follow-up (account snapshot, merge-crash fix).
- `data/registry/analytics_history.json` on main: **records: [] — NOT live yet.**
  No live record exists until the workflow below is added in the GitHub UI
  (the Muse GitHub App cannot create/edit `.github/workflows/*`) and a run
  succeeds with an insights-scoped token.
- Secret NAMES already referenced by existing workflows (values never read):
  `META_IG_USER_ID`, `META_ACCESS_TOKEN`, `META_PAGE_ID`. Whether the token
  carries insights scope is unverified until first run; ingestion fails
  loudly (all-`insights_error` raises) instead of silently writing nothing.

## What ingestion does (`scripts/ingest_analytics.py`)
- Per Reel (Graph `/{media-id}/insights`): views, reach, likes, comments,
  shares, saved→saves, total_interactions, ig_reels_avg_watch_time→
  avg_watch_ms, ig_reels_video_view_total_time→watch_total_ms,
  reels_skip_rate→skip_rate (%).
- Account level (Graph has NO per-Reel follows/profile_visits):
  `followers_count`, `media_count` from the IG user node; `profile_views`,
  `follower_count` day insights where scope allows; stored as
  `account_snapshots[]` (last 90) with `follows_delta` vs previous snapshot.
  Account-insights failure is recorded in the snapshot, not hidden.
- Merge into `data/registry/analytics_history.json` by media_id, attaching
  publish tags from `data/registry/publish_tags.json` (written at publish by
  `publishing/executor.record_publish_tags`: hook_pattern/archetype/format/
  layout/keyword/content_id). An `insights_error` refresh never wipes
  previously measured metrics.
- Channel report appended to `data/agent_channel/channel.jsonl` mentioning
  @hook_agent @visual_director @analytics_feedback with views/skip/watch/
  comments/saves/shares, killed formats/hooks, weights, account followers/
  delta/profile_views.

## Consumers (actually wired, verified in code)
- `reel_studio/agents.py` PerformanceAnalyst: `pattern_weights` +
  `killed(hook_pattern)` → `ctx.pattern_weights` (killed = 0.05), consumed
  by hook scoring. Static priors only while history is empty (noted in ctx).
- `agents/motion_studio.py` AnalyticsFeedbackAgent: `archetype_scores` +
  `killed(archetype)` (killed = -1.0) → design/archetype selection.
- `autonomy/loop.py` detect_analytics_failures + `agent_channel/standup.py`:
  skip/follows drops from analytics_history in standup/autonomy reports.
- Auto-kill rule: format/hook_pattern killed after 3 straight
  underperformers (skip_rate > 90, or follows=0 + comments=0 at views ≥ 50).

## Token scope needed
- Unified/Facebook login: `instagram_basic` + `instagram_manage_insights`.
- Instagram login: `instagram_business_basic` +
  `instagram_business_manage_insights`, set `META_LOGIN_FLOW=instagram_login`.
- Secrets page (names only):
  https://github.com/dataaimentor/dataaimentor-content-platform/settings/secrets/actions

## USER-ONLY STEP: add the daily workflow (App cannot edit workflow files)
Open https://github.com/dataaimentor/dataaimentor-content-platform/new/main/.github/workflows
name the file `analytics_ingest.yml`, paste exactly:

```yaml
name: Analytics Ingest (daily)
on:
  schedule: [{cron: "45 3 * * *"}]  # 09:15 IST
  workflow_dispatch: {}
permissions: {contents: write}
concurrency: analytics-ingest
jobs:
  ingest:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: {python-version: "3.11"}
      - env:
          PYTHONPATH: src
          META_LOGIN_FLOW: unified_login
          META_API_VERSION: v27.0
          META_IG_USER_ID: ${{ secrets.META_IG_USER_ID }}
          META_ACCESS_TOKEN: ${{ secrets.META_ACCESS_TOKEN }}
        run: python scripts/ingest_analytics.py
      - run: |
          git config user.name dataaimentor-bot
          git config user.email dataaimentor-bot@users.noreply.github.com
          git add data/registry/analytics_history.json data/agent_channel/channel.jsonl
          git diff --cached --quiet || git commit -m "chore: analytics ingest (Meta Graph)"
          git pull --rebase origin main && git push
```

Then run it once manually:
https://github.com/dataaimentor/dataaimentor-content-platform/actions/workflows/analytics_ingest.yml
Green run commits real records + channel report; red run prints the exact
Graph scope error to fix on the token. Until that first green run, analytics
is code-complete but NOT live and weights stay on static priors.
