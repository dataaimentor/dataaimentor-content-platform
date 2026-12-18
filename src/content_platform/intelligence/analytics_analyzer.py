"""Analytics ingestion and educational performance recommendations."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from content_platform.core.state_manager import StateManager


class AnalyticsAnalyzer:
    """Ingests manual/imported analytics and produces educational recommendations."""

    ANALYTICS_FILE = "registry/analytics_history.json"

    def __init__(self, state_manager: StateManager) -> None:
        self.state = state_manager

    def record_metrics(self, entry: dict[str, Any]) -> dict[str, Any]:
        """Record analytics metrics for a content_id."""
        data = self.state.read_json(self.ANALYTICS_FILE, default={"version": "1.0", "records": []})
        record = {
            "content_id": entry["content_id"],
            "topic": entry.get("topic", ""),
            "format": entry.get("format", "reel"),
            "pillar": entry.get("pillar", "Data Engineering"),
            "views": int(entry.get("views", 0)),
            "reach": int(entry.get("reach", 0)),
            "likes": int(entry.get("likes", 0)),
            "comments": int(entry.get("comments", 0)),
            "shares": int(entry.get("shares", 0)),
            "saves": int(entry.get("saves", 0)),
            "profile_visits": int(entry.get("profile_visits", 0)),
            "bio_link_taps": int(entry.get("bio_link_taps", 0)),
            "followers": int(entry.get("followers", 0)),
            "hook": entry.get("hook", ""),
            "archetype": entry.get("archetype", ""),
            "published_at": entry.get("published_at", ""),
            "completion_rate": float(entry.get("completion_rate", 0.0)),
            "recorded_at": datetime.now(timezone.utc).isoformat(),
        }
        # Educational value score prioritizes saves, shares, and completion rate over raw views.
        # Dec 2026 baseline: discovery was strong (92% non-follower views) but conversion was
        # weak (132 profile visits / 8,717 views), so conversion per 1,000 views is a
        # first-class metric alongside saves/shares per 1,000 views.
        reach = max(1, record["reach"] or record["views"])
        views = max(1, record["views"] or record["reach"])
        record["save_rate"] = round(record["saves"] / reach, 4)
        record["engagement_rate"] = round(
            (record["likes"] + record["comments"] + record["shares"] + record["saves"]) / reach,
            4,
        )
        for name in ("saves", "shares", "comments", "profile_visits"):
            record[f"{name}_per_1000_views"] = round(record[name] * 1000 / views, 2)
        record["saves_plus_shares_per_1000_views"] = round(
            (record["saves"] + record["shares"]) * 1000 / views, 2
        )
        data.setdefault("records", []).append(record)
        self.state.write_json_atomic(self.ANALYTICS_FILE, data)
        return record

    def generate_report(self) -> dict[str, Any]:
        """Summarize historical performance and recommend topics/formats."""
        records = self.state.read_json(
            self.ANALYTICS_FILE, default={"version": "1.0", "records": []}
        ).get("records", [])
        if not records:
            return {
                "total_records": 0,
                "format_summary": {},
                "recommendations": ["No analytics data imported yet; continue balanced schedule."],
            }

        by_format: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for rec in records:
            by_format[rec["format"]].append(rec)

        format_summary: dict[str, dict[str, float]] = {}
        for fmt, items in by_format.items():
            n = len(items)
            format_summary[fmt] = {
                "count": n,
                "avg_save_rate": round(sum(i.get("save_rate", 0) for i in items) / n, 4),
                "avg_completion_rate": round(sum(i.get("completion_rate", 0) for i in items) / n, 4),
                "avg_saves_plus_shares_per_1000_views": round(
                    sum(i.get("saves_plus_shares_per_1000_views", 0) for i in items) / n, 2
                ),
                "avg_profile_visits_per_1000_views": round(
                    sum(i.get("profile_visits_per_1000_views", 0) for i in items) / n, 2
                ),
            }

        total_views = sum(int(r.get("views", 0)) for r in records)
        totals = {
            key: sum(int(r.get(key, 0)) for r in records)
            for key in ("views", "saves", "shares", "comments", "profile_visits", "bio_link_taps")
        }
        conversion = {
            f"{key}_per_1000_views": round(totals[key] * 1000 / total_views, 2) if total_views else 0.0
            for key in ("saves", "shares", "comments", "profile_visits")
        }

        high_save = sorted(records, key=lambda r: r.get("save_rate", 0), reverse=True)[:3]
        recommendations = [
            f"Consider creating a deeper PDF guide or carousel for high-save topic: {r['topic']}"
            for r in high_save
            if r.get("topic")
        ]
        if total_views and conversion["profile_visits_per_1000_views"] < 25:
            recommendations.append(
                "Profile conversion is below 25 visits per 1,000 views: strengthen the pinned "
                "start-here Reel, the first-2-seconds follow reason, and the end-card series promise "
                "before increasing posting volume."
            )
        if total_views and (conversion["saves_per_1000_views"] + conversion["shares_per_1000_views"]) < 25:
            recommendations.append(
                "Saves plus shares are below 25 per 1,000 views: lead with contrast/mistake hooks "
                "and end on a saveable checklist or decision frame."
            )
        return {
            "total_records": len(records),
            "totals": totals,
            "conversion_per_1000_views": conversion,
            "format_summary": format_summary,
            "recommendations": recommendations or ["Maintain current balanced educational mix."],
        }
