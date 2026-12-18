---
name: shotcraft
---

# ShotCraft Skill (Remotion shot recipes)

Inspired by Video ShotCraft (github.com/Vincentwei1021/video-shotcraft,
Apache-2.0): shot recipe cards, storyboard before render, real page/product
captures, beat-synced cuts, sound design, frame QA. Our cards in
recipes.json are original implementations for data/AI reels.

## Workflow (agent chain)
1. Storyboard: map every beat to ONE recipe card (category per beat:
   opening -> typography/ui-entrance -> data/interaction proof ->
   transition -> rhythm -> outro CTA).
2. Capture real proof first (real execution, real page, real table state);
   simulated panels are never the main visual.
3. Animate in Remotion (30fps, springs, camera push/parallax), minimalist:
   one focal object, <=12 words besides captions, no progress bar/slide
   numbers, attractive per-archetype palette.
4. Beat sync: cuts/impacts land on spoken keywords (librosa optional).
5. Frame QA: sample frames, check clutter, contrast, safe zones, motion
   density, muted readability before publish.

## Rules
- Recipe is chosen per beat by VisualDirector; storyboard is audit-attached.
- English voice, translation-safe voice-only mix by default.
- Keyword CTA acted out in outro recipe; caption keyword first line.

## Hard rules (AGENTS.md is source of truth)
- Safe zones: nothing important in top 12%, bottom 25%, or centred column x64-1016 balanced margins, glyphs/captions clear of rail icons (x>950); captions 62-72% height, <=5 words.
- Hero 70-90% frame width, huge animations, motion every 0.4-0.8s, no empty halves, zoom capped, text auto-fit never clipped.
- Every reel unique across all permutations (palette/theme/format/font/animation/layout/mascot/sticker/CTA/pace); stickers max 2/scene.
- Comment-to-DM every reel: specific keyword first caption line, acted CTA, respective topic-specific PDF committed pre-publish.
- Poster 1s + outro 2s with repo logo (like/comment/share/follow @dataaimentor).
- Real model or loud fallback; topic-specific script/PDF; no stock filler, no ellipsis truncation, promise = delivered.
- QA publish-by-default: warn/auto-fix/regenerate; block only catastrophic (broken/silent media, false claims, exact duplicate, unfixable keyword/PDF).
- Exactly 20 agents: 8 departments x maker+critic + 4 monitors, MCP blackboard, pair consensus, monitor arbitrates.
- Storyboard every beat to a recipe before render; opening first, outro last; frame QA after.
- Recipes drive distinct Remotion animation, not just labels; capture real pages/tools as hero material.

## Frame QA overlap gate (19 Dec 2026)
- Estimated zone overlaps (headline+cards vs caption band, colliding
  overlay recipes, outro missing spoken comment+follow) are
  catastrophic and block in QualityGate; taste issues still warn.
- Render stills and eyeball them before claiming a layout fix.

## Heavy motion QA (19 Dec 2026)
- Motion density >=6 simultaneous motions/scene, any 0.5s window moving; frame QA samples multiple timestamps, not one still.

## Guides structure/dimensions (19 Dec 2026, CHECKS rejection)
Structure/dimensions only, never guides exact style/format: 1080x1920,
centred column x64-1016 (balanced margins, centre 540), header pills auto-fit inside safe width, one filled
content-sized focal panel y336-1152, captions y1208-1372 clear,
2-4 labels in narration order, no duplicate text, contrast >=4.5,
no empty gradient hero, diagrams inside reserved rows. Poster 1s +
outro 2s same dimensions, unique palette/format, heavy animation.
