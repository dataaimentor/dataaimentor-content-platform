"""Content planner generating balanced multi-day schedules without repetition."""

from __future__ import annotations

from typing import Any

from content_platform.intelligence.topic_deduplication import TopicDeduplicator
from content_platform.intelligence.topic_discovery import TopicDiscovery


class ContentPlanner:
    """Generates balanced multi-day educational content plans (30 days x 1 Reel by default)."""

    def __init__(self, strategy_config: dict[str, Any]) -> None:
        self.strategy = strategy_config
        dedup_cfg = strategy_config.get("deduplication", {})
        self.dedup = TopicDeduplicator(
            similarity_threshold=float(dedup_cfg.get("similarity_threshold", 0.72))
        )
        self.discovery = TopicDiscovery(self.dedup)

    def generate_plan(
        self,
        existing_items: list[dict[str, Any]] | None = None,
        days: int | None = None,
        daily_reels: int | None = None,
    ) -> list[dict[str, Any]]:
        """Build a balanced plan of `days * daily_reels` Reel items."""
        horizon = days if days is not None else int(self.strategy.get("planning_horizon_days", 30))
        per_day = daily_reels if daily_reels is not None else int(self.strategy.get("daily_reels_target", 2))
        total = horizon * per_day

        existing = list(existing_items or [])
        data_topics = self.discovery.discover_topics(
            existing, limit=(total + 1) // 2, pillar="Data Engineering"
        )
        ai_topics = self.discovery.discover_topics(
            existing + data_topics, limit=total // 2 + 1, pillar="AI Engineering"
        )

        archetypes = self.strategy.get("reel_archetypes", ["concept_explanation"])
        plan: list[dict[str, Any]] = []
        d_idx = 0
        a_idx = 0

        for slot in range(total):
            day = (slot // per_day) + 1
            slot_in_day = (slot % per_day) + 1
            # Alternate Data Engineering and AI Engineering
            use_data = (slot % 2 == 0 and d_idx < len(data_topics)) or a_idx >= len(ai_topics)
            if use_data and d_idx < len(data_topics):
                topic_item = data_topics[d_idx]
                d_idx += 1
            elif a_idx < len(ai_topics):
                topic_item = ai_topics[a_idx]
                a_idx += 1
            else:
                break

            archetype = archetypes[slot % len(archetypes)]
            companion = ["carousel"] if slot % 5 == 0 else (["guide"] if slot % 10 == 3 else [])

            plan.append(
                {
                    "day": day,
                    "slot": slot_in_day,
                    "format": "reel",
                    "archetype": archetype,
                    "topic": topic_item["topic"],
                    "category": topic_item["category"],
                    "pillar": topic_item["pillar"],
                    "difficulty": topic_item["difficulty"],
                    "learning_objective": topic_item["learning_objective"],
                    "companion_formats": companion,
                }
            )
        return plan
