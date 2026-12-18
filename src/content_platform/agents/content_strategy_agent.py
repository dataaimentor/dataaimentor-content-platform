"""Agent 2: Content Strategy and Planning Agent."""

from __future__ import annotations

from typing import Any

from content_platform.agents.base_agent import BaseAgent


class ContentStrategyAgent(BaseAgent):
    """Converts research briefs into structured content strategy recommendations."""

    name = "content_strategy_agent"
    output_schema = None

    def build_prompts(self, payload: dict[str, Any]) -> tuple[str, str]:
        brief = payload.get("brief", {})
        qa_feedback = payload.get("qa_feedback", [])
        content_format = payload.get("format", "reel")
        system_prompt = (
            "Guides structure/dimensions only (not style): one focal idea per scene, "
            "2-4 labelled elements in narration order, screen labels not transcript, "
            "no duplicate headline/body/card text, filled hero, contrast-safe. "
            "You are content_strategy_agent for Data AI Mentor. Convert the research brief into a "
            "structured content plan with format, archetype, hook, learning_objective, and companion_formats. When QA feedback is supplied, revise the content strategy to directly resolve each blocker; do not ignore critical feedback."
        )
        user_prompt = (
            f"Topic: {brief.get('topic', '')}\n"
            f"Category: {brief.get('category', '')}\n"
            f"Difficulty: {brief.get('difficulty', 'intermediate')}\n"
            f"Learning Objective: {brief.get('learning_objective', '')}\n"
            f"Content format: {content_format}\n"
            f"QA feedback requiring rework: {qa_feedback}\n"
            "Return JSON with recommended_format, archetype, hook, target_audience, learning_objective, companion_formats, and a concise rework_rationale. When feedback is supplied, materially revise the hook/approach to address it. "
            "Also return motion_cards: exactly 3 objects {title (<=6 words, a fix/tool/trap), body (<=25 words), terminal_lines (1-3 short code/CLI lines, <=54 chars each)} for a numbered-fix tutorial reel, plus lead_magnet_keyword (one specific uppercase word for this topic). Hook = first scene/poster headline: curiosity, contrarian or pain claim, <=8 words, big on screen, never a generic topic/lesson title (no 'X Explained/Overview/matters in production'); keyword is spoken and shown within the first 3 seconds, so the hook must land before it. "
            "Also return hook_type: exactly one of unpopular_opinion, bold_claim, blunt_confession, flip_the_advice, just_changed, unusual_routine, story_open, and write the hook by filling that type's template with this topic's specifics (original wording, no copied claims or view counts). For hook-formula topics, scenes walk the seven types with one Data+AI example each, then pick-one/film-variations/keep-winner, and the PDF carries all seven fill-in templates."
        )
        return system_prompt, user_prompt

    def postprocess(self, output: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
        required = ("recommended_format", "archetype", "hook", "learning_objective")
        for key in required:
            if not output.get(key):
                raise ValueError(f"Strategy output missing required field: {key}")
        return output

    def deterministic_fallback(self, payload: dict[str, Any]) -> dict[str, Any]:
        from content_platform.quality.topic_specific import sanitize_strategy

        brief = payload.get("brief", {})
        strategy, _ = sanitize_strategy(
            {"archetype": payload.get("archetype", "concept_explanation")},
            brief, force_cards=True)
        return {
            "recommended_format": "reel",
            "archetype": strategy.get("archetype", "concept_explanation"),
            "hook": strategy["hook"],
            "target_audience": brief.get(
                "target_audience", "Data and AI engineers"),
            "learning_objective": strategy["learning_objective"],
            "companion_formats": ["carousel", "guide"],
            "rationale": strategy.get("rationale", ""),
            "motion_cards": strategy.get("motion_cards", []),
        }
