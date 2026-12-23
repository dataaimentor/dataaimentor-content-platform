# Analytics: Meta Graph primary (Windsor not required)

User decision 2026-12-24: Windsor not required, Meta Graph insights fine.

- Workflow: `.github/workflows/analytics_ingest.yml`, daily 09:15 IST + manual.
- Secrets (names only): `META_IG_USER_ID`, `META_ACCESS_TOKEN`.
  Token needs `instagram_manage_insights` (unified/facebook login) +
  `instagram_basic`; Instagram-login tokens need
  `instagram_business_manage_insights` and `META_LOGIN_FLOW=instagram_login`.
- Metrics per Reel: views, reach, likes, comments, shares, saved,
  total_interactions, ig_reels_avg_watch_time (ms),
  ig_reels_video_view_total_time, reels_skip_rate (% skip <=3s).
  Graph has NO per-Reel follows/profile_visits (feed/story only).
- Output: `data/registry/analytics_history.json` merged with publish tags;
  summary posted to `data/agent_channel/channel.jsonl` mentioning
  @hook_agent @visual_director @analytics_feedback.
- Agents consuming: PerformanceAnalyst pattern_weights, AnalyticsFeedback
  archetype_scores/killed, standup analytics state.
- Loud failure: missing secrets or all insights_error raises; check token scope.
- Secrets page: https://github.com/dataaimentor/dataaimentor-content-platform/settings/secrets/actions
- Workflow page: https://github.com/dataaimentor/dataaimentor-content-platform/actions/workflows/analytics_ingest.yml
