"""Rendered-frame QA: blockers block. Checks actual pixels + audio."""
from __future__ import annotations

import re
import subprocess
from content_platform.utils.ffmpeg_bin import ffmpeg as _ffmpeg_bin
from pathlib import Path

from PIL import Image

from .contract import SAFE


def extract_frames(video: Path, out: Path, times: list[float]) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for i, t in enumerate(times):
        p = out / f"frame_{i}_{t:.1f}s.jpg"
        r = subprocess.run([_ffmpeg_bin(), "-y", "-ss", str(t), "-i", str(video),
                            "-frames:v", "1", "-q:v", "3", str(p)],
                           capture_output=True, text=True)
        if r.returncode != 0 or not p.exists():
            raise RuntimeError(f"frame extract failed at {t}s: {r.stderr[-300:]}")
        paths.append(p)
    return paths


def frame_blockers(frame: Path) -> list[str]:
    b = []
    with Image.open(frame) as im:
        if im.size != (1080, 1920):
            b.append(f"{frame.name} size {im.size} != 1080x1920")
            return b
        px = im.convert("RGB")
        # safe zones: top/bottom bands must be near-background (no bright text)
        for name, box in (("top", (0, 0, 1080, SAFE["top"] - 60)),
                          ("bottom", (0, 1920 - SAFE["bottom"] + 120, 1080, 1920))):
            crop = px.crop(box).resize((54, 20))
            bright = sum(1 for p in crop.getdata() if sum(p) > 560)
            if bright > 12:
                b.append(f"{frame.name} bright content in {name} safe zone ({bright}px)")
        # not blank/compacted: centre band must have variance
        centre = px.crop((64, 400, 1016, 1150)).resize((48, 38))
        vals = [sum(p) for p in centre.getdata()]
        if max(vals) - min(vals) < 120:
            b.append(f"{frame.name} centre band blank/compacted")
    return b


def audio_blockers(video: Path) -> list[str]:
    r = subprocess.run([_ffmpeg_bin(), "-i", str(video), "-af", "volumedetect",
                        "-f", "null", "-"], capture_output=True, text=True)
    m = re.search(r"mean_volume:\s*(-?[\d.]+) dB", r.stderr)
    if not m:
        return ["no audio stream / volumedetect failed"]
    mean = float(m.group(1))
    if mean < -45:
        return [f"audio near-silent mean_volume {mean} dB"]
    return []


def qa_video(video: Path, out: Path, duration: float) -> dict:
    times = [0.5, 1.5, duration / 2, max(duration - 0.5, 0.5)]  # poster/content/outro
    frames = extract_frames(video, out, times)
    blockers: list[str] = []
    for f in frames:
        blockers += frame_blockers(f)
    blockers += audio_blockers(video)
    return {"frames": [str(f) for f in frames], "times": times, "blockers": blockers,
            "approved": not blockers}


def copyright_gate(reel_meta: dict, channel=None, max_rounds: int = 3) -> dict:
    """Copyright QA for a guides-lesson reel. Never kills the reel:
    issues go back to the owning agent via the common channel to
    rectify, then re-QA; only unresolved escalates to CEO."""
    from content_platform.copyright_qa.rectify import rectify_loop
    return rectify_loop(reel_meta, channel=channel, max_rounds=max_rounds)
