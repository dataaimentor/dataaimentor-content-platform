# Instagram Publishing & Scheduling Guide

## 1. Provider Strategy
- **Default provider**: `meta` (official Meta Instagram Content Publishing API)
- **Optional alternative**: `zapier` (webhook delivery via `ZAPIER_PUBLISH_WEBHOOK_URL`)
- **Single-provider rule**: Exactly one provider may publish a given content item (`assert_publishing_allowed`).
- **Safety default**: `AUTO_PUBLISH=false` everywhere. AI agents cannot enable publishing.

## 2. Meta API Authentication Flows

### Option A: Unified Login (recommended for new Meta apps; `META_LOGIN_FLOW=unified_login`, default)
- **Host**: `https://graph.facebook.com/{META_API_VERSION}` (default `v27.0`)
- **Token**: Use the Business Integration System User access token generated for the app Unified Login configuration. Store the raw token in `META_ACCESS_TOKEN`; do not include a `Bearer ` prefix.
- **Account validation**: The adapter resolves `/me` as the integration system user, then calls `/me/assigned_instagram_accounts` and verifies that `META_IG_USER_ID` is among the assigned Instagram assets.
- **Required permissions**: `instagram_basic` and `instagram_content_publish`.
- **Asset requirement**: The Instagram professional account must be included in the Unified Login configuration and assigned to the integration. `META_IG_USER_ID` must be the numeric Instagram account ID, not the app ID, business ID, or username.
- **Scope**: This implementation consumes an already-generated Unified Login system-user token; it does not run the interactive browser login or authorization-code exchange.

### Option B: Instagram API with Instagram Login (`META_LOGIN_FLOW=instagram_login`)
- **Host**: `https://graph.instagram.com/{META_API_VERSION}` (default `v27.0`)
- **Account requirement**: Instagram Professional Account (Business or Creator). No Facebook Page required.
- **Required permissions**:
  - `instagram_business_basic`
  - `instagram_business_content_publish`

### Option C: Instagram Graph API with Facebook Login (`META_LOGIN_FLOW=facebook_login`)
- **Host**: `https://graph.facebook.com/{META_API_VERSION}`
- **Account requirement**: Instagram Business Account linked to a Facebook Page.
- **Required permissions**:
  - `instagram_basic`
  - `instagram_content_publish`
  - `pages_read_engagement`

### Public HTTPS Media Requirement
Meta's `/media` endpoint requires publicly accessible `https://` URLs (`video_url` / `image_url`). Configure `PUBLIC_MEDIA_BASE_URL` (or `R2_PUBLIC_BASE_URL`) pointing to your public HTTPS media bucket/CDN.

## 3. Schedule (`Asia/Kolkata`)
- **Slots**: `08:00` IST (Morning Reel) and `19:00` IST (Evening Reel), 2 Reels daily.
- **Buffer**: 7-day approved-content buffer (`14` approved upcoming posts).
- **Workflow**: `.github/workflows/scheduled_publish.yml` (concurrency-locked, gated by `vars.AUTO_PUBLISH == 'true'`).

## 4. Manual Verification & Live Test Commands

```bash
# 1. Validate Meta credentials (read-only)
PYTHONPATH=src python scripts/publish_scheduled.py --validate-meta

# 2. Check publication monitoring report & buffer
PYTHONPATH=src python scripts/publish_scheduled.py --report

# 3. Manual live-test of a single explicitly approved item (only after owner approval)
AUTO_PUBLISH=true PYTHONPATH=src python scripts/publish_scheduled.py --live-test <CONTENT_ID> --confirm-live
```

> **Note**: Carousel and Reel publishing have been verified against mocked Meta API responses. Run `--validate-meta` to verify the live Unified Login token and assigned Instagram asset before any explicitly authorized live publish test.

## 5. Comment keyword → PDF by DM (this repo's Reels)

Every Reel published from this repo opens its caption (and ends its final scene)
with a single comment ask specific to that Reel, e.g. “📘 Comment RANK and I'll DM
you the free 6-page ROW_NUMBER vs RANK vs DENSE_RANK Guide PDF.” The keyword is
derived from the Reel's topic/hook (or an LLM-suggested keyword in the script JSON)
by `src/content_platform/lead_magnet/per_reel.py`, avoiding generic catalog and
already-registered keywords. At generate time the pipeline builds that Reel's own
PDF from its script/research brief (concept, worked example, mistakes, checklist,
interview questions) at `data/lead_magnet/pdfs/reel-<keyword>.pdf` and appends
`data/lead_magnet/registry.json`; the daily workflows' `git add -A` persist step
commits both before publishing, and the DM link is the raw.githubusercontent URL
of the committed PDF (same hosting as Reel media; this repo has no Pages site).
Carousels still offer the generic catalog guide.

How delivery works:

- `.github/workflows/comment_to_pdf.yml` runs **every 15 minutes** and executes
  `scripts/poll_comment_keywords.py --send`.
- The poller (`src/content_platform/lead_magnet/comment_poller.py`) lists recent
  posts, keeps those whose caption says “Comment KEYWORD”, reads their comments, and
  sends each matching commenter **one Instagram private reply** containing that
  post's PDF link. Resolution order: (1) the per-Reel registry
  (`data/lead_magnet/registry.json`), (2) the guides-repo pattern
  `https://dataaimentor.github.io/guides/reel-<keyword>.pdf` if a HEAD check finds
  it (guides lesson Reels), (3) the generic catalog guide
  (`config/lead_magnets.json`, GitHub Pages first, raw fallback) so older posts
  offering SQL/SPARK/ROADMAP keep working. `GUIDE`/`PDF` also count as asking.
- Instagram rules honoured: one private reply per comment, only within 7 days of
  the comment, never to the account itself. Outcomes are recorded by comment ID only
  (no usernames) in `data/lead_magnet/private_replies.json`, which the workflow
  commits back to `main` — so nobody is DM'd twice.
- `config/settings.json` → `lead_magnet.comment_automation_enabled` and
  `lead_magnet_enabled` are `true`.

Required configuration (Settings → Secrets and variables → Actions):

- Secrets: `META_IG_USER_ID` (numeric Instagram account ID) and `META_ACCESS_TOKEN`
  (Unified Login system-user token). The poller fails the run with a clear error
  naming the missing secret if either is absent.
- Variable (optional): `META_PAGE_ID`.
- Kill switch: set repository variable `COMMENT_DM_ENABLED=false` to stop sending;
  scheduled runs then only read and report. Unset/`true` = sending on.
- Token permissions: in addition to publishing (`instagram_basic`,
  `instagram_content_publish`), the token needs comment read access
  (`instagram_manage_comments`, or `instagram_business_manage_comments` for
  Instagram Login) and Instagram messaging / private-reply permission for the
  account. If Meta refuses private replies, the run stops and logs the error code
  instead of retrying every comment.

Manual test:

1. From a **different** Instagram account, comment the keyword (e.g. `SQL`) on the
   latest Reel from this repo.
2. Wait up to ~15 minutes for the next scheduled run (or run the workflow manually from
   Actions → “Comment keyword -> 20-page PDF by DM” with **send** enabled).
3. Check that account's DMs for the PDF link, then check `main` for a
   `chore: record comment keyword PDF replies` commit updating
   `data/lead_magnet/private_replies.json`.

- Faster delivery (optional): change the cron in
  `.github/workflows/comment_to_pdf.yml` from `*/15 * * * *` to `*/5 * * * *`.
  Editing workflow files needs an account/app with the GitHub `workflows`
  permission, which the Muse GitHub App does not currently have.

## Audio translation (Meta AI voice translation)

Reels are produced in English with voice-only audio (`TRANSLATION_SAFE=true`
default: no music bed, no SFX) so they stay eligible for Instagram's
"Translate your voice with Meta AI". There is **no Graph API container
parameter** for this toggle (verified Dec 2026 against container options:
cover_url, share_to_feed, trial_params, is_ai_generated) — do not invent one.
To enable translations, publish/schedule from the Instagram app:
More options → Translate voice → select all languages. Scheduling ahead lets
translations be ready at go-live.
