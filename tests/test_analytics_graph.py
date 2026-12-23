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
