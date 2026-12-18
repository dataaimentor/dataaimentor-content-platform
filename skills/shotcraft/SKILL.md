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
