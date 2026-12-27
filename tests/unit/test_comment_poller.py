from datetime import datetime, timedelta, timezone

from content_platform.lead_magnet.catalog import LeadMagnetCatalog
from content_platform.lead_magnet.comment_poller import CommentKeywordPoller, StateFile
from content_platform.lead_magnet.meta_messaging_client import MetaMessagingError

NOW = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
IG = "1784"


def ts(hours_ago):
    return (NOW - timedelta(hours=hours_ago)).strftime("%Y-%m-%dT%H:%M:%S+0000")


class FakeSender:
    def __init__(self, error=None):
        self.sent, self.error = [], error

    def send_private_reply(self, comment_id, text):
        if self.error:
            raise self.error
        self.sent.append((comment_id, text))
        return {"message_id": f"m{comment_id}"}


def graph(media, comments):
    def get(url):
        if "/media?" in url:
            return {"data": media}
        mid = url.split("/v27.0/")[1].split("/")[0]
        return {"data": comments.get(mid, [])}
    return get


def make(tmp_path, media, comments, sender):
    return CommentKeywordPoller(LeadMagnetCatalog.load(), StateFile(tmp_path / "s.json"), IG, graph(media, comments),
                                sender, url_check=lambda u: True, now=NOW, sleep_fn=lambda s: None, log=lambda m: None,
                                follow_gate=False)  # legacy direct-PDF path; gate covered in test_follow_gate.py


SQL_POST = {"id": "p1", "timestamp": ts(5), "comments_count": 4,
            "caption": "Your JOIN is silently dropping rows.\n\n📘 Comment SQL and I'll DM you the free 20-page SQL for Data Engineers PDF."}


def test_catalog_reads_keyword_and_guide_from_captions():
    cat = LeadMagnetCatalog.load()
    kw, g = cat.for_caption(SQL_POST["caption"])
    assert (kw, g.id) == ("SQL", "sql")
    kw, g = cat.for_caption("💬 Comment 'DATA' below and I'll send you the complete 20-page Data Modelling Masterclass PDF")
    assert (kw, g.id) == ("DATA", "data-modelling")
    assert cat.for_caption("Tell us in the comments. comment which topic you want next") == (None, None)
    assert cat.for_topic("Spark Out of Memory Errors and Disk Spill", "Apache Spark").id == "apache-spark"
    assert cat.for_topic("Reranking Retrieved Chunks with Cross-Encoders", "RAG").id == "rag"
    assert all(len(cat.pdf_urls(g)) == 2 and cat.pdf_urls(g)[0].endswith(".pdf") for g in cat.guides)


def test_only_keyword_comments_get_one_reply_each(tmp_path, monkeypatch):
    monkeypatch.setenv("COMMENT_ANY_WORD", "off")  # the keyword-only mode stays available
    comments = {"p1": [
        {"id": "c1", "text": "SQL please!", "timestamp": ts(1), "from": {"id": "u1"}},
        {"id": "c2", "text": "great post", "timestamp": ts(1), "from": {"id": "u2"}},
        {"id": "c3", "text": "sql", "timestamp": ts(2), "from": {"id": IG}},  # our own comment
        {"id": "c4", "text": "SQL", "timestamp": ts(24 * 8), "from": {"id": "u4"}},  # older than 7 days
    ]}
    sender = FakeSender()
    poller = make(tmp_path, [SQL_POST], comments, sender)
    res = poller.run(send=True)
    poller.state.save()
    assert [c for c, _ in sender.sent] == ["c1"]
    assert "SQL for Data Engineers" in sender.sent[0][1] and ".pdf" in sender.sent[0][1]
    assert res.sent == 1 and res.skipped_expired == 1
    again = make(tmp_path, [SQL_POST], comments, FakeSender())
    assert again.run(send=True).sent == 0  # never twice
    assert "u1" not in (tmp_path / "s.json").read_text()  # no commenter ids or names stored


def test_dry_run_sends_nothing(tmp_path):
    comments = {"p1": [{"id": "c1", "text": "SQL", "timestamp": ts(1), "from": {"id": "u1"}}]}
    sender = FakeSender()
    res = make(tmp_path, [SQL_POST], comments, sender).run(send=False)
    assert res.would_send == 1 and not sender.sent


def test_permission_error_stops_run_and_keeps_tries(tmp_path):
    comments = {"p1": [{"id": "c1", "text": "SQL", "timestamp": ts(1), "from": {"id": "u1"}},
                       {"id": "c2", "text": "SQL", "timestamp": ts(1), "from": {"id": "u2"}}]}
    sender = FakeSender(MetaMessagingError("no permission", error_code=10))
    poller = make(tmp_path, [SQL_POST], comments, sender)
    res = poller.run(send=True)
    assert res.failed == 1 and res.stopped_reason.startswith("Instagram refused")
    assert poller.state.get("c1")["attempts"] == 0


def test_caption_and_reel_cta_offer_the_matching_pdf():
    from content_platform.generators.caption_generator import CaptionGenerator
    out = CaptionGenerator().generate({"topic": "ROW_NUMBER vs RANK vs DENSE_RANK", "learning_objective": "x" * 12}, category="SQL")
    assert out["caption"].splitlines()[2] == "📘 Comment SQL and I'll DM you the free 20-page SQL for Data Engineers PDF."
    kw, g = LeadMagnetCatalog.load().for_caption(out["caption"])
    assert (kw, g.id) == ("SQL", "sql")


def test_comment_to_dm_setup_is_enabled_for_this_repos_reels():
    """Guard the live setup: flags on, scheduled poller, secret preflight, state file."""
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    settings = json.loads((root / "config/settings.json").read_text(encoding="utf-8"))
    assert settings["lead_magnet"]["comment_automation_enabled"] is True
    assert settings["lead_magnet"]["lead_magnet_enabled"] is True

    workflow = (root / ".github/workflows/comment_to_pdf.yml").read_text(encoding="utf-8")
    assert 'cron: "*/15 * * * *"' in workflow  # */5 needs the GitHub App's workflows permission
    # Scheduled runs send unless the kill switch is set; manual runs need send=true.
    assert "vars.COMMENT_DM_ENABLED != 'false'" in workflow
    assert "inputs.send" in workflow
    assert "poll_comment_keywords.py --send" in workflow
    assert "secrets.META_IG_USER_ID" in workflow
    assert "secrets.META_ACCESS_TOKEN" in workflow

    state = json.loads((root / "data/lead_magnet/private_replies.json").read_text(encoding="utf-8"))
    assert state["version"] == "1.0"
    assert isinstance(state["comments"], dict)


def test_missing_meta_secrets_fail_loudly(tmp_path, monkeypatch):
    from content_platform.lead_magnet.comment_poller import build_from_env
    monkeypatch.delenv("META_IG_USER_ID", raising=False)
    monkeypatch.delenv("META_ACCESS_TOKEN", raising=False)
    try:
        build_from_env(tmp_path / "s.json", send=True)
        raise AssertionError("expected SystemExit")
    except SystemExit as exc:
        assert "META_IG_USER_ID" in str(exc) and "META_ACCESS_TOKEN" in str(exc)


def test_any_comment_gets_the_pdf_once_per_person(tmp_path, monkeypatch):
    """27 Dec 2026 (owner): any words count, so nobody is missed."""
    monkeypatch.delenv("COMMENT_ANY_WORD", raising=False)
    comments = {"p1": [
        {"id": "c1", "text": "great post", "timestamp": ts(1), "from": {"id": "u1"}},
        {"id": "c2", "text": "🔥🔥", "timestamp": ts(1), "from": {"id": "u2"}},
        {"id": "c3", "text": "one more from me", "timestamp": ts(1), "from": {"id": "u1"}},  # same person
        {"id": "c4", "text": "nice", "timestamp": ts(1), "from": {"id": IG}},  # our own comment
    ]}
    sender = FakeSender()
    poller = make(tmp_path, [SQL_POST], comments, sender)
    res = poller.run(send=True)
    poller.state.save()
    assert sorted(c for c, _ in sender.sent) == ["c1", "c2"]
    assert res.sent == 2
    assert "u1" not in (tmp_path / "s.json").read_text()  # still no commenter ids stored
    assert make(tmp_path, [SQL_POST], comments, FakeSender()).run(send=True).sent == 0
