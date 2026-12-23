"""Poster design department: 1s cover maker + critic + free tools.

Open-source/free only (Pillow, OFL fonts, ISC/MIT-style icons, Openverse
CC0/CC-BY, optional local tesseract/rembg). See skills/poster-design,
skills/poster-critique, prompts/poster_maker.md, prompts/poster_critic.md.
"""
from .agents import (PosterCriticAgent, PosterMakerAgent, choose_style,
                     design_poster, shorten_hook)
from .tools import (COVER_STYLES, MAX_HOOK_CHARS, TOOLS, asset_search,
                    call_tool, font_catalog, icon_catalog, ocr_check,
                    palette_contrast, remove_background, render_poster,
                    suggest_palette, thumbnail_score)

__all__ = [
    "COVER_STYLES", "MAX_HOOK_CHARS", "TOOLS",
    "PosterCriticAgent", "PosterMakerAgent", "choose_style",
    "design_poster", "shorten_hook",
    "asset_search", "call_tool", "font_catalog", "icon_catalog",
    "ocr_check", "palette_contrast", "remove_background",
    "render_poster", "suggest_palette", "thumbnail_score",
]
