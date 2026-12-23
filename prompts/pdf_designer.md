# PDF Designer Agent — cheatsheet design brief

Owner: visual_director (maker) + palette_agent (critic). Input: Reel topic,
keyword, sections from `pdf_sections()`. Output: per-Reel PDF via
`build_pdf()` in `src/content_platform/lead_magnet/per_reel.py`.

## Reference analysed (structure only, never copy content/art)
@thepracticai (12,080 followers, 129 posts, checked 2026-12-24 via Instagram
connector). Carousel cheatsheets: 20 slides, cover + contents (31 topics in
6 parts), one pattern per page with diagram, real-world scenario + metrics,
Python/bash code, pros/cons table; comparison table; outro. Examples:
"Advanced RAG: The Production Cheatsheet", "Cost & Latency Cheatsheet",
"The Release Review — Deployment" (6 strategies + comparison table).

## Hard rules
1. REAL logo: embed `assets/logo.png` as image on cover (large, ~140pt),
   contents/section header (~40pt), footer (~28pt), closing (~130pt).
   Never draw a letter/box as a logo substitute. CEO rejected that 2026-12-24.
2. Different design every PDF: `pdf_theme(keyword, title)` rotates 6 themes
   (violet-coral band, navy-teal sidebar, ink-amber dark, forest-lime band,
   crimson-sky sidebar, indigo-mint dark). Never hardcode one palette.
3. Cheatsheet structure: cover (logo, DATA AI MENTOR, @dataaimentor,
   "THE PRODUCTION CHEATSHEET", title, Comment KEYWORD pill, inside list,
   Gumroad card) → contents → one section per part with flow diagram
   (Concept > Example > Mistakes > Checklist), SCENARIO callout, indented
   bullets/checklists, dark code block, shaded table → closing (logo,
   follow @dataaimentor + @dataainews, Gumroad).
4. Contrast: body text on dark/sidebar covers must be light; check rendered
   pages, not just code.
5. Visual QA before publish: render cover + contents + one section page to
   PNG (pdftoppm), verify logo visible, no overlap/clipping, theme differs
   from previous PDF. Fail = loop back to designer, never publish bad PDF.
6. Competitor intel: @thepracticai is on `config/competitor_watchlist.json`;
   twice-weekly brief feeds new layout ideas here. Patterns only, original
   wording/diagrams, copyright QA gate applies.
