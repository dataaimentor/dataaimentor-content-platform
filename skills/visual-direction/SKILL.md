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
