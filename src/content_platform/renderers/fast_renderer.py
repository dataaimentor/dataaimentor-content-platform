"""Fast open-source fallback renderer: Pillow scene cards + FFmpeg motion.

Backup in the chain Remotion -> fast (this) -> v2 Playwright frames.
Manim/MoviePy were evaluated: both pull heavy native deps (cairo/pango,
numpy stacks) that cost more install time on a cold runner than the
render they save. Pillow + FFmpeg are already dependencies, fully
open-source, and render a 40s reel in seconds: one 1080x1920 card per
scene (same scenes, palette, captions, keyword, outro as Remotion),
animated with FFmpeg zoompan (slow push-in) + fade transitions.
"""
from __future__ import annotations

import subprocess
import textwrap
from pathlib import Path
from typing import Any

from content_platform.utils.logging import get_logger

logger = get_logger(__name__)
W, H = 1080, 1920


def _rgb(hex_color: str, fallback: tuple[int, int, int]) -> tuple[int, int, int]:
    h = str(hex_color or "").lstrip("#")
    if len(h) == 6:
        try:
            return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
        except ValueError:
            pass
    return fallback


def _font(repo_root: Path, size: int, bold: bool = True):
    from PIL import ImageFont
    names = ["Poppins-Bold.ttf", "SpaceGrotesk.ttf"] if bold else \
        ["Poppins-Regular.ttf", "Poppins-Medium.ttf"]
    for name in names:
        path = repo_root / "fonts" / name
        if path.exists():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def _wrap(draw, text: str, font, max_width: int) -> list[str]:
    lines: list[str] = []
    for para in str(text or "").split("\n"):
        words, cur = para.split(), ""
        for word in words:
            trial = f"{cur} {word}".strip()
            if draw.textlength(trial, font=font) <= max_width or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = word
        if cur:
            lines.append(cur)
    return lines


def render_scene_card(spec: dict[str, Any], scene: dict[str, Any],
                      repo_root: Path, dest: Path) -> Path:
    from PIL import Image, ImageDraw
    u = spec.get("uniqueness") or {}
    pal = u.get("palette") or {}
    base = _rgb(pal.get("base"), (10, 8, 32))
    base2 = _rgb(pal.get("base2"), (28, 16, 64))
    primary = _rgb(pal.get("primary"), (0, 229, 255))
    ink = _rgb(pal.get("ink"), (255, 255, 255))
    img = Image.new("RGB", (W, H), base)
    draw = ImageDraw.Draw(img, "RGBA")
    for y in range(H):  # vertical gradient base2 -> base
        t = y / H
        draw.line([(0, y), (W, y)],
                  fill=tuple(int(base2[i] + (base[i] - base2[i]) * t) for i in range(3)))
    draw.ellipse([W // 2 - 520, 180, W // 2 + 520, 1220], fill=primary + (28,))
    # Header pill (safe band y>=248, centred, rail clear)
    header = "@dataaimentor"
    hf = _font(repo_root, 40)
    hw = draw.textlength(header, font=hf)
    draw.rounded_rectangle([(W - hw) / 2 - 36, 248, (W + hw) / 2 + 36, 324],
                           radius=38, fill=(0, 0, 0, 110), outline=primary + (200,), width=3)
    draw.text(((W - hw) / 2, 264), header, font=hf, fill=ink)
    y = 400
    kicker = str(scene.get("kicker") or "").strip()
    if kicker:
        kf = _font(repo_root, 42)
        kw = draw.textlength(kicker.upper(), font=kf)
        draw.text(((W - kw) / 2, y), kicker.upper(), font=kf, fill=primary)
        y += 80
    # Headline auto-fit, centred, <=4 lines
    headline = str(scene.get("headline") or spec.get("topic") or "")
    for size in (118, 104, 92, 80, 68):
        font = _font(repo_root, size)
        lines = _wrap(draw, headline, font, 880)
        if len(lines) <= 4:
            break
    for line in lines[:4]:
        lw = draw.textlength(line, font=font)
        draw.text(((W - lw) / 2, y), line, font=font, fill=ink)
        y += int(size * 1.12)
    y += 30
    body = str(scene.get("body") or "")
    if body and body.strip().lower() != headline.strip().lower():
        bf = _font(repo_root, 52, bold=False)
        for line in _wrap(draw, body, bf, 840)[:4]:
            lw = draw.textlength(line, font=bf)
            draw.text(((W - lw) / 2, y), line, font=bf, fill=ink)
            y += 66
        y += 20
    checklist = [str(x) for x in scene.get("checklist", [])][:3]
    cf = _font(repo_root, 50)
    for item in checklist:
        if y > 1080:
            break
        draw.rounded_rectangle([140, y, 940, y + 92], radius=24,
                               fill=(0, 0, 0, 100), outline=primary + (160,), width=3)
        text = item if draw.textlength(item, font=cf) <= 720 else \
            textwrap.shorten(item, width=34, placeholder="…")
        draw.text((190, y + 18), "✓", font=cf, fill=primary)
        draw.text((250, y + 18), text, font=cf, fill=ink)
        y += 112
    keyword = str(scene.get("keyword") or "")
    if keyword:
        kf = _font(repo_root, 54)
        label = f"Comment {keyword}"
        kw = draw.textlength(label, font=kf)
        draw.rounded_rectangle([(W - kw) / 2 - 44, 1130, (W + kw) / 2 + 44, 1230],
                               radius=50, fill=primary)
        draw.text(((W - kw) / 2, 1152), label, font=kf,
                  fill=_rgb(pal.get("onPrimary"), (0, 0, 0)))
    # Caption pill in reserved band (62-72% height), narration text
    narration = str(scene.get("narration") or "")
    if narration:
        cap_font = _font(repo_root, 56)
        cap_lines = _wrap(draw, narration, cap_font, 760)[:2]
        box_h = 56 + len(cap_lines) * 70
        draw.rounded_rectangle([110, 1270, 910, 1270 + box_h], radius=32,
                               fill=(0, 0, 0, 190))
        cy = 1298
        for line in cap_lines:
            lw = draw.textlength(line, font=cap_font)
            draw.text(((1020 - lw) / 2, cy), line, font=cap_font, fill=(255, 255, 255))
            cy += 70
    dest.parent.mkdir(parents=True, exist_ok=True)
    img.save(dest, format="PNG")
    return dest


def render_fast(spec: dict[str, Any], durations: list[float], mixed_audio: Path,
                output_dir: Path, repo_root: Path, ffmpeg_exe: str) -> dict[str, Path]:
    """Render reel.mp4 + cover.jpg from scene cards via FFmpeg zoompan."""
    scenes = spec.get("scenes", [])
    if not scenes:
        raise RuntimeError("fast renderer: no scenes")
    cards = [render_scene_card(spec, scene, repo_root,
                               output_dir / f"fast_card_{i}.png")
             for i, scene in enumerate(scenes, start=1)]
    fps = 24
    inputs: list[str] = []
    filters: list[str] = []
    for i, (card, dur) in enumerate(zip(cards, durations)):
        inputs += ["-loop", "1", "-t", f"{dur:.2f}", "-i", str(card)]
        frames = max(1, round(dur * fps))
        filters.append(
            f"[{i}:v]scale=1200:2133,zoompan=z='1+0.08*on/{frames}'"
            f":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
            f":d={frames}:s={W}x{H}:fps={fps},"
            f"fade=t=in:st=0:d=0.25,fade=t=out:st={max(0.0, dur - 0.25):.2f}:d=0.25,"
            f"setsar=1[v{i}]")
    concat = "".join(f"[v{i}]" for i in range(len(cards)))
    filters.append(f"{concat}concat=n={len(cards)}:v=1:a=0[vout]")
    video = output_dir / "reel.mp4"
    cmd = [ffmpeg_exe, "-y", *inputs, "-i", str(mixed_audio),
           "-filter_complex", ";".join(filters),
           "-map", "[vout]", "-map", f"{len(cards)}:a",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k",
           "-t", f"{sum(durations):.2f}", str(video)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if proc.returncode != 0 or not video.exists() or video.stat().st_size < 50_000:
        raise RuntimeError(f"fast renderer ffmpeg failed: {(proc.stderr or '')[-1200:]}")
    cover = output_dir / "cover.jpg"
    subprocess.run([ffmpeg_exe, "-y", "-ss", "1.2", "-i", str(video),
                    "-frames:v", "1", "-q:v", "3", str(cover)],
                   check=True, capture_output=True)
    logger.info("Fast fallback reel: %d scenes, %.1fs", len(cards), sum(durations))
    return {"video": video, "cover": cover, "audio": mixed_audio}
