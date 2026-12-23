"""Poster-design tools for the 1-second @dataaimentor Reel cover.

Open-source / free only, no API keys, no paid services:
- Pillow (HPND) rendering + thumbnail scoring, stdlib otherwise.
- OFL Google Fonts catalogue (metadata only; nothing is downloaded).
- Lucide/Tabler-style icon names (ISC/MIT families) with original,
  simple-shape SVG path data drawn for this module.
- Openverse (api.openverse.org) CC0/CC-BY asset search, no key needed.
- Optional local tools (tesseract, rembg) are used only if already
  installed; every optional path degrades gracefully with
  ``{"available": False, ...}`` instead of raising.

Every public function accepts either positional arguments or a single
dict (MCP-style), and returns a JSON-serialisable dict. Runs the same
locally and in GitHub Actions.
"""
from __future__ import annotations

import colorsys
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import textwrap
from functools import lru_cache
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

WIDTH, HEIGHT = 1080, 1920
SAFE_TOP, SAFE_BOTTOM, SAFE_SIDES = 210, 360, 64
MAX_HOOK_CHARS = 46
HANDLE = "@dataaimentor"
# Five cover styles; "number" is accepted as an alias of "stat".
COVER_STYLES = ["icon", "stat", "versus", "question", "warning"]
_STYLE_ALIASES = {"number": "stat", "big-icon": "icon", "tiles": "versus"}

# ---------------------------------------------------------------- colours

_NAMED = {"black": (0, 0, 0), "white": (255, 255, 255)}


def _parse_colour(value) -> tuple[int, int, int]:
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        return tuple(max(0, min(255, int(round(float(c))))) for c in value[:3])  # type: ignore[return-value]
    text = str(value).strip().lower()
    if text in _NAMED:
        return _NAMED[text]
    text = text.lstrip("#")
    if len(text) == 3:
        text = "".join(ch * 2 for ch in text)
    if len(text) != 6 or not re.fullmatch(r"[0-9a-f]{6}", text):
        raise ValueError(f"unrecognised colour: {value!r} (want #rrggbb)")
    return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _hex(rgb) -> str:
    return "#%02x%02x%02x" % tuple(int(c) for c in rgb[:3])


def _luminance(rgb) -> float:
    def channel(c: int) -> float:
        c = c / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (channel(c) for c in rgb[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _ratio(fg_rgb, bg_rgb) -> float:
    lo, hi = sorted((_luminance(fg_rgb), _luminance(bg_rgb)))
    return (hi + 0.05) / (lo + 0.05)


def palette_contrast(fg, bg=None) -> dict:
    """WCAG 2.x contrast ratio for a foreground/background pair."""
    if isinstance(fg, dict):
        fg, bg = fg.get("fg", fg.get("foreground")), fg.get("bg", fg.get("background"))
    fg_rgb, bg_rgb = _parse_colour(fg), _parse_colour(bg)
    ratio = _ratio(fg_rgb, bg_rgb)
    return {
        "fg": _hex(fg_rgb), "bg": _hex(bg_rgb),
        "ratio": round(ratio, 4), "contrast_ratio": round(ratio, 4),
        "pass": ratio >= 4.5, "passes": ratio >= 4.5,
        "aa_normal": ratio >= 4.5, "aa_large": ratio >= 3.0,
        "aaa_normal": ratio >= 7.0, "threshold": 4.5,
    }


def _hsl_hex(h: float, s: float, lightness: float) -> str:
    r, g, b = colorsys.hls_to_rgb(h % 1.0, max(0.0, min(1.0, lightness)),
                                  max(0.0, min(1.0, s)))
    return _hex((round(r * 255), round(g * 255), round(b * 255)))


def _force_contrast(colour: str, against: str, minimum: float = 4.5) -> str:
    """Walk lightness away from `against` until contrast is guaranteed."""
    rgb = _parse_colour(colour)
    h, lightness, s = colorsys.rgb_to_hls(*(c / 255 for c in rgb))
    darken = _luminance(_parse_colour(against)) > 0.35
    for _ in range(101):
        candidate = _hsl_hex(h, s, lightness)
        if _ratio(_parse_colour(candidate), _parse_colour(against)) >= minimum:
            return candidate
        lightness += -0.01 if darken else 0.01
        if not 0.0 <= lightness <= 1.0:
            break
    # Black or white always clears 4.5 against any colour.
    return "#000000" if _ratio((0, 0, 0), _parse_colour(against)) >= \
        _ratio((255, 255, 255), _parse_colour(against)) else "#ffffff"


def suggest_palette(seed=None, topic=None) -> dict:
    """Deterministic HSL palette for a seed/topic, contrast-guaranteed.

    Same seed/topic always yields the same palette (stable across runs
    and machines); foreground and accent both clear WCAG AA (>=4.5)
    against the background by construction.
    """
    if isinstance(seed, dict):
        topic = seed.get("topic", topic)
        seed = seed.get("seed", topic)
    key = str(seed if seed is not None else (topic or "dataaimentor"))
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    hue = digest[0] / 255.0
    dark = digest[1] % 3 != 0  # mostly dark jewel, sometimes light paper
    if dark:
        background = _hsl_hex(hue, 0.55, 0.10 + (digest[2] % 5) * 0.01)
        foreground = _force_contrast(_hsl_hex(hue, 0.25, 0.96), background)
    else:
        background = _hsl_hex(hue, 0.45, 0.93)
        foreground = _force_contrast(_hsl_hex(hue, 0.60, 0.12), background)
    accent = _force_contrast(_hsl_hex(hue + 0.45, 0.85, 0.45 if dark else 0.38),
                             background)
    muted = _force_contrast(_hsl_hex(hue, 0.30, 0.75 if dark else 0.30),
                            background)
    return {
        "seed": key, "topic": topic, "theme": "dark" if dark else "light",
        "background": background, "bg": background,
        "foreground": foreground, "fg": foreground, "text": foreground,
        "accent": accent, "muted": muted,
        "contrast": round(_ratio(_parse_colour(foreground),
                                 _parse_colour(background)), 4),
        "accent_contrast": round(_ratio(_parse_colour(accent),
                                        _parse_colour(background)), 4),
        "pass": True, "passes": True,
    }


# ---------------------------------------------------------------- catalogues

_FONTS = [
    ("Inter", [400, 600, 700, 800, 900]), ("Poppins", [400, 600, 700, 800]),
    ("Montserrat", [400, 600, 700, 800, 900]), ("Roboto", [400, 500, 700, 900]),
    ("Open Sans", [400, 600, 700, 800]), ("Lato", [400, 700, 900]),
    ("Oswald", [400, 500, 600, 700]), ("Archivo", [400, 600, 700, 800, 900]),
    ("Space Grotesk", [400, 500, 600, 700]), ("Caveat", [400, 600, 700]),
    ("Kalam", [300, 400, 700]), ("Patrick Hand", [400]),
    ("JetBrains Mono", [400, 600, 700, 800]),
    ("IBM Plex Mono", [400, 500, 600, 700]), ("Fira Code", [400, 600, 700]),
]
_FONT_CACHE_DIRS = [
    os.environ.get("POSTER_FONT_CACHE", ""),
    str(Path.home() / ".cache" / "content-platform" / "fonts"),
    "assets/fonts", "/usr/share/fonts",
]


@lru_cache(maxsize=64)
def _cached_font_path(name: str):
    needle = re.sub(r"[^a-z0-9]", "", name.lower())
    for base in _FONT_CACHE_DIRS:
        if not base or not Path(base).is_dir():
            continue
        for path in Path(base).rglob("*.[to]tf"):
            if needle in re.sub(r"[^a-z0-9]", "", path.stem.lower()):
                return str(path)
    return None


def font_catalog(query=None) -> dict:
    """OFL Google Fonts catalogue. Metadata + local-cache check only.

    No download is required or attempted; rendering falls back to a
    locally installed DejaVu when a catalogue font is not cached.
    """
    if isinstance(query, dict):
        query = query.get("query")
    fonts = []
    for name, weights in _FONTS:
        if query and str(query).lower() not in name.lower():
            continue
        cache_path = _cached_font_path(name)
        fonts.append({
            "name": name, "family": name, "licence": "OFL-1.1",
            "license": "OFL-1.1", "source": "Google Fonts",
            "weights": weights, "cached": cache_path is not None,
            "cache_path": cache_path,
        })
    return {"available": True, "count": len(fonts), "fonts": fonts,
            "download_required": False,
            "fallback": "DejaVu Sans Bold (local system font)"}


# Original simple-shape path data (24x24 grid) under Lucide/Tabler-style
# names; geometry drawn for this module, not copied from either set.
_ICONS = {
    "database": ("data storage sql table",
                 "M4 5a8 3 0 1 0 16 0a8 3 0 1 0-16 0M4 5v14a8 3 0 0 0 16 0V5"
                 "M4 12a8 3 0 0 0 16 0"),
    "chart-bar": ("chart graph analytics stats",
                  "M4 20V10M10 20V4M16 20v-8M22 20H2"),
    "code": ("code programming developer",
             "M8 6l-6 6 6 6M16 6l6 6-6 6M13 4l-2 16"),
    "alert-triangle": ("warning danger mistake alert",
                       "M12 3L2 21h20L12 3zM12 10v5M12 18.5v.5"),
    "help-circle": ("question why help",
                    "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z"
                    "M9.5 9a2.5 2.5 0 1 1 3.4 2.3c-.6.3-.9.8-.9 1.7M12 17v.5"),
    "check": ("check success done correct", "M4 12.5l5 5L20 6.5"),
    "x": ("cross wrong no close", "M5 5l14 14M19 5L5 19"),
    "arrow-right": ("arrow next forward", "M3 12h17M14 5l7 7-7 7"),
    "zap": ("bolt lightning fast speed", "M13 2L4 14h6l-1 8 9-12h-6l1-8z"),
    "book-open": ("book guide pdf learn",
                  "M12 6c-2-1.5-5-2-8-2v14c3 0 6 .5 8 2 2-1.5 5-2 8-2V4"
                  "c-3 0-6 .5-8 2zM12 6v14"),
    "clock": ("clock time schedule",
              "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3.5 2"),
    "search": ("search find query",
               "M10.5 18a7.5 7.5 0 1 0 0-15 7.5 7.5 0 0 0 0 15zM16 16l5.5 5.5"),
    "layers": ("layers stack architecture",
               "M12 3l9 5-9 5-9-5 9-5zM3 13l9 5 9-5M3 17.5l9 5 9-5"),
    "cpu": ("cpu chip ai model compute",
            "M7 7h10v10H7zM10 10h4v4h-4zM9 2v3M15 2v3M9 19v3M15 19v3"
            "M2 9h3M2 15h3M19 9h3M19 15h3"),
    "git-branch": ("git branch version",
                   "M6 4a2 2 0 1 0 0 .01M6 20a2 2 0 1 0 0 .01"
                   "M18 8a2 2 0 1 0 0 .01M6 6v12M18 10c0 5-7 3-10 6"),
    "shield": ("shield security safe",
               "M12 3l8 3v6c0 5-3.5 7.5-8 9-4.5-1.5-8-4-8-9V6l8-3z"
               "M9 12l2.2 2.2L15.5 10"),
}


def icon_catalog(query=None) -> dict:
    """Lucide (ISC) / Tabler (MIT) style icons with inline SVG strings."""
    if isinstance(query, dict):
        query = query.get("query")
    icons = []
    for name, (tags, path) in _ICONS.items():
        if query and str(query).lower() not in f"{name} {tags}":
            continue
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" '
               'viewBox="0 0 24 24" fill="none" stroke="currentColor" '
               'stroke-width="2" stroke-linecap="round" '
               f'stroke-linejoin="round"><path d="{path}"/></svg>')
        icons.append({"name": name, "tags": tags.split(), "path": path,
                      "svg": svg, "licence": "ISC/MIT-style, original geometry",
                      "license": "ISC/MIT-style, original geometry"})
    return {"available": True, "count": len(icons), "icons": icons,
            "sources": ["Lucide (ISC)", "Tabler Icons (MIT)"]}


# ---------------------------------------------------------------- rendering

_FONT_PATHS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "/opt/homebrew/share/fonts/DejaVuSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/arial.ttf",
]


def _font(size: int, bold: bool = True):
    from PIL import ImageFont
    env = os.environ.get("POSTER_FONT_PATH")
    candidates = ([env] if env else []) + _FONT_PATHS
    if not bold:
        candidates = [c.replace("-Bold", "") for c in candidates] + candidates
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            try:
                return ImageFont.truetype(candidate, int(size))
            except OSError:
                continue
    try:
        return ImageFont.load_default(size=int(size))
    except TypeError:  # very old Pillow
        return ImageFont.load_default()


def _text_size(draw, text: str, font) -> tuple[int, int]:
    box = draw.textbbox((0, 0), text, font=font)
    return box[2] - box[0], box[3] - box[1]


def _fit_lines(draw, text: str, max_width: int, start: int, minimum: int,
               max_lines: int = 4):
    """Auto-fit: shrink until wrapped headline fits width + line budget."""
    size = start
    while size >= minimum:
        font = _font(size)
        # ~0.58em average glyph width for bold sans; verified per line below.
        chars = max(6, int(max_width / (size * 0.58)))
        lines = textwrap.wrap(text, width=chars) or [text]
        if len(lines) <= max_lines and all(
                _text_size(draw, line, font)[0] <= max_width for line in lines):
            return font, lines, size
        size -= 6
    font = _font(minimum)
    chars = max(6, int(max_width / (minimum * 0.58)))
    return font, (textwrap.wrap(text, width=chars) or [text])[:max_lines], minimum


def _draw_centred(draw, cx, y, text, font, fill):
    width, height = _text_size(draw, text, font)
    draw.text((cx - width / 2, y), text, font=font, fill=fill)
    return height


def _focal_icon(draw, icon: str, cx, cy, radius, accent, bg, fg):
    """One big focal glyph, drawn with simple Pillow shapes."""
    draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius],
                 fill=accent)
    ink = "#000000" if _ratio((0, 0, 0), _parse_colour(accent)) >= \
        _ratio((255, 255, 255), _parse_colour(accent)) else "#ffffff"
    r, w = radius * 0.58, max(10, int(radius * 0.09))
    name = (icon or "zap").lower()
    if name == "database":
        for dy in (-0.55, 0.0, 0.55):
            draw.ellipse([cx - r, cy + dy * r - r * 0.28,
                          cx + r, cy + dy * r + r * 0.28], outline=ink, width=w)
        draw.line([cx - r, cy - r * 0.55, cx - r, cy + r * 0.55], fill=ink, width=w)
        draw.line([cx + r, cy - r * 0.55, cx + r, cy + r * 0.55], fill=ink, width=w)
    elif name in ("chart-bar", "chart", "bar-chart"):
        for i, frac in enumerate((0.45, 0.95, 0.65)):
            x = cx - r + i * r * 0.75
            draw.rectangle([x, cy + r - 2 * r * frac, x + r * 0.45, cy + r],
                           fill=ink)
    elif name == "code":
        _draw_centred(draw, cx, cy - r * 0.62, "</>", _font(int(r * 1.15)), ink)
    elif name == "check":
        draw.line([cx - r * 0.8, cy, cx - r * 0.2, cy + r * 0.65,
                   cx + r * 0.85, cy - r * 0.7], fill=ink, width=w * 2,
                  joint="curve")
    elif name == "search":
        draw.ellipse([cx - r * 0.85, cy - r * 0.85, cx + r * 0.45, cy + r * 0.45],
                     outline=ink, width=w * 2)
        draw.line([cx + r * 0.35, cy + r * 0.35, cx + r * 0.9, cy + r * 0.9],
                  fill=ink, width=w * 2)
    elif name == "clock":
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=ink, width=w * 2)
        draw.line([cx, cy, cx, cy - r * 0.65], fill=ink, width=w * 2)
        draw.line([cx, cy, cx + r * 0.5, cy + r * 0.3], fill=ink, width=w * 2)
    elif name == "layers":
        for dy in (-0.55, 0.0, 0.55):
            draw.polygon([(cx, cy + dy * r - r * 0.35), (cx + r, cy + dy * r),
                          (cx, cy + dy * r + r * 0.35), (cx - r, cy + dy * r)],
                         outline=ink, width=w)
    elif name == "cpu":
        draw.rectangle([cx - r * 0.75, cy - r * 0.75, cx + r * 0.75,
                        cy + r * 0.75], outline=ink, width=w * 2)
        draw.rectangle([cx - r * 0.3, cy - r * 0.3, cx + r * 0.3,
                        cy + r * 0.3], fill=ink)
    elif name == "book-open":
        draw.rectangle([cx - r * 0.85, cy - r * 0.7, cx + r * 0.85,
                        cy + r * 0.7], outline=ink, width=w * 2)
        draw.line([cx, cy - r * 0.7, cx, cy + r * 0.7], fill=ink, width=w)
    else:  # zap and any unknown icon: bold bolt
        draw.polygon([(cx + r * 0.25, cy - r), (cx - r * 0.65, cy + r * 0.2),
                      (cx - r * 0.05, cy + r * 0.2), (cx - r * 0.25, cy + r),
                      (cx + r * 0.65, cy - r * 0.2), (cx + r * 0.05, cy - r * 0.2)],
                     fill=ink)


def render_poster(spec, out_path=None) -> dict:
    """Render the 1s poster/cover frame: 1080x1920 PNG via Pillow.

    spec: {hook (<=46 chars, enforced), keyword, style, icon, stat,
    left/right or versus, subtext, handle, palette:{background,
    foreground, accent}, font_scale}. Colours are contrast-checked and
    auto-corrected to WCAG AA; nothing important sits in the safe zones
    (top 210 / bottom 360 / sides 64).
    """
    if isinstance(spec, dict) and out_path is None:
        out_path = spec.get("out_path") or spec.get("path")
    if not isinstance(spec, dict) or not out_path:
        raise ValueError("render_poster needs a spec dict and out_path")
    hook = str(spec.get("hook") or spec.get("headline") or
               spec.get("title") or "").strip()
    if not hook:
        raise ValueError("poster hook is required")
    if len(hook) > MAX_HOOK_CHARS:
        raise ValueError(
            f"hook is {len(hook)} chars; max {MAX_HOOK_CHARS} for a 1s poster")
    style = _STYLE_ALIASES.get(str(spec.get("style") or "icon").lower(),
                               str(spec.get("style") or "icon").lower())
    if style not in COVER_STYLES:
        raise ValueError(f"unknown cover style {style!r}; use {COVER_STYLES}")
    palette_in = spec.get("palette") or {}
    suggested = suggest_palette(spec.get("seed") or hook,
                                spec.get("topic"))
    bg = _hex(_parse_colour(palette_in.get("background", palette_in.get(
        "bg", spec.get("background", suggested["background"])))))
    fg = _hex(_parse_colour(palette_in.get("foreground", palette_in.get(
        "fg", spec.get("foreground", suggested["foreground"])))))
    accent = _hex(_parse_colour(palette_in.get("accent",
                                               spec.get("accent",
                                                        suggested["accent"]))))
    adjusted = False
    if _ratio(_parse_colour(fg), _parse_colour(bg)) < 4.5:
        fg, adjusted = _force_contrast(fg, bg), True
    if _ratio(_parse_colour(accent), _parse_colour(bg)) < 3.0:
        accent, adjusted = _force_contrast(accent, bg, minimum=3.0), True
    keyword = re.sub(r"[^A-Za-z0-9]", "",
                     str(spec.get("keyword") or "")).upper()
    handle = str(spec.get("handle") or HANDLE)
    font_scale = float(spec.get("font_scale") or 1.0)

    from PIL import Image, ImageDraw
    image = Image.new("RGB", (WIDTH, HEIGHT), bg)
    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    acc = _parse_colour(accent)
    od.ellipse([WIDTH - 420, -260, WIDTH + 260, 420], fill=acc + (70,))
    od.ellipse([-300, HEIGHT - 480, 380, HEIGHT + 200], fill=acc + (55,))
    image = Image.alpha_composite(image.convert("RGBA"), overlay).convert("RGB")
    draw = ImageDraw.Draw(image)
    cx, content_w = WIDTH // 2, WIDTH - 2 * SAFE_SIDES
    bottom_limit = HEIGHT - SAFE_BOTTOM  # 1560

    # Handle inside the top safe boundary.
    _draw_centred(draw, cx, SAFE_TOP + 24, handle, _font(44), fg)

    # Hook headline, auto-fit, upper-middle of the safe band.
    start = int(124 * font_scale)
    font, lines, font_size = _fit_lines(draw, hook.upper(), content_w,
                                        start, 54)
    y = SAFE_TOP + 130
    line_h = int(font_size * 1.12)
    for line in lines:
        _draw_centred(draw, cx, y, line, font, fg)
        y += line_h
    focal_cy = min(max(y + 300, 980), bottom_limit - 300)

    # Exactly one focal object.
    if style == "icon":
        _focal_icon(draw, str(spec.get("icon") or "zap"), cx, focal_cy,
                    235, accent, bg, fg)
    elif style == "stat":
        stat = str(spec.get("stat") or spec.get("number") or
                   spec.get("value") or "10x")
        sfont, slines, _ = _fit_lines(draw, stat, content_w, 300, 90,
                                      max_lines=1)
        _draw_centred(draw, cx, focal_cy - 170, slines[0], sfont, accent)
        label = str(spec.get("stat_label") or spec.get("label") or "")
        if label:
            _draw_centred(draw, cx, focal_cy + 150, label.upper(),
                          _font(46), fg)
    elif style == "versus":
        pair = spec.get("versus") or [spec.get("left") or "BEFORE",
                                      spec.get("right") or "AFTER"]
        tile_w, tile_h, gap = 420, 430, 40
        x0 = cx - tile_w - gap // 2
        for i, label in enumerate(pair[:2]):
            x = x0 + i * (tile_w + gap)
            fill = accent if i == 1 else fg
            draw.rounded_rectangle([x, focal_cy - tile_h // 2, x + tile_w,
                                    focal_cy + tile_h // 2], radius=36,
                                   fill=fill)
            ink = "#000000" if _ratio((0, 0, 0), _parse_colour(fill)) >= \
                _ratio((255, 255, 255), _parse_colour(fill)) else "#ffffff"
            # Keep labels clear of the central VS badge.
            tfont, tlines, _ = _fit_lines(draw, str(label).upper(),
                                          tile_w - 150, 76, 36, max_lines=3)
            ty = focal_cy - len(tlines) * 44
            label_cx = x + tile_w // 2 + (-34 if i == 0 else 34)
            for line in tlines:
                _draw_centred(draw, label_cx, ty, line, tfont, ink)
                ty += int(tfont.size * 1.12) if hasattr(tfont, "size") else 84
        draw.ellipse([cx - 72, focal_cy - 72, cx + 72, focal_cy + 72],
                     fill=bg, outline=fg, width=6)
        _draw_centred(draw, cx, focal_cy - 42, "VS", _font(64), fg)
    elif style == "question":
        draw.ellipse([cx - 235, focal_cy - 235, cx + 235, focal_cy + 235],
                     fill=accent)
        ink = "#000000" if _ratio((0, 0, 0), _parse_colour(accent)) >= \
            _ratio((255, 255, 255), _parse_colour(accent)) else "#ffffff"
        _draw_centred(draw, cx, focal_cy - 190, "?", _font(380), ink)
    elif style == "warning":
        draw.polygon([(cx, focal_cy - 250), (cx + 270, focal_cy + 210),
                      (cx - 270, focal_cy + 210)], fill=accent)
        ink = "#000000" if _ratio((0, 0, 0), _parse_colour(accent)) >= \
            _ratio((255, 255, 255), _parse_colour(accent)) else "#ffffff"
        _draw_centred(draw, cx, focal_cy - 110, "!", _font(300), ink)

    subtext = str(spec.get("subtext") or "")
    if subtext:
        _draw_centred(draw, cx, min(focal_cy + 290, bottom_limit - 190),
                      subtext[:64], _font(42, bold=False), fg)

    # Keyword pill, last element inside the bottom safe boundary.
    if keyword:
        pill_text = f"Comment {keyword}"
        pfont = _font(52)
        tw, th = _text_size(draw, pill_text, pfont)
        pad_x, pill_h = 44, 104
        pill_w = tw + 2 * pad_x
        x0, y0 = cx - pill_w / 2, bottom_limit - pill_h - 28
        draw.rounded_rectangle([x0, y0, x0 + pill_w, y0 + pill_h],
                               radius=pill_h // 2, fill=accent)
        ink = "#000000" if _ratio((0, 0, 0), _parse_colour(accent)) >= \
            _ratio((255, 255, 255), _parse_colour(accent)) else "#ffffff"
        draw.text((cx - tw / 2, y0 + (pill_h - th) / 2 - 6), pill_text,
                  font=pfont, fill=ink)

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    image.save(out, format="PNG")
    contrast = palette_contrast(fg, bg)
    return {
        "ok": True, "available": True, "path": str(out),
        "width": WIDTH, "height": HEIGHT, "style": style,
        "contrast": contrast["ratio"], "contrast_pass": contrast["pass"],
        "hook": hook, "hook_chars": len(hook), "keyword": keyword,
        "handle": handle, "font_size": font_size,
        "palette": {"background": bg, "foreground": fg, "accent": accent},
        "palette_adjusted": adjusted,
        "safe_zones": {"top": SAFE_TOP, "bottom": SAFE_BOTTOM,
                       "sides": SAFE_SIDES},
        "duration_seconds": 1,
    }


# ---------------------------------------------------------------- scoring

def _image_stats(image) -> dict:
    grey = image.convert("L")
    hist = grey.histogram()
    total = max(1, sum(hist))
    mean = sum(i * n for i, n in enumerate(hist)) / total
    variance = sum(n * (i - mean) ** 2 for i, n in enumerate(hist)) / total
    stddev = math.sqrt(variance)
    from PIL import ImageFilter
    edges = grey.filter(ImageFilter.FIND_EDGES)
    edge_hist = edges.histogram()
    edge_density = sum(edge_hist[41:]) / total
    # Text/ink estimate: pixels far from the corner (background) tone.
    corners = [grey.getpixel(p) for p in
               [(2, 2), (grey.width - 3, 2), (2, grey.height - 3),
                (grey.width - 3, grey.height - 3)]]
    bg_tone = sorted(corners)[len(corners) // 2]
    ink = sum(n for i, n in enumerate(hist) if abs(i - bg_tone) > 60) / total
    return {"mean": round(mean, 2), "stddev": round(stddev, 2),
            "edge_density": round(edge_density, 4),
            "ink_coverage": round(ink, 4)}


def thumbnail_score(image_path) -> dict:
    """Readability at feed-thumbnail size, Pillow only.

    Downscales to 270x480 and 135x240 and scores luminance contrast,
    edge density, ink/text-region coverage, and how much structure
    survives the smaller downscale. Score 0-100 plus an issues list.
    """
    if isinstance(image_path, dict):
        image_path = image_path.get("image_path") or image_path.get("path")
    path = Path(str(image_path))
    if not path.is_file():
        return {"available": False, "ok": False, "score": 0,
                "path": str(path), "issues": ["image file not found"]}
    from PIL import Image
    try:
        with Image.open(path) as opened:
            image = opened.convert("RGB")
    except Exception as exc:  # unreadable/corrupt image: graceful
        return {"available": False, "ok": False, "score": 0,
                "path": str(path), "issues": [f"unreadable image: {exc}"]}
    small = image.resize((270, 480), Image.LANCZOS)
    tiny = image.resize((135, 240), Image.LANCZOS)
    stats, tiny_stats = _image_stats(small), _image_stats(tiny)

    contrast_score = min(100.0, stats["stddev"] / 0.62)
    density = stats["edge_density"]
    if density < 0.004:
        edge_score = density / 0.004 * 45
    elif density <= 0.20:
        edge_score = 70 + 30 * min(1.0, density / 0.03)
    else:
        edge_score = max(25.0, 100 - (density - 0.20) * 220)
    ink = stats["ink_coverage"]
    if ink < 0.02:
        ink_score = ink / 0.02 * 40
    elif ink <= 0.55:
        ink_score = 75 + 25 * min(1.0, ink / 0.10)
    else:
        ink_score = max(30.0, 100 - (ink - 0.55) * 140)
    retention = 0.0 if density == 0 else min(
        1.0, tiny_stats["edge_density"] / density)
    retention_score = retention * 100
    score = round(0.35 * contrast_score + 0.25 * edge_score +
                  0.20 * ink_score + 0.20 * retention_score, 1)
    score = max(0.0, min(100.0, score))

    issues = []
    if stats["stddev"] < 32:
        issues.append("low luminance contrast at thumbnail size")
    if density < 0.004:
        issues.append("too sparse: almost no edges/text survive downscale")
    if density > 0.20:
        issues.append("too busy/cluttered at thumbnail size")
    if ink < 0.02:
        issues.append("mostly blank: focal object/text too small")
    if ink > 0.55:
        issues.append("ink coverage too high: background/foreground merge")
    if retention < 0.35 and density >= 0.004:
        issues.append("detail collapses at 135x240 (text likely too small)")
    return {
        "available": True, "ok": True, "path": str(path),
        "width": image.width, "height": image.height,
        "score": score, "issues": issues,
        "downscales": {"270x480": stats, "135x240": tiny_stats},
        "contrast": {"stddev": stats["stddev"], "mean": stats["mean"]},
        "edge_density": density,
        "text_region_estimate": ink, "ink_coverage": ink,
        "retention": round(retention, 4),
    }


# ---------------------------------------------------------------- optional

def ocr_check(image_path, expected_words=None) -> dict:
    """OCR via a locally installed tesseract; graceful when absent."""
    if isinstance(image_path, dict):
        expected_words = image_path.get("expected_words", expected_words)
        image_path = image_path.get("image_path") or image_path.get("path")
    if isinstance(expected_words, str):
        expected_words = expected_words.split()
    expected = [str(w) for w in (expected_words or [])]
    binary = shutil.which("tesseract")
    if not binary:
        return {"available": False, "ok": False, "path": str(image_path),
                "found": [], "missing": expected, "score": 0.0,
                "reason": "tesseract not installed (optional, free: "
                          "apt/brew install tesseract)"}
    try:
        proc = subprocess.run([binary, str(image_path), "stdout",
                               "--psm", "6"], capture_output=True,
                              text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"available": False, "ok": False, "path": str(image_path),
                "found": [], "missing": expected, "score": 0.0,
                "reason": f"tesseract failed: {exc}"}
    text = proc.stdout or ""
    lowered = text.lower()
    found = [w for w in expected if w.lower() in lowered]
    missing = [w for w in expected if w not in found]
    return {"available": True, "ok": not missing, "path": str(image_path),
            "text": text.strip()[:2000], "found": found, "missing": missing,
            "score": round(len(found) / len(expected), 4) if expected else 1.0}


def asset_search(query, limit: int = 8, timeout: float = 8.0) -> dict:
    """Openverse CC0/CC-BY image search. No key; graceful offline."""
    if isinstance(query, dict):
        limit = int(query.get("limit", limit))
        timeout = float(query.get("timeout", timeout))
        query = query.get("query", "")
    limit = max(1, min(50, int(limit)))
    params = urlencode({"q": str(query), "license": "cc0,by",
                        "page_size": limit, "filter_dead": "false"})
    request = Request(f"https://api.openverse.org/v1/images/?{params}",
                      headers={"User-Agent": "dataaimentor-poster-design/1.0"})
    try:
        with urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (URLError, OSError, ValueError, TimeoutError) as exc:
        return {"available": False, "ok": False, "query": str(query),
                "results": [], "count": 0,
                "reason": f"Openverse unreachable (offline-safe): {exc}"}
    results = []
    for item in payload.get("results", []):
        licence = str(item.get("license") or "").lower()
        if licence not in ("cc0", "by"):  # drop nc/nd/sa even if returned
            continue
        results.append({
            "title": item.get("title") or "", "url": item.get("url") or "",
            "licence": licence, "license": licence,
            "creator": item.get("creator") or "",
            "landing_url": item.get("foreign_landing_url") or "",
        })
        if len(results) >= limit:
            break
    return {"available": True, "ok": True, "query": str(query),
            "results": results, "count": len(results),
            "source": "Openverse (api.openverse.org), CC0/CC-BY only"}


def remove_background(image_path, out=None) -> dict:
    """Background removal via rembg if installed; graceful otherwise."""
    if isinstance(image_path, dict):
        out = image_path.get("out") or image_path.get("out_path") or out
        image_path = image_path.get("image_path") or image_path.get("path")
    try:
        import rembg  # optional, open-source (MIT); not a hard dependency
    except ImportError:
        return {"available": False, "ok": False, "path": str(image_path),
                "reason": "rembg not installed (optional: pip install rembg)"}
    try:
        data = Path(str(image_path)).read_bytes()
        result = rembg.remove(data)
        out_path = Path(str(out))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(result)
    except Exception as exc:  # model/runtime failure: still graceful
        return {"available": False, "ok": False, "path": str(image_path),
                "reason": f"rembg failed: {exc}"}
    return {"available": True, "ok": True, "path": str(out_path),
            "source": str(image_path)}


# ---------------------------------------------------------------- MCP wiring

def _schema(properties: dict, required=()) -> dict:
    return {"type": "object", "properties": properties,
            "required": list(required)}


_STR = {"type": "string"}
TOOLS = [
    {"name": "palette_contrast",
     "description": "WCAG contrast ratio + AA pass (>=4.5) for fg/bg hex colours.",
     "inputSchema": _schema({"fg": _STR, "bg": _STR}, ["fg", "bg"])},
    {"name": "suggest_palette",
     "description": "Deterministic HSL palette for a seed/topic, AA-guaranteed.",
     "inputSchema": _schema({"seed": _STR, "topic": _STR})},
    {"name": "font_catalog",
     "description": "OFL Google Fonts list with weights + local-cache status.",
     "inputSchema": _schema({"query": _STR})},
    {"name": "icon_catalog",
     "description": "Lucide/Tabler-style icons with inline SVG path data.",
     "inputSchema": _schema({"query": _STR})},
    {"name": "render_poster",
     "description": "Render 1080x1920 1s poster (hook<=46, one focal object, "
                    "safe zones, keyword pill). Styles: icon/stat/versus/"
                    "question/warning (number=stat).",
     "inputSchema": _schema({"spec": {"type": "object"},
                             "out_path": _STR}, ["spec", "out_path"])},
    {"name": "thumbnail_score",
     "description": "Thumbnail readability score 0-100 at 270x480 + 135x240.",
     "inputSchema": _schema({"image_path": _STR}, ["image_path"])},
    {"name": "ocr_check",
     "description": "Check expected words via local tesseract if installed.",
     "inputSchema": _schema({"image_path": _STR,
                             "expected_words": {"type": "array",
                                                "items": _STR}},
                            ["image_path"])},
    {"name": "asset_search",
     "description": "Openverse CC0/CC-BY asset search, no key, offline-safe.",
     "inputSchema": _schema({"query": _STR,
                             "limit": {"type": "integer"}}, ["query"])},
    {"name": "remove_background",
     "description": "Remove background via rembg if installed, else unavailable.",
     "inputSchema": _schema({"image_path": _STR, "out": _STR},
                            ["image_path", "out"])},
]

_DISPATCH = {
    "palette_contrast": lambda a: palette_contrast(a.get("fg"), a.get("bg")),
    "suggest_palette": lambda a: suggest_palette(a.get("seed"), a.get("topic")),
    "font_catalog": lambda a: font_catalog(a.get("query")),
    "icon_catalog": lambda a: icon_catalog(a.get("query")),
    "render_poster": lambda a: render_poster(a.get("spec") or a,
                                             a.get("out_path") or a.get("path")),
    "thumbnail_score": lambda a: thumbnail_score(a.get("image_path") or a.get("path")),
    "ocr_check": lambda a: ocr_check(a.get("image_path") or a.get("path"),
                                     a.get("expected_words")),
    "asset_search": lambda a: asset_search(a.get("query", ""),
                                           int(a.get("limit", 8))),
    "remove_background": lambda a: remove_background(
        a.get("image_path") or a.get("path"), a.get("out") or a.get("out_path")),
}


def call_tool(name: str, args: dict | None = None) -> dict:
    """MCP-style dispatcher: call_tool(name, args) -> JSON-able dict."""
    handler = _DISPATCH.get(str(name))
    if handler is None:
        return {"available": False, "ok": False,
                "error": f"unknown tool {name!r}",
                "tools": [tool["name"] for tool in TOOLS]}
    try:
        return handler(dict(args or {}))
    except (ValueError, TypeError) as exc:
        return {"available": True, "ok": False, "error": str(exc),
                "tool": str(name)}
