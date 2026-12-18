"""Pillow-based 1080x1350 Instagram Carousel renderer with balanced layout.

Renders both the legacy standard carousel and the ``handbook_carousel``
archetype (8-20 dense slides previewing the keyword PDF): cover hook with a
keyword pill, contents rows with PDF page numbers, section previews with
code blocks, a tick-box checklist, and a final oversized keyword CTA slide.

Layout is measured in pixels (never character counts): titles and body text
shrink through a size ladder until the whole slide fits above the footer, so
dense handbook slides stay readable instead of overflowing the card.
Open-source only: Pillow + the repo's Poppins/JetBrains Mono fonts, with a
DejaVu fallback when the fonts dir is not supplied.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

# Palette (dark neon, matching the motion-tutorial Reels).
BG = (11, 16, 32)
CARD = (15, 23, 42)
CARD_EDGE = (51, 65, 85)
ACCENT = (56, 189, 248)       # sky
ACCENT_DARK = (14, 116, 144)
AMBER = (251, 191, 36)        # keyword / CTA
TEXT = (248, 250, 252)
BODY = (226, 232, 240)
MUTED = (148, 163, 184)
CODE_BG = (2, 6, 23)

_BADGE_LABELS = {
    "cover": "HANDBOOK",
    "contents": "CONTENTS",
    "preview": "PDF PREVIEW",
    "checklist": "CHECKLIST",
    "cta": "FREE PDF",
    "concept": "CONCEPT",
    "code": "CODE",
    "comparison": "WATCH OUT",
    "takeaway": "TAKEAWAYS",
}

_FONT_FALLBACKS = {
    "Poppins-Bold.ttf": ("DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"),
    "Poppins-Medium.ttf": ("DejaVuSans.ttf", "LiberationSans-Regular.ttf"),
    "Poppins-Regular.ttf": ("DejaVuSans.ttf", "LiberationSans-Regular.ttf"),
    "JetBrainsMono-Regular.ttf": ("DejaVuSansMono.ttf", "LiberationMono-Regular.ttf"),
}
_SYSTEM_FONT_DIRS = (
    Path("/usr/share/fonts/truetype/dejavu"),
    Path("/usr/share/fonts/truetype/liberation"),
    Path("/usr/share/fonts"),
)


class CarouselRenderer:
    """Renders CarouselSpec slides into 1080x1350 PNG images."""

    WIDTH = 1080
    HEIGHT = 1350
    MARGIN = 88            # text inset inside the card
    CONTENT_BOTTOM = HEIGHT - 128
    # Sparse slides get large type; dense handbook previews shrink to fit.
    BODY_SIZES = (38, 36, 34, 32, 30, 28, 26, 24)

    def __init__(self, fonts_dir: Path | None = None) -> None:
        self.fonts_dir = Path(fonts_dir) if fonts_dir else None
        self._font_cache: dict[tuple[str, int], ImageFont.FreeTypeFont | ImageFont.ImageFont] = {}

    # -- fonts / text measurement --------------------------------------------

    def _load_font(self, name: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
        key = (name, size)
        if key in self._font_cache:
            return self._font_cache[key]
        candidates = [name, *_FONT_FALLBACKS.get(name, ())]
        search_dirs = [
            d for d in (self.fonts_dir, Path(__file__).resolve().parents[3] / "fonts")
            if d is not None
        ] + list(_SYSTEM_FONT_DIRS)
        font: ImageFont.FreeTypeFont | ImageFont.ImageFont | None = None
        for directory in search_dirs:
            for candidate in candidates:
                path = directory / candidate
                if path.exists():
                    font = ImageFont.truetype(str(path), size=size)
                    break
            if font is not None:
                break
        if font is None:  # last resort; layout still measured, just smaller
            font = ImageFont.load_default()
        self._font_cache[key] = font
        return font

    @staticmethod
    def _wrap(draw: ImageDraw.ImageDraw, text: str, font: Any, max_width: int) -> list[str]:
        """Pixel-measured word wrap; over-long words are hard-split."""
        lines: list[str] = []
        for paragraph in str(text).splitlines() or [""]:
            words = paragraph.split()
            if not words:
                lines.append("")
                continue
            line = ""
            for word in words:
                trial = f"{line} {word}".strip()
                if draw.textlength(trial, font=font) <= max_width:
                    line = trial
                    continue
                if line:
                    lines.append(line)
                while draw.textlength(word, font=font) > max_width and len(word) > 1:
                    cut = max(1, int(len(word) * max_width / draw.textlength(word, font=font)))
                    lines.append(word[:cut])
                    word = word[cut:]
                line = word
            if line:
                lines.append(line)
        return lines or [""]

    def _fit_title(
        self, draw: ImageDraw.ImageDraw, title: str, max_width: int,
        sizes: tuple[int, ...], max_lines: int = 3,
    ) -> tuple[Any, list[str], int]:
        for size in sizes:
            font = self._load_font("Poppins-Bold.ttf", size)
            lines = self._wrap(draw, title, font, max_width)
            if len(lines) <= max_lines:
                return font, lines, int(size * 1.18)
        font = self._load_font("Poppins-Bold.ttf", sizes[-1])
        lines = self._wrap(draw, title, font, max_width)[:max_lines]
        lines[-1] = lines[-1].rstrip(" .") + "…"
        return font, lines, int(sizes[-1] * 1.18)

    # -- main entry ------------------------------------------------------------

    def render(self, spec: dict[str, Any], output_dir: Path) -> list[Path]:
        """Render all slides in spec to output_dir/slide-{i}.png (1080x1350)."""
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        slides = spec.get("slides", []) or []
        total = len(slides)
        keyword = str(spec.get("keyword") or "")
        paths: list[Path] = []
        for idx, slide in enumerate(slides, start=1):
            next_title = str(slides[idx].get("title", "")) if idx < total else ""
            img = self._render_slide(slide, idx, total, keyword, next_title)
            out_path = output_dir / f"slide-{idx}.png"
            img.save(out_path, format="PNG")
            paths.append(out_path)
        return paths

    # -- slide scaffolding -----------------------------------------------------

    def _render_slide(
        self, slide: dict[str, Any], idx: int, total: int, keyword: str,
        next_title: str = "",
    ) -> Image.Image:
        img = Image.new("RGB", (self.WIDTH, self.HEIGHT), BG)
        draw = ImageDraw.Draw(img)
        slide_type = str(slide.get("slide_type", "concept"))
        slide_keyword = str(slide.get("keyword") or keyword)

        # Decor: top accent bar, faint rings, card.
        draw.rectangle([(0, 0), (self.WIDTH, 14)], fill=ACCENT)
        for radius in (260, 190, 120):
            draw.ellipse(
                [(self.WIDTH - radius, -radius // 2), (self.WIDTH + radius, radius + radius // 2)],
                outline=(30, 41, 59), width=2,
            )
        draw.rounded_rectangle(
            [(48, 108), (self.WIDTH - 48, self.HEIGHT - 104)],
            radius=28, fill=CARD, outline=CARD_EDGE, width=2,
        )

        # Header: brand, position, progress segments (8-20 handbook slides).
        font_brand = self._load_font("Poppins-Bold.ttf", 26)
        draw.text((self.MARGIN, 40), "DATA AI MENTOR", font=font_brand, fill=ACCENT)
        counter = f"{idx} / {total}"
        draw.text(
            (self.WIDTH - self.MARGIN - draw.textlength(counter, font=font_brand), 40),
            counter, font=font_brand, fill=MUTED,
        )
        if total > 1:
            seg_gap, seg_y = 6, 82
            seg_w = (self.WIDTH - 2 * self.MARGIN - seg_gap * (total - 1)) / total
            for n in range(total):
                x = self.MARGIN + n * (seg_w + seg_gap)
                draw.rounded_rectangle(
                    [(x, seg_y), (x + seg_w, seg_y + 7)], radius=3,
                    fill=ACCENT if n < idx else (51, 65, 85),
                )

        y = 148
        y = self._draw_badge(draw, slide, slide_type, y)
        if slide_type == "cta" and slide_keyword:
            y = self._draw_cta_head(draw, slide, slide_keyword, y)
        else:
            y = self._draw_title_block(draw, slide, slide_type, y)
        show_next = bool(next_title) and slide_type != "cover"
        y = self._draw_bullets(draw, slide, slide_type, y,
                               reserve=92 if show_next else 0)
        if slide.get("code"):
            self._draw_code(draw, slide, y, reserve=92 if show_next else 0)
        if show_next:
            self._draw_next_strip(draw, next_title)
        if slide_type == "cover" and slide_keyword:
            self._draw_keyword_pill(draw, slide_keyword)
        self._draw_footer(draw, idx, total, slide_keyword)
        return img

    def _draw_badge(
        self, draw: ImageDraw.ImageDraw, slide: dict[str, Any], slide_type: str, y: int
    ) -> int:
        font = self._load_font("Poppins-Bold.ttf", 24)
        label = str(slide.get("badge") or _BADGE_LABELS.get(slide_type, slide_type.upper()))
        width = int(draw.textlength(label, font=font)) + 44
        fill = AMBER if slide_type in ("cover", "cta") else ACCENT_DARK
        ink = (17, 24, 39) if slide_type in ("cover", "cta") else (224, 242, 254)
        draw.rounded_rectangle([(self.MARGIN, y), (self.MARGIN + width, y + 46)],
                               radius=23, fill=fill)
        draw.text((self.MARGIN + 22, y + 9), label, font=font, fill=ink)
        if slide.get("pdf_page"):
            chip = f"PDF p. {slide['pdf_page']}"
            chip_w = int(draw.textlength(chip, font=font)) + 40
            x = self.WIDTH - self.MARGIN - chip_w
            draw.rounded_rectangle([(x, y), (x + chip_w, y + 46)], radius=23,
                                   outline=ACCENT, width=2)
            draw.text((x + 20, y + 9), chip, font=font, fill=ACCENT)
        return y + 72

    def _draw_title_block(
        self, draw: ImageDraw.ImageDraw, slide: dict[str, Any], slide_type: str, y: int
    ) -> int:
        max_width = self.WIDTH - 2 * self.MARGIN
        sizes = (76, 68, 60, 54) if slide_type == "cover" else (58, 52, 46, 42)
        font, lines, line_h = self._fit_title(
            draw, str(slide.get("title", "")), max_width, sizes,
            max_lines=4 if slide_type == "cover" else 3,
        )
        for line in lines:
            draw.text((self.MARGIN, y), line, font=font, fill=TEXT)
            y += line_h
        if slide.get("subtitle"):
            y += 10
            font_sub = self._load_font("Poppins-Medium.ttf", 30)
            for line in self._wrap(draw, str(slide["subtitle"]), font_sub, max_width)[:2]:
                draw.text((self.MARGIN, y), line, font=font_sub, fill=ACCENT)
                y += 42
        y += 18
        draw.rectangle([(self.MARGIN, y), (self.MARGIN + 120, y + 6)], fill=AMBER)
        return y + 36

    def _draw_cta_head(
        self, draw: ImageDraw.ImageDraw, slide: dict[str, Any], keyword: str, y: int
    ) -> int:
        """Final slide: the keyword itself is the visual (comment driver)."""
        y += 26
        font_small = self._load_font("Poppins-Bold.ttf", 34)
        label = "COMMENT THIS KEYWORD"
        draw.text(((self.WIDTH - draw.textlength(label, font=font_small)) / 2, y),
                  label, font=font_small, fill=MUTED)
        y += 64
        max_width = self.WIDTH - 2 * self.MARGIN - 80
        font, lines, line_h = self._fit_title(
            draw, keyword, max_width, (110, 96, 84, 72), max_lines=1)
        pill_h = line_h + 56
        draw.rounded_rectangle(
            [(self.MARGIN, y), (self.WIDTH - self.MARGIN, y + pill_h)],
            radius=32, fill=AMBER,
        )
        text_w = draw.textlength(lines[0], font=font)
        draw.text(((self.WIDTH - text_w) / 2, y + 26), lines[0],
                  font=font, fill=(17, 24, 39))
        y += pill_h + 34
        if slide.get("subtitle"):
            font_sub = self._load_font("Poppins-Medium.ttf", 34)
            for line in self._wrap(draw, str(slide["subtitle"]), font_sub,
                                   self.WIDTH - 2 * self.MARGIN)[:2]:
                draw.text(((self.WIDTH - draw.textlength(line, font=font_sub)) / 2, y),
                          line, font=font_sub, fill=ACCENT)
                y += 46
        return y + 22

    # -- body ------------------------------------------------------------------

    def _bullet_layout(
        self, draw: ImageDraw.ImageDraw, bullets: list[str], slide_type: str,
        available: int, code_reserve: int = 0,
    ) -> tuple[Any, list[list[str]], int, int]:
        """Pick the largest body size whose wrapped bullets fit ``available``."""
        indent = 52 if slide_type in ("checklist", "preview", "concept",
                                      "comparison", "takeaway", "code") else 0
        if slide_type == "contents":
            indent = 64
        max_width = self.WIDTH - 2 * self.MARGIN - indent
        if slide_type == "contents":
            max_width -= 130  # page number column
        chosen: tuple[Any, list[list[str]], int, int] | None = None
        for size in self.BODY_SIZES:
            font = self._load_font("Poppins-Regular.ttf", size)
            wrapped = [self._wrap(draw, b, font, max_width) for b in bullets]
            line_h = int(size * 1.34)
            gap = 20 if slide_type != "contents" else 14
            height = sum(len(w) * line_h + gap for w in wrapped)
            chosen = (font, wrapped, line_h, gap)
            if height + code_reserve <= available:
                break
        assert chosen is not None
        font, wrapped, line_h, gap = chosen
        # Defensive truncation: never paint over the footer/code block.
        budget = available - code_reserve
        kept: list[list[str]] = []
        used = 0
        for lines in wrapped:
            block = len(lines) * line_h + gap
            if used + block <= budget:
                kept.append(lines)
                used += block
            elif kept and used + line_h + gap <= budget:
                kept.append(["…"])
                break
            else:
                break
        return font, kept or wrapped[:1], line_h, gap

    def _draw_bullets(
        self, draw: ImageDraw.ImageDraw, slide: dict[str, Any], slide_type: str,
        y: int, reserve: int = 0,
    ) -> int:
        bullets = [str(b) for b in slide.get("bullets", []) if str(b).strip()]
        if not bullets:
            return y
        available = self.CONTENT_BOTTOM - reserve - y
        if slide_type == "cover" and slide.get("keyword"):
            available -= 104  # keyword pill sits below the cover bullets
        code_lines = [ln for ln in str(slide.get("code", "")).splitlines() if ln.strip()]
        font, wrapped, line_h, gap = self._bullet_layout(
            draw, bullets, slide_type, available,
            code_reserve=min(420, len(code_lines) * 36 + 64) if code_lines else 0)
        for bullet, lines in zip(bullets, wrapped):
            top = y
            if slide_type == "contents":
                y = self._draw_contents_row(draw, bullet, lines, font, line_h, y)
            elif slide_type == "checklist":
                draw.rounded_rectangle(
                    [(self.MARGIN, top + 6), (self.MARGIN + 30, top + 36)],
                    radius=7, outline=AMBER, width=3,
                )
                for line in lines:
                    draw.text((self.MARGIN + 52, y), line, font=font, fill=BODY)
                    y += line_h
            elif slide_type == "cover":
                draw.rectangle([(self.MARGIN, top + 8), (self.MARGIN + 8, top + line_h - 6)],
                               fill=ACCENT)
                for line in lines:
                    draw.text((self.MARGIN + 32, y), line, font=font, fill=BODY)
                    y += line_h
            else:
                draw.ellipse([(self.MARGIN + 4, top + 14), (self.MARGIN + 20, top + 30)],
                             fill=ACCENT)
                for line in lines:
                    draw.text((self.MARGIN + 52, y), line, font=font, fill=BODY)
                    y += line_h
            y += gap
            if slide_type == "contents":
                draw.line([(self.MARGIN, y - gap // 2),
                           (self.WIDTH - self.MARGIN, y - gap // 2)],
                          fill=(30, 41, 59), width=2)
        return y

    def _draw_contents_row(
        self, draw: ImageDraw.ImageDraw, bullet: str, lines: list[str],
        font: Any, line_h: int, y: int,
    ) -> int:
        match = re.match(r"^(\d+)\.\s*(.*?)(?:\s*—\s*p\.\s*(\d+))?$", bullet)
        if not match:  # free-form contents bullet: plain row
            for line in lines:
                draw.text((self.MARGIN + 64, y), line, font=font, fill=BODY)
                y += line_h
            return y
        number, _title, page = match.groups()
        font_num = self._load_font("Poppins-Bold.ttf", 26)
        draw.ellipse([(self.MARGIN, y + 2), (self.MARGIN + 44, y + 46)], fill=ACCENT_DARK)
        num_w = draw.textlength(number, font=font_num)
        draw.text((self.MARGIN + (44 - num_w) / 2, y + 9), number,
                  font=font_num, fill=(224, 242, 254))
        # Re-wrap the bare title (bullet text included number/page chrome).
        title_lines = self._wrap(
            draw, _title, font, self.WIDTH - 2 * self.MARGIN - 64 - 130)
        for line in title_lines:
            draw.text((self.MARGIN + 64, y), line, font=font, fill=BODY)
            y += line_h
        if page:
            label = f"p. {page}"
            draw.text(
                (self.WIDTH - self.MARGIN - draw.textlength(label, font=font_num),
                 y - line_h + 4),
                label, font=font_num, fill=AMBER,
            )
        return y

    def _draw_code(self, draw: ImageDraw.ImageDraw, slide: dict[str, Any],
                   y: int, reserve: int = 0) -> None:
        available = self.CONTENT_BOTTOM - reserve - y - 8
        if available < 120:
            return
        code_lines = [ln.rstrip() for ln in str(slide["code"]).strip().splitlines() if ln.strip()]
        font = self._load_font("JetBrainsMono-Regular.ttf", 25)
        line_h = 36
        max_lines = max(1, min(len(code_lines), (available - 44) // line_h))
        code_lines = code_lines[:max_lines]
        box_h = len(code_lines) * line_h + 44
        draw.rounded_rectangle(
            [(self.MARGIN, y), (self.WIDTH - self.MARGIN, y + box_h)],
            radius=18, fill=CODE_BG, outline=ACCENT, width=2,
        )
        cy = y + 22
        max_width = self.WIDTH - 2 * self.MARGIN - 48
        for line in code_lines:
            text = line
            while text and draw.textlength(text, font=font) > max_width:
                text = text[:-2].rstrip() + "…"
            draw.text((self.MARGIN + 24, cy), text, font=font, fill=BODY)
            cy += line_h

    def _draw_keyword_pill(self, draw: ImageDraw.ImageDraw, keyword: str) -> None:
        font = self._load_font("Poppins-Bold.ttf", 32)
        label = f"Comment {keyword} for the free PDF"
        width = int(draw.textlength(label, font=font)) + 56
        y = self.CONTENT_BOTTOM - 84
        draw.rounded_rectangle([(self.MARGIN, y), (self.MARGIN + width, y + 64)],
                               radius=32, fill=AMBER)
        draw.text((self.MARGIN + 28, y + 14), label, font=font, fill=(17, 24, 39))

    def _draw_next_strip(self, draw: ImageDraw.ImageDraw, next_title: str) -> None:
        """Swipe driver pinned to the card bottom: what the next slide holds."""
        font = self._load_font("Poppins-Medium.ttf", 28)
        y = self.CONTENT_BOTTOM - 72
        draw.rounded_rectangle(
            [(self.MARGIN, y), (self.WIDTH - self.MARGIN, y + 64)],
            radius=18, fill=(11, 16, 32), outline=CARD_EDGE, width=2,
        )
        label = f"Next: {next_title}"
        max_width = self.WIDTH - 2 * self.MARGIN - 150
        while label and draw.textlength(label, font=font) > max_width:
            label = label[:-2].rstrip() + "…"
        draw.text((self.MARGIN + 24, y + 16), label, font=font, fill=MUTED)
        draw.text((self.WIDTH - self.MARGIN - 24
                   - draw.textlength("Swipe >", font=font), y + 16),
                  "Swipe >", font=font, fill=ACCENT)

    def _draw_footer(
        self, draw: ImageDraw.ImageDraw, idx: int, total: int, keyword: str
    ) -> None:
        font = self._load_font("Poppins-Medium.ttf", 28)
        draw.text((self.MARGIN, self.HEIGHT - 76), "@dataaimentor",
                  font=font, fill=MUTED)
        hint = "Swipe >" if idx < total else (
            f"Comment {keyword}" if keyword else "Save for later")
        draw.text(
            (self.WIDTH - self.MARGIN - draw.textlength(hint, font=font),
             self.HEIGHT - 76),
            hint, font=font, fill=ACCENT if idx < total else AMBER,
        )
