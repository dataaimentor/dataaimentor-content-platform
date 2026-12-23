# Instagram own + competitor intelligence

Agents: `analytics_feedback` (manager) + `topic_scout`/`opportunity_scout`
own this; briefs go to channel for @hook_agent @scriptwriter
@visual_director @analytics_feedback @topic_scout. MCP: `competitor_tool`
(watchlist/fetch_competitor/analyze_watchlist/competitor_brief/
share_competitor_brief/own_summary/public_tool_status).
Run: `python3 scripts/competitor_intel.py --share` (weekly).

## Own account (@dataaimentor) — Meta Graph primary
`guides_lesson/analytics.py` + `scripts/ingest_analytics.py`: media,
views/reach/likes/comments/shares/saved, avg watch, skip rate, merged
with publish tags (hook pattern/format/keyword). No per-Reel
follows/profile_visits in Graph — use account follower delta.
**Needed from CEO/Meta (exact):**
1. Secret `META_IG_USER_ID` = @dataaimentor IG user id.
2. Secret `META_ACCESS_TOKEN` with `instagram_manage_insights`
   (+ `instagram_basic`, `pages_read_engagement` for competitors),
   Facebook/Unified login flow (`META_LOGIN_FLOW` != instagram_login).
3. Add workflow file via GitHub UI (App cannot edit workflows):
   https://github.com/dataaimentor/dataaimentor-content-platform/new/main/.github/workflows
   daily analytics ingest + weekly competitor intel, secrets:
   https://github.com/dataaimentor/dataaimentor-content-platform/settings/secrets/actions
Until then history is empty and agents are starved — loud, not silent.
Windsor rejected (user 2026-12-24). No paid tools.

## Competitors — Meta Business Discovery (official, free)
`GET graph.facebook.com/{ver}/{our_ig_id}?fields=business_discovery.username(X){followers_count,media_count,biography,website,media.limit(25){caption,permalink,timestamp,like_count,comments_count,view_count,media_type,media_product_type}}`
Public Business/Creator accounts only; personal/age-gated return nothing.
No follower lists, demographics, stories, saves/shares/skip for rivals.
Advanced Access/App Review may be needed beyond own linked accounts.
Watchlist: `config/competitor_watchlist.json` (thepromptshub,
datawithkrishna, ultra.skills, techinseconds_daily, wdf_ai, reach.ai_,
abhi_techhub, githubprojects, frontend_champs, sanskarr.tiwari,
makstudiohq, + style refs). Metrics: followers/post efficiency,
low-posts/high-followers flag (>=700 followers, <=60 posts — the
~30-post/700-follower case), cadence/week, median views,
views/follower, engagement %, keyword-CTA rate + keywords, hook
patterns, format mix, outlier posts (>=3x median views), top by comments.

## Free fallback tools researched (OFF by default)
| Tool | Licence | Use | Limits |
|---|---|---|---|
| Instaloader | MIT | public profile/posts metadata | anonymous 401/429, cloud IPs stricter; login = account risk + ToS |
| gallery-dl | GPL-2.0 | public post metadata/media | cookies often needed, breaks on IG changes |
| yt-dlp | Unlicense | single public Reel | per-IP limits, extractor breaks |
| Apify/hosted scrapers | paid | — | rejected: paid |
Rules: never login-scrape, never bypass, rate-limit, provenance recorded,
structure/patterns only — no verbatim copying (copyright QA gate applies).
Enable detection only via `COMPETITOR_PUBLIC_FALLBACK=1` after CEO OK.
