# Instagram Publishing & Scheduling Guide

## 1. Provider Strategy
- **Default provider**: `meta` (official Meta Instagram Content Publishing API)
- **Optional alternative**: `zapier` (webhook delivery via `ZAPIER_PUBLISH_WEBHOOK_URL`)
- **Single-provider rule**: Exactly one provider may publish a given content item (`assert_publishing_allowed`).
- **Global kill switch**: `AUTO_PUBLISH=false` disables all application automation workflows and is an unconditional runtime publishing stop.
- **Automated QA approval**: Human approval is removed. Items are approved only after deterministic, factual, media, and AI QA gates pass.

## 2. Meta API Authentication Flows

### Option A: Instagram API with Instagram Login (`META_LOGIN_FLOW=instagram_login`, default)
- **Host**: `https://graph.instagram.com/{META_API_VERSION}` (default `v27.0`)
- **Account requirement**: Instagram Professional Account (Business or Creator). No Facebook Page required.
- **Required permissions**:
  - `instagram_business_basic`
  - `instagram_business_content_publish`

### Option B: Instagram Graph API with Facebook Login (`META_LOGIN_FLOW=facebook_login`)
- **Host**: `https://graph.facebook.com/{META_API_VERSION}`
- **Account requirement**: Instagram Business Account linked to a Facebook Page.
- **Required permissions**:
  - `instagram_basic`
  - `instagram_content_publish`
  - `pages_read_engagement`

### Public HTTPS Media Requirement
Meta's `/media` endpoint requires publicly accessible `https://` URLs (`video_url` / `image_url`). Configure `PUBLIC_MEDIA_BASE_URL` (or `R2_PUBLIC_BASE_URL`) pointing to your public HTTPS media bucket/CDN.

## 3. Durable Media & State

- Configure Actions secrets `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, and `R2_BUCKET_NAME`.
- Configure repository variable `R2_PUBLIC_BASE_URL` as the public HTTPS bucket base URL and ensure anonymous read access is enabled for uploaded media (prefer a custom R2 domain).
- Generation uploads publishable media to R2 and stores its HTTPS URLs in the queue. Queue, media registry, and publication history are committed so Actions runners share state.
- Carousel slides are converted to RGB JPEG for Meta; original PNG archive images are retained.
- Missing R2 configuration blocks publishing with `blocked_storage`; local runner paths are never assumed to be publicly reachable.

## 4. Schedule (`Asia/Kolkata`)
- **Slots**: `08:00` IST (Morning Reel) and `19:00` IST (Evening Reel), 2 Reels daily.
- **Buffer**: 7-day approved-content buffer (`14` approved upcoming posts).
- **Workflow**: `.github/workflows/scheduled_publish.yml` (concurrency-locked, gated by `vars.AUTO_PUBLISH == 'true'`).

## 5. Manual Verification & Live Test Commands

```bash
# 1. Validate Meta credentials (read-only)
PYTHONPATH=src python scripts/publish_scheduled.py --validate-meta

# 2. Check publication monitoring report & buffer
PYTHONPATH=src python scripts/publish_scheduled.py --report

# 3. Manual live-test of one item that passed automated QA (only after deliberately enabling the global switch)
AUTO_PUBLISH=true PYTHONPATH=src python scripts/publish_scheduled.py --live-test <CONTENT_ID> --confirm-live
```

> **Note**: Carousel and Reel publishing have been thoroughly verified against mocked Meta API responses; live API publication remains unexecuted until you provide live credentials and explicitly authorize a `--live-test` run. Keep `AUTO_PUBLISH=false` during development and CI validation.
