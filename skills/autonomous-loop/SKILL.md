---
name: autonomous-loop
description: Loop every failure to its owner until Instagram publish is confirmed.
---

# Autonomous Loop (self-sustainable pipeline)

Owner goal (19 Dec 2026): the entire pipeline is self-sustainable,
self-reliable, and autonomous end to end. If something breaks at any
agent or process, the other agents take care of it. Loop everything
until the video passes QA and publishes to Instagram.

## Rules
- Publish-confirmed is the ONLY successful exit. Empty slot, silent
  qa_blocked, and exit-0-with-nothing-published are defects.
- Every failure is classified and routed to its department manager:
  model -> research+script/fact_check, visual/QA ->
  design+editing+qa/palette_agent, publish -> ops/publisher_agent.
- Repair ladder escalates: retry -> alternate FREE model (never paid/
  prepaid) -> fast Pillow+FFmpeg renderer -> design rework / re-roll
  uniqueness -> alternate topic -> deterministic loud fallback.
- Strict visual QA loops back before publish: filled hero/panel, no
  overlap/duplicate text, safe zones (x64-1016, captions 1208-1372),
  strong hook + keyword in first 3s, poster cover, outro logo +
  follow + comment keyword spoken and on-screen. Final attempt
  downgrades non-catastrophic visual defects to loud warnings — the
  slot never empties, catastrophic classes still block.
- Publish retries are duplicate-safe: never retry a queue item already
  marked published; uncertain Meta containers reconcile by creation_id.
- Bounded safety caps always: LOOP_MAX_ATTEMPTS (8), LOOP_MAX_PER_CLASS
  (4), LOOP_DEADLINE_SECONDS (2100), LOOP_PUBLISH_RETRIES (5),
  LOOP_QA_MAX_ATTEMPTS (4), exponential backoff. Cap exhaustion raises
  loudly with the full ledger so ops playbooks rerun the workflow.
- Every loop is loud: `::warning::` annotations + ledger in the result
  file/archive. Silence is failure.

## Where it lives
- `src/content_platform/core/autonomous_loop.py` — classifier, routing,
  repair ladders, strict visual QA, `run_until_published` driver.
- `scripts/run_pipeline.py` — generation loop (alternate free model /
  fast renderer / alternate topic repairs).
- `src/content_platform/core/pipeline.py` — strict visual QA loop-back
  inside the QA rework cycle (min 3 attempts).
- `scripts/publish_scheduled.py` — publish retry loop with backoff.
