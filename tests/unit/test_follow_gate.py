"""Follow-gated comment-to-DM: state machine, polling, webhook, Meta payloads."""

from datetime import datetime, timedelta, timezone

from content_platform.lead_magnet import follow_gate as fg
from content_platform.lead_magnet.catalog import LeadMagnetCatalog
from content_platform.lead_magnet.comment_poller import CommentKeywordPoller, StateFile
from content_platform.lead_magnet.meta_messaging_client import MetaMessagingClient

NOW = datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc)
IG = "1784"
USER = "igsid-user-1"
POST = {"id": "p1", "timestamp": (NOW - timedelta(hours=5)).strftime("%Y-%m-%dT%H:%M:%S+0000"),
        "comments_count": 1,
        "caption": "📘 Comment SQL and I'll DM you the free 20-page SQL for Data Engineers PDF."}
COMMENTS = {"p1": [{"id": "c1", "text": "SQL", "timestamp": (NOW - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S+0000"),
                    "from": {"id": "commenter-1"}}]}


def ts(minutes_ago):
    return (NOW - timedelta(minutes=minutes_ago)).strftime("%Y-%m-%dT%H:%M:%S+0000")


class GateSender:
    """following: queue of is_following answers (True/False/None)."""

    def __init__(self, following=()):
        self.private, self.messages, self.following = [], [], list(following)
        self.checks = 0

    def send_private_reply(self, comment_id, text, quick_replies=None):
        self.private.append((comment_id, text, quick_replies))
        return {"message_id": "m-private", "recipient_id": USER}

    def send_message(self, recipient_id, text, quick_replies=None):
        self.messages.append((recipient_id, text, quick_replies))
        return {"message_id": f"m{len(self.messages)}", "recipient_id": recipient_id}

    def is_following(self, igsid):
        assert igsid == USER
        self.checks += 1
        return self.following.pop(0) if self.following else None


def make(tmp_path, sender, conversations=(), now=NOW):
    def get(url):
        if "/conversations?" in url:
            return {"data": list(conversations)}
        if "/media?" in url:
            return {"data": [POST]}
        return {"data": COMMENTS["p1"]}

    return CommentKeywordPoller(LeadMagnetCatalog.load(), StateFile(tmp_path / "s.json"), IG,
                                get, sender, url_check=lambda u: True, now=now,
                                sleep_fn=lambda s: None, log=lambda m: None)


def run(poller):
    res = poller.run(send=True)
    poller.state.save()  # the CLI script persists state after every run
    return res


def conv(*inbound):
    """inbound: (message_id, text, minutes_ago) from the user."""
    return [{"id": "conv1",
             "participants": {"data": [{"id": IG}, {"id": USER}]},
             "messages": {"data": [
                 {"id": mid, "message": text, "created_time": ts(mins),
                  "from": {"id": USER}} for mid, text, mins in inbound]}}]


def test_flag_defaults_true_and_env_overrides():
    assert fg.follow_gate_enabled({}) is True
    assert fg.follow_gate_enabled({"FOLLOW_GATE": "false"}) is False
    assert fg.follow_gate_enabled({"FOLLOW_GATE": "0"}) is False
    assert fg.follow_gate_enabled({"FOLLOW_GATE": "true"}) is True


def test_payloads_and_title_cap():
    assert fg.parse_payload(fg.payload(fg.ACTION_ACCESS, "c1")) == ("ACCESS", "c1")
    assert fg.parse_payload("nope") is None
    for title in (fg.ACCESS_TITLE, fg.VISIT_TITLE, fg.FOLLOWING_TITLE):
        assert len(title) <= 20
    text, quick = fg.access_prompt({"title": "SQL Guide", "pages": 20, "url": "https://x/y.pdf"}, "c1")
    assert "y.pdf" not in text  # no PDF link before the gate
    assert quick == [{"content_type": "text", "title": "Send me the access",
                      "payload": "FOLLOW_GATE:ACCESS:c1"}]
    assert fg.action_from_text("I'm following ✅") == fg.ACTION_FOLLOWING
    assert fg.action_from_text("random chat") is None


def test_comment_sends_gate_prompt_not_pdf(tmp_path):
    sender = GateSender()
    poller = make(tmp_path, sender)
    res = run(poller)
    assert res.sent == 1 and res.delivered == 0
    _cid, text, quick = sender.private[0]
    assert ".pdf" not in text and quick[0]["title"] == "Send me the access"
    rec = poller.state.get("c1")
    assert rec["status"] == fg.PENDING_ACCESS and rec["recipient_id"] == USER
    assert rec["pdf_url"].endswith(".pdf")
    # Never a second private reply for the same comment.
    assert run(make(tmp_path, GateSender())).sent == 0


def test_full_loop_until_follow_then_delivers(tmp_path):
    sender = GateSender(following=[False, False, True])
    poller = make(tmp_path, sender, now=NOW - timedelta(minutes=30))
    run(poller)

    poller = make(tmp_path, sender, conv(("t1", "Send me the access", 10)))
    res = run(poller)
    assert res.follow_prompts == 1 and poller.state.get("c1")["status"] == fg.AWAITING_FOLLOW
    _rid, text, quick = sender.messages[-1]
    assert "not following me yet" in text and "instagram.com/dataaimentor" in text
    assert [q["title"] for q in quick] == ["Visit Profile", "I'm following ✅"]
    assert ".pdf" not in text

    # Taps "I'm following" without following: loop re-checks, prompts again.
    poller = make(tmp_path, sender, conv(("t1", "Send me the access", 10),
                                         ("t2", "I'm following ✅", 5)))
    run(poller)
    assert poller.state.get("c1")["status"] == fg.AWAITING_FOLLOW
    assert sender.checks == 2

    # Now actually following: PDF delivered.
    poller = make(tmp_path, sender, conv(("t1", "Send me the access", 10),
                                         ("t2", "I'm following ✅", 5),
                                         ("t3", "I'm following ✅", 1)))
    res = run(poller)
    assert res.delivered == 1
    rec = poller.state.get("c1")
    assert rec["status"] == fg.DELIVERED and rec["follow_check"] == "following"
    assert ".pdf" in sender.messages[-1][1]
    # Terminal: further taps do nothing.
    assert poller.handle_message_event(
        fg.MessageEvent(sender_id=USER, action=fg.ACTION_FOLLOWING, comment_id="c1"))["status"] == "ignored"


def test_existing_follower_gets_pdf_on_access_tap(tmp_path):
    sender = GateSender(following=[True])
    run(make(tmp_path, sender, now=NOW - timedelta(minutes=30)))
    poller = make(tmp_path, sender, conv(("t1", "Send me the access", 2)))
    assert run(poller).delivered == 1
    assert ".pdf" in sender.messages[-1][1]


def test_unavailable_profile_field_asks_once_then_delivers_logged(tmp_path):
    sender = GateSender(following=[None, None])
    run(make(tmp_path, sender, now=NOW - timedelta(minutes=30)))
    poller = make(tmp_path, sender, conv(("t1", "Send me the access", 5)))
    run(poller)
    assert poller.state.get("c1")["status"] == fg.AWAITING_FOLLOW  # asked to follow
    poller = make(tmp_path, sender, conv(("t1", "Send me the access", 5),
                                         ("t2", "I'm following ✅", 1)))
    assert run(poller).delivered == 1
    rec = poller.state.get("c1")
    assert rec["fallback_used"] is True and rec["follow_check"] == "unavailable"


def test_visit_profile_tap_sends_link_and_recheck(tmp_path):
    sender = GateSender(following=[False])
    run(make(tmp_path, sender, now=NOW - timedelta(minutes=30)))
    poller = make(tmp_path, sender, conv(("t1", "Send me the access", 9),
                                         ("t2", "Visit Profile", 3)))
    run(poller)
    _rid, text, quick = sender.messages[-1]
    assert "instagram.com/dataaimentor" in text
    assert [q["title"] for q in quick] == ["I'm following ✅"]
    assert poller.state.get("c1")["status"] == fg.AWAITING_FOLLOW


def test_tap_after_24h_window_is_not_answered(tmp_path):
    sender = GateSender(following=[True])
    run(make(tmp_path, sender, now=NOW - timedelta(minutes=30)))
    late = NOW + timedelta(hours=25)
    poller = make(tmp_path, sender, conv(("t1", "Send me the access", 10)), now=late)
    # Conversation message timestamp is relative to NOW; at +25h it is stale.
    res = run(poller)
    assert res.window_missed == 1 and not sender.messages
    assert poller.state.get("c1")["status"] == fg.WINDOW_MISSED


def test_webhook_events_both_shapes_and_handler(tmp_path):
    payload = {"entry": [
        {"messaging": [{"sender": {"id": USER}, "timestamp": int(NOW.timestamp() * 1000),
                        "message": {"mid": "w1", "text": "Send me the access",
                                    "quick_reply": {"payload": "FOLLOW_GATE:ACCESS:c1"}}}]},
        {"changes": [{"field": "messaging_postbacks",
                      "value": {"sender": {"id": USER},
                                "postback": {"title": "I'm following ✅",
                                             "payload": "FOLLOW_GATE:FOLLOWING:c1"}}}]},
    ]}
    events = fg.extract_message_events(payload)
    assert [(e.action, e.comment_id) for e in events] == [("ACCESS", "c1"), ("FOLLOWING", "c1")]

    sender = GateSender(following=[True])
    poller = make(tmp_path, sender)
    run(poller)
    out = poller.handle_message_event(events[0])
    assert out["status"] == fg.DELIVERED and ".pdf" in sender.messages[-1][1]


def test_meta_client_payloads_and_profile_check():
    calls = []

    def transport(method, url, headers, body, timeout):
        calls.append((method, url, body))
        if method == "GET":
            return 200, {"id": USER, "is_user_follow_business": True}
        return 200, {"message_id": "m1", "recipient_id": USER}

    client = MetaMessagingClient(access_token="tok", login_flow="unified_login",
                                 api_version="v27.0", ig_user_id=IG, transport=transport,
                                 sleep_fn=lambda s: None)
    client.send_private_reply("c1", "hi", quick_replies=[
        {"content_type": "text", "title": "Send me the access", "payload": "FOLLOW_GATE:ACCESS:c1"}])
    method, url, body = calls[-1]
    assert body["recipient"] == {"comment_id": "c1"}
    assert body["message"]["quick_replies"][0]["payload"] == "FOLLOW_GATE:ACCESS:c1"

    client.send_message(USER, "follow?")
    assert calls[-1][2]["recipient"] == {"id": USER}
    assert client.is_following(USER) is True
    assert "is_user_follow_business" in calls[-1][1]

    missing = MetaMessagingClient(access_token="tok", ig_user_id=IG,
                                  transport=lambda *a: (200, {"id": USER}), sleep_fn=lambda s: None)
    assert missing.is_following(USER) is None
    refused = MetaMessagingClient(access_token="tok", ig_user_id=IG,
                                  transport=lambda *a: (400, {"error": {"code": 10, "message": "no"}}),
                                  sleep_fn=lambda s: None)
    assert refused.is_following(USER) is None
