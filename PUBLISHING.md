# Instagram Publishing Guide

## 1. Provider Strategy
- **Default provider**: `meta` (official Meta Instagram Content Publishing API)
- **Optional alternative**: `zapier` (webhook delivery via `ZAPIER_PUBLISH_WEBHOOK_URL`)
- **Single-provider rule**: Exactly one provider may publish a given content item.
- **Global kill switch**: `AUTO_PUBLISH=false` is an unconditional runtime publishing stop; generation and archiving continue.
- **Automated QA approval**: Human approval is removed. Items are publishable only after deterministic, factual, media, and AI QA gates pass and public media URLs are configured.

## 2. Direct Daily Publishing Workflows
Each daily workflow generates its own content, then publishes that same content directly after the pipeline returns a QA-approved queue item.

| Workflow | IST schedule | Published item |
|---|---:|---|
| `daily_reels.yml` | 06:00 | Standard Reel |
| `daily_carousels.yml` | 13:00 | Carousel |
| `daily_deep_reels.yml` | 17:00 | Deep explainer Reel; companion PDF is archived |

Scheduled runs publish only when `AUTO_PUBLISH=true`. Manual dispatch requires `AUTO_PUBLISH=true` and `live_publish=true`.

## 3. Meta API Authentication
Instagram Login uses `https://graph.instagram.com/{META_API_VERSION}`; Facebook Login uses `https://graph.facebook.com/{META_API_VERSION}`. Configure the corresponding Instagram permissions and professional account.

## 4. Public Media URLs (Vendor-Neutral)
Meta requires publicly accessible HTTPS media URLs.

Configure secrets `META_IG_USER_ID` and `META_ACCESS_TOKEN`. Configure `PUBLIC_MEDIA_BASE_URL` only when the chosen external origin already serves the generated media files at matching relative paths. The application does not upload files to Cloudflare R2 or any other object-storage vendor. Without a public media origin, generation and local archiving continue, but publishing is blocked safely. Carousel PNG archives remain unchanged; JPEG copies are prepared for Meta.

## 5. CLI Checks
```bash
PYTHONPATH=src python scripts/publish_scheduled.py --validate-meta
PYTHONPATH=src python scripts/publish_scheduled.py --report
AUTO_PUBLISH=true PYTHONPATH=src python scripts/publish_scheduled.py --publish-now <CONTENT_ID> --confirm-live
```
