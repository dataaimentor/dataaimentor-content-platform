# QA rule book

- QA blocks, it does not warn: rendered-frame defects, visual defects and scripts from the offline mock model stop the reel (QA_STRICT).
- Missing video or audio, silent audio and exact duplicates always block.
- A blocked reel goes back through the repair loop (other model, renderer, topic) before the slot is given up.
- Check the real rendered frames, not the plan.
- Report every block with the exact reason so the owning department can fix it.

## Added 25 Dec 2026 (reference creator analysis)

- Block a reel whose claim or link can't be checked, or whose text is cut off in any scene's first, middle or last frame.

- Block a voice that sounds flat (pitch spread under 1 semitone) or a sound effect that isn't in the sound library with a CC0, royalty-free or self-made licence.

- Block any build-and-earn reel, caption or PDF that promises income, shows earnings or links a Gumroad page that isn't set in config.
