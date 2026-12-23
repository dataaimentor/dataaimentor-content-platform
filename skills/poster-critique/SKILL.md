---
name: poster-critique
description: Critique an @dataaimentor 1s poster/cover — thumbnail readability, WCAG contrast, hook/keyword/safe-zone rules — and loop revisions until score >=70 (max 3 renders).
---

# Poster Critique

The critic exists so the owner never spots a defect in the feed first.
Implementation: `PosterCriticAgent` + `design_poster()` loop in
`src/content_platform/poster_design/agents.py`; prompt:
`prompts/poster_critic.md`. Deterministic and free — no LLM, no paid
service; optional OCR (local tesseract) only if already installed.

## Scoring (0-100, accept >=70)

- Thumbnail readability (50): `thumbnail_score` downscales to 270x480
  and 135x240, scoring luminance contrast, edge density, ink/text-region
  coverage, and structure retained at the smaller size. If it doesn't
  read as a thumbnail, it doesn't read in the feed.
- Hook rules (15): present, **<=46 chars**, a claim not a single word;
  near-limit hooks lose points (shorter reads faster in 1s).
- Contrast (15): foreground/background WCAG ratio **>=4.5**
  (`palette_contrast`); below that, demand a `suggest_palette()` swap.
- Funnel (10): keyword pill present (`Comment KEYWORD`, same keyword as
  caption/voice/PDF) + `@dataaimentor` handle.
- Safe zones (10): top 210 / bottom 360 / sides 64 honoured; nothing
  important under Instagram UI.

Optional: `ocr_check(image, expected_words)` verifies hook/keyword text
is machine-readable when tesseract is available; `{"available": false}`
is a skip, never a failure.

## Critique loop (maker <-> critic)

1. Maker renders candidate (`skills/poster-design/SKILL.md`).
2. Critic scores + lists concrete issues/suggestions (no vague taste).
3. If score <70, maker revises deterministically: shorten hook at a word
   boundary, swap to a contrast-guaranteed palette, scale headline up,
   then rotate cover style (icon/stat/versus/question/warning) and trim
   the hook further.
4. **Max 3 candidate renders.** Stop early on accept (>=70); otherwise
   keep the best-scoring candidate — a good poster ships, the slot is
   never emptied by poster QA alone.
5. Report every revision (score, style, issues) so failures are visible,
   never silently shipped.

## Reject-on-sight defects

Hook >46 chars or generic title; more than one focal object; text in
safe zones; contrast <4.5; missing keyword pill/handle; invented stat;
clutter that collapses at 135x240; progress bar or slide numbers.
Outro check: last 1s carries logo + follow + "Comment KEYWORD" ask.
