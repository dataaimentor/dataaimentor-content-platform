"""Premium comment-keyword guide PDF (25 Dec 2026).

Page system modelled on the @thepracticai cheatsheet carousels he named as
the bar (teardown: claude.ai/artifact/KzHrRvPh2uoGSj1tvUUCn2): carousel-shaped
4:5 pages, one fixed page anatomy (running header, page counter, big section
number beside the title, short paragraphs, tinted meaning boxes, dark code
block, dark-header table), one accent colour, two type families. We copy the
system, never their words, art or box labels: our own slate navy + muted
periwinkle palette, Manrope ExtraBold headlines, JetBrains Mono code (both
free, SIL OFL, in fonts/), our pipeline hero diagram, our logo on the cover
and on the closing page with a line asking readers to follow our accounts.

Pages are drawn with Pillow and saved as one PDF; no new dependency.
"""
from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Iterable

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[3]
FONTS = ROOT / "fonts"
LOGO = ROOT / "assets" / "logo.png"

BASE_W, BASE_H = 1080, 1350          # Instagram 4:5, same shape as a carousel slide
SCALE = 1.5                          # draw at 1620 x 2025 for crisp zoom
M = 72                               # outer margin (base px)

NAVY = (28, 23, 63)
NAVY_2 = (38, 33, 82)
PERI = (139, 147, 216)               # muted periwinkle accent
PERI_SOFT = (201, 196, 240)
VIOLET = (74, 31, 224)
INK = (15, 13, 31)
SLATE = (91, 100, 120)
PAPER = (255, 255, 255)
TINT = (243, 242, 253)
CODE_BG = (22, 19, 48)
CODE_FG = (226, 228, 245)
BOXES = {  # meaning colours only inside meaning boxes
    "tip": ((255, 246, 222), (181, 71, 8), "Interview tip"),
    "job": ((236, 234, 252), (74, 31, 224), "On the job"),
    "prove": ((231, 246, 236), (31, 122, 63), "Prove it"),
    "warn": ((253, 236, 236), (180, 35, 24), "Watch out"),
}
FOLLOW_ACCOUNTS = [
    ("@dataaimentor", "Instagram · Facebook · Threads"),
    ("@dataainews", "Daily Data & AI news on Instagram"),
]


def _s(v: float) -> int:
    return int(round(v * SCALE))


_FONT_CACHE: dict[tuple, ImageFont.FreeTypeFont] = {}


def font(kind: str, size: float) -> ImageFont.FreeTypeFont:
    key = (kind, size)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    px = _s(size)
    if kind == "mono":
        f = ImageFont.truetype(str(FONTS / "JetBrainsMono-Regular.ttf"), px)
    else:
        f = ImageFont.truetype(str(FONTS / "Manrope.ttf"), px)
        weight = {"xbold": b"ExtraBold", "bold": b"Bold", "semi": b"SemiBold",
                  "medium": b"Medium", "regular": b"Regular"}[kind]
        try:
            f.set_variation_by_name(weight)
        except Exception:  # static font file: keep its own weight
            pass
    _FONT_CACHE[key] = f
    return f


# ---------------------------------------------------------------- text utils
def _runs(text: str, bold_lead: bool) -> list[tuple[str, bool]]:
    """Split 'Lead: rest' into a bold lead run and a regular run."""
    if bold_lead:
        m = re.match(r"^([^:]{2,48}:)(\s.*)$", text)
        if m:
            return [(m.group(1), True), (m.group(2), False)]
    return [(text, False)]


def wrap_runs(runs: list[tuple[str, bool]], width: float, size: float,
              reg: str = "regular", bold: str = "bold") -> list[list[tuple[str, bool]]]:
    """Greedy word wrap of styled runs into lines that fit width (base px)."""
    words: list[tuple[str, bool]] = []
    for text, b in runs:
        for i, w in enumerate(re.split(r"(\s+)", text)):
            if w and not w.isspace():
                words.append((w, b))
    lines: list[list[tuple[str, bool]]] = [[]]
    cur = 0.0
    space = font(reg, size).getlength(" ") / SCALE
    for w, b in words:
        wl = font(bold if b else reg, size).getlength(w) / SCALE
        add = wl if not lines[-1] else space + wl
        if lines[-1] and cur + add > width:
            lines.append([(w, b)]); cur = wl
        else:
            lines[-1].append((w, b)); cur += add
    return [ln for ln in lines if ln]


def draw_runs(d: ImageDraw.ImageDraw, x: float, y: float, line, size, col,
              reg="regular", bold="bold", bold_col=None) -> None:
    cx = x
    space = font(reg, size).getlength(" ") / SCALE
    for i, (w, b) in enumerate(line):
        if i:
            cx += space
        f = font(bold if b else reg, size)
        d.text((_s(cx), _s(y)), w, font=f, fill=(bold_col or col) if b else col)
        cx += f.getlength(w) / SCALE


def wrap_plain(text: str, kind: str, size: float, width: float) -> list[str]:
    return [" ".join(w for w, _ in ln) for ln in wrap_runs([(text, False)], width, size, kind, kind)]


# ---------------------------------------------------------------- blocks
_GLYPHS = {"✓": "", "✗": "", "✔": "", "✘": "", "❌": "", "✅": "", "→": "->"}


def _clean(text: str) -> str:
    """Drop symbols Manrope has no glyph for (they print as empty boxes)."""
    for k, v in _GLYPHS.items():
        text = text.replace(k, v)
    return re.sub(r"\s{2,}", " ", text).replace("- ->", "->").strip() if text.strip() else text


def blocks(sections: Iterable[tuple[str, list[str]]]):
    """(heading, [(kind, text)]) per section; kinds mirror per_reel._blocks."""
    for heading, lines in sections:
        out, code = [], []
        for raw in lines:
            raw = str(raw).rstrip()
            if raw.startswith("    ") and raw.strip():
                code.append(raw[4:]); continue
            if code:
                out.append(("code", "\n".join(code))); code = []
            if not raw.strip():
                continue
            t = _clean(raw.strip())
            if t.startswith("- [ ]"):
                out.append(("check", t[5:].strip()))
            elif t.startswith("- "):
                out.append(("bullet", t[2:].strip()))
            elif t.startswith("Q:"):
                out.append(("box:tip", t[2:].strip()))
            elif t.startswith("Prove it:"):
                out.append(("box:prove", t[9:].strip()))
            elif t.startswith("Expected output:"):
                out.append(("box:job", t))
            elif "|" in t and t.count("|") >= 2:
                out.append(("table", t))
            else:
                out.append(("p", t))
        if code:
            out.append(("code", "\n".join(code)))
        # consecutive table rows become one table
        merged = []
        for kind, text in out:
            if kind == "table" and merged and merged[-1][0] == "table":
                merged[-1] = ("table", merged[-1][1] + "\n" + text)
            else:
                merged.append((kind, text))
        yield heading, merged


# ---------------------------------------------------------------- pages
class Page:
    def __init__(self, bg=PAPER):
        self.im = Image.new("RGB", (_s(BASE_W), _s(BASE_H)), bg)
        self.d = ImageDraw.Draw(self.im)
        # invisible text layer (x, y, size, text) so the PDF is searchable
        # and code can be copied, like a scanned book with OCR text
        self.texts: list[tuple[float, float, float, str]] = []
        self.im.info["texts"] = self.texts

    def runs(self, x, y, line, size, col, reg="regular", bold="bold", bold_col=None):
        draw_runs(self.d, x, y, line, size, col, reg, bold, bold_col)
        self.texts.append((x, y, size, " ".join(w for w, _ in line)))

    def rect(self, x, y, w, h, fill, r=0, outline=None, width=1):
        box = [_s(x), _s(y), _s(x + w), _s(y + h)]
        if r:
            self.d.rounded_rectangle(box, radius=_s(r), fill=fill, outline=outline,
                                     width=_s(width) if outline else 0)
        else:
            self.d.rectangle(box, fill=fill, outline=outline)

    def text(self, x, y, s, kind, size, col, anchor="la"):
        self.d.text((_s(x), _s(y)), s, font=font(kind, size), fill=col, anchor=anchor)
        w = font(kind, size).getlength(s) / SCALE
        tx = x - w if anchor[0] == "r" else x - w / 2 if anchor[0] == "m" else x
        ty = y - size / 2 if anchor[1] == "m" else y
        self.texts.append((tx, ty, size, s))

    def tracked(self, x, y, s, kind, size, col, track=0.25):
        cx = x
        f = font(kind, size)
        self.texts.append((x, y, size, s))
        for ch in s:
            self.d.text((_s(cx), _s(y)), ch, font=f, fill=col)
            cx += f.getlength(ch) / SCALE + size * track
        return cx

    def logo(self, x, y, size):
        if not LOGO.exists():
            return
        lg = Image.open(LOGO).convert("RGBA")
        lg = lg.resize((_s(size), _s(size)), Image.LANCZOS)
        self.im.paste(lg, (_s(x), _s(y)), lg)

    def grid(self, col, step=54):
        for gx in range(0, BASE_W, step):
            self.d.line([(_s(gx), 0), (_s(gx), _s(BASE_H))], fill=col, width=1)
        for gy in range(0, BASE_H, step):
            self.d.line([(0, _s(gy)), (_s(BASE_W), _s(gy))], fill=col, width=1)


def _short(text: str, n: int) -> str:
    text = re.sub(r"\s+", " ", str(text)).strip()
    return text if len(text) <= n else text[: n - 1].rsplit(" ", 1)[0] + "…"


def _hero(p: Page, nodes: list[str], y0: float) -> None:
    """Our signature hero: a data pipeline, last stage highlighted."""
    nodes = [_short(n, 14) for n in nodes][:4] or ["Source", "Bronze", "Silver", "Gold"]
    while len(nodes) < 3:
        nodes.append(["Check", "Ship"][len(nodes) - 1] if len(nodes) else "Source")
    n = len(nodes)
    gap = 28
    w = (BASE_W - 2 * M - gap * (n - 1)) / n
    h = 120
    for i, label in enumerate(nodes):
        x = M + i * (w + gap)
        last = i == n - 1
        p.rect(x, y0, w, h, PERI if last else NAVY_2, r=18,
               outline=None if last else (70, 66, 120), width=2)
        p.text(x + 18, y0 + 18, f"{i + 1:02d}", "mono", 18, NAVY if last else PERI)
        for j, ln in enumerate(wrap_plain(label, "bold", 24, w - 36)[:2]):
            p.text(x + 18, y0 + 50 + j * 30, ln, "bold", 24, NAVY if last else PAPER)
        if not last:
            ax = x + w + 4
            p.d.line([(_s(ax), _s(y0 + h / 2)), (_s(ax + gap - 8), _s(y0 + h / 2))],
                     fill=PERI, width=_s(3))
            p.d.polygon([(_s(ax + gap - 6), _s(y0 + h / 2)),
                         (_s(ax + gap - 16), _s(y0 + h / 2 - 7)),
                         (_s(ax + gap - 16), _s(y0 + h / 2 + 7))], fill=PERI)
    # rows-in / rows-out rail under the pipeline
    ry = y0 + h + 40
    p.d.line([(_s(M), _s(ry)), (_s(BASE_W - M), _s(ry))], fill=(70, 66, 120), width=_s(2))
    p.text(M, ry + 14, "rows in", "mono", 16, (150, 150, 200))
    p.text(BASE_W - M, ry + 14, "rows out, checked", "mono", 16, PERI, anchor="ra")


def cover(title: str, keyword: str, category: str, promise: str, chips: list[str],
          n_pages: int, n_sections: int) -> Image.Image:
    p = Page(NAVY)
    p.grid((34, 29, 72))
    p.logo(M, 64, 112)
    p.text(M + 128, 92, "Data AI Mentor", "xbold", 30, PAPER)
    p.text(M + 128, 132, "Data | AI | Cloud | Career", "medium", 19, PERI_SOFT)
    pill = f"FREE GUIDE · {category.upper()}"[:28]
    pw = font("bold", 18).getlength(pill) / SCALE + 44
    p.rect(BASE_W - M - pw, 88, pw, 46, None, r=23, outline=PERI, width=2)
    p.text(BASE_W - M - pw / 2, 111, pill, "bold", 18, PERI_SOFT, anchor="mm")
    _hero(p, chips, 236)
    y = 500
    p.tracked(M, y, "FIELD GUIDE FOR DATA ENGINEERS", "bold", 20, PERI, 0.28)
    y += 52
    t = re.sub(r"\s+Guide$", "", title).strip()
    lines = wrap_plain(t, "xbold", 100, BASE_W - 2 * M)
    size = 100 if len(lines) <= 3 else 74
    lines = wrap_plain(t, "xbold", size, BASE_W - 2 * M)[:4]
    for i, ln in enumerate(lines):
        p.text(M, y, ln, "xbold", size, PERI_SOFT if i == len(lines) - 1 and len(lines) > 1 else PAPER)
        y += size * 1.08
    y += 30
    for ln in wrap_plain(promise, "semi", 34, BASE_W - 2 * M)[:3]:
        p.text(M, y, ln, "semi", 34, (214, 216, 240)); y += 48
    y += 24
    proof = f"{n_pages} pages  ·  {n_sections} sections  ·  code you can run  ·  interview questions"
    p.text(M, y, proof, "mono", 18, PERI); y += 50
    cx = M
    for c in [_short(c, 22) for c in chips[:5]]:
        cw = font("semi", 19).getlength(c) / SCALE + 34
        if cx + cw > BASE_W - M:
            break
        p.rect(cx, y, cw, 44, NAVY_2, r=22)
        p.text(cx + cw / 2, y + 22, c, "semi", 19, PAPER, anchor="mm")
        cx += cw + 12
    fy = BASE_H - 210
    p.rect(M, fy, BASE_W - 2 * M, 88, NAVY_2, r=20)
    p.tracked(M + 30, fy + 18, "FOLLOW OUR ACCOUNTS", "bold", 15, PERI, 0.25)
    p.text(M + 30, fy + 46, "@dataaimentor  ·  @dataainews", "xbold", 26, PAPER)
    p.text(BASE_W - M - 30, fy + 58, "Instagram · Facebook · Threads", "medium", 17, PERI_SOFT, anchor="ra")
    p.rect(0, BASE_H - 92, BASE_W, 92, (20, 16, 46))
    p.text(M, BASE_H - 46, "@dataaimentor", "bold", 22, PAPER, anchor="lm")
    p.text(BASE_W - M, BASE_H - 46, f"You commented {keyword}. Keep this one.", "medium", 19,
           PERI_SOFT, anchor="rm")
    return p.im


def contents(title: str, heads: list[tuple[str, int]], total: int) -> Image.Image:
    p = Page()
    _running_header(p, title, "Contents", 2, total)
    p.text(M, 170, "What's inside", "xbold", 58, INK)
    y = 268
    col_w = (BASE_W - 2 * M - 40) / 2
    per_col = (len(heads) + 1) // 2
    for i, (h, pg) in enumerate(heads):
        col = 0 if i < per_col else 1
        x = M + col * (col_w + 40)
        yy = y + (i if col == 0 else i - per_col) * 52
        p.text(x, yy, f"{i + 1:02d}", "mono", 20, VIOLET)
        p.text(x + 46, yy, _short(h, 30), "semi", 21, INK)
        p.text(x + col_w, yy, str(pg), "mono", 18, SLATE, anchor="ra")
        p.d.line([(_s(x), _s(yy + 38)), (_s(x + col_w), _s(yy + 38))], fill=(228, 228, 240), width=1)
    by = max(y + per_col * 52 + 40, BASE_H - 330)
    p.rect(M, by, BASE_W - 2 * M, 220, TINT, r=20)
    p.rect(M, by, 8, 220, PERI)
    p.text(M + 34, by + 28, "How to use this guide", "xbold", 28, NAVY)
    tips = ["Read one section a day. Each one fits on a page.",
            "Run every code block and change one input before you move on.",
            "Answer the interview tips out loud, with a real story from your work."]
    for i, t in enumerate(tips):
        p.text(M + 34, by + 82 + i * 42, f"{i + 1}", "mono", 20, VIOLET)
        p.text(M + 66, by + 80 + i * 42, t, "medium", 21, INK)
    _footer(p, 2, total)
    return p.im


def _running_header(p: Page, title: str, section: str, page_no: int, total: int) -> None:
    p.logo(M, 46, 44)
    p.text(M + 56, 54, "Data AI Mentor", "bold", 17, NAVY)
    p.text(M + 56, 76, _short(re.sub(r"\s+Guide$", "", title), 46), "medium", 15, SLATE)
    p.text(BASE_W - M, 54, f"{page_no:02d} / {total:02d}", "mono", 17, VIOLET, anchor="ra")
    p.text(BASE_W - M, 78, _short(section, 34), "medium", 15, SLATE, anchor="ra")
    p.rect(M, 112, BASE_W - 2 * M, 2, (230, 230, 242))


def _footer(p: Page, page_no: int, total: int) -> None:
    p.text(M, BASE_H - 58, "@dataaimentor", "semi", 16, SLATE)
    p.text(BASE_W - M, BASE_H - 58, "Save it. Share it with one engineer.", "medium", 16,
           SLATE, anchor="ra")


BODY = 25
LINE = 37
TOP = 150
BOTTOM = BASE_H - 96


def _measure(kind: str, text: str) -> float:
    w = BASE_W - 2 * M
    if kind == "p":
        return len(wrap_runs(_runs(text, True), w, BODY)) * LINE + 16
    if kind in ("bullet", "check"):
        return len(wrap_runs(_runs(text, True), w - 40, BODY)) * LINE + 12
    if kind.startswith("box:"):
        return len(wrap_runs([(text, False)], w - 68, 23)) * 34 + 86
    if kind == "code":
        lines = text.split("\n")
        n = sum(max(1, len(ln) // 52 + 1) for ln in lines)
        return n * 31 + 70
    if kind == "table":
        return len(text.split("\n")) * 58 + 22
    return LINE


def _draw_block(p: Page, kind: str, text: str, y: float) -> float:
    w = BASE_W - 2 * M
    if kind == "p":
        for ln in wrap_runs(_runs(text, True), w, BODY):
            p.runs(M, y, ln, BODY, INK, bold_col=NAVY); y += LINE
        return y + 16
    if kind in ("bullet", "check"):
        if kind == "bullet":
            p.d.ellipse([_s(M + 4), _s(y + 12), _s(M + 16), _s(y + 24)], fill=VIOLET)
        else:
            p.rect(M, y + 6, 22, 22, None, r=5, outline=VIOLET, width=2)
        for ln in wrap_runs(_runs(text, True), w - 40, BODY):
            p.runs(M + 40, y, ln, BODY, INK, bold_col=NAVY); y += LINE
        return y + 12
    if kind.startswith("box:"):
        bg, fg, label = BOXES[kind[4:]]
        lines = wrap_runs([(text, False)], w - 68, 23)
        h = len(lines) * 34 + 72
        p.rect(M, y, w, h, bg, r=18)
        p.rect(M, y, 8, h, fg)
        p.tracked(M + 34, y + 20, label.upper(), "bold", 16, fg, 0.18)
        yy = y + 52
        for ln in lines:
            p.runs(M + 34, yy, ln, 23, INK); yy += 34
        return y + h + 14
    if kind == "code":
        raw = text.split("\n")
        lines: list[str] = []
        for ln in raw:
            while len(ln) > 52:
                lines.append(ln[:52]); ln = "  " + ln[52:]
            lines.append(ln)
        h = len(lines) * 31 + 56
        p.rect(M, y, w, h, CODE_BG, r=18)
        for i, c in enumerate(((255, 95, 87), (254, 188, 46), (40, 200, 64))):
            p.d.ellipse([_s(M + 22 + i * 22), _s(y + 16), _s(M + 34 + i * 22), _s(y + 28)], fill=c)
        yy = y + 42
        for ln in lines:
            p.text(M + 26, yy, ln, "mono", 20, CODE_FG); yy += 31
        return y + h + 16
    if kind == "table":
        rows = [[c.strip() for c in r.split("|")] for r in text.split("\n")]
        ncol = max(len(r) for r in rows)
        cw = w / ncol
        yy = y
        for ri, r in enumerate(rows):
            bg = NAVY if ri == 0 else (TINT if ri % 2 == 0 else PAPER)
            p.rect(M, yy, w, 58, bg, r=10 if ri == 0 else 0)
            for ci, cell in enumerate(r):
                p.text(M + ci * cw + 18, yy + 29, _short(cell, int(cw / 12)),
                       "bold" if ri == 0 else "medium", 18, PAPER if ri == 0 else INK, anchor="lm")
            yy += 58
        return yy + 22
    return y + LINE


def _heading_height(heading: str, x0: float) -> float:
    hl = wrap_plain(heading, "xbold", 44, BASE_W - M - x0)[:2]
    return max(100, 20 + len(hl) * 50) + 40


def flow_pages(title: str, secs, start_no: int, total: int):
    """Lay sections out continuously, like a dense cheatsheet page.

    A section starts on a new page only when its heading and first block do
    not fit; a long section continues on the next page. Returns
    (images, [(heading, page_no)])."""
    pages: list[tuple[Page, str]] = []
    heads: list[tuple[str, int]] = []

    def new_page(label):
        pg = Page(); pages.append((pg, label)); return pg

    p = None
    y = BOTTOM
    for idx, (heading, items) in enumerate(secs, 1):
        num = f"{idx:02d}"
        nx = M + font("xbold", 76).getlength(num) / SCALE + 22
        need = _heading_height(heading, nx) + (_measure(*items[0]) if items else 0)
        if p is None or y + 40 + need > BOTTOM:
            p = new_page(heading); y = TOP
        elif y > TOP:
            y += 40
            p.rect(M, y - 22, BASE_W - 2 * M, 2, (236, 236, 246))
        heads.append((heading, start_no + len(pages) - 1))
        p.text(M, y - 6, num, "xbold", 76, PERI)
        hl = wrap_plain(heading, "xbold", 44, BASE_W - M - nx)[:2]
        for i, ln in enumerate(hl):
            p.text(nx, y + 6 + i * 50, ln, "xbold", 44, INK)
        y += max(100, 20 + len(hl) * 50) + 18
        p.rect(M, y - 14, 64, 6, VIOLET)
        y += 22
        for kind, text in items:
            h = _measure(kind, text)
            if y + h > BOTTOM:
                p = new_page(heading); y = TOP
                p.text(M, y, f"{num}  {_short(heading, 40)} (continued)", "bold", 24, SLATE)
                y += 56
            y = _draw_block(p, kind, text, y)
    for i, (pg, label) in enumerate(pages):
        _running_header(pg, title, label, start_no + i, total)
        _footer(pg, start_no + i, total)
    return [pg.im for pg, _ in pages], heads


def closing(keyword: str, total: int) -> Image.Image:
    p = Page(NAVY)
    p.grid((34, 29, 72))
    p.logo(BASE_W / 2 - 150, 150, 300)
    p.text(BASE_W / 2, 520, "You made it to the end.", "xbold", 54, PAPER, anchor="ma")
    p.text(BASE_W / 2, 592, "Now run the code once, then teach it to someone.", "medium", 25,
           PERI_SOFT, anchor="ma")
    y = 690
    p.rect(M, y, BASE_W - 2 * M, 330, NAVY_2, r=24)
    p.tracked(M + 40, y + 34, "FOLLOW OUR ACCOUNTS", "bold", 20, PERI, 0.28)
    for i, (handle, where) in enumerate(FOLLOW_ACCOUNTS):
        yy = y + 96 + i * 104
        p.text(M + 40, yy, handle, "xbold", 40, PAPER)
        p.text(M + 40, yy + 52, where, "medium", 22, PERI_SOFT)
    y += 370
    chip = f"More free guides: comment the keyword on any of our reels"
    p.text(BASE_W / 2, y, chip, "semi", 22, (214, 216, 240), anchor="ma")
    p.text(BASE_W / 2, y + 46, f"This one was {keyword}.", "mono", 20, PERI, anchor="ma")
    p.text(BASE_W / 2, BASE_H - 70, "dataaimentor.gumroad.com  ·  books and interview guides",
           "medium", 18, PERI_SOFT, anchor="ma")
    return p.im


def build_premium_pdf(title: str, keyword: str, sections: list[tuple[str, list[str]]],
                      category: str = "Data Engineering", chips: list[str] | None = None) -> bytes:
    secs = [(h, items) for h, items in blocks(sections) if items]
    concepts = [_clean(c) for c in (chips or []) if 1 < len(_clean(c)) <= 26][:5]
    promise = ""
    for h, items in secs:
        for kind, text in items:
            if not promise and kind == "p":
                promise = text
            if kind == "bullet" and len(concepts) < 5 and not chips:
                lead = text.split(":")[0]
                if 2 < len(lead) <= 26:
                    concepts.append(lead)
    promise = _short(promise or f"Everything you need to use {title} at work.", 120)

    body, heads = flow_pages(title, secs, 3, 99)
    total = 3 + len(body)
    body, heads = flow_pages(title, secs, 3, total)
    pages = [cover(title, keyword, category, promise, concepts, total, len(secs)),
             contents(title, heads, total)] + body + [closing(keyword, total)]
    return write_pdf(pages, title)


def write_pdf(images: list[Image.Image], title: str = "") -> bytes:
    """Minimal PDF writer: each page is one Flate-compressed indexed image.

    Flat-colour pages quantised to a 128-colour palette stay crisp (no JPEG
    ringing on text) at about 50-80 KB a page, small enough for a DM link."""
    import zlib
    w_pt, h_pt = BASE_W * 0.6, BASE_H * 0.6      # 648 x 810 pt page
    objs: list[bytes] = []

    def add(b: bytes) -> int:
        objs.append(b); return len(objs)

    page_ids = []
    pages_id_placeholder = b"/Parent 0 0 R"
    f1 = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    for im in images:
        q = im.convert("RGB").quantize(colors=128, method=Image.Quantize.MEDIANCUT)
        pal = bytes(q.getpalette()[: 128 * 3]).ljust(128 * 3, b"\0")
        data = zlib.compress(q.tobytes(), 9)
        iw, ih = q.size
        img = add(b"<< /Type /XObject /Subtype /Image /Width %d /Height %d "
                  b"/ColorSpace [/Indexed /DeviceRGB 127 <%s>] /BitsPerComponent 8 "
                  b"/Filter /FlateDecode /Length %d >>\nstream\n" % (iw, ih, pal.hex().encode(), len(data))
                  + data + b"\nendstream")
        content = b"q %.2f 0 0 %.2f 0 0 cm /Im0 Do Q" % (w_pt, h_pt)
        layer = []
        for (tx, ty, size, txt) in im.info.get("texts", []):
            t = txt.encode("latin-1", "ignore").replace(b"\\", b"\\\\") \
                .replace(b"(", b"\\(").replace(b")", b"\\)")
            if not t.strip():
                continue
            fs = size * 0.6
            layer.append(b"BT 3 Tr /F1 %.1f Tf %.1f %.1f Td (%s) Tj ET"
                         % (fs, tx * 0.6, h_pt - (ty + size * 0.85) * 0.6, t))
        if layer:
            content += b"\n" + b"\n".join(layer)
        cid = add(b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream")
        page_ids.append(add(b"<< /Type /Page " + pages_id_placeholder +
                            b" /MediaBox [0 0 %.2f %.2f] /Resources << /XObject << /Im0 %d 0 R >>"
                            b" /Font << /F1 %d 0 R >> >> /Contents %d 0 R >>" % (w_pt, h_pt, img, f1, cid)))
    kids = b" ".join(b"%d 0 R" % i for i in page_ids)
    pages_id = add(b"<< /Type /Pages /Kids [" + kids + b"] /Count %d >>" % len(page_ids))
    objs = [o.replace(pages_id_placeholder, b"/Parent %d 0 R" % pages_id) for o in objs]
    safe_title = re.sub(r"[()\\\r\n]", " ", title).encode("latin-1", "ignore")
    info = add(b"<< /Title (" + safe_title + b") /Author (Data AI Mentor) >>")
    catalog = add(b"<< /Type /Catalog /Pages %d 0 R >>" % pages_id)
    out = bytearray(b"%PDF-1.4\n"); offsets = []
    for i, obj in enumerate(objs, 1):
        offsets.append(len(out)); out += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for off in offsets:
        out += b"%010d 00000 n \n" % off
    out += (b"trailer\n<< /Size %d /Root %d 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n"
            % (len(objs) + 1, catalog, info, xref))
    return bytes(out)
