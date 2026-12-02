# Instagram Publishing Guide

## 1. Provider Strategy

- **Default provider**: `meta` (official Meta Instagram Content Publishing API)
- **Optional alternative**: `zapier` (webhook delivery via `ZAPIER_PUBLISH_WEBHOOK_URL`)
- **Single-provider rule**: Exactly one provider may publish a given content item.
- **Global kill switch**: `AUTO_PUBLISH=false` is an unconditional runtime publishing stop; generation and archiving continue.
- **Automated QA approval**: Human approval is removed. Items are publishable only after deterministic, factual, media, and AI QA gates pass and public media URLs are verified.

## 2. Direct Daily Publishing Workflows

Each daily workflow generates its own content, then publishes that same content directly after the pipeline returns a QA-approved queue item:

| Workflow | IST schedule | Published item |
|---|---:|---|
| `daily_reels.yml` | 06:00 | Standard Reel |
| `daily_carousels.yml` | 13:00 | Carousel |
| `daily_deep_reels.yml` | 17:00 | Deep explainer Reel; companion PDF is archived, not posted as an Instagram Reel |

There is no separate scheduled-publishing workflow or publishing time-slot queue. The existing locked, idempotent per-content executor and publication history are reused by each workflow.

Scheduled runs publish only when repository variable `AUTO_PUBLISH=true`. Manual workflow dispatch requires both `AUTO_PUBLISH=true` and the explicit `live_publish=true` input. The workflow's publish step is skipped otherwise; generation and archiving still run.

## 3. Meta API Authentication

### Instagram Login (`META_LOGIN_FLOW=instagram_login`, default)
- Host: `https://graph.instagram.com/{META_API_VERSION}`
- Account: Instagram Professional Account (Business or Creator)
- Permissions: `instagram_business_basic`, `instagram_business_content_publish`

### Facebook Login (`META_LOGIN_FLOW=facebook_login`)
- Host: `https://graph.facebook.com/{META_API_VERSION}`
- Account: Instagram Business Account linked to a Facebook Page
- Permissions: `instagram_basic`, `instagram_content_publish`, `pages_read_engagement`

## 4. Public Media URLs (Vendor-Neutral)

Meta requires publicly accessible HTTPS media URLs.

Configure Actions secrets `META_IG_USER_ID` and `META_ACCESS_TOKEN`. Configure `PUBLIC_MEDIA_BASE_URL` only when an external HTTPS origin already serves the generated media files at matching relative paths. No object-storage account or credentials are used.
- `PUBLISH_PROVIDER` — `meta` or `zapier` (defaults to `meta`)
- `META_LOGIN_FLOW` — `instagram_login` or `facebook_login`
- `META_API_VERSION` — defaults to `v27.0`

Generation and archiving use local, content-hashed storage. Without a configured public media origin, generation and archiving continue while publishing is safely blocked. Carousel PNGs are converted to RGB JPEG for Meta publishing; the PNG archive remains unchanged.

## 5. CLI Checks and Manual Live Tests

```bash
# Validate Meta credentials (read-only)
PYTHONPATH=src python scripts/publish_scheduled.py --validate-meta

# Print publication history/queue report
PYTHONPATH=src python scripts/publish_scheduled.py --report

# Publish one unscheduled, QA-approved queue item immediately
AUTO_PUBLISH=true PYTHONPATH=src python scripts/publish_scheduled.py --publish-now <CONTENT_ID> --confirm-live
```

The daily workflows call the same `--publish-now` path for the content they just generated. This path enforces the global kill switch, QA status, public media URLs, per-content locking, and idempotency. Do not manually mark failed QA content as approved.
