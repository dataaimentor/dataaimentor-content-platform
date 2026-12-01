"""Media quality checks for Reels (MP4), Carousels (PNG), and Guides (PDF)."""

from __future__ import annotations

import re
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

import imageio_ffmpeg
from PIL import Image
from pypdf import PdfReader


def check_carousel_media(slide_paths: list[Path], rules: dict[str, Any]) -> list[str]:
    """Validate carousel slide count, dimensions, and non-empty visual content."""
    cfg = rules.get("media_checks", {}).get("carousel", {})
    req_w, req_h = int(cfg.get("required_width", 1080)), int(cfg.get("required_height", 1350))
    min_slides, max_slides = int(cfg.get("min_slides", 4)), int(cfg.get("max_slides", 10))
    max_uniform = float(cfg.get("max_uniform_pixel_ratio", 0.88))
    blockers: list[str] = []
    if not min_slides <= len(slide_paths) <= max_slides:
        blockers.append(f"Carousel slide count {len(slide_paths)} outside [{min_slides}, {max_slides}].")
    for path in slide_paths:
        if not path.exists():
            blockers.append(f"Missing carousel slide: {path}")
            continue
        try:
            with Image.open(path) as im:
                if im.size != (req_w, req_h):
                    blockers.append(f"Slide {path.name} has size {im.size}, expected {(req_w, req_h)}.")
                pixels = list(im.convert("RGB").resize((108, 135)).getdata())
                ratio = Counter(pixels).most_common(1)[0][1] / len(pixels)
                if ratio > max_uniform:
                    blockers.append(f"Slide {path.name} appears overly empty (uniform ratio {ratio:.2f} > {max_uniform}).")
        except Exception as exc:
            blockers.append(f"Could not decode carousel slide {path.name}: {exc}")
    return blockers


def check_pdf_media(pdf_path: Path, rules: dict[str, Any]) -> list[str]:
    """Validate PDF header, size, readability, and configured minimum page count."""
    cfg = rules.get("media_checks", {}).get("guide", {})
    min_bytes, min_pages = int(cfg.get("min_bytes", 5000)), int(cfg.get("min_pages", 1))
    if not pdf_path.exists():
        return [f"Missing PDF file: {pdf_path}"]
    blockers: list[str] = []
    raw = pdf_path.read_bytes()
    if len(raw) < min_bytes:
        blockers.append(f"PDF size {len(raw)} bytes is below minimum {min_bytes} bytes.")
    if not raw.startswith(b"%PDF-"):
        blockers.append("Generated file does not have a valid %PDF- header.")
        return blockers
    try:
        reader = PdfReader(str(pdf_path), strict=False)
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception:
                blockers.append("Generated PDF is encrypted and cannot be inspected.")
                return blockers
        count = len(reader.pages)
        if count < min_pages:
            blockers.append(f"PDF page count {count} is below configured minimum {min_pages}.")
        if count == 0:
            blockers.append("Generated PDF contains no pages.")
    except Exception as exc:
        blockers.append(f"Generated PDF cannot be parsed: {exc}")
    return blockers


def _run_ffmpeg(ffmpeg_exe: str, args: list[str]) -> str:
    proc = subprocess.run([ffmpeg_exe, *args], capture_output=True, text=True, check=False, timeout=120)
    return proc.stderr or proc.stdout


def check_reel_media(video_path: Path, rules: dict[str, Any]) -> list[str]:
    """Probe Reel resolution, FPS, duration, audio level, and black-frame ratio."""
    cfg = rules.get("media_checks", {}).get("reel", {})
    req_w, req_h = int(cfg.get("required_width", 1080)), int(cfg.get("required_height", 1920))
    allowed_fps = {int(v) for v in cfg.get("allowed_fps", [24, 30])}
    min_dur, max_dur = float(cfg.get("min_duration_seconds", 12)), float(cfg.get("max_duration_seconds", 90))
    require_audio = bool(cfg.get("require_audio_stream", True))
    min_volume = float(cfg.get("min_mean_volume_db", -45))
    max_black_ratio = float(cfg.get("max_empty_frame_ratio", 0.85))
    if not video_path.exists():
        return [f"Missing Reel video: {video_path}"]

    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    info = _run_ffmpeg(ffmpeg, ["-hide_banner", "-i", str(video_path)])
    blockers: list[str] = []
    dm = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", info)
    duration = None
    if not dm:
        blockers.append("Could not parse video duration from FFmpeg output.")
    else:
        h, m, sec = dm.groups()
        duration = int(h) * 3600 + int(m) * 60 + float(sec)
        if not min_dur <= duration <= max_dur:
            blockers.append(f"Reel duration {duration:.1f}s outside [{min_dur}, {max_dur}]s.")

    rm = re.search(r"Video:.*?(\d{3,4})x(\d{3,4})", info)
    if not rm:
        blockers.append("Could not parse video resolution from FFmpeg output.")
    elif (int(rm.group(1)), int(rm.group(2))) != (req_w, req_h):
        blockers.append(f"Reel resolution {rm.group(1)}x{rm.group(2)} != {(req_w, req_h)}.")

    fm = re.search(r"(\d+(?:\.\d+)?)\s*fps", info)
    if not fm:
        blockers.append("Could not parse Reel FPS from FFmpeg output.")
    elif min(abs(float(fm.group(1)) - fps) for fps in allowed_fps) > 0.5:
        blockers.append(f"Reel FPS {float(fm.group(1)):g} not in allowed {sorted(allowed_fps)}.")

    has_audio = "Audio:" in info
    if require_audio and not has_audio:
        blockers.append("Reel video is missing an audio stream.")
    elif has_audio:
        vol = _run_ffmpeg(ffmpeg, ["-hide_banner", "-i", str(video_path), "-vn", "-af", "volumedetect", "-f", "null", "-"])
        vm = re.search(r"mean_volume:\s*(-?\d+(?:\.\d+)?)\s*dB", vol)
        if not vm:
            blockers.append("Could not measure Reel mean audio volume.")
        elif float(vm.group(1)) < min_volume:
            blockers.append(f"Reel mean audio volume {float(vm.group(1)):.1f} dB is below minimum {min_volume:.1f} dB.")

    if duration and duration > 0:
        black = _run_ffmpeg(ffmpeg, ["-hide_banner", "-i", str(video_path), "-vf", "blackdetect=d=0.10:pix_th=0.10", "-an", "-f", "null", "-"])
        spans = re.findall(r"black_start:([0-9.]+).*?black_end:([0-9.]+)", black)
        black_seconds = sum(max(0.0, float(end) - float(start)) for start, end in spans)
        ratio = min(1.0, black_seconds / duration)
        if ratio > max_black_ratio:
            blockers.append(f"Reel black/empty frame ratio {ratio:.2f} exceeds maximum {max_black_ratio:.2f}.")
    return blockers
