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

Every Reel published from this repo ends its caption (and final scene) with a single
comment ask, e.g. “📘 Comment SQL and I'll DM you the free 20-page SQL for Data
Engineers PDF.” The keyword and guide are chosen by
`src/content_platform/lead_magnet/catalog.py` to match the Reel's topic.

How delivery works:

- `.github/workflows/comment_to_pdf.yml` runs **every 15 minutes** and executes
  `scripts/poll_comment_keywords.py --send`.
- The poller (`src/content_platform/lead_magnet/comment_poller.py`) lists recent
  posts, keeps those whose caption says “Comment KEYWORD”, reads their comments, and
  sends each matching commenter **one Instagram private reply** containing that
  post's 20-page PDF link (GitHub Pages first, raw file as fallback). `GUIDE`/`PDF`
  also count as asking.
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
