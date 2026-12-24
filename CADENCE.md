# Publish cadence — @dataaimentor growth sprint

Goal: **58 → 5,000 followers by 2027-01-01**. English, open-source first.

Machine-readable plan: [`config/publish_cadence.json`](config/publish_cadence.json),
validated by `tests/unit/test_publish_cadence.py`.

> **Status: plan only, not wired.** Nothing reads `publish_cadence.json` yet, and the
> `CADENCE_*` env vars below are proposed, not implemented. Turning a slot on needs
> the workflow edits listed under [Workflow changes needed](#workflow-changes-needed),
> which the Muse GitHub App cannot make (it lacks the `workflows` permission).
> Only the 08:00 motion reel below is live today.

## Why this shape (competitor findings, 18 Dec 2026)

- **Keyword-gated asset on every post** is the #1 comment driver. Every slot here
  gates a real asset behind a per-post specific keyword; caption line 1 is the hook and line 2 is the CTA
  (`📘 Comment KEYWORD and I'll DM you the free … PDF`); hook first since 24 Dec 2026,
  save/share ask, ≤5 hashtags last.
- **Carousels = comments, reels = reach.** Morning motion reel for reach,
  evening handbook carousel for comments/saves.
- **Daily opportunity image card** and a **weekly free list + community prompt**
  are the repeatable rituals competitors run.
- **Cadence without an asset dilutes.** Extra slots stay off until their asset
  pipeline passes QA. If a slot has no QA-passed asset that day, skip it —
  a missed slot beats a bare post.

## Fixed points (do not touch)

| Time (IST) | Owner | What |
| --- | --- | --- |
| 14:30 daily | guides repo | Lesson reel |
| 19:30 daily | guides repo | Lesson reel |
| every 15 min | this repo | `comment_to_pdf.yml` poller DMs the PDF for keyword comments |

No slot in this plan starts within 90 minutes of a guides lesson, and no two
slots from this repo start within 120 minutes of each other (both enforced by test).

## Slots (all IST, Asia/Kolkata)

| Slot id | Time | Days | Format | Role | Gated asset | Keyword |
| --- | --- | --- | --- | --- | --- | --- |
| `motion_reel_morning` | 08:00 | daily | motion reel | reach | per-reel specific PDF, committed pre-publish | per-post, e.g. `SQLAGENT` |
| `song_reel_evening` | 17:00 | daily | song reel (folk/DJ/energetic/qawwali-battle rotating; versus topics = rival-persona battle rounds + verdict) | reach/shares | per-reel PDF | per-post |
| `opportunity_card_midday` | 11:30 | daily | opportunity card (image) | comments, profile visits | opportunity pack: links, eligibility, deadline, starter checklist PDF | per-post, e.g. `FREECERT` |
| `handbook_carousel_evening` | 21:30 | Mon/Wed/Fri | handbook carousel (8–20 slides) | comments, saves | handbook PDF, previewed with real pages | per-post, e.g. `SPARKBOOK` |
| `free_list_saturday` | 21:30 | Sat | free list | shares, saves | full linked list of free/open-source tools | per-week, e.g. `FREETOOLS` |
| `community_prompt_sunday` | 21:30 | Sun | community prompt | comments, replies | starter checklist/template PDF tied to the prompt | per-post, e.g. `STACK` |

Notes per slot:

- **08:00 motion reel (live).** Existing slot; motion_tutorial majority format,
  per-reel keyword + PDF, hook on caption line 1, CTA on line 2 and the end card.
- **11:30 opportunity card.** One concrete, verified, in-date opportunity per day
  (open-source project, free course/certification, dataset, tool, role). 3h clear
  of the 14:30 guides lesson. Skip the day rather than post a stale opportunity.
- **21:30 handbook carousel.** 2h after the 19:30 guides lesson and in the
  US-morning window for the English audience. Final slide is the keyword CTA.
  This deliberately replaces the paused 13:00 carousel slot, which split reach
  with the guides lessons — do not restore 13:00.
- **Saturday free list.** Weekend browsing; the post shows names + one-line
  verdicts, the keyword gates the full linked list. Fresh keyword weekly so old
  comments never receive a stale list.
- **Sunday community prompt.** One comment does both jobs —
  "Comment STACK + your current stack" — the keyword triggers the DM and the rest
  of the comment is the community answer. No second, competing comment ask.
- **Tue/Thu evenings stay empty** from this repo on purpose: guides only, no
  stacking, and a clean read on whether the evening slots help.

Daily load at full rollout: 2 posts from this repo + 2 guides lessons, plus one
21:30 post on Mon/Wed/Fri/Sat/Sun. That is the ceiling, not a floor — phases
below turn slots on one at a time.

## Env vars to enable slots

Set as GitHub Actions variables (`vars.*`) once the workflow wiring exists.
A slot may only publish with `AUTO_PUBLISH=true` inside its own enabled gate.

| Env var | Default | Status | Enables |
| --- | --- | --- | --- |
| `CADENCE_MOTION_REEL_ENABLED` | `true` | proposed | 08:00 motion reel (already live without it) |
| `CADENCE_OPPORTUNITY_CARD_ENABLED` | `false` | proposed | daily 11:30 opportunity card |
| `CADENCE_HANDBOOK_CAROUSEL_ENABLED` | `false` | proposed | Mon/Wed/Fri 21:30 handbook carousel |
| `CADENCE_FREE_LIST_ENABLED` | `false` | proposed | Saturday 21:30 free list |
| `CADENCE_COMMUNITY_PROMPT_ENABLED` | `false` | proposed | Sunday 21:30 community prompt |
| `AUTO_PUBLISH` | `false` | existing | publishing safety switch, per workflow |
| `COMMENT_DM_ENABLED` | unset = on | existing | must not be `false`, or keyword comments get no DM and every CTA breaks |
| `MOTION_TUTORIAL` | unset = growth-sprint share | existing | `1`/`0` override for motion_tutorial share in the morning reel |

## Workflow changes needed

**Not done here** — the Muse GitHub App lacks the `workflows` permission, so
`.github/workflows/` was not edited. A human (or an app with that permission)
must make these changes; cron times are UTC (IST = UTC+5:30):

| File | Change | Cron (UTC) |
| --- | --- | --- |
| `.github/workflows/daily_reels.yml` | None required (already 08:00 IST). Optional: gate on `CADENCE_MOTION_REEL_ENABLED`. | `30 2 * * *` (existing) |
| `.github/workflows/cadence_opportunity_card.yml` | **Create new**: daily opportunity card, gated on `vars.CADENCE_OPPORTUNITY_CARD_ENABLED == 'true'`. | `0 6 * * *` (= 11:30 IST) |
| `.github/workflows/daily_carousels.yml` | **Edit**: schedule is paused at 13:00 IST — replace, don't restore. New schedule Mon/Wed/Fri 21:30 IST, gated on `vars.CADENCE_HANDBOOK_CAROUSEL_ENABLED == 'true'`, handbook carousel format. | `0 16 * * 1,3,5` (= 21:30 IST) |
| `.github/workflows/cadence_weekly.yml` | **Create new**: two separately gated jobs — free list Sat, community prompt Sun, both 21:30 IST. | `0 16 * * 6`, `0 16 * * 0` |
| `.github/workflows/comment_to_pdf.yml` | None: already polls every 15 min. New asset types must resolve through the same keyword registry/catalog the poller already reads. | `*/15 * * * *` (existing) |
| `.github/workflows/daily_deep_reels.yml` | **Leave paused.** Its 19:00 IST slot landed 30 min before the 19:30 guides lesson; this plan has no 19:00 slot. | — |
| `.github/workflows/ci.yml` | None: `tests/unit/test_publish_cadence.py` is auto-discovered. | — |

Code wiring still needed alongside the workflows (not in this change): generators
for the opportunity card / handbook carousel / free list / community prompt, asset
+ keyword registration so the poller can DM them, and reading the `CADENCE_*`
gates. Until then the env vars above do nothing.

## Rollout

1. **Phase 0 — now:** `motion_reel_morning` only. Exit: publishes reliably with
   per-reel keyword + PDF and QA pass.
2. **Phase 1 — asset engines:** `opportunity_card_midday`, then
   `handbook_carousel_evening`. Enable one at a time, ≥2 days apart, after 3
   consecutive QA-passed dry runs, so metric movement is attributable.
3. **Phase 2 — weekly rituals:** `free_list_saturday`, then
   `community_prompt_sunday`, one per week, once Phase 1 slots hold
   comments/1k at or above the morning reel for a week.

## Review rules

- Primary metric: **comments per 1,000 views**; also profile visits/1k and
  saves+shares/1k (free list judged on shares/1k). Review daily during the sprint.
- Disable a slot (env var → `false`) if it trails the morning reel on its primary
  metric for 3 consecutive posts; fix the asset/hook before re-enabling.
- Never move a slot into the 90-minute buffer around 14:30/19:30 to chase a
  metric — change the format or asset first.

Song reel: `CADENCE_SONG_REEL_ENABLED`, workflow `.github/workflows/daily_song_reels.yml` (create via browser UI, cron `30 11 * * *` = 17:00 IST, `--song-reel`).
