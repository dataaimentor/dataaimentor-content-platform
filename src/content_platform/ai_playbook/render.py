"""Slides for the daily AI businesses post: Explore-style cover, idea slides, CTA slide.

Everything is drawn at 2x (owner rule) and saved as 1080x1350 JPEG for Instagram
plus 2x PNG for the PDF preview. A "look" (palette x fonts x cover layout x 3D
object) is picked per day and never repeats any of the last 12 looks."""
from __future__ import annotations

import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from content_platform.ai_playbook import REPO_ROOT

SC = 2
W, H = 1080, 1350
M = 72
FONTS = REPO_ROOT / "fonts" / "design"
LOGO = REPO_ROOT / "assets" / "logo.png"

PALETTES = {
    "violet-paper": dict(bg=((250, 248, 255), (234, 228, 255)), ink=(16, 14, 40), soft=(92, 92, 128),
                         hero=(108, 43, 255), hl=(214, 255, 64), card=(255, 255, 255), dark=False),
    "midnight-lime": dict(bg=((14, 16, 32), (30, 28, 64)), ink=(255, 255, 255), soft=(186, 190, 214),
                          hero=(198, 244, 50), hl=(139, 61, 255), card=(32, 36, 64), dark=True),
    "coral-cream": dict(bg=((255, 246, 238), (255, 226, 212)), ink=(38, 20, 18), soft=(120, 90, 84),
                        hero=(255, 86, 60), hl=(255, 214, 64), card=(255, 255, 255), dark=False),
    "ocean-night": dict(bg=((6, 24, 44), (10, 60, 88)), ink=(255, 255, 255), soft=(170, 206, 222),
                        hero=(76, 201, 240), hl=(255, 183, 3), card=(16, 46, 72), dark=True),
    "mint-sand": dict(bg=((244, 252, 246), (214, 244, 228)), ink=(10, 40, 30), soft=(70, 110, 96),
                      hero=(0, 168, 120), hl=(255, 122, 160), card=(255, 255, 255), dark=False),
    "plum-gold": dict(bg=((36, 10, 44), (74, 20, 82)), ink=(255, 255, 255), soft=(220, 190, 228),
                      hero=(255, 196, 40), hl=(46, 230, 166), card=(58, 24, 70), dark=True),
    "sky-pop": dict(bg=((236, 246, 255), (208, 230, 255)), ink=(12, 26, 60), soft=(80, 100, 140),
                    hero=(36, 110, 255), hl=(255, 93, 162), card=(255, 255, 255), dark=False),
    "charcoal-orange": dict(bg=((22, 22, 24), (44, 40, 38)), ink=(255, 255, 255), soft=(200, 196, 190),
                            hero=(255, 136, 0), hl=(76, 201, 240), card=(48, 46, 44), dark=True),
}
# (display font, display weight, body font, body weight, body bold)
FONT_PAIRS = [
    ("Archivo.ttf", "Black", "Inter.ttf", "Medium", "Bold"),
    ("Unbounded.ttf", "Black", "DMSans.ttf", "Regular", "Bold"),
    ("Anton.ttf", None, "Manrope.ttf", "Medium", "ExtraBold"),
    ("Syne.ttf", "ExtraBold", "Outfit.ttf", "Regular", "Bold"),
    ("Sora.ttf", "ExtraBold", "IBMPlexSans.ttf", "Regular", "Bold"),
    ("Fraunces.ttf", "Black", "Inter.ttf", "Regular", "Bold"),
    ("BebasNeue.ttf", None, "SpaceGrotesk.ttf", "Regular", "Bold"),
]
LAYOUTS = ["number-left", "number-top", "number-circle", "strike", "split-band"]
OBJECTS = ["tile-fan", "robot", "phone", "cube-stack", "rocket"]
ACCENTS = [(198, 244, 50), (255, 107, 74), (76, 201, 240), (255, 183, 3), (46, 230, 166),
           (255, 93, 162), (202, 178, 252), (139, 61, 255)]


@dataclass
class Look:
    palette: str
    fonts: int
    layout: str
    obj: str

    @property
    def key(self) -> str:
        return f"{self.palette}|{self.fonts}|{self.layout}|{self.obj}"


def pick_look(seed: str, recent: list[str]) -> Look:
    """A look whose palette, layout and object all differ from the last 3 posts
    and whose whole combination is not in the last 12."""
    rng = random.Random(seed)
    last = [r.split("|") for r in recent[-3:]]
    for _ in range(500):
        lk = Look(rng.choice(list(PALETTES)), rng.randrange(len(FONT_PAIRS)), rng.choice(LAYOUTS),
                  rng.choice(OBJECTS))
        if lk.key in recent[-12:]:
            continue
        if any(lk.palette == r[0] or lk.layout == r[2] or lk.obj == r[3] for r in last if len(r) == 4):
            continue
        return lk
    return lk


# ---------------------------------------------------------------- drawing helpers
def font(file: str, px: float, var: str | None = None) -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(str(FONTS / file), int(px * SC))
    if var:
        try:
            f.set_variation_by_name(var)
        except Exception:  # noqa: BLE001 - static font or missing instance
            pass
    return f


class Canvas:
    def __init__(self, look: Look, h: int = H):
        self.look, self.h = look, h
        self.p = PALETTES[look.palette]
        self.fp = FONT_PAIRS[look.fonts]
        self.img = vgrad(W * SC, h * SC, *self.p["bg"]).convert("RGBA")
        self.d = ImageDraw.Draw(self.img)
        self.boxes: list[tuple[float, float, float, float, str]] = []

    def disp(self, px):
        return font(self.fp[0], px, self.fp[1])

    def body(self, px, bold=False):
        return font(self.fp[2], px, self.fp[4] if bold else self.fp[3])

    def tw(self, s, fo):
        return self.d.textlength(s, font=fo) / SC

    def text(self, x, y, s, fo, fill, tag=""):
        self.d.text((x * SC, y * SC), s, font=fo, fill=fill)
        b = self.d.textbbox((x * SC, y * SC), s, font=fo)
        self.boxes.append((b[0] / SC, b[1] / SC, b[2] / SC, b[3] / SC, tag or s[:20]))
        return b[2] / SC, b[3] / SC

    def wrap(self, s, fo, maxw):
        out, cur = [], ""
        for w in str(s).split():
            t = (cur + " " + w).strip()
            if self.tw(t, fo) <= maxw:
                cur = t
            else:
                if cur:
                    out.append(cur)
                cur = w
        return out + ([cur] if cur else [])

    def para(self, x, y, s, fo, fill, maxw, lh=1.25, max_lines=4, center=False):
        lines = self.wrap(s, fo, maxw)[:max_lines]
        asc, desc = fo.getmetrics()
        step = (asc + desc) * lh / SC
        for ln in lines:
            self.text(x + ((maxw - self.tw(ln, fo)) / 2 if center else 0), y, ln, fo, fill)
            y += step
        return y

    def fit(self, s, file_var, maxw, start, floor=40):
        px = start
        while px > floor:
            fo = font(file_var[0], px, file_var[1])
            if self.tw(s, fo) <= maxw:
                return fo
            px -= 4
        return font(file_var[0], floor, file_var[1])

    def rr(self, box, r, fill=None, outline=None, width=0):
        self.d.rounded_rectangle([v * SC for v in box], int(r * SC), fill=fill, outline=outline,
                                 width=int(width * SC))

    def logo(self, x, y, size):
        lg = Image.open(LOGO).convert("RGBA").resize((int(size * SC), int(size * SC)), Image.LANCZOS)
        mask = Image.new("L", lg.size, 0)
        ImageDraw.Draw(mask).ellipse([0, 0, lg.size[0] - 1, lg.size[1] - 1], fill=255)
        self.img.paste(lg, (int(x * SC), int(y * SC)), mask)
        self.boxes.append((x, y, x + size, y + size, "logo"))

    def brand(self, y=52):
        self.logo(M, y, 64)
        self.text(M + 80, y + 17, "dataaimentor", self.body(27, True), self.p["ink"], "handle")

    def save(self, png: Path | None, jpg: Path | None):
        rgb = self.img.convert("RGB")
        if png:
            rgb.save(png, optimize=True)
        if jpg:
            rgb.resize((W, self.h), Image.LANCZOS).save(jpg, quality=92)
        return rgb


def vgrad(w, h, top, bot):
    g = Image.new("RGB", (1, 256))
    for y in range(256):
        t = y / 255
        g.putpixel((0, y), tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)))
    return g.resize((w, h), Image.BICUBIC)


def lighten(c, t):
    return tuple(int(v + (255 - v) * t) for v in c)


def darken(c, t):
    return tuple(int(v * (1 - t)) for v in c)


def shadow_paste(img, tile, x, y, blur=26, off=20, alpha=110):
    sh = Image.new("RGBA", tile.size, (10, 10, 40, 0))
    sh.putalpha(tile.split()[-1].point(lambda v: v * alpha // 255))
    pad = blur * 3
    big = Image.new("RGBA", (tile.size[0] + pad * 2, tile.size[1] + pad * 2), (0, 0, 0, 0))
    big.paste(sh, (pad, pad), sh)
    big = big.filter(ImageFilter.GaussianBlur(blur))
    img.alpha_composite(big, (max(0, x - pad), max(0, y - pad + off)))
    img.alpha_composite(tile, (x, y))


def glossy(size, c1, c2, radius, glyph="", gfont=None, label="", lfont=None):
    s = int(size * SC)
    t = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    m = Image.new("L", (s, s), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, s - 1, s - 1], int(s * radius), fill=255)
    t.paste(vgrad(s, s, c1, c2).convert("RGBA"), (0, 0), m)
    hl = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    ImageDraw.Draw(hl).rounded_rectangle([int(s * .06), int(s * .05), int(s * .94), int(s * .44)],
                                         int(s * .2), fill=(255, 255, 255, 70))
    t = Image.alpha_composite(t, Image.composite(hl, Image.new("RGBA", (s, s), (0, 0, 0, 0)), m))
    d = ImageDraw.Draw(t)
    if glyph and gfont:
        gw = d.textlength(glyph, font=gfont)
        d.text(((s - gw) / 2, s * 0.14), glyph, font=gfont, fill=(255, 255, 255))
    if label and lfont:
        lw = d.textlength(label, font=lfont)
        d.text(((s - lw) / 2, s * 0.7), label, font=lfont, fill=(255, 255, 255))
    return t


# ---------------------------------------------------------------- 3D objects
def obj_tile_fan(cv: Canvas, tools: list[str], x0, y0, w, hgt):
    n = min(5, max(3, len(tools)))
    size = min(200, (w - 40) / n + 30, hgt - 70)
    y0 += (hgt - size - 60) / 2
    rots = [12, 5, -2, -8, -14][:n]
    step = (w - size) / max(1, n - 1)
    for k in range(n):
        c1 = ACCENTS[(k * 3) % len(ACCENTS)]
        name = tools[k % len(tools)]
        tile = glossy(size, lighten(c1, .1), darken(c1, .35), .24, name[:1].upper(),
                      cv.disp(size * .42), name[:12], cv.body(size * .11, True))
        tile = tile.rotate(rots[k], resample=Image.BICUBIC, expand=True)
        y = y0 + abs(k - (n - 1) / 2) * 20
        shadow_paste(cv.img, tile, int((x0 + k * step) * SC), int(y * SC))
    cv.boxes.append((x0, y0, x0 + w, y0 + size + 60, "object"))


def obj_robot(cv: Canvas, tools, x0, y0, w, hgt):
    s = min(w, 460, hgt / 0.96)
    y0 += (hgt - s * .94) / 2
    cx = x0 + w / 2
    hero = cv.p["hero"]
    head = glossy(s * .78, lighten(hero, .25), darken(hero, .4), .32)
    d = ImageDraw.Draw(head)
    hs = head.size[0]
    face = [hs * .14, hs * .26, hs * .86, hs * .72]
    d.rounded_rectangle(face, int(hs * .14), fill=(20, 22, 44, 255))
    for ex in (.34, .66):
        d.ellipse([hs * ex - hs * .07, hs * .4, hs * ex + hs * .07, hs * .54], fill=(120, 255, 220, 255))
    d.rounded_rectangle([hs * .38, hs * .6, hs * .62, hs * .64], 6, fill=(120, 255, 220, 255))
    ant = Image.new("RGBA", (hs, int(hs * 1.2)), (0, 0, 0, 0))
    da = ImageDraw.Draw(ant)
    da.rectangle([hs * .485, 0, hs * .515, hs * .22], fill=darken(hero, .3) + (255,))
    da.ellipse([hs * .43, 0, hs * .57, hs * .14], fill=cv.p["hl"] + (255,))
    ant.alpha_composite(head, (0, int(hs * .2)))
    shadow_paste(cv.img, ant, int((cx - hs / SC / 2) * SC), int(y0 * SC))
    cv.boxes.append((cx - s * .39, y0, cx + s * .39, y0 + s * .94, "object"))


def obj_phone(cv: Canvas, tools, x0, y0, w, hgt):
    pw = min(300, w * .5, hgt / 1.9)
    ph = pw * 1.75
    y0 += (hgt - ph * 1.08) / 2
    cx = x0 + w / 2
    phone = Image.new("RGBA", (int(pw * SC), int(ph * SC)), (0, 0, 0, 0))
    d = ImageDraw.Draw(phone)
    S = SC
    d.rounded_rectangle([0, 0, pw * S - 1, ph * S - 1], int(44 * S), fill=(20, 20, 30, 255))
    d.rounded_rectangle([10 * S, 10 * S, (pw - 10) * S, (ph - 10) * S], int(36 * S), fill=(245, 246, 250, 255))
    d.rounded_rectangle([pw * S * .38, 18 * S, pw * S * .62, 30 * S], 8 * S, fill=(20, 20, 30, 255))
    bf = cv.body(19, True)
    y = 60
    for k, name in enumerate((tools * 3)[:4]):
        col = ACCENTS[(k * 2 + 1) % len(ACCENTS)]
        right = k % 2 == 1
        bw = min(pw - 60, d.textlength(name, font=bf) / S + 40)
        bx = (pw - 24 - bw) if right else 24
        d.rounded_rectangle([bx * S, y * S, (bx + bw) * S, (y + 52) * S], 22 * S, fill=col + (255,))
        d.text(((bx + 20) * S, (y + 14) * S), name, font=bf, fill=(16, 16, 30))
        y += 74
    phone = phone.rotate(-8, resample=Image.BICUBIC, expand=True)
    shadow_paste(cv.img, phone, int((cx - phone.size[0] / SC / 2) * SC), int(y0 * SC), blur=30, off=26)
    cv.boxes.append((cx - pw * .6, y0, cx + pw * .6, y0 + ph * 1.05, "object"))


def obj_cube_stack(cv: Canvas, tools, x0, y0, w, hgt):
    s = min(210, w / 3, hgt / 2.35)
    y0 += (hgt - s * 2.3) / 2
    cx = x0 + w / 2
    pos = [(-s * .55, s * .62), (s * .55, s * .62), (0, 0)]
    for k, (dx, dy) in enumerate(pos):
        col = ACCENTS[(k * 3 + 2) % len(ACCENTS)]
        cube = Image.new("RGBA", (int(s * 1.8 * SC), int(s * 1.9 * SC)), (0, 0, 0, 0))
        d = ImageDraw.Draw(cube)
        a, b = s * SC * .9, s * SC * .5
        top = [(a, 0), (2 * a * .95, b), (a, 2 * b), (a * .05, b)]
        left = [(a * .05, b), (a, 2 * b), (a, 2 * b + a), (a * .05, b + a)]
        right = [(a, 2 * b), (2 * a * .95, b), (2 * a * .95, b + a), (a, 2 * b + a)]
        d.polygon(top, fill=lighten(col, .35) + (255,))
        d.polygon(left, fill=col + (255,))
        d.polygon(right, fill=darken(col, .3) + (255,))
        name = tools[k % len(tools)][:1].upper() if tools else "AI"
        gf = cv.disp(s * .42)
        gw = d.textlength(name, font=gf)
        d.text((a * .52 - gw / 2, b + a * .2), name, font=gf, fill=(255, 255, 255))
        shadow_paste(cv.img, cube, int((cx + dx - s * .9) * SC), int((y0 + dy) * SC), blur=20, off=14)
    cv.boxes.append((cx - s * 1.5, y0, cx + s * 1.5, y0 + s * 2.3, "object"))


def obj_rocket(cv: Canvas, tools, x0, y0, w, hgt):
    s = min(380, w * .6, hgt / 1.62)
    y0 += (hgt - s * 1.6) / 2
    cx = x0 + w / 2
    r = Image.new("RGBA", (int(s * SC), int(s * 1.4 * SC)), (0, 0, 0, 0))
    d = ImageDraw.Draw(r)
    S = s * SC
    hero, hl = cv.p["hero"], cv.p["hl"]
    d.polygon([(S * .5, 0), (S * .72, S * .35), (S * .72, S * .95), (S * .28, S * .95), (S * .28, S * .35)],
              fill=(244, 244, 250, 255))
    d.polygon([(S * .5, 0), (S * .72, S * .35), (S * .28, S * .35)], fill=hero + (255,))
    d.ellipse([S * .39, S * .42, S * .61, S * .64], fill=(30, 40, 80, 255), outline=hero + (255,), width=int(S * .03))
    d.polygon([(S * .28, S * .68), (S * .08, S * 1.0), (S * .28, S * .95)], fill=darken(hero, .2) + (255,))
    d.polygon([(S * .72, S * .68), (S * .92, S * 1.0), (S * .72, S * .95)], fill=darken(hero, .2) + (255,))
    d.polygon([(S * .34, S * .95), (S * .5, S * 1.38), (S * .66, S * .95)], fill=hl + (255,))
    d.polygon([(S * .42, S * .95), (S * .5, S * 1.2), (S * .58, S * .95)], fill=(255, 255, 255, 230))
    r = r.rotate(-18, resample=Image.BICUBIC, expand=True)
    shadow_paste(cv.img, r, int((cx - r.size[0] / SC / 2) * SC), int(y0 * SC), blur=30, off=24)
    cv.boxes.append((cx - s * .7, y0, cx + s * .7, y0 + s * 1.5, "object"))


OBJECT_FNS = {"tile-fan": obj_tile_fan, "robot": obj_robot, "phone": obj_phone,
              "cube-stack": obj_cube_stack, "rocket": obj_rocket}


# ---------------------------------------------------------------- slides
def highlight_word(cv: Canvas, x, y, words: list[str], fo, fill, hl_word: str):
    """Draw words on one line, the highlight word on a marker swash."""
    for w_ in words:
        ww = cv.tw(w_, fo)
        if w_.lower().strip(".,!") == hl_word.lower():
            asc, desc = fo.getmetrics()
            hh = (asc + desc) / SC
            x += 14
            cv.rr([x - 12, y + hh * .16, x + ww + 12, y + hh * 1.0], 10, fill=cv.p["hl"])
            col = (16, 16, 30) if sum(cv.p["hl"]) > 380 else (255, 255, 255)
            cv.text(x, y, w_, fo, col)
        else:
            cv.text(x, y, w_, fo, fill)
        x += ww + cv.tw(" ", fo) + (14 if w_.lower().strip(".,!") == hl_word.lower() else 0)


def cover(post: dict[str, Any], look: Look, h: int = H) -> Canvas:
    cv = Canvas(look, h)
    p = cv.p
    off = (h - H) / 2
    cv.brand(52 + (off * .4 if h > H else 0))
    n, year = str(post["n"]), str(post["year"])
    title = str(post.get("title") or "you can start").strip()
    hl = str(post.get("highlight") or "")
    tools = [t["name"] for t in post["tools_used"]]
    disp_fv = (cv.fp[0], cv.fp[1])
    lay = look.layout
    ink, soft = p["ink"], p["soft"]
    top = 150 + off * .5
    if lay in ("number-left", "strike"):
        nf = cv.disp(520)
        cv.text(M - 16, top - 40, n, nf, p["hero"], "number")
        hx = M + cv.tw(n, nf) + 24
        mw = W - M - hx
        cv.text(hx, top + 90, "AI", cv.fit("AI", disp_fv, mw, 130), ink)
        bfo = cv.fit("businesses", disp_fv, mw, 96)
        cv.text(hx, top + 230, "businesses", bfo, ink)
        y = top + 350
        if lay == "strike":
            sf = cv.body(44, True)
            x1, y1 = cv.text(hx, y, "no big budget", sf, soft)
            cv.d.line([(hx * SC, (y + (y1 - y) * .58) * SC), (x1 * SC, (y + (y1 - y) * .58) * SC)],
                      fill=p["hero"], width=7 * SC)
            y = y1 + 14
        yfo = cv.fit(f"in {year}", disp_fv, mw, 100)
        highlight_word(cv, hx, y, ["in", year], yfo, ink, year)
        obj_y, obj_h = top + 560 + off * .3, 380
        sub = title
    elif lay == "number-top":
        nf = cv.disp(440)
        nw = cv.tw(n, nf)
        cv.text((W - nw) / 2, top - 40, n, nf, p["hero"], "number")
        line = f"AI businesses in {year}"
        fo = cv.fit(line, disp_fv, W - 2 * M, 84)
        lw = cv.tw(line, fo)
        highlight_word(cv, (W - lw) / 2, top + 400, line.split(), fo, ink, year)
        obj_y, obj_h = top + 540 + off * .3, 360
        sub = title
    elif lay == "number-circle":
        r = 230
        cxy = (M + r, top + r - 10)
        cv.d.ellipse([(cxy[0] - r) * SC, (cxy[1] - r) * SC, (cxy[0] + r) * SC, (cxy[1] + r) * SC], fill=p["hero"])
        nf = cv.disp(330)
        nb = cv.d.textbbox((0, 0), n, font=nf)
        numcol = (16, 16, 30) if sum(p["hero"]) > 420 else (255, 255, 255)
        cv.d.text((cxy[0] * SC - (nb[2] + nb[0]) / 2, cxy[1] * SC - (nb[3] + nb[1]) / 2), n, font=nf, fill=numcol)
        cv.boxes.append((cxy[0] - r, cxy[1] - r, cxy[0] + r, cxy[1] + r, "number"))
        hx = M + 2 * r + 30
        mw = W - M - hx
        cv.text(hx, top + 40, "AI", cv.fit("AI", disp_fv, mw, 120), ink)
        cv.text(hx, top + 170, "businesses", cv.fit("businesses", disp_fv, mw, 80), ink)
        highlight_word(cv, hx, top + 290, [year], cv.fit(year, disp_fv, mw, 110), ink, year)
        obj_y, obj_h = top + 520 + off * .3, 380
        sub = title
    else:  # split-band: colour band top with the number, object below
        band_h = 560 + off * .5
        cv.rr([0, -40, W, band_h], 60, fill=p["hero"])
        bandink = (16, 16, 30) if sum(p["hero"]) > 420 else (255, 255, 255)
        cv.logo(M, 52 + off * .4, 64)
        cv.text(M + 80, 69 + off * .4, "dataaimentor", cv.body(27, True), bandink)
        nf = cv.disp(400)
        cv.text(M - 10, 140 + off * .5, n, nf, bandink, "number")
        hx = M + cv.tw(n, nf) + 30
        mw = W - M - hx
        cv.text(hx, 210 + off * .5, "AI businesses", cv.fit("AI businesses", disp_fv, mw, 80), bandink)
        cv.text(hx, 320 + off * .5, f"in {year}", cv.fit(f"in {year}", disp_fv, mw, 110), bandink)
        obj_y, obj_h = band_h + 40, 380
        sub = title
    bottom = h - (off * .6 if h > H else 0)
    sy = bottom - 270
    OBJECT_FNS[look.obj](cv, tools, M + 20, obj_y, W - 2 * M - 40, sy - 40 - obj_y)
    sfo = cv.fit(sub, (cv.fp[2], cv.fp[4]), W - 2 * M, 58, 34)
    sw = cv.tw(sub, sfo) + (28 if hl else 0)
    words = sub.split()
    highlight_word(cv, (W - sw) / 2, sy, words, sfo, ink, hl if hl and lay != "number-top" else "")
    tag = "with the exact tools to use"
    tf = cv.body(32)
    cv.text((W - cv.tw(tag, tf)) / 2, sy + 84, tag, tf, soft)
    sw_t = "Swipe \u2192"
    swf = cv.body(30, True)
    bw = cv.tw(sw_t, swf) + 44
    by = h - 118 - (off * .6 if h > H else 0)
    cv.rr([W - M - bw, by, W - M, by + 62], 31, fill=ink)
    cv.text(W - M - bw + 22, by + 13, sw_t, swf, p["bg"][0])
    return cv


def idea_slide(post: dict[str, Any], i: int, look: Look) -> Canvas:
    cv = Canvas(look)
    p = cv.p
    idea = post["ideas"][i]
    acc = ACCENTS[(i + look.fonts) % len(ACCENTS)]
    # accent used as text: darken bright accents on light pages so they stay readable
    tacc = acc if p["dark"] or sum(acc) < 420 else darken(acc, .42)
    cv.brand()
    num = f"{i + 1:02d}"
    nf = cv.disp(170)
    cv.text(M, 140, num, nf, tacc, "number")
    nx = M + cv.tw(num, nf) + 26
    cv.para(nx, 170, idea["name"], cv.disp(54), p["ink"], W - M - nx, lh=1.1, max_lines=3)
    y = 380
    y = cv.para(M, y, idea["tag"], cv.body(33), p["soft"], W - 2 * M, max_lines=3) + 22
    cv.rr([M, y, W - M, y + 74], 20, fill=p["card"])
    cv.text(M + 26, y + 20, "Who pays:", cv.body(28, True), tacc)
    wx = M + 26 + cv.tw("Who pays: ", cv.body(28, True))
    cv.para(wx, y + 20, idea["who"], cv.body(28), p["ink"], W - M - 26 - wx, max_lines=1)
    y += 104
    for k, step in enumerate(idea["steps"]):
        cv.d.ellipse([M * SC, (y + 2) * SC, (M + 46) * SC, (y + 48) * SC], fill=acc)
        sc_col = (16, 16, 30) if sum(acc) > 420 else (255, 255, 255)
        cv.text(M + 15, y + 6, str(k + 1), cv.body(27, True), sc_col)
        y = max(y + 64, cv.para(M + 66, y + 4, step, cv.body(31), p["ink"], W - 2 * M - 66, max_lines=2) + 18)
    y += 6
    cv.text(M, y, "TOOLS", cv.body(24, True), p["soft"])
    y += 40
    x = M
    tf = cv.body(28, True)
    for name in idea["tools"]:
        tw_ = cv.tw(name, tf) + 40
        if x + tw_ > W - M:
            x, y = M, y + 66
        cv.rr([x, y, x + tw_, y + 54], 27, fill=acc)
        tcol = (16, 16, 30) if sum(acc) > 420 else (255, 255, 255)
        cv.text(x + 20, y + 11, name, tf, tcol)
        x += tw_ + 14
    y += 86
    box_top = min(y + 10, H - 250)
    cv.rr([M, box_top, W - M, box_top + 170], 22, outline=tacc, width=3)
    cv.text(M + 26, box_top + 20, "Watch out", cv.body(26, True), tacc)
    cv.para(M + 26, box_top + 60, idea["watch"], cv.body(27), p["ink"], W - 2 * M - 52, max_lines=3)
    return cv


def cta_slide(post: dict[str, Any], look: Look) -> Canvas:
    cv = Canvas(look)
    p = cv.p
    cv.logo((W - 150) / 2, 170, 150)
    kw = post["keyword"]
    line1 = "Comment"
    f1 = cv.disp(96)
    cv.text((W - cv.tw(line1, f1)) / 2, 360, line1, f1, p["ink"])
    kf = cv.fit(kw, (cv.fp[0], cv.fp[1]), W - 2 * M - 80, 150)
    kw_w = cv.tw(kw, kf)
    asc, desc = kf.getmetrics()
    kh = (asc + desc) / SC
    cv.rr([(W - kw_w) / 2 - 40, 500, (W + kw_w) / 2 + 40, 500 + kh + 30], 34, fill=p["hero"])
    kcol = (16, 16, 30) if sum(p["hero"]) > 420 else (255, 255, 255)
    cv.text((W - kw_w) / 2, 512, kw, kf, kcol)
    y = 500 + kh + 80
    msg = f"and we'll DM you the free starter guide: a first-week plan, a first message to clients and all {post['n']} ideas with their tools."
    y = cv.para(M + 20, y, msg, cv.body(38), p["ink"], W - 2 * M - 40, max_lines=4, center=True)
    y += 50
    for line in ("Save this for later", "Follow @dataaimentor for more ways to build with Data & AI"):
        y = cv.para(M + 20, y, line, cv.body(32, True), p["soft"], W - 2 * M - 40, max_lines=2, center=True) + 10
    arrow = "\u2193"
    af = cv.disp(90)
    cv.text((W - cv.tw(arrow, af)) / 2, min(H - 190, y + 40), arrow, af, p["hero"])
    return cv


def render_all(post: dict[str, Any], look: Look, out: Path) -> dict[str, Any]:
    out.mkdir(parents=True, exist_ok=True)
    slides = []
    canvases = [cover(post, look)] + [idea_slide(post, i, look) for i in range(post["n"])] + [cta_slide(post, look)]
    problems = []
    for k, cv in enumerate(canvases, 1):
        jpg, png = out / f"slide-{k:02d}.jpg", out / f"slide-{k:02d}@2x.png"
        cv.save(png, jpg)
        slides.append({"jpg": jpg, "png": png})
        for x0, y0, x1, y1, tag in cv.boxes:
            if x0 < 24 or x1 > W - 24 or y0 < 0 or y1 > H - 24:
                problems.append(f"slide {k}: {tag!r} outside the safe area ({x0:.0f},{y0:.0f},{x1:.0f},{y1:.0f})")
    tall = cover(post, look, 1920)
    tall.save(out / "reel-cover@2x.png", out / "reel-cover.jpg")
    return {"slides": slides, "reel_cover": out / "reel-cover.jpg", "problems": problems}
