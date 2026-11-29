"""Instagram caption and hashtag generator."""

from __future__ import annotations

from typing import Any


class CaptionGenerator:
    """Generates educational Instagram captions, hashtags, and CTAs."""

    CATEGORY_HASHTAGS = {
        "Python": ["#Python", "#PythonTips", "#DataEngineering"],
        "SQL": ["#SQL", "#DataAnalytics", "#DataEngineering"],
        "PySpark": ["#PySpark", "#ApacheSpark", "#BigData"],
        "RAG": ["#RAG", "#GenAI", "#LLMEngineering"],
        "AI Agents": ["#AIAgents", "#AgenticAI", "#AIEngineering"],
        "MCP": ["#MCP", "#ModelContextProtocol", "#AIAgents"],
    }

    def generate(self, spec: dict[str, Any], category: str = "Data Engineering") -> dict[str, Any]:
        """Generate caption text, hashtags, and formatted full_caption."""
        topic = spec.get("topic") or spec.get("title", "Data & AI Engineering")
        objective = spec.get("learning_objective", "")
        cta = spec.get("cta", "Save this post and follow @dataaimentor.")
        refs = spec.get("references", [])
        ref_line = ""
        if refs:
            first = refs[0]["url"] if isinstance(refs[0], dict) else refs[0]
            ref_line = f"\n\nReference: {first}"

        base_tags = ["#DataAIMentor", "#DataEngineering", "#AIEngineering", "#TechEducation"]
        cat_tags = self.CATEGORY_HASHTAGS.get(category, [])
        hashtags = list(dict.fromkeys([*cat_tags, *base_tags]))[:8]

        caption = (
            f"{topic}\n\n"
            f"Learning objective: {objective}\n\n"
            f"{cta}"
            f"{ref_line}\n\n"
            + " ".join(hashtags)
        )
        return {
            "caption": caption,
            "hashtags": hashtags,
            "cta": cta,
        }
