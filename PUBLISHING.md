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
Carousels (standard and handbook) get the same treatment: a dynamic
per-post keyword decided before rendering, so the final CTA slide, caption
line 1 and the registered PDF (`data/lead_magnet/registry.json`) all carry
the identical keyword; the poller and webhook deliver that PDF behind the
same follow gate. Guides lesson Reels likewise use dynamic per-lesson
keywords with a specific PDF per lesson (guides PR #72), resolved via the
guides pattern below — no standard/catalog keyword on new posts.

How delivery works:

- `.github/workflows/comment_to_pdf.yml` runs **every 15 minutes** and executes
  `scripts/poll_comment_keywords.py --send`.
- The poller (`src/content_platform/lead_magnet/comment_poller.py`) lists recent
  posts, keeps those whose caption says “Comment KEYWORD”, reads their comments, and
  sends each matching commenter **one Instagram private reply**. With
  `FOLLOW_GATE=true` (default, `config/settings.json` → `lead_magnet.follow_gate`)
  that reply contains **no PDF link** — only a "Send me the access" quick
  reply. The tap is an inbound message, which opens Meta's 24-hour messaging
  window and grants the consent the User Profile API requires before it will
  return `is_user_follow_business` (a comment alone grants neither). The
  poller then checks the follow: following → PDF link delivered; not
  following → "Hey! It seems you're not following me yet…" with Visit
  Profile / I'm following ✅ quick replies, re-checking on every tap until
  they follow. If the profile field is unavailable (permission/app-review
  gap), it asks once, then delivers on the tap and records `fallback_used`.
  Taps are picked up by polling conversations each run (state machine:
  `pending_access` → `awaiting_follow` → `delivered` in
  `data/lead_magnet/private_replies.json`); a hosted webhook subscribed to
  `messages` + `messaging_postbacks` can advance the same state machine
  instantly via `CommentToDMHandler.process_message_webhook`.
  `FOLLOW_GATE=false` restores the direct-PDF private reply — it is the
  **only** direct path: the hosted webhook (`scripts/lead_magnet_webhook.py`,
  `CommentToDMHandler.handle_comment`) routes through the identical gate
  state machine and shared `private_replies.json` (access prompt →
  `pending_access` → tap → follow check/loop/fallback → PDF), for Reels
  and carousels alike. Note the gate
  costs one extra tap and up to ~15 min per step on the polling path, and
  the private reply lands in Requests for non-followers — that is exactly
  the audience the gate converts. Resolution order: (1) the per-Reel registry
  (`data/lead_magnet/registry.json`), (2) the guides-repo pattern
  `https://dataaimentor.github.io/guides/reel-<keyword>.pdf` if a HEAD check finds
  it (guides lesson Reels), (3) the generic catalog guide
  (`config/lead_magnets.json`, GitHub Pages first, raw fallback) so older posts
  offering SQL/SPARK/ROADMAP keep working. `GUIDE`/`PDF` also count as asking.
- Instagram rules honoured: one private reply per comment, only within 7 days of
  the comment, never to the account itself; follow-ups only after the user
  responds and within 24 hours of that response (each tap restarts the
  window); follow status is checked only after that messaging consent.
  Outcomes are recorded by comment ID plus the app-scoped recipient id Meta
  returns (no usernames) in `data/lead_magnet/private_replies.json`, which
  the workflow commits back to `main` — so nobody is DM'd twice.
- `config/settings.json` → `lead_magnet.comment_automation_enabled` and
  `lead_magnet_enabled` are `true`.

Follow-gate coverage — every publishing path (verified 19 Dec 2026):

| Path | Caption keyword (line 1) | PDF resolution | Gate |
|---|---|---|---|
| `daily_reels.yml` (standard/motion Reel) | per-Reel keyword, pipeline auto-fix | per-Reel registry | poller + webhook |
| `daily_deep_reels.yml` (deep Reel + guide) | per-Reel keyword, pipeline auto-fix | per-Reel registry / associated guide | poller + webhook |
| `daily_carousels.yml` (midday Reel or carousel) | per-post dynamic keyword (slide CTA == caption) | per-post registry PDF | poller + webhook |
| `content_generation.yml` (preview only, no publish) | same pipeline captions | same | n/a until published via queue |
| guides lesson Reels (other repo) | dynamic per-lesson keyword, caption line 1 + spoken CTA | guides pattern (specific per-lesson PDF) → catalog fallback for old posts | this repo's poller (+ webhook if hosted) |
| `youtube_publish.yml` (YouTube) | keyword/PDF line prepended to description from pipeline result | per-Reel registry PDF URL; DM via Instagram | n/a on YouTube; follow gate on Instagram |
| `comment_to_pdf.yml` (delivery) | — | registry → guides pattern → catalog | `FOLLOW_GATE` default true |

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
  account (`instagram_manage_messages` / `pages_messaging`, or
  `instagram_business_manage_messages` for Instagram Login — the same
  permission covers conversation reads, follow-up sends and the
  `is_user_follow_business` profile field; serving accounts beyond the
  app's own testers needs Meta app review for these). If Meta refuses private replies, the run stops and logs the error code
  instead of retrying every comment.

Manual test:

1. From a **different** Instagram account, comment the keyword (e.g. `SQL`) on the
   latest Reel from this repo.
2. Wait up to ~15 minutes for the next scheduled run (or run the workflow manually from
   Actions → “Comment keyword -> 20-page PDF by DM” with **send** enabled).
3. Check that account's DMs: tap "Send me the access", follow @dataaimentor
   if prompted, tap "I'm following ✅", and the PDF link arrives on a later
   run. Then check `main` for a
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
