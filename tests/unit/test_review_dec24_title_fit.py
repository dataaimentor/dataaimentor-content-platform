"""24 Dec 2026 review: long titles shorten instead of failing the render."""


def test_long_item_is_shortened_not_fatal():
    from PIL import Image, ImageDraw
    from content_platform.guides_lesson.renderer import fit_line
    d = ImageDraw.Draw(Image.new("RGB", (1080, 1920)))
    text = "✗ Broken: Star Schema Grain Mistakes That Double-Count Revenue"
    font, shown = fit_line(d, text, 500, 52, floor=34)
    assert d.textlength(shown, font=font) <= 500
    assert shown.endswith("…") and shown.startswith("✗ Broken:")


def test_clip_drops_dangling_word():
    from content_platform.guides_lesson.adapter import _clip
    assert _clip("Star Schema Grain Mistakes That Double-Count Revenue", 34) == \
        "Star Schema Grain Mistakes"
