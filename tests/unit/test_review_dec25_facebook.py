"""Facebook 403s (25 Dec 2026): errors say why, one reel can't stop the
poller, and only non-permission upload failures are retried."""
from __future__ import annotations

import io
import json
import urllib.error

import pytest

from content_platform.crosspost import fb_comment_dm as dm
from content_platform.crosspost import graph
from content_platform.crosspost import guides_crosspost as xp


def _http_error(code, body):
    return urllib.error.HTTPError("https://graph.facebook.com/x?access_token=SECRET", code,
                                  "Forbidden", {}, io.BytesIO(json.dumps(body).encode()))


def test_graph_error_names_cause_and_hides_token(monkeypatch):
    def boom(req, timeout=0):
        raise _http_error(403, {"error": {"code": 10, "message":
                          "Requires pages_read_user_content permission"}})
    monkeypatch.setattr(graph.urllib.request, "urlopen", boom)
    with pytest.raises(graph.GraphError) as ei:
        graph.request("GET", "https://graph.facebook.com/v27.0/1/comments?access_token=SECRET")
    e = ei.value
    assert e.is_permission and e.code == 10
    assert "pages_read_user_content" in str(e) and "missing a permission" in str(e)
    assert "SECRET" not in str(e) and "SECRET" not in e.url


def test_comments_retry_without_from_field(monkeypatch):
    calls = []

    def fake(method, url, data=None):
        calls.append(url)
        if "from," in url:
            raise graph.GraphError(403, 10, None, "needs pages_read_user_content")
        return {"data": [{"id": "c1", "message": "RANK please"}]}
    monkeypatch.setattr(dm, "_req", fake)
    assert dm.keyword_comments("v1", "t") == [{"id": "c1", "message": "RANK please"}]
    assert len(calls) == 2 and "from," not in calls[1]


def test_one_unreadable_reel_does_not_stop_the_run(monkeypatch, tmp_path):
    reg = tmp_path / "reg.json"
    reg.write_text(json.dumps({"a:facebook": {"status": "published", "id": "v1", "keyword": "RANK"},
                               "b:facebook": {"status": "published", "id": "v2", "keyword": "JOIN"}}))
    monkeypatch.setenv("FB_PAGE_ID", "p"); monkeypatch.setenv("FB_PAGE_ACCESS_TOKEN", "t")
    seen = []

    def comments(vid, token):
        seen.append(vid)
        if vid == "v1":
            raise graph.GraphError(403, 10, None, "no")
        return []
    monkeypatch.setattr(dm, "keyword_comments", comments)
    monkeypatch.setattr(dm, "recent_inbound", lambda p, t: [])
    out = dm.run(state_path=str(tmp_path / "s.json"), registry_path=str(reg), dry_run=False)
    assert seen == ["v1", "v2"]
    assert any("comments-unreadable" in str(r) for r in out)


@pytest.mark.parametrize("prev,expect", [
    ({"status": "failed", "retry": True, "attempts": 1}, True),
    ({"status": "failed", "retry": True, "attempts": 3}, False),
    ({"status": "failed", "retry": False, "attempts": 1}, False),   # permission/token
    ({"status": "failed", "error": "HTTP Error 403: Forbidden"}, False),  # old entries
    ({"status": "published", "id": "1"}, False),
])
def test_only_safe_failures_are_retried(prev, expect):
    assert xp._retryable(prev) is expect


def test_missing_scopes_report():
    rep = {"scopes": ["pages_show_list", "pages_manage_posts", "pages_read_engagement"]}
    miss = graph.missing_scopes(rep)
    assert "publish reels" not in miss
    assert miss["read comments"] == ["pages_read_user_content"]
