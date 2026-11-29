# Existing Systems (Read-Only Inventory)

All three existing Data AI Mentor repositories were inspected in **read-only mode** and remain completely untouched.

## 1. `dataaimentor/instagram-reels-engine`
- **Stack**: Python, Playwright, Edge TTS, imageio-ffmpeg, Pillow (`requirements.txt`).
- **Workflow**: `.github/workflows/daily-reels.yml` (daily at 01:30 UTC / 7:00 AM IST, gated by `vars.AUTO_PUBLISH == 'true'`).
- **Outputs**: 9:16 `reel.mp4`, `cover.jpg`, `caption.txt`, `spec.json` under `archive/`.
- **Coexistence**: The new platform uses `AUTO_PUBLISH=false` and manual `workflow_dispatch` only, with zero overlap on schedules or publishing.

## 2. `dataaimentor/guides`
- **Stack**: Python, Pillow, fonttools, Playwright, Edge TTS, imageio-ffmpeg.
- **Workflow**: `.github/workflows/instagram-morning.yml` (daily at 13:30 UTC / 7:00 PM IST, gated by `vars.AUTO_PUBLISH == 'true'`).
- **Outputs**: PDF guides under `docs/`, Character Explainer Reels (`*-reel.mp4`), GitHub Pages site.
- **Coexistence**: Independent repository; new platform does not modify `docs/` or GitHub Pages.

## 3. `dataaimentor/instagram_handle`
- **Stack**: Python, Pillow (`cloud/requirements.txt`).
- **Workflow**: `.github/workflows/daily-instagram.yml` (daily at 12:30 UTC / 6:00 PM IST, creates GitHub Release for Zapier -> Instagram).
- **Outputs**: Multi-slide PNG carousels under `slides/<date>-<slug>/`.
- **Coexistence**: Completely isolated; new platform does not create releases or trigger Zapier.
