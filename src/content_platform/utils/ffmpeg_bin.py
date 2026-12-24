"""Path to an ffmpeg binary that exists (25 Dec 2026).

GitHub's ubuntu-latest image can come without ffmpeg; the 24 Dec preview run
failed with "No such file or directory: 'ffmpeg'". Prefer the system binary,
else the one the imageio-ffmpeg wheel ships (already in requirements.txt).
"""
from __future__ import annotations

import functools
import shutil


@functools.lru_cache(maxsize=1)
def ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        return "ffmpeg"
