# Live pipeline wiring (2026-12-24 CEO directive)

Audit found poster maker/critic, research-scout briefs, copyright rectify
and analytics weights built but NOT consumed by the live guides-lesson
pipeline (fixed navy/yellow renderer poster, LLM brief only, copyright
gate never called, hook_pattern hardcoded, analytics_history 0 records).

Now `core/pipeline.py` reel branch calls
`guides_lesson/live_wiring.py` every attempt:
1. `analytics_choice(load_analytics_records)` -> hook_pattern/cover_style
   from Meta Graph weights, killed patterns excluded; empty history =
   loud deterministic default (no fake weights).
2. `research_match(channel_briefs)` + `enrich_brief`: cited scout
   findings/angles enrich the brief script/hook/design consume.
3. `choose_poster`: poster maker/critic loop picks the actual 1s cover
   (`poster_path` in renderer = poster frames + cover.jpg); its unique
   palette (contrast >=4.5) drives content + outro colours.
4. `copyright_preflight`: rectify loop before render/publish, rectified
   script used for voice; unresolved escalates to CEO via channel,
   reel never killed.
5. Rendered-frame QA blockers loop back through the quality gate
   (final-attempt warn-publish unchanged, slot never empties).
6. `spec["live_wiring"]` + channel summary record poster score/palette,
   research match, analytics records/weights, copyright status.

Structure unchanged: exact 1s poster -> content -> 1s logo outro
Follow + Comment KEYWORD; 08:00 standard, 17:00 song-slot guides-lesson
no singing. Guides untouched, free/open-source, Meta Graph primary.

Blocker: analytics ingest workflow YAML cannot be pushed by the GitHub
App (docs in PR #101); add via UI so history records >0 and weights bite.
