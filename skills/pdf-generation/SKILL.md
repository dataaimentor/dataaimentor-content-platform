---
name: pdf-generation
description: The gated asset must be genuinely useful.
---

# PDF Generation

The gated asset must be genuinely useful.

## Rules
- Per-reel specific PDF, actual page count in caption
- Sections: why, concept, worked example, mistakes, checklist, interview Qs, exact prompts
- Preview pages in handbook carousel
- Registry entry committed before publish

## Examples
- reel-system.pdf with architecture + prompts

## Hard rules (AGENTS.md is source of truth)
- Safe zones: nothing important in top 12%, bottom 25%, or centred column x64-1016 balanced margins, glyphs/captions clear of rail icons (x>950); captions 62-72% height, <=5 words.
- Hero 70-90% frame width, huge animations, motion every 0.4-0.8s, no empty halves, zoom capped, text auto-fit never clipped.
- Every reel unique across all permutations (palette/theme/format/font/animation/layout/mascot/sticker/CTA/pace); stickers max 2/scene.
- Comment-to-DM every reel: specific keyword first caption line, acted CTA, respective topic-specific PDF committed pre-publish.
- Poster 1s + outro 2s with repo logo (like/comment/share/follow @dataaimentor).
- Real model or loud fallback; topic-specific script/PDF; no stock filler, no ellipsis truncation, promise = delivered.
- QA publish-by-default: warn/auto-fix/regenerate; block only catastrophic (broken/silent media, false claims, exact duplicate, unfixable keyword/PDF).
- Exactly 20 agents: 8 departments x maker+critic + 4 monitors, MCP blackboard, pair consensus, monitor arbitrates.
- Respective PDF per reel, topic-specific, real page count, registry+file committed before publish, DM URL live.
- Failure = guaranteed topic-specific fallback PDF, never catalog-only, never blocks slot.

## Design (CEO directive 2026-12-24)
- Reference: @thepracticai carousel cheatsheets — cover + contents, one
  pattern per page, diagram + scenario/metrics + code + pros/cons table,
  comparison table, outro. Structure only, never copy content/art.
- Real `assets/logo.png` embedded large on cover, header, footer, closing.
  Drawn letter logo is banned.
- Different palette/layout every PDF: 6 rotating themes in `pdf_theme()`.
- Full brief: `prompts/pdf_designer.md`. Visual QA rendered pages required.
