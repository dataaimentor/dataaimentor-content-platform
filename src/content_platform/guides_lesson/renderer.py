"""Deterministic Pillow+FFmpeg guides-lesson renderer.

Single labelled renderer, fail-closed: no voice audio -> raise (never
tone/silence/slideshow fallback). Guides structure exactly: 1.0s
poster (hook/cover) -> content scenes -> 1.0s logo outro
(follow + comment KEYWORD for PDF, spoken/on-screen).
type with easing motion every frame.
"""
from __future__ import annotations

import json
import math
import subprocess
from content_platform.utils.ffmpeg_bin import ffmpeg as _ffmpeg_bin
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .contract import (CANVAS, CAPTION_BAND, OUTRO_SECONDS, POSTER_SECONDS,
                       SAFE, LessonSpec, Scene, contrast, validate)

W, H = CANVAS
BG = (13, 18, 38); PANEL = (24, 33, 64); INK = (245, 247, 255)
MUTED = (174, 186, 220); ACCENT = (255, 196, 0); GOOD = (52, 211, 153)
BAD = (248, 113, 113); CODE_BG = (8, 11, 24)
FONT_DIRS = ["/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/truetype/liberation"]
FPS = 24

def _rgb(h, default):
    try:
        h = str(h).lstrip("#")
        return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))
    except Exception:
        return default

def _blend(a, b, f=0.18):
    return tuple(round(a[i] + (b[i]-a[i])*f) for i in range(3))

def _pal(spec):
    """Poster-maker palette for content/outro; default navy/yellow if none.
    Contrast was validated in contract.validate (>=4.5 fg/bg)."""
    pal = getattr(spec, "palette", None) or {}
    if not pal.get("background"):
        return {"bg": BG, "panel": PANEL, "ink": INK, "muted": MUTED, "accent": ACCENT}
    bg = _rgb(pal.get("background"), BG); ink = _rgb(pal.get("foreground"), INK)
    return {"bg": bg, "panel": _blend(bg, ink, 0.14), "ink": ink,
            "muted": _rgb(pal.get("muted"), MUTED),
            "accent": _rgb(pal.get("accent"), ACCENT)}

def _on_accent(accent):
    return (15, 15, 25) if contrast((15, 15, 25), accent) >= contrast((255, 255, 255), accent) else (255, 255, 255)


def _font(size: int, bold: bool = True, mono: bool = False) -> ImageFont.FreeTypeFont:
    names = (["DejaVuSansMono-Bold.ttf", "LiberationMono-Bold.ttf"] if mono
             else ["DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"] if bold
             else ["DejaVuSans.ttf", "LiberationSans-Regular.ttf"])
    for d in FONT_DIRS:
        for n in names:
            p = Path(d) / n
            if p.exists():
                return ImageFont.truetype(str(p), size)
    return ImageFont.load_default(size=size)  # type: ignore[arg-type]


def fit_font(draw: ImageDraw.ImageDraw, text: str, max_w: int,
             start: int, floor: int = 44, mono: bool = False) -> ImageFont.FreeTypeFont:
    """Auto-fit with hard floor; below floor caller must shorten text."""
    size = start
    while size > floor:
        f = _font(size, mono=mono)
        if draw.textlength(text, font=f) <= max_w:
            return f
        size -= 6
    f = _font(floor, mono=mono)
    if draw.textlength(text, font=f) > max_w:
        raise ValueError(f"text does not fit at font floor {floor}: {text!r}")
    return f


def fit_line(draw: ImageDraw.ImageDraw, text: str, max_w: int, start: int,
             floor: int = 44, mono: bool = False) -> tuple[ImageFont.FreeTypeFont, str]:
    """Like fit_font, but shortens the text word by word (ending in "…")
    instead of failing the render when it still does not fit at the floor.
    24 Dec 2026: both reels failed on "✗ Broken: Star Schema Grain Mistakes That"."""
    try:
        return fit_font(draw, text, max_w, start, floor=floor, mono=mono), text
    except ValueError:
        pass
    f = _font(floor, mono=mono)
    words = text.split()
    while len(words) > 1:
        words.pop()
        cand = " ".join(words).rstrip(" ,;:-") + "…"
        if draw.textlength(cand, font=f) <= max_w:
            return f, cand
    cand = text
    while len(cand) > 1 and draw.textlength(cand + "…", font=f) > max_w:
        cand = cand[:-1]
    return f, cand + "…"


def _wrap(draw, text, font, max_w):
    lines, cur = [], ""
    for word in text.split():
        t = f"{cur} {word}".strip()
        if draw.textlength(t, font=font) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur); cur = word
    if cur:
        lines.append(cur)
    return lines


def _ease(t: float) -> float:
    return 1 - (1 - min(max(t, 0), 1)) ** 3


def _rr(d, box, r, **kw):
    d.rounded_rectangle(box, radius=r, **kw)


def draw_scene(spec: LessonSpec, scene: Scene, t: float, idx: int) -> Image.Image:
    """t = progress 0..1 within scene. All important content in safe zone."""
    pal = _pal(spec)
    assert contrast(pal["ink"], pal["bg"]) >= 4.5
    img = Image.new("RGB", (W, H), pal["bg"])
    d = ImageDraw.Draw(img, "RGBA")
    # animated background grid (motion, decorative only)
    off = int(40 * t)
    for x in range(-80 + off, W, 90):
        d.line([(x, 0), (x - 300, H)], fill=(255, 255, 255, 14), width=2)
    x0, x1 = SAFE["left"], W - SAFE["right"]
    # header: eyebrow + keyword pill (small, rail-clear)
    d.text((x0, SAFE["top"] + 18), "@dataaimentor", font=_font(36), fill=pal["muted"])
    pill = f"Comment {spec.keyword}"
    pf = _font(32)
    pw = d.textlength(pill, font=pf) + 44
    _rr(d, [x1 - pw, SAFE["top"] + 8, x1, SAFE["top"] + 66], 29, fill=pal["accent"])
    d.text((x1 - pw + 22, SAFE["top"] + 20), pill, font=pf, fill=_on_accent(pal["accent"]))
    # headline (cover-hook on scene 0)
    rise = int(46 * (1 - _ease(min(t * 2.2, 1))))
    hf = _font(92 if idx == 0 else 76)
    lines = _wrap(d, scene.headline, hf, x1 - x0)
    if len(lines) > 3:
        hf = _font(64); lines = _wrap(d, scene.headline, hf, x1 - x0)
    y = 330 + rise
    for ln in lines:
        d.text((x0, y), ln, font=hf, fill=pal["ink"]); y += int(hf.size * 1.12)
    d.rectangle([x0, y + 8, x0 + int(180 * _ease(t * 1.6)), y + 20], fill=pal["accent"])
    y += 56
    if scene.body:
        bf = _font(44, bold=False)
        for ln in _wrap(d, scene.body, bf, x1 - x0)[:2]:
            d.text((x0, y), ln, font=bf, fill=pal["muted"]); y += 56
        y += 18
    panel = [x0, y, x1, CAPTION_BAND[0] - 36]
    _rr(d, panel, 36, fill=pal["panel"], outline=_blend(pal["bg"], pal["ink"], 0.45), width=3)
    _visual(d, scene, panel, max(t, 0.9) if idx == 0 else t, pal)
    # caption band: narration chunk, <=7 words, safe
    words = scene.narration.split()
    chunk = max(1, math.ceil(len(words) / 3))
    part = min(2, int(t * 3))
    cap = " ".join(words[part * chunk:(part + 1) * chunk])
    cf = _font(46)
    cl = _wrap(d, cap, cf, x1 - x0 - 80)[:2]
    cy = CAPTION_BAND[0] + 26
    _rr(d, [x0, CAPTION_BAND[0], x1 - 90, CAPTION_BAND[0] + 44 + 58 * len(cl)], 28,
        fill=(0, 0, 0, 190))
    for ln in cl:
        d.text((x0 + 36, cy), ln, font=cf, fill=INK); cy += 58
    return img


def _visual(d, scene: Scene, panel, t: float, pal=None) -> None:
    pal = pal or {"ink": INK, "muted": MUTED, "accent": ACCENT, "bg": BG, "panel": PANEL}
    x0, y0, x1, y1 = panel
    pad = 44; ix0, ix1 = x0 + pad, x1 - pad
    if scene.type in ("code", "terminal"):
        _rr(d, [ix0, y0 + 36, ix1, y1 - 36], 24, fill=CODE_BG)
        for j, c in enumerate((BAD, ACCENT, GOOD)):
            d.ellipse([ix0 + 28 + j * 44, y0 + 62, ix0 + 56 + j * 44, y0 + 90], fill=c)
        shown = max(1, int(len(scene.code) * _ease(t * 1.4)))
        yy = y0 + 128
        for line in scene.code[:shown]:
            f = fit_font(d, line or " ", ix1 - ix0 - 64, 40, floor=30, mono=True)
            col = GOOD if line.strip().startswith(("#", "--", "✓")) else pal["ink"]
            d.text((ix0 + 32, yy), line, font=f, fill=col); yy += max(54, (y1 - y0 - 180) // max(len(scene.code), 1))
    elif scene.type == "stat":
        num = scene.stat
        f = fit_font(d, num, ix1 - ix0, 230, floor=110)
        tw = d.textlength(num, font=f)
        scale_y = y0 + 90 + int(30 * (1 - _ease(t * 2)))
        d.text(((W - tw) / 2, scale_y), num, font=f, fill=pal["accent"])
        lf = _font(46, bold=False)
        for i, ln in enumerate(_wrap(d, scene.stat_label, lf, ix1 - ix0)[:2]):
            tw2 = d.textlength(ln, font=lf)
            d.text(((W - tw2) / 2, y1 - 190 + i * 56), ln, font=lf, fill=pal["muted"])
        bw = int((ix1 - ix0) * _ease(t * 1.5))
        d.rectangle([ix0, y1 - 64, ix0 + bw, y1 - 44], fill=GOOD)
    elif scene.type in ("flow", "points", "compare", "scenario", "hook", "recap"):
        items = scene.items or [scene.body or scene.headline]
        n = len(items)
        row_h = (y1 - y0 - 72) // max(n, 1)
        for i, it in enumerate(items):
            p = max(0.45, _ease(min(max(t * 1.8 - i * 0.18, 0), 1)))  # content visible frame 1, no empty panel
            if p <= 0:
                continue
            slide = int(70 * (1 - p))
            ry = y0 + 40 + i * row_h
            bad = it.strip().startswith(("✗", "X ", "Before"))
            good = it.strip().startswith(("✓", "After"))
            _rr(d, [ix0 + slide, ry, ix1, ry + row_h - 18], 22,
                fill=(58, 30, 44) if bad else (22, 58, 48) if good else _blend(pal["panel"], pal["ink"], 0.10))
            d.ellipse([ix0 + 24 + slide, ry + 22, ix0 + 76 + slide, ry + 74],
                      fill=BAD if bad else GOOD if good else pal["accent"])
            nf = _font(36)
            d.text((ix0 + 40 + slide, ry + 28), str(i + 1), font=nf, fill=(15, 15, 25))
            f, shown = fit_line(d, it, ix1 - ix0 - 150, 52, floor=34)
            d.text((ix0 + 104 + slide, ry + max(24, row_h//2 - 30)), shown, font=f, fill=pal["ink"])


def _centre(d, text, y, font, fill):
    d.text(((W - d.textlength(text, font=font)) / 2, y), text, font=font, fill=fill)


def draw_poster(spec: LessonSpec, t: float = 0.5) -> Image.Image:
    """1s poster: readable hook/cover, keyword pill, brand. Frame 0."""
    pal = _pal(spec)
    img = Image.new("RGB", (W, H), pal["bg"]); d = ImageDraw.Draw(img, "RGBA")
    x0, x1 = SAFE["left"], W - SAFE["right"]
    _centre(d, "@dataaimentor", SAFE["top"] + 30, _font(40), pal["muted"])
    hf = _font(104); lines = _wrap(d, spec.hook, hf, x1 - x0)
    if len(lines) > 4:
        hf = _font(84); lines = _wrap(d, spec.hook, hf, x1 - x0)
    y = 520
    for ln in lines:
        _centre(d, ln, y, hf, pal["ink"]); y += int(hf.size * 1.15)
    d.rectangle([W//2 - 90, y + 30, W//2 + 90, y + 46], fill=pal["accent"])
    pill = f"Comment {spec.keyword} for the free PDF"
    pf, pill = fit_line(d, pill, x1 - x0 - 80, 44, floor=34)
    pw = d.textlength(pill, font=pf) + 72
    _rr(d, [(W-pw)/2, y + 110, (W+pw)/2, y + 110 + pf.size + 44], 40, fill=pal["accent"])
    _centre(d, pill, y + 132, pf, _on_accent(pal["accent"]))
    _centre(d, spec.topic, CAPTION_BAND[0] + 40, _font(42, bold=False), pal["muted"])
    return img


def draw_outro(spec: LessonSpec, t: float = 0.5) -> Image.Image:
    """Final 1s: logo + follow + comment KEYWORD for PDF."""
    pal = _pal(spec)
    img = Image.new("RGB", (W, H), pal["bg"]); d = ImageDraw.Draw(img, "RGBA")
    cx, cy, r = W // 2, 620, 150
    d.ellipse([cx-r, cy-r, cx+r, cy+r], fill=pal["accent"])
    _centre(d, "D", cy - 82, _font(150), _on_accent(pal["accent"]))
    _centre(d, "Data AI Mentor", 840, _font(76), pal["ink"])
    _centre(d, "Follow @dataaimentor", 980, _font(54), GOOD)
    lines = _wrap(d, f"Comment {spec.keyword} for the free PDF", _font(58), W - 180)
    y = 1100
    for ln in lines:
        _centre(d, ln, y, _font(58), pal["ink"]); y += 72
    return img



def render(spec: LessonSpec, out_dir: Path, audio_path: Path,
           scene_seconds: float = 5.0, poster_path=None) -> dict:
    """Render 1s poster + content + 1s outro reel.mp4 + cover.jpg."""
    blockers = validate(spec)
    if blockers:
        raise ValueError("contract blockers: " + "; ".join(blockers))
    if not audio_path.exists() or audio_path.stat().st_size < 10_000:
        raise FileNotFoundError(f"voice audio missing/small: {audio_path} "
                                "(fail-closed, no tone fallback)")
    out_dir.mkdir(parents=True, exist_ok=True)
    frames = out_dir / "frames"; frames.mkdir(exist_ok=True)
    total = 0
    def _emit(img):
        nonlocal total
        img.save(frames / f"{total:05d}.jpg", quality=88); total += 1
    poster_img = None
    if poster_path and Path(poster_path).exists():
        # Maker/critic-chosen cover IS the 1s poster + cover.jpg.
        with Image.open(poster_path) as _p:
            poster_img = _p.convert("RGB").resize((W, H))
    for f in range(int(POSTER_SECONDS * FPS)):          # 1.0s poster
        _emit(poster_img.copy() if poster_img is not None else draw_poster(spec, f / FPS))
    for idx, scene in enumerate(spec.scenes):          # content
        n = int(scene_seconds * FPS)
        for f in range(n):
            _emit(draw_scene(spec, scene, f / max(n - 1, 1), idx))
    for f in range(int(OUTRO_SECONDS * FPS)):           # 1.0s logo outro
        _emit(draw_outro(spec, f / FPS))
    cover = out_dir / "cover.jpg"
    (poster_img if poster_img is not None else draw_poster(spec, 0.25)).save(cover, quality=92)
    video = out_dir / "reel.mp4"
    cmd = [_ffmpeg_bin(), "-y", "-framerate", str(FPS), "-i", str(frames / "%05d.jpg"),
           "-i", str(audio_path), "-c:v", "libx264", "-pix_fmt", "yuv420p",
           "-r", str(FPS), "-c:a", "aac", "-shortest",
           "-movflags", "+faststart", str(video)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not video.exists():
        raise RuntimeError(f"ffmpeg failed: {r.stderr[-800:]}")
    meta = {"renderer": spec.renderer, "cover": str(cover), "video": str(video),
            "thumb_offset_ms": 250, "share_to_feed": True,
            "poster_seconds": POSTER_SECONDS, "outro_seconds": OUTRO_SECONDS,
            "poster_source": "poster_maker_critic" if poster_img is not None else "renderer_default",
            "duration_seconds": POSTER_SECONDS + OUTRO_SECONDS + scene_seconds * len(spec.scenes),
            **spec.tags()}
    (out_dir / "render_meta.json").write_text(json.dumps(meta, indent=2))
    return meta
