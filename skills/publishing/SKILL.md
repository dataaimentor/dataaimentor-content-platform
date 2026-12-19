---
name: publishing
description: Publish by default; block only catastrophic.
---

# Publishing

Publish by default; block only catastrophic.

## Rules
- QA warnings never empty a slot
- Caption keyword line 1, <=5 hashtags, English, voice-only audio
- Executor/queue is authoritative; readiness manifest is advisory
- Loop-until-publish: failures loop to ops/publisher_agent with backoff retry; only Instagram-confirmed publish exits success; never retry an already-published queue item (see autonomous-loop skill)

## Hard rules (AGENTS.md is source of truth)
- Safe zones: nothing important in top 12%, bottom 25%, or centred column x64-1016 balanced margins, glyphs/captions clear of rail icons (x>950); captions 62-72% height, <=5 words.
- Hero 70-90% frame width, huge animations, motion every 0.4-0.8s, no empty halves, zoom capped, text auto-fit never clipped.
- Every reel unique across all permutations (palette/theme/format/font/animation/layout/mascot/sticker/CTA/pace); stickers max 2/scene.
- Comment-to-DM every reel: specific keyword first caption line, acted CTA, respective topic-specific PDF committed pre-publish.
- Poster 1s + outro 2s with repo logo (like/comment/share/follow @dataaimentor).
- Real model or loud fallback; topic-specific script/PDF; no stock filler, no ellipsis truncation, promise = delivered.
- QA publish-by-default: warn/auto-fix/regenerate; block only catastrophic (broken/silent media, false claims, exact duplicate, unfixable keyword/PDF).
- Exactly 20 agents: 8 departments x maker+critic + 4 monitors, MCP blackboard, pair consensus, monitor arbitrates.
- Readiness manifest: keyword/caption/media/PDF consistent pre-queue; executor confirms publish, agents never claim unverified publishes.
- Ops: monitor runs, classify failure, playbook fix, rerun with backoff, deduped issue if exhausted.
