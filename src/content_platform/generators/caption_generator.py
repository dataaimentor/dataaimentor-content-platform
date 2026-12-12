"""Instagram caption and hashtag generator."""

from __future__ import annotations

from typing import Any

from content_platform.intelligence.growth_playbook import hashtags_for, playbook_entry
from content_platform.lead_magnet.catalog import LeadMagnetCatalog

FOLLOW_CTA = "Follow @dataaimentor for one Data & AI lesson a day, in under a minute."


class CaptionGenerator:
    """Generates hook-first Instagram captions with a comment question, CTA and hashtags.

    Instagram shows only the first line before "more", so that line is the hook, not the
    topic title. Reels that opened with a problem or myth reached about 1.7 times as many
    accounts as reels that opened with a title (see growth_playbook.py).
    """

    def generate(
        self,
        spec: dict[str, Any],
        category: str = "Data Engineering",
        pillar: str = "",
    ) -> dict[str, Any]:
        """Generate caption text, hashtags, and formatted full_caption."""
        topic = spec.get("topic") or spec.get("title", "Data & AI Engineering")
        entry = playbook_entry(topic) or {}
        hook = entry.get("hook") or spec.get("hook") or f"Most engineers get {topic} wrong."
        question = entry.get("question") or f"How do you handle {topic} in your projects?"
        objective = spec.get("learning_objective", "")
        save_line = (
            "Save this carousel for your next interview or code review."
            if spec.get("slides")
            else "Save this for your next interview or code review."
        )
        refs = spec.get("references", [])
        ref_line = ""
        if refs:
            first = refs[0]["url"] if isinstance(refs[0], dict) else refs[0]
            ref_line = f"\n\nReference: {first}"

        hashtags = hashtags_for(category, pillar)
        guide = LeadMagnetCatalog.load().for_topic(topic, category)

        lines = [hook, "", f"📌 {topic}"]
        if objective:
            lines.append(objective)
        # The PDF line sits right after the value lines: posts that offered a PDF for a keyword
        # got almost every comment the account has received (comment_poller.py sends it).
        lines += ["", LeadMagnetCatalog.caption_cta_for(guide), "", f"💬 {question}", "", f"🔖 {save_line}", f"➕ {FOLLOW_CTA}"]
        caption = "\n".join(lines) + ref_line + "\n\n" + " ".join(hashtags)
        return {
            "caption": caption,
            "hashtags": hashtags,
            "cta": FOLLOW_CTA,
            "hook": hook,
            "question": question,
            "lead_magnet": {"guide_id": guide.id, "keyword": guide.keyword, "title": guide.title},
        }
