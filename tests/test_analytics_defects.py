import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from content_platform.guides_lesson.analytics import fetch_insights, merge_history

def test_insights_error_has_media_id(tmp_path):
    def get(url, token):
        if "/media?" in url:
            return {"data": [{"id": "9", "media_type": "REELS"}]}
        raise RuntimeError("scope missing")
    rows = fetch_insights(get=get, env={"META_IG_USER_ID": "u", "META_ACCESS_TOKEN": "t"})
    assert rows[0]["media_id"] == "9" and "insights_error" in rows[0]
    recs = merge_history(tmp_path / "h.json", rows, {})
    assert recs[0]["media_id"] == "9"
