"""Pillow-based 1080x1350 Instagram Carousel renderer with balanced layout."""

from __future__ import annotations

import textwrap
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont


class CarouselRenderer:
    """Renders CarouselSpec slides into 1080x1350 PNG images."""

    WIDTH = 1080
    HEIGHT = 1350

    def __init__(self, fonts_dir: Path | None = None) -> None:
        self.fonts_dir = fonts_dir

    def _load_font(self, name: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
        if self.fonts_dir and (self.fonts_dir / name).exists():
            return ImageFont.truetype(str(self.fonts_dir / name), size=size)
        return ImageFont.load_default()

    def render(self, spec: dict[str, Any], output_dir: Path) -> list[Path]:
        """Render all slides in spec to output_dir/slide-{i}.png."""
        output_dir.mkdir(parents=True, exist_ok=True)
        slides = spec.get("slides", [])
        total = len(slides)
        paths: list[Path] = []

        font_brand = self._load_font("Poppins-Bold.ttf", 26)
        font_title = self._load_font("Poppins-Bold.ttf", 54)
        font_sub = self._load_font("Poppins-Medium.ttf", 30)
        font_body = self._load_font("Poppins-Regular.ttf", 34)
        font_code = self._load_font("JetBrainsMono-Regular.ttf", 24)

        for idx, slide in enumerate(slides, start=1):
            img = Image.new("RGB", (self.WIDTH, self.HEIGHT), (11, 16, 32))
            draw = ImageDraw.Draw(img)

            # Subtle top accent bar and card container
            draw.rectangle([(0, 0), (self.WIDTH, 14)], fill=(56, 189, 248))
            draw.rounded_rectangle(
                [(56, 96), (self.WIDTH - 56, self.HEIGHT - 110)],
                radius=28,
                fill=(15, 23, 42),
                outline=(51, 65, 85),
                width=2,
            )

            # Header
            draw.text((88, 44), "DATA AI MENTOR", font=font_brand, fill=(56, 189, 248))
            draw.text(
                (self.WIDTH - 190, 44),
                f"{idx} / {total}",
                font=font_brand,
                fill=(148, 163, 184),
            )

            y = 148
            # Slide type badge
            badge_text = slide.get("slide_type", "concept").upper()
            draw.rounded_rectangle([(96, y), (310, y + 44)], radius=22, fill=(14, 116, 144))
            draw.text((118, y + 7), badge_text, font=font_brand, fill=(224, 242, 254))
            y += 76

            # Title wrapped
            for line in textwrap.wrap(slide.get("title", ""), width=26):
                draw.text((96, y), line, font=font_title, fill=(248, 250, 252))
                y += 68

            if slide.get("subtitle"):
                y += 8
                for line in textwrap.wrap(slide["subtitle"], width=42):
                    draw.text((96, y), line, font=font_sub, fill=(125, 211, 252))
                    y += 42

            y += 28
            # Bullets
            for bullet in slide.get("bullets", []):
                wrapped = textwrap.wrap(f"• {bullet}", width=44)
                for b_idx, b_line in enumerate(wrapped):
                    prefix = "" if b_idx == 0 else "  "
                    draw.text((96, y), f"{prefix}{b_line}", font=font_body, fill=(226, 232, 240))
                    y += 46
                y += 16

            # Optional code block
            if slide.get("code"):
                y += 12
                code_lines = slide["code"].strip().splitlines()[:12]
                box_h = max(140, len(code_lines) * 34 + 44)
                draw.rounded_rectangle(
                    [(96, y), (self.WIDTH - 96, min(self.HEIGHT - 140, y + box_h))],
                    radius=18,
                    fill=(2, 6, 23),
                    outline=(56, 189, 248),
                    width=2,
                )
                cy = y + 22
                for cline in code_lines:
                    draw.text((120, cy), cline[:56], font=font_code, fill=(226, 232, 240))
                    cy += 34

            # Footer
            draw.text(
                (88, self.HEIGHT - 74),
                "@dataaimentor • Save for later",
                font=font_sub,
                fill=(148, 163, 184),
            )

            out_path = output_dir / f"slide-{idx}.png"
            img.save(out_path, format="PNG")
            paths.append(out_path)

        return paths
