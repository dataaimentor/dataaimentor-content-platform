"""Guides' reel look inside content platform (25 Dec 2026, owner's ask).

He found guides' reels "top notch" and content platform's poorly edited.
Content platform drew flat Pillow frames with one system font, one navy and
yellow palette and a fixed 5 s per scene. Guides draws every frame as a web
page (template.html) with an art-directed layout, font pair, background,
contrast-checked palette, mascot, transitions and word captions, and changes
scene when the line is spoken.

This package carries guides' template.html and design.py unchanged and maps
content platform's own trap and explainer scenes onto guides' scene types.
Content platform keeps its series, topics, voice and publishing.
GUIDES_LOOK=off goes back to the old Pillow renderers.
"""
from __future__ import annotations

import os


def enabled() -> bool:
    return os.environ.get("GUIDES_LOOK", "on").strip().lower() not in ("off", "false", "0")
