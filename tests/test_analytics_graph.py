import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from content_platform.guides_lesson.analytics import fetch_insights, normalize

def fake_get(url, token):
    if "/media?" in url:
        return {"data": [{"id": "1", "media_type": "REELS", "permalink": "https://ig/r/1", "timestamp": "2026-12-24T00:00:00+0000"}]}
    return {"data": [
        {"name": "views", "values": [{"value": 120}]},
        {"name": "reels_skip_rate", "values": [{"value": 0.92}]},
        {"name": "ig_reels_avg_watch_time", "values": [{"value": 2000}]},
        {"name": "comments", "values": [{"value": 2}]},
        {"name": "saved", "values": [{"value": 3}]},
        {"name": "shares", "values": [{"value": 1}]},
    ]}

def test_fetch_normalizes_skip_watch():
    rows = fetch_insights(get=fake_get, env={"META_IG_USER_ID": "u", "META_ACCESS_TOKEN": "t"})
    assert rows[0]["views"] == 120 and rows[0]["skip_rate"] == 92.0
    assert rows[0]["avg_watch_ms"] == 2000 and rows[0]["saves"] == 3

def test_missing_secrets_loud():
    try:
        fetch_insights(get=fake_get, env={})
        assert False
    except RuntimeError as e:
        assert "META_IG_USER_ID" in str(e)

def test_error_record_merges_without_wiping(tmp_path=None):
    import tempfile
    from content_platform.guides_lesson.analytics import merge_history
    p = Path(tempfile.mkdtemp()) / "h.json"
    merge_history(p, [{"media_id": "1", "views": 500, "timestamp": "t1"}],
                  {"1": {"hook_pattern": "mistake", "format": "lesson"}})
    rows = merge_history(p, [{"media_id": "1", "insights_error": "scope"}],
                         {"1": {"hook_pattern": "mistake"}})
    assert rows[0]["views"] == 500 and rows[0]["hook_pattern"] == "mistake"
    assert rows[0]["insights_error"] == "scope"

def test_account_snapshot_and_delta():
    import tempfile
    from content_platform.guides_lesson.analytics import (
        fetch_account_snapshot, merge_history)
    def get(url, token):
        if "fields=followers_count" in url:
            return {"followers_count": 62, "media_count": 135}
        return {"data": [{"name": "profile_views", "values": [{"value": 9}]},
                         {"name": "follower_count", "values": [{"value": 1}]}]}
    env = {"META_IG_USER_ID": "u", "META_ACCESS_TOKEN": "t"}
    snap = fetch_account_snapshot(get=get, env=env)
    assert snap["followers_count"] == 62 and snap["profile_views"] == 9
    p = Path(tempfile.mkdtemp()) / "h.json"
    merge_history(p, [], {}, account_snapshot={**snap, "followers_count": 60})
    merge_history(p, [], {}, account_snapshot=snap)
    doc = json.loads(p.read_text())
    assert doc["account_snapshots"][-1]["follows_delta"] == 2

def test_killed_and_weights_consumed_schema():
    from content_platform.guides_lesson.analytics import killed, pattern_weights
    bad = [{"media_id": str(i), "hook_pattern": "song", "format": "song",
            "views": 100, "skip_rate": 94, "comments": 0, "follows": 0,
            "timestamp": f"t{i}"} for i in range(3)]
    good = [{"media_id": f"g{i}", "hook_pattern": "mistake", "views": 200,
             "skip_rate": 70, "comments": 4, "follows": 1,
             "timestamp": f"t{i}"} for i in range(2)]
    assert killed(bad + good, "hook_pattern") == {"song"}
    w = pattern_weights(bad + good)
    assert "song" not in w and w["mistake"] > 0


def test_snapshot_profile_views_survives_follower_count_400():
    from content_platform.guides_lesson.analytics import fetch_account_snapshot
    def get(url, token):
        if "fields=followers_count" in url:
            return {"followers_count": 62, "media_count": 135}
        if "follower_count" in url:
            raise RuntimeError("Graph HTTP 400: follower_count needs 100+")
        assert "metric_type=total_value" in url
        return {"data": [{"name": "profile_views",
                          "total_value": {"value": 17}}]}
    snap = fetch_account_snapshot(get=get, env={
        "META_IG_USER_ID": "u", "META_ACCESS_TOKEN": "t"})
    assert snap["profile_views"] == 17 and snap["followers_count"] == 62
    assert "follower_count_error" in snap
    assert "account_insights_error" not in snap
