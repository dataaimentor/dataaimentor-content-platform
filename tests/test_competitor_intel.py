import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from content_platform.competitor_intel import (analyze_account, build_brief,
    call_tool, fetch_business_discovery, normalize_account, own_summary)

BD = {"username": "rival", "followers_count": 750, "media_count": 30,
      "media": {"data": [
        {"id": "1", "caption": "Stop using pandas?\nComment POLARS for PDF #data",
         "permalink": "https://instagram.com/reel/x/", "timestamp": "2026-12-20T10:00:00+0000",
         "media_type": "VIDEO", "media_product_type": "REELS",
         "like_count": 100, "comments_count": 80, "view_count": 9000},
        {"id": "2", "caption": "9 SQL tricks\nComment SQL",
         "permalink": "https://instagram.com/p/y/", "timestamp": "2026-12-22T10:00:00+0000",
         "media_type": "CAROUSEL_ALBUM", "like_count": 50,
         "comments_count": 40, "view_count": 1000},
        {"id": "3", "caption": "Daily tip", "permalink": "z",
         "timestamp": "2026-12-23T10:00:00+0000", "media_type": "VIDEO",
         "media_product_type": "REELS", "like_count": 10,
         "comments_count": 1, "view_count": 800}]}}

def test_low_posts_high_followers_flagged():
    a = analyze_account(normalize_account(BD))
    assert a["followers_per_post"] == 25.0
    assert a["low_posts_high_followers"] and a["efficiency_outlier"]
    assert a["keyword_cta_rate"] == 0.67 and "POLARS" in a["keywords"]
    assert a["hook_patterns"]["question"] == 1
    assert a["outlier_posts"] and a["cadence_per_week"]

def test_business_discovery_mock_and_loud_secrets():
    seen = {}
    def fake_get(url, token):
        seen["url"] = url
        return {"business_discovery": BD}
    acct = fetch_business_discovery("rival", get=fake_get, env={
        "META_IG_USER_ID": "123", "META_ACCESS_TOKEN": "t"})
    assert acct["followers"] == 750
    assert "business_discovery.username%28rival%29" in seen["url"] or \
           "business_discovery.username(rival)" in seen["url"]
    try:
        fetch_business_discovery("rival", get=fake_get, env={})
        raise AssertionError("should raise")
    except RuntimeError as e:
        assert "META_IG_USER_ID" in str(e)
    try:
        fetch_business_discovery("rival", get=fake_get, env={
            "META_IG_USER_ID": "1", "META_ACCESS_TOKEN": "t",
            "META_LOGIN_FLOW": "instagram_login"})
        raise AssertionError("should raise")
    except RuntimeError as e:
        assert "Facebook/Unified" in str(e)

def test_brief_own_and_tools(tmp_path=None):
    a = analyze_account(normalize_account(BD))
    own = own_summary([{"views": 100, "skip_rate": 92, "comments": 0,
                        "saves": 1, "shares": 0}], followers=62)
    brief = build_brief([a], own)
    assert "LOW-POSTS/HIGH-FOLLOWERS" in brief and "@hook_agent" in brief
    assert "datawithkrishna" in call_tool("watchlist")["watchlist"]
    assert call_tool("public_tool_status")["enabled"] is False


def test_wrong_handle_rejected():
    def fake_get(url, token):
        return {"business_discovery": {**BD, "username": "sanskarr.ig"}}
    try:
        fetch_business_discovery("sanskarr.tiwari", get=fake_get, env={
            "META_IG_USER_ID": "1", "META_ACCESS_TOKEN": "t"})
        raise AssertionError("should raise")
    except RuntimeError as e:
        assert "handle mismatch" in str(e)
