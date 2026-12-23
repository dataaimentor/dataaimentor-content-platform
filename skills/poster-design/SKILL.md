---
name: poster-design
description: Design the 1-second poster/cover frame for an @dataaimentor Reel — hook <=46 chars, one focal object, safe zones, WCAG contrast, keyword pill — with free/open-source tools only.
---

# Poster Design (1s cover frame)

The first 1s of every Reel is a poster that doubles as the cover. It must
read instantly at feed-thumbnail size. Implementation:
`src/content_platform/poster_design/` (`tools.py` + `agents.py`,
`PosterMakerAgent`), prompt: `prompts/poster_maker.md`. Free/open-source
only; runs locally and in GitHub Actions; optional tools degrade
gracefully (`{"available": false, ...}`), never block the slot.

## Hard rules

- Canvas 1080x1920. Safe zones: nothing important in top 210px, bottom
  360px, or 64px sides (Instagram UI lives there).
- Hook headline **<=46 characters**, one curiosity/contrarian/pain claim,
  never a generic topic title. Auto-fit huge type to the safe width.
- **One focal object** only, 70-90% of frame width, centred. Minimalist:
  negative space around the hero, no clutter, no progress bar, no slide
  numbers.
- Contrast-checked colours: foreground/background WCAG ratio **>=4.5**
  (`palette_contrast`); use `suggest_palette(seed/topic)` for a
  deterministic, contrast-guaranteed HSL palette. Red = danger,
  green = success, nothing else semantic.
- Keyword pill inside the safe band: `Comment KEYWORD` — the same
  per-Reel keyword as caption first line, voice, and PDF.
- `@dataaimentor` handle inside the top safe boundary.
- Outro note: the last 1s mirrors the poster — repo logo, "Follow
  @dataaimentor", "Comment KEYWORD for the free PDF", like/comment/share.

## Five cover styles (pick one, rotate, never repeat back-to-back)

1. `icon` — one big icon in an accent disc (database, chart, code, bolt…).
2. `stat` (alias `number`) — one huge number/stat + short label; stats
   only from verified brief sources, never invented.
3. `versus` — two tiles (BEFORE/AFTER, X vs Y) with a VS badge.
4. `question` — giant "?" focal for question hooks.
5. `warning` — warning triangle + "!" for mistake/trap hooks.

## Tools (MCP registry `TOOLS`, dispatcher `call_tool(name, args)`)

- `palette_contrast(fg, bg)` / `suggest_palette(seed, topic)`
- `font_catalog()` — OFL Google Fonts (name, OFL-1.1, weights),
  local-cache aware, no download required; DejaVu fallback.
- `icon_catalog(query)` — Lucide (ISC)/Tabler (MIT)-style names with
  inline SVG path data.
- `render_poster(spec, out_path)` — Pillow 1080x1920 render + meta
  (path, size, style, contrast, hook_chars).
- `asset_search(query, limit)` — Openverse CC0/CC-BY only, no key,
  offline-safe. Record licence + creator for anything used.
- `remove_background(image, out)` — rembg if installed, else unavailable.
- `thumbnail_score(image)` / `ocr_check(image, words)` — see
  `skills/poster-critique/SKILL.md`.

## Workflow

1. Draft hook (<=46 chars) + keyword + style from the Reel brief.
2. `PosterMakerAgent.make(spec, out)` renders the candidate.
3. Hand to the critic; revise per `poster-critique` loop (max 3 renders,
   accept at score >=70, keep the best). Never publish an unchecked poster.
