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
