# Guides-framework redo (2026-12-23)

User: disliked content-platform thumbnails/animations; copy guides
framework without disturbing guides. Guides repo untouched (read-only
reference). Followers flat 62 / 135 posts; analytics was not feeding
generation (empty history, static weights).

## What changed
- `guides_lesson` package is primary standard-Reel renderer:
  typed scenes (hook/code/flow/compare/scenario/stat/terminal/points/recap),
  hard char limits, 5-9 scenes, 85-140 narration words, recap last,
  cover-hook frame 0 (no 1s logo poster), 5 cover styles
  (question/negative/warning/number/versus), cover.jpg at 0.25s,
  safe zones top210/bottom360/sides64, caption band y1208-1372,
  contrast >=4.5, font floor, fail-closed (no tone/slideshow fallback).
- Hooks: concrete mistake/number/receipt; generic titles banned;
  keyword spoken in recap only (caption line 1 unchanged, small pill ok).
- Song format disabled in config/code gate: 17:00 slot renders a
  guides-lesson, no singing. `3 FIXES LOCKED` scaffolding banned.
- Analytics closed loop: `scripts/ingest_analytics.py` fetches Graph
  insights (META_IG_USER_ID/META_ACCESS_TOKEN), merges into
  `data/registry/analytics_history.json` with publish tags
  (`data/registry/publish_tags.json`: media_id -> hook/archetype/layout),
  auto-kills format/hook after 3 straight underperformers
  (skip>90 or follows=0+comments=0 at >=50 views).
- Frame QA (`guides_lesson/qa.py`): cover/hook/mid/recap frames,
  safe-zone/blank checks, volumedetect; blockers block.

## Workflow patch (App cannot edit .github/workflows)
Add `.github/workflows/analytics_ingest.yml`:

```yaml
name: Analytics Ingest (daily)
on:
  schedule: [{cron: "45 3 * * *"}]  # 09:15 IST
  workflow_dispatch: {}
permissions: {contents: write}
jobs:
  ingest:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: {python-version: "3.11"}
      - run: pip install -r requirements.txt
      - env:
          PYTHONPATH: src
          META_LOGIN_FLOW: unified_login
          META_API_VERSION: v27.0
          META_IG_USER_ID: ${{ secrets.META_IG_USER_ID }}
          META_ACCESS_TOKEN: ${{ secrets.META_ACCESS_TOKEN }}
        run: python scripts/ingest_analytics.py
      - run: |
          git config user.name dataaimentor-bot
          git config user.email dataaimentor-bot@users.noreply.github.com
          git add data/registry/analytics_history.json
          git diff --cached --quiet || git commit -m "chore: analytics ingest"
          git pull --rebase origin main && git push
```

Also disable/retire `daily_song_reels.yml` schedule in Actions UI;
code gate already converts its slot to guides-lesson (no singing).
Token needs insights scope (`instagram_manage_insights`); if missing,
ingestion fails loudly / records insights_error per media.

## Integration patch (existing files)
- `core/pipeline.py`: before render, `lesson=build_lesson(spec,brief,reel_keyword)`;
  render via `guides_lesson.renderer.render` with per-scene TTS audio from
  existing ReelRenderer synth; record `spec["guides_lesson"]=lesson.tags()`;
  QA via `guides_lesson.qa.qa_video`, blockers block. Song branch: replace
  `apply_song_mode` with same guides-lesson path + log
  `song disabled: guides-lesson slot, no singing`.
- `core/autonomous_loop.py`: `ensure_opening_cta` must NOT inject keyword
  into scene-1 narration for guides_lesson; poster duration 0 (cover-hook
  frame 0); strict QA drops keyword-first-3s spoken requirement, keeps
  recap spoken keyword.
- `publishing/meta_adapter.py`: `publish_reel(..., cover_url=None,
  thumb_offset_ms=250)` adds `cover_url` or `thumb_offset` +
  `share_to_feed=true`; queue item carries cover media URL + publish tags.
- `publishing/executor.py`: on publish, write
  `data/registry/publish_tags.json[media_id]=tags` for analytics merge.
- `reel_studio/agents.py` PerformanceAnalyst + `agents/motion_studio.py`
  AnalyticsFeedbackAgent: delegate to `guides_lesson.analytics`
  pattern_weights/archetype_scores/killed on analytics_history records.
- `generators/reel_generator.py`: remove `3 fixes. Locked.` promise scene.
