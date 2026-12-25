"""Media quality checks for Reels (MP4), Carousels (PNG), and Guides (PDF)."""

from __future__ import annotations

import re
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

import imageio_ffmpeg
from PIL import Image


def check_carousel_media(slide_paths: list[Path], rules: dict[str, Any]) -> list[str]:
    """Validate carousel slide count, dimensions, and non-empty visual content."""
    cfg = rules.get("media_checks", {}).get("carousel", {})
    req_w = int(cfg.get("required_width", 1080))
    req_h = int(cfg.get("required_height", 1350))
    min_slides = int(cfg.get("min_slides", 4))
    max_slides = int(cfg.get("max_slides", 10))
    max_uniform = float(cfg.get("max_uniform_pixel_ratio", 0.88))

    blockers: list[str] = []
    if not (min_slides <= len(slide_paths) <= max_slides):
        blockers.append(f"Carousel slide count {len(slide_paths)} outside [{min_slides}, {max_slides}].")

    for path in slide_paths:
        if not path.exists():
            blockers.append(f"Missing carousel slide: {path}")
            continue
        with Image.open(path) as im:
            if im.size != (req_w, req_h):
                blockers.append(f"Slide {path.name} has size {im.size}, expected {(req_w, req_h)}.")
            # Downsample for fast uniform-pixel / empty-slide detection
            thumb = im.convert("RGB").resize((108, 135))
            pixels = list(thumb.getdata())
            most_common_count = Counter(pixels).most_common(1)[0][1]
            uniform_ratio = most_common_count / len(pixels)
            if uniform_ratio > max_uniform:
                blockers.append(
                    f"Slide {path.name} appears overly empty (uniform ratio {uniform_ratio:.2f} > {max_uniform})."
                )
    return blockers


def check_pdf_media(pdf_path: Path, rules: dict[str, Any]) -> list[str]:
    """Validate generated PDF exists, has valid header, and meets minimum byte size."""
    cfg = rules.get("media_checks", {}).get("guide", {})
    min_bytes = int(cfg.get("min_bytes", 5000))
    blockers: list[str] = []

    if not pdf_path.exists():
        return [f"Missing PDF file: {pdf_path}"]
    raw = pdf_path.read_bytes()
    if len(raw) < min_bytes:
        blockers.append(f"PDF size {len(raw)} bytes is below minimum {min_bytes} bytes.")
    if not raw.startswith(b"%PDF-"):
        blockers.append("Generated file does not have a valid %PDF- header.")
    # Owner's rule (25 Dec 2026): logo on the cover and the last page,
    # clickable links to our Instagram accounts and a follow line.
    try:
        from content_platform.lead_magnet.premium_pdf import brand_problems
        # Clickable account links are readable in any PDF; the logo and follow
        # line are checked where each builder draws them (Chromium compresses text).
        blockers += [f"PDF brand rule: {p}" for p in brand_problems(raw) if p.startswith("no clickable")]
    except ImportError:
        pass
    return blockers


def check_reel_media(video_path: Path, rules: dict[str, Any]) -> list[str]:
    """Probe MP4 video with FFmpeg to verify resolution, FPS, duration, and audio."""
    cfg = rules.get("media_checks", {}).get("reel", {})
    req_w = int(cfg.get("required_width", 1080))
    req_h = int(cfg.get("required_height", 1920))
    allowed_fps = set(cfg.get("allowed_fps", [24, 30]))
    min_dur = float(cfg.get("min_duration_seconds", 12.0))
    max_dur = float(cfg.get("max_duration_seconds", 90.0))
    require_audio = bool(cfg.get("require_audio_stream", True))

    if not video_path.exists():
        return [f"Missing Reel video: {video_path}"]

    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    proc = subprocess.run(
        [ffmpeg_exe, "-i", str(video_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    info = proc.stderr
    blockers: list[str] = []

    dur_match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", info)
    if not dur_match:
        blockers.append("Could not parse video duration from FFmpeg output.")
    else:
        hrs, mins, secs = dur_match.groups()
        duration = int(hrs) * 3600 + int(mins) * 60 + float(secs)
        if not (min_dur <= duration <= max_dur):
            blockers.append(f"Reel duration {duration:.1f}s outside [{min_dur}, {max_dur}]s.")

    res_match = re.search(r"Video:.*?(\d{3,4})x(\d{3,4})", info)
    if not res_match:
        blockers.append("Could not parse video resolution from FFmpeg output.")
    else:
        w, h = int(res_match.group(1)), int(res_match.group(2))
        if (w, h) != (req_w, req_h):
            blockers.append(f"Reel resolution {w}x{h} != {req_w}x{req_h}.")

    fps_match = re.search(r"(\d+(?:\.\d+)?)\s*fps", info)
    if fps_match:
        fps_val = round(float(fps_match.group(1)))
        if fps_val not in allowed_fps:
            blockers.append(f"Reel FPS {fps_val} not in allowed {sorted(allowed_fps)}.")

    if require_audio and "Audio:" not in info:
        blockers.append("Reel video is missing an audio stream.")

    return blockers
