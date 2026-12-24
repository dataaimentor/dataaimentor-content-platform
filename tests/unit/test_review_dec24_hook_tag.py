"""24 Dec 2026 review: analytics reads the real hook line for tagging."""
from content_platform.guides_lesson.analytics import caption_hook, normalize


def test_caption_hook_skips_cta_and_blank_lines():
    cta_first = "📘 Comment SQL and I'll DM you the free PDF.\n\nCan you solve this in one query?\n\n#sql"
    hook_first = "Can you solve this in one query?\n\n📘 Comment SQL and I'll DM you the free PDF."
    assert caption_hook(cta_first) == "Can you solve this in one query?"
    assert caption_hook(hook_first) == "Can you solve this in one query?"


def test_question_hook_is_tagged_question():
    rec = normalize({"id": "1", "caption": "📘 Comment SQL ...\n\nCan you solve this in one query?"}, {})
    assert rec["hook_pattern"] == "question"
