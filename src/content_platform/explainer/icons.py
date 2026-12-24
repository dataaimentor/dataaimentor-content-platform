"""Flat everyday-object icons drawn with Pillow (our own artwork, no assets).

Each draw function takes the ImageDraw, a centre (cx, cy), a size s (height
in px), a colour and an angle-free style; rotation is done by the caller on
a sprite. Shapes are simple and bold so they read on a phone at a glance.
"""
from __future__ import annotations

from PIL import Image, ImageDraw


def _shade(c, f):
    return tuple(max(0, min(255, int(v * f))) for v in c[:3])


def book(d, cx, cy, s, c):
    w, h = s * 0.42, s
    x0, y0 = cx - w / 2, cy - h / 2
    d.rounded_rectangle([x0, y0, x0 + w, y0 + h], radius=s * 0.05, fill=c)
    d.rectangle([x0 + w * 0.12, y0 + h * 0.14, x0 + w * 0.88, y0 + h * 0.2], fill=_shade(c, 1.35))
    d.rectangle([x0 + w * 0.12, y0 + h * 0.78, x0 + w * 0.88, y0 + h * 0.84], fill=_shade(c, 1.35))
    d.rectangle([x0, y0, x0 + w * 0.1, y0 + h], fill=_shade(c, 0.75))


def box(d, cx, cy, s, c):
    w = s
    d.polygon([(cx - w / 2, cy - w * 0.15), (cx, cy - w * 0.38), (cx + w / 2, cy - w * 0.15), (cx, cy + w * 0.08)],
              fill=_shade(c, 1.25))
    d.polygon([(cx - w / 2, cy - w * 0.15), (cx, cy + w * 0.08), (cx, cy + w * 0.45), (cx - w / 2, cy + w * 0.22)],
              fill=c)
    d.polygon([(cx + w / 2, cy - w * 0.15), (cx, cy + w * 0.08), (cx, cy + w * 0.45), (cx + w / 2, cy + w * 0.22)],
              fill=_shade(c, 0.78))
    d.line([(cx - w * 0.25, cy - w * 0.265), (cx + w * 0.25, cy - w * 0.035)], fill=_shade(c, 0.6), width=max(2, int(s * 0.04)))


def envelope(d, cx, cy, s, c):
    w, h = s, s * 0.66
    x0, y0 = cx - w / 2, cy - h / 2
    d.rounded_rectangle([x0, y0, x0 + w, y0 + h], radius=s * 0.06, fill=c)
    d.polygon([(x0, y0), (cx, cy + h * 0.08), (x0 + w, y0)], fill=_shade(c, 0.78))


def jar(d, cx, cy, s, c):
    w, h = s * 0.62, s
    d.rounded_rectangle([cx - w / 2, cy - h * 0.32, cx + w / 2, cy + h / 2], radius=s * 0.14, fill=c)
    d.rounded_rectangle([cx - w * 0.38, cy - h / 2, cx + w * 0.38, cy - h * 0.3], radius=s * 0.05, fill=_shade(c, 0.6))
    d.rectangle([cx - w * 0.36, cy - h * 0.05, cx + w * 0.36, cy + h * 0.2], fill=(250, 246, 236))


def database(d, cx, cy, s, c):
    w, h = s * 0.8, s
    e = h * 0.18
    for k in (2, 1, 0):
        y = cy - h / 2 + k * h * 0.3
        d.rectangle([cx - w / 2, y + e / 2, cx + w / 2, y + h * 0.3 + e / 2], fill=_shade(c, 0.85 + 0.08 * k))
        d.ellipse([cx - w / 2, y + h * 0.3, cx + w / 2, y + h * 0.3 + e], fill=_shade(c, 0.85 + 0.08 * k))
    d.ellipse([cx - w / 2, cy - h / 2, cx + w / 2, cy - h / 2 + e], fill=_shade(c, 1.3))


def doc(d, cx, cy, s, c):
    w, h = s * 0.74, s
    x0, y0 = cx - w / 2, cy - h / 2
    d.polygon([(x0, y0), (x0 + w * 0.7, y0), (x0 + w, y0 + h * 0.22), (x0 + w, y0 + h), (x0, y0 + h)], fill=(246, 244, 255))
    d.polygon([(x0 + w * 0.7, y0), (x0 + w, y0 + h * 0.22), (x0 + w * 0.7, y0 + h * 0.22)], fill=_shade(c, 1.0))
    for k in range(4):
        d.rectangle([x0 + w * 0.15, y0 + h * (0.36 + k * 0.14), x0 + w * (0.85 - 0.12 * (k % 2)), y0 + h * (0.42 + k * 0.14)],
                    fill=c)


def person(d, cx, cy, s, c):
    r = s * 0.2
    d.ellipse([cx - r, cy - s / 2, cx + r, cy - s / 2 + 2 * r], fill=(255, 214, 170))
    d.rounded_rectangle([cx - s * 0.3, cy - s * 0.06, cx + s * 0.3, cy + s / 2], radius=s * 0.18, fill=c)


def coin(d, cx, cy, s, c):
    r = s / 2
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=_shade(c, 0.8))
    d.ellipse([cx - r * 0.82, cy - r * 0.82, cx + r * 0.82, cy + r * 0.82], fill=c)
    d.rectangle([cx - r * 0.12, cy - r * 0.45, cx + r * 0.12, cy + r * 0.45], fill=_shade(c, 0.75))


def fruit(d, cx, cy, s, c):
    r = s * 0.42
    d.ellipse([cx - r, cy - r * 0.9, cx + r, cy + r], fill=c)
    d.ellipse([cx - r * 0.55, cy - r * 0.55, cx - r * 0.15, cy - r * 0.2], fill=_shade(c, 1.35))
    d.line([(cx, cy - r * 0.9), (cx + r * 0.15, cy - r * 1.3)], fill=(110, 70, 40), width=max(3, int(s * 0.06)))
    d.ellipse([cx + r * 0.1, cy - r * 1.35, cx + r * 0.6, cy - r * 1.05], fill=(80, 190, 110))


def bottle(d, cx, cy, s, c):
    w, h = s * 0.42, s
    d.rounded_rectangle([cx - w / 2, cy - h * 0.2, cx + w / 2, cy + h / 2], radius=s * 0.12, fill=c)
    d.rectangle([cx - w * 0.22, cy - h / 2, cx + w * 0.22, cy - h * 0.18], fill=_shade(c, 0.8))
    d.rectangle([cx - w / 2, cy + h * 0.02, cx + w / 2, cy + h * 0.22], fill=(250, 246, 236))


def plate(d, cx, cy, s, c):
    r = s / 2
    d.ellipse([cx - r, cy - r * 0.62, cx + r, cy + r * 0.62], fill=(240, 240, 248))
    d.ellipse([cx - r * 0.6, cy - r * 0.36, cx + r * 0.6, cy + r * 0.36], fill=c)


def shirt(d, cx, cy, s, c):
    w = s
    d.polygon([(cx - w * 0.2, cy - w * 0.45), (cx - w * 0.5, cy - w * 0.25), (cx - w * 0.38, cy - w * 0.05),
               (cx - w * 0.28, cy - w * 0.12), (cx - w * 0.28, cy + w * 0.45), (cx + w * 0.28, cy + w * 0.45),
               (cx + w * 0.28, cy - w * 0.12), (cx + w * 0.38, cy - w * 0.05), (cx + w * 0.5, cy - w * 0.25),
               (cx + w * 0.2, cy - w * 0.45), (cx, cy - w * 0.32)], fill=c)


def puzzle(d, cx, cy, s, c):
    a = s * 0.36
    d.rounded_rectangle([cx - a, cy - a, cx + a, cy + a], radius=s * 0.06, fill=c)
    d.ellipse([cx - a * 0.32, cy - a * 1.4, cx + a * 0.32, cy - a * 0.75], fill=c)
    d.ellipse([cx + a * 0.75, cy - a * 0.32, cx + a * 1.4, cy + a * 0.32], fill=c)


def star(d, cx, cy, s, c):
    import math
    pts = []
    for k in range(10):
        r = s / 2 if k % 2 == 0 else s / 4.6
        a = -math.pi / 2 + k * math.pi / 5
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    d.polygon(pts, fill=c)


ICONS = {"book": book, "box": box, "envelope": envelope, "jar": jar, "database": database,
         "doc": doc, "person": person, "coin": coin, "fruit": fruit, "bottle": bottle,
         "plate": plate, "shirt": shirt, "puzzle": puzzle, "star": star}


def sprite(name: str, s: int, colour, angle: float = 0.0) -> Image.Image:
    """Icon on a transparent square, rotated; paste with itself as mask."""
    size = int(s * 1.8)
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ICONS[name](ImageDraw.Draw(im), size / 2, size / 2, s, tuple(colour))
    return im.rotate(angle, resample=Image.BICUBIC) if angle else im
