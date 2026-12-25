# Production playbook

## Pipeline
LessonSpec (6 scenes) -> Pillow frames 1080x1920 -> ffmpeg (system or imageio-ffmpeg) -> poster 1 s + content + outro 1 s.

## Lessons
- Dec 24: both reels failed on title overflow; `fit_line()` now shortens instead of failing.
- Dec 24: the runner had no ffmpeg; the renderer now finds one and the workflow installs it.
- The 220 Hz tone fallback once posted silent reels; it is now refused.

## Reel-quality rules (25 Dec 2026)

Source: the owner's analysis of a reference creator and his free-guide library (Claude Doc "Reference creator breakdown and dataaitelugu playbook", 25 Dec 2026), rewritten in English for @dataaimentor. Borrow structures, never words, visuals or notes; never name or tag the creator.

- Change the visual every 3 to 6 seconds; slow zoom on stills; cut every pause longer than the humanized beat.
- Frame 0 is already complete, so the cover never shows a blank frame (the 1 s poster does this).
- Each element animates in under a second with ease-out timing.
- Motion vocabulary: word-by-word title for the hook, word-pop captions with key words in the one accent colour, bars that count up for numbers, a ring counter for progress, a cursor zoom for tool demos.
- One accent colour per frame; headline under 8 words, body under 25 words.
- Safe zones: nothing important in the top 210 px or bottom 360 px (our `SAFE`; the reference used 250/400, which is stricter and also fine).
- Check the first, middle and last frame of every scene for cut-off or misspelt text, and keep a timing table (scene, start, end, words).
- Voice: one voice for the account (the owner's), short chunks, punctuation for pauses, respell English terms that come out wrong, and pass a 1.25x listen test.
- Optional for later: a simple drawn mascot as a recurring character, only our own drawing.

## Latest numbers (written by the workflow)

<!-- latest-numbers:start -->
Updated 2026-12-25 from 51 measured reels (medians over the last 14).
- Median views 74.0, skip rate 91.1%, average watch 2.4 s; 6 saves and 0 comments in total.
- Next hook pattern: versus (from own analytics).
- Killed patterns (3 weak reels in a row): number, question.
<!-- latest-numbers:end -->
