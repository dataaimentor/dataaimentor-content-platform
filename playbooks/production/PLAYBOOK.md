# Production playbook

## Pipeline
LessonSpec (6 scenes) -> Pillow frames 1080x1920 -> ffmpeg (system or imageio-ffmpeg) -> poster 1 s + content + outro 1 s.

## Lessons
- Dec 24: both reels failed on title overflow; `fit_line()` now shortens instead of failing.
- Dec 24: the runner had no ffmpeg; the renderer now finds one and the workflow installs it.
- The 220 Hz tone fallback once posted silent reels; it is now refused.

## Latest numbers (written by the workflow)

<!-- latest-numbers:start -->
Updated 2026-12-25 from 51 measured reels (medians over the last 14).
- Median views 74.0, skip rate 91.1%, average watch 2.4 s; 6 saves and 0 comments in total.
- Next hook pattern: versus (from own analytics).
- Killed patterns (3 weak reels in a row): number, question.
<!-- latest-numbers:end -->
