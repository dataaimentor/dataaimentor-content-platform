#!/usr/bin/env python3
"""Daily Meta Graph analytics ingestion + channel report.

Source: Meta Graph only (Windsor not required, user decision 2026-12-24).
Secrets: META_IG_USER_ID, META_ACCESS_TOKEN (needs instagram_manage_insights
for unified/facebook login). Loud failure if missing/insufficient scope.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from content_platform.guides_lesson.analytics import (  # noqa: E402
    archetype_scores, fetch_account_snapshot, fetch_insights, killed,
    merge_history, pattern_weights)


def channel_report(root: Path, records: list[dict], summary: dict) -> None:
    """Post analytics summary for hook/design/analytics agents."""
    ok = [r for r in records if not r.get("insights_error")]
    errs = [r for r in records if r.get("insights_error")]
    latest = ok[-1] if ok else {}
    msg = {
        "id": f"analytics-{datetime.now(timezone.utc):%Y%m%d%H%M%S}",
        "ts": datetime.now(timezone.utc).isoformat(),
        "author": "analytics_feedback", "type": "strategy",
        "thread_id": "analytics-daily",
        "mentions": ["hook_agent", "visual_director", "analytics_feedback"],
        "text": (
            f"@hook_agent @visual_director Meta Graph analytics ingest: "
            f"{len(ok)} records ok, {len(errs)} insights_error, "
            f"latest {latest.get('permalink')} views={latest.get('views')} "
            f"skip={latest.get('skip_rate')} avg_watch_ms={latest.get('avg_watch_ms')} "
            f"comments={latest.get('comments')} saves={latest.get('saves')} "
            f"shares={latest.get('shares')}. "
            f"Killed formats={summary['killed_formats']} hooks={summary['killed_hooks']} "
            f"pattern_weights={summary['pattern_weights']} "
            f"archetype_scores={summary['archetype_scores']}. "
            f"Account followers={summary.get('account', {}).get('followers_count')} "
            f"follows_delta={summary.get('account', {}).get('follows_delta')} "
            f"profile_views={summary.get('account', {}).get('profile_views')}. "
            "Graph has no per-Reel follows/profile_visits; account delta used."),
    }
    path = root / "data/agent_channel/channel.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps(msg) + "\n")


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    history = root / "data/registry/analytics_history.json"
    tags_path = root / "data/registry/publish_tags.json"
    tags = json.loads(tags_path.read_text()) if tags_path.exists() else {}
    fresh = fetch_insights()  # raises loudly if secrets/scope missing
    if fresh and all(r.get("insights_error") for r in fresh):
        raise RuntimeError(
            "All Graph insights failed; check META_ACCESS_TOKEN "
            "instagram_manage_insights scope: " + str(fresh[0]["insights_error"])[:200])
    snapshot = fetch_account_snapshot()
    records = merge_history(history, fresh, tags, account_snapshot=snapshot)
    summary = {"records": len(records), "source": "meta_graph",
               "killed_formats": sorted(killed(records, "format")),
               "killed_hooks": sorted(killed(records, "hook_pattern")),
               "pattern_weights": pattern_weights(records),
               "archetype_scores": archetype_scores(records), "account": snapshot}
    channel_report(root, records, summary)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
