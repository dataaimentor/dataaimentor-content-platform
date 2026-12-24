"""Instagram caption and hashtag generator."""

from __future__ import annotations

from typing import Any

from content_platform.intelligence.growth_playbook import hashtags_for, playbook_entry
from content_platform.lead_magnet.catalog import LeadMagnetCatalog
from content_platform.lead_magnet.per_reel import caption_cta as per_reel_caption_cta

FOLLOW_CTA = ("Follow @dataaimentor on Instagram, Facebook and Threads "
              "for regular Data + AI updates. Follow @dataainews on Instagram "
              "for daily Data AI news.")
try:
    from content_platform.promo import GUMROAD_LINE
except ImportError:  # promo module ships with the cross-post overlay
    GUMROAD_LINE = ("📚 Check out the latest books and Interview guides "
                    "from Data AI Mentor: https://dataaimentor.gumroad.com/")

_STOP = {"the", "a", "an", "and", "or", "of", "to", "in", "on", "for",
         "with", "is", "are", "your", "you", "this", "that", "it",
         "how", "why", "what", "when"}


def _similar(a: str, b: str) -> bool:
    """True when two lines restate each other (token containment)."""
    import re
    ta = {t for t in re.findall(r"[a-z0-9]+", str(a).lower())
          if len(t) > 2 and t not in _STOP}
    tb = {t for t in re.findall(r"[a-z0-9]+", str(b).lower())
          if len(t) > 2 and t not in _STOP}
    if not ta or not tb:
        return False
    return len(ta & tb) / min(len(ta), len(tb)) >= 0.6


class CaptionGenerator:
    """Generates Instagram captions with the hook first, then the PDF comment CTA and hashtags.

    Instagram shows only the first line before "more", so that line is the hook. The
    comment-keyword CTA ("📘 Comment KEYWORD and I'll DM you the free … PDF") follows
    right after it. 24 Dec 2026 review: after the 18 Dec switch to CTA-first captions,
    median reel reach fell from ~116 to ~71, skip rose from ~87% to ~92% and saves fell
    from 35 to 6, so the user asked to put the hook back on line 1.

    Dec 2026 analytics (17 Nov-16 Dec): 125 saves and 47 shares against 75 likes and
    18 comments, with only 132 profile visits from 8,717 views. So the caption keeps a
    single comment ask (the PDF keyword), asks for a save/share, and gives a specific
    follow reason. Reference URLs are not printed: Instagram captions are not clickable
    and a generic fallback reference once shipped on unrelated topics. References stay
    in the content spec and PDF guide, where they can be checked.
    """

    def generate(
        self,
        spec: dict[str, Any],
        category: str = "Data Engineering",
        pillar: str = "",
        per_reel: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Generate caption text, hashtags, and formatted full_caption."""
        topic = spec.get("topic") or spec.get("title", "Data & AI Engineering")
        entry = playbook_entry(topic) or {}
        hook = entry.get("hook") or spec.get("hook") or f"Most engineers get {topic} wrong."
        question = entry.get("question") or f"How do you handle {topic} in your projects?"
        objective = spec.get("learning_objective", "")
        save_line = (
            "Save this carousel for your next interview or code review, and share it with one engineer who needs it."
            if spec.get("slides")
            else "Save this for your next interview or code review, and share it with one engineer who needs it."
        )
        hashtags = hashtags_for(category, pillar)
        guide = None if per_reel else LeadMagnetCatalog.load().for_topic(topic, category)

        # CTA right after the hook: posts that offered a PDF for a keyword got almost every
        # comment the account has received (comment_poller.py sends it). It is the caption's
        # only comment ask; `question` stays in the returned dict for on-screen use.
        cta_line = per_reel_caption_cta(per_reel) if per_reel else LeadMagnetCatalog.caption_cta_for(guide)
        # Line 2 must not restate the topic (21 Dec review: hook line
        # duplicated the 📌 topic line, no curiosity gap). When
        # hook ~= topic, drop the topic line; objective carries detail.
        # Hook first (24 Dec 2026): line 1 is what decides whether people stay.
        if _similar(hook, topic):
            lines = [hook, "", cta_line]
            if objective and not _similar(objective, hook):
                lines += ["", objective]
        else:
            lines = [hook, "", cta_line, "", f"📌 {topic}"]
            if objective:
                lines.append(objective)
        lines += ["", f"🔖 {save_line}", f"➕ {FOLLOW_CTA}", GUMROAD_LINE]
        caption = "\n".join(lines) + "\n\n" + " ".join(hashtags)
        return {
            "caption": caption,
            "hashtags": hashtags,
            "cta": FOLLOW_CTA,
            "hook": hook,
            "question": question,
            "lead_magnet": (
                {"guide_id": f"reel-{per_reel['keyword'].lower()}", "keyword": per_reel["keyword"],
                 "title": per_reel["title"], "pages": per_reel.get("pages"), "url": per_reel.get("url")}
                if per_reel else
                {"guide_id": guide.id, "keyword": guide.keyword, "title": guide.title}
            ),
        }
