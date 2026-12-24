# Production playbook

## Pipeline
LessonSpec (6 scenes) -> Pillow frames 1080x1920 -> ffmpeg (system or imageio-ffmpeg) -> poster 1 s + content + outro 1 s.

## Lessons
- Dec 24: both reels failed on title overflow; `fit_line()` now shortens instead of failing.
- Dec 24: the runner had no ffmpeg; the renderer now finds one and the workflow installs it.
- The 220 Hz tone fallback once posted silent reels; it is now refused.

## Latest numbers (written by the workflow)

<!-- latest-numbers:start -->
Updated 2026-12-24 from 48 measured reels (medians over the last 14).
- Median views 112.0, skip rate 92.7%, average watch 2.1 s; 8 saves and 2 comments in total.
- Next hook pattern: number (from competitor outliers).
- Killed patterns (3 weak reels in a row): statement.
<!-- latest-numbers:end -->
