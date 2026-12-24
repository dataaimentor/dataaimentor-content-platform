"""PR department (25 Dec 2026): public replies on our own posts, own-reel cross-posts."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from content_platform.community.auto_reply import AutoReplier, classify, compose
from content_platform.crosspost import own_reels

NOW = datetime(2026, 12, 25, 12, tzinfo=timezone.utc)


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S+0000")


def test_classify():
    kw = {"SQLTRAP1"}
    assert classify("SQLTRAP1", kw) == "dm"
    assert classify("sqltrap1 please", kw) == "dm"
    assert classify("why does NULL break it?", kw) == "question"
    assert classify("🔥🔥", kw) == "emoji"
    assert classify("great explanation", kw) == "thanks"
    assert classify("check my page for followers", kw) is None
    assert classify("visit https://x.y", kw) is None
    assert classify("this is a scam", kw) is None
    assert classify("", kw) is None


def test_compose_varies_and_never_mentions_anyone():
    used: set[str] = set()
    texts = [compose("thanks", f"u{i}", used, 2, 0) for i in range(5)]
    assert len(set(texts)) == 5
    for kind in ("thanks", "dm", "question", "emoji"):
        for i in range(6):
            assert "@" not in compose(kind, "someone", set(), 3, i)
            assert "tag" not in compose(kind, "someone", set(), 3, i).lower()


def test_mention_free_keeps_only_our_handles():
    from content_platform.community.auto_reply import mention_free
    out = mention_free("Thanks @bigcreator! Follow @dataaimentor and @DataAINews")
    assert "@bigcreator" not in out and "@dataaimentor" in out and "@DataAINews" in out


class FakeGraph:
    def __init__(self, comments):
        self.comments, self.posts = comments, []

    def __call__(self, method, url, data=None, timeout=30):
        if method == "POST":
            self.posts.append((url, data["message"]))
            return {"id": "r"}
        if "/media?" in url:
            return {"data": [{"id": "m1", "timestamp": iso(NOW - timedelta(hours=5))},
                             {"id": "old", "timestamp": iso(NOW - timedelta(days=9))}]}
        if "m1/comments" in url:
            return {"data": self.comments}
        raise AssertionError(url)


def test_replies_once_skips_self_spam_and_old(tmp_path):
    comments = [
        {"id": "c1", "text": "SQLTRAP1", "timestamp": iso(NOW), "username": "asha", "from": {"id": "9"}},
        {"id": "c2", "text": "nice", "timestamp": iso(NOW), "username": "ravi", "from": {"id": "8"}},
        {"id": "c3", "text": "thanks all", "timestamp": iso(NOW), "username": "me", "from": {"id": "IG"}},
        {"id": "c4", "text": "dm me for followers", "timestamp": iso(NOW), "username": "bot", "from": {"id": "7"}},
        {"id": "c5", "text": "old one", "timestamp": iso(NOW - timedelta(days=5)), "username": "x", "from": {"id": "6"}},
    ]
    g = FakeGraph(comments)
    state = tmp_path / "s.json"
    r = AutoReplier("IG", "t", state, {"SQLTRAP1"}, req=g, now=NOW, sleep=lambda s: None)
    r.run(send=True)
    replied = [u.split("/")[-2] for u, _ in g.posts]
    assert replied == ["c1", "c2"]
    assert "DM" in g.posts[0][1] or "PDF" in g.posts[0][1]
    # second run: nothing new
    g.posts.clear()
    AutoReplier("IG", "t", state, {"SQLTRAP1"}, req=g, now=NOW, sleep=lambda s: None).run(send=True)
    assert g.posts == []


def test_dry_run_sends_nothing(tmp_path):
    g = FakeGraph([{"id": "c1", "text": "nice", "timestamp": iso(NOW), "username": "a", "from": {"id": "2"}}])
    out = AutoReplier("IG", "t", tmp_path / "s.json", set(), req=g, now=NOW).run(send=False)
    assert g.posts == [] and out


def test_recent_reels_finds_committed_mp4(tmp_path):
    (tmp_path / "data/registry").mkdir(parents=True)
    (tmp_path / "output/storage/cnt-1").mkdir(parents=True)
    (tmp_path / "output/storage/cnt-1/reel_0_a.mp4").write_bytes(b"x")
    now = datetime.now(timezone.utc)
    ev = [{"content_id": "cnt-1", "format": "reel", "final_status": "published",
           "actual_execution_timestamp": now.isoformat(), "instagram_media_id": "1"},
          {"content_id": "cnt-2", "format": "reel", "final_status": "published",
           "actual_execution_timestamp": now.isoformat()},
          {"content_id": "cnt-1", "format": "reel", "final_status": "published",
           "actual_execution_timestamp": (now - timedelta(days=5)).isoformat()}]
    (tmp_path / "data/registry/publication_history.json").write_text(json.dumps({"events": ev}))
    got = own_reels.recent_reels(tmp_path)
    assert [g["content_id"] for g in got] == ["cnt-1"]
    assert got[0]["mp4"] == "output/storage/cnt-1/reel_0_a.mp4"


def test_own_reels_dry_run(tmp_path, monkeypatch):
    monkeypatch.setattr(own_reels, "recent_reels", lambda root: [
        {"content_id": "cnt-1", "instagram_media_id": "1", "mp4": "output/storage/cnt-1/r.mp4"}])
    monkeypatch.setattr(own_reels, "ig_caption", lambda mid: "One NULL... thanks @someone. Comment SQLTRAP1 for the PDF")
    rows = own_reels.run(registry_path=str(tmp_path / "reg.json"), dry_run=True)
    assert {r[1] for r in rows} == {"facebook", "threads"}
    assert all("dry-run" in str(r[2]) for r in rows)
    assert all("@someone" not in str(r[2]) for r in rows)


def test_collab_rungs_and_write(tmp_path):
    from content_platform.community import collab_targets as ct
    snap = {"analyses": [{"username": "small", "followers": 200, "engagement_rate_pct": 9},
                         {"username": "mid", "followers": 2000, "engagement_rate_pct": 1},
                         {"username": "huge", "followers": 200000, "engagement_rate_pct": 0.5}]}
    r = ct.rank(snap, 61)
    assert [a["username"] for a in r["peer"]] == ["small"]
    assert [a["username"] for a in r["next"]] == ["mid"]
    assert [a["username"] for a in r["learn"]] == ["huge"]
    (tmp_path / "data/competitor_intel").mkdir(parents=True)
    (tmp_path / "playbooks/distribution").mkdir(parents=True)
    (tmp_path / "data/competitor_intel/latest.json").write_text(json.dumps(snap))
    (tmp_path / "playbooks/distribution/COLLABS.md").write_text(
        "# x\n<!-- collab-targets:start -->\nold\n<!-- collab-targets:end -->\n")
    assert ct.write(tmp_path, 61, "2026-12-25")
    text = (tmp_path / "playbooks/distribution/COLLABS.md").read_text()
    assert "@small" in text and "old" not in text and text.count("collab-targets:start") == 1
    assert not ct.write(tmp_path, 61, "2026-12-25")
