---
name: visual-direction
description: Real proof footage only; simulated panels banned as main visual.
---

# Visual Direction

References win with REAL visuals: screen recordings of actual tools,
real code executing, real tables transforming, cinematic single subject.

## Rules
- Main visual must be real: executed commands + real output/state
  (renderers/real_visuals.py, DuckDB/SQLite), Playwright screen-recording
  of real open-source sites/local demos, or real terminal capture.
- Simulated/fake UI panels banned as the main visual; allowed only as
  minimal labels/CTA card.
- One focal object per scene, <=12 words besides captions, negative space.
- No progress bar, no slide numbers, no checklist chrome.
- Attractive per-archetype palette; red=danger, green=success only.
- State changes synced to spoken keyword (rows drop on "truncate").
- Manim scene optional on provisioned renderer (manim/); not in daily
  Actions (pycairo compile + system libs unreliable there).

## Examples
- TRUNCATE trap: real DuckDB BEGIN/TRUNCATE/ROLLBACK, rows drop/restore,
  DROP real error on screen, keyword TRUNCATE.
- DuckDB demo: real terminal query on real CSV, output appears.

## Guides structure transfer (guides outperform CP: saves/follows, best 701v)
- Series eyebrow ("SQL TRAPS · EPISODE 1"), avatar/handle corner, bold
  white/red contrast-claim hook, flow diagram, numbered before->after
  cards, real code/terminal demo, 3 takeaways, next-episode follow hook.
- Compress guides 51s median to 30-40s (avg watch 2-4s, skip ~85%):
  hook + keyword in first 3s, one sentence per scene, English.
- Save-bait comparison frame ("SAVE THIS FRAME") + keyword first line/PDF
  for comments (guides had zero comments without keyword).

## Hard rules (AGENTS.md is source of truth)
- Safe zones: nothing important in top 12%, bottom 25%, or centred column x64-1016 balanced margins, glyphs/captions clear of rail icons (x>950); captions 62-72% height, <=5 words.
- Hero 70-90% frame width, huge animations, motion every 0.4-0.8s, no empty halves, zoom capped, text auto-fit never clipped.
- Every reel unique across all permutations (palette/theme/format/font/animation/layout/mascot/sticker/CTA/pace); stickers max 2/scene.
- Comment-to-DM every reel: specific keyword first caption line, acted CTA, respective topic-specific PDF committed pre-publish.
- Poster 1s + outro 2s with repo logo (like/comment/share/follow @dataaimentor).
- Real model or loud fallback; topic-specific script/PDF; no stock filler, no ellipsis truncation, promise = delivered.
- QA publish-by-default: warn/auto-fix/regenerate; block only catastrophic (broken/silent media, false claims, exact duplicate, unfixable keyword/PDF).
- Exactly 20 agents: 8 departments x maker+critic + 4 monitors, MCP blackboard, pair consensus, monitor arbitrates.
- Real visuals only: executed code/terminal/table, real screen-recording, presenter/mascot hero; simulated panels banned as main visual.
- Receipt cards: name + real domain + proof stat + benefit; light-paper manual book-on-stage is a first-class format (elevatedecodes).

## Layout zone contract (19 Dec 2026, SAMPLING reel rejection)
- Prevention by construction, not collision cleanup: reserved zones
  (header strip y248-324, content y336-1152, caption band y1208-1372,
  x64-1016 centred) + measured/auto-fit text + flow layout. Source: Remotion
  layout-utils practice (fitText/fitTextOnNLines, safe-area padding)
  and ShotCraft frame QA; guides reels are the quality bar.
- ONE focal element; headline <=3 lines; cards compact; if headline +
  cards cannot fit the content band, shorten copy — never overflow
  into captions. Captions are outside all animation transforms.
- Ransom tiles: one row only, kicker <=12 chars, never duplicated by
  an eyebrow; long kicker = no tiles. Stickers never over headline,
  cards, captions, or rail.
- No colliding overlays (charts/gauges/cursors/chips over focal).
- Outro last 2s: repo logo prominent + Follow @dataaimentor +
  Comment KEYWORD for the free PDF, spoken and on screen.

## Heavy motion direction (19 Dec 2026)
- Design for movement: hero morphs/floats in 3D, background particles/grid/scan, camera never locked. Unique palette/format/font/animation seed per reel. Slideshow = rejection.

## Guides structure/dimensions (19 Dec 2026, CHECKS rejection)
Structure/dimensions only, never guides exact style/format: 1080x1920,
centred column x64-1016 (balanced margins, centre 540), header pills auto-fit inside safe width, one filled
content-sized focal panel y336-1152, captions y1208-1372 clear,
2-4 labels in narration order, no duplicate text, contrast >=4.5,
no empty gradient hero, diagrams inside reserved rows. Poster 1s +
outro 2s same dimensions, unique palette/format, heavy animation.
