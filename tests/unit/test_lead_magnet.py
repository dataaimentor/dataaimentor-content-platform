"""Comprehensive mocked tests for Reel-specific PDF lead magnets and Comment-to-DM automation."""

from __future__ import annotations

import hashlib
import hmac
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from content_platform.core.event_manager import EventManager
from content_platform.core.state_manager import StateManager
from content_platform.intelligence.content_registry import ContentRegistry
from content_platform.lead_magnet.comment_webhook import (
    CommentToDMHandler,
    verify_webhook_challenge,
    verify_webhook_signature,
)
from content_platform.lead_magnet.dashboard_api import get_lead_magnet_dashboard_rows
from content_platform.lead_magnet.delivery_history import LeadMagnetDeliveryHistory
from content_platform.lead_magnet.dm_template import DMTemplateRenderer, InvalidPDFURLError, validate_direct_pdf_url
from content_platform.lead_magnet.meta_messaging_client import MetaMessagingClient
from content_platform.publishing.content_lock import ContentLockManager
from content_platform.publishing.meta_adapter import MetaPublishingAdapter
from content_platform.publishing.publication_history import PublicationHistory
from content_platform.publishing.publishing_queue import PublishingQueue
from content_platform.publishing.scheduler import PublishingScheduler
from content_platform.utils.config_loader import load_platform_config


def _make_webhook(comment_id: str, media_id: str, username: str = "learner1", text: str = "GUIDE") -> dict[str, Any]:
    return {
        "object": "instagram",
        "entry": [
            {
                "id": "17841400000",
                "changes": [
                    {
                        "field": "comments",
                        "value": {
                            "id": comment_id,
                            "text": text,
                            "from": {"id": "user_1", "username": username},
                            "media": {"id": media_id},
                        },
                    }
                ],
            }
        ],
    }


def _setup_lead_magnet(tmp_path: Path, fail_comment_ids: set[str] | None = None, comment_enabled: bool = True, lm_enabled: bool = True, follow_gate: bool = False, gate_poller=None, gate_state=None):
    # Direct-PDF assertions below pin FOLLOW_GATE=false explicitly; the
    # default (gate on) is covered by the follow-gate tests at the bottom.
    cfg = load_platform_config()
    sm = StateManager(data_dir=tmp_path, schemas_dir=cfg.resolve_path("schemas_dir"))
    registry = ContentRegistry(sm)
    delivery_history = LeadMagnetDeliveryHistory(sm)
    sent_dms: list[dict[str, Any]] = []
    lock = threading.Lock()
    fail_set = fail_comment_ids or set()

    def transport(_m: str, _u: str, _h: dict, body: dict[str, Any], _t: int) -> tuple[int, dict]:
        cid = body["recipient"]["comment_id"]
        if cid in fail_set:
            return 500, {"error": {"message": "Temporary Meta error", "code": 1}}
        with lock:
            sent_dms.append({"comment_id": cid, "text": body["message"]["text"],
                             "quick_replies": body["message"].get("quick_replies")})
            msg_id = f"mid_{len(sent_dms)}"
        return 200, {"message_id": msg_id, "recipient_id": "ig_user_99"}

    client = MetaMessagingClient(
        access_token="valid_dm_token",
        transport=transport,
        max_retries=1,
        sleep_fn=lambda _s: None,
    )
    handler = CommentToDMHandler(
        registry=registry,
        delivery_history=delivery_history,
        messaging_client=client,
        template_renderer=DMTemplateRenderer(),
        comment_automation_enabled=comment_enabled,
        lead_magnet_enabled=lm_enabled,
        follow_gate=follow_gate,
        gate_poller=gate_poller,
        gate_state=gate_state,
    )
    return sm, registry, delivery_history, handler, sent_dms


def _register_reel_with_pdf(
    registry: ContentRegistry,
    content_id: str,
    title: str,
    ig_media_id: str,
    guide_id: str,
    pdf_filename: str,
) -> None:
    registry.register_item(
        topic=title,
        category="Data Engineering",
        pillar="Data Engineering",
        content_format="reel",
        difficulty="intermediate",
        learning_objective=f"Master {title} in production.",
        content_id=content_id,
    )
    registry.associate_pdf(
        reel_content_id=content_id,
        guide_id=guide_id,
        pdf_filename=pdf_filename,
        pdf_path=f"output/guides/{pdf_filename}",
        pdf_url=f"https://dataaimentor.github.io/guides/{pdf_filename}",
    )
    registry.set_instagram_media_id(content_id, ig_media_id)


def test_1_2_3_comments_on_reels_a_b_c_send_exact_pdfs(tmp_path: Path) -> None:
    _sm, registry, _dh, handler, sent_dms = _setup_lead_magnet(tmp_path)
    _register_reel_with_pdf(registry, "REEL_A", "Python Decorators", "ig_101", "GUIDE_A", "python-decorators.pdf")
    _register_reel_with_pdf(registry, "REEL_B", "SQL Window Functions", "ig_102", "GUIDE_B", "sql-window-functions.pdf")
    _register_reel_with_pdf(registry, "REEL_C", "PySpark Optimization", "ig_103", "GUIDE_C", "pyspark-optimization.pdf")

    r_a = handler.process_webhook(_make_webhook("c_1", "ig_101", "alice"))[0]
    r_b = handler.process_webhook(_make_webhook("c_2", "ig_102", "bob"))[0]
    r_c = handler.process_webhook(_make_webhook("c_3", "ig_103", "carol"))[0]

    assert r_a["pdf_url"] == "https://dataaimentor.github.io/guides/python-decorators.pdf"
    assert r_b["pdf_url"] == "https://dataaimentor.github.io/guides/sql-window-functions.pdf"
    assert r_c["pdf_url"] == "https://dataaimentor.github.io/guides/pyspark-optimization.pdf"
    assert "python-decorators.pdf" in sent_dms[0]["text"]
    assert "sql-window-functions.pdf" in sent_dms[1]["text"]
    assert "pyspark-optimization.pdf" in sent_dms[2]["text"]


def test_4_reel_without_pdf_does_not_send_generic_link(tmp_path: Path) -> None:
    _sm, registry, _dh, handler, sent_dms = _setup_lead_magnet(tmp_path)
    registry.register_item(
        topic="Reel Without PDF",
        category="Python",
        pillar="Data Engineering",
        content_format="reel",
        difficulty="beginner",
        learning_objective="Explain Python sets cleanly.",
        content_id="REEL_NO_PDF",
    )
    registry.set_instagram_media_id("REEL_NO_PDF", "ig_no_pdf")

    res = handler.process_webhook(_make_webhook("c_nopdf", "ig_no_pdf"))[0]
    assert res["status"] == "skipped_disabled"
    assert sent_dms == []


def test_5_carousel_covered_guide_rejected(tmp_path: Path) -> None:
    # Carousel captions offer the catalog guide, so a carousel comment is
    # covered (gated by default; direct here only because FOLLOW_GATE=false
    # is pinned in _setup_lead_magnet). Non-reel/carousel formats get nothing.
    _sm, registry, _dh, handler, sent_dms = _setup_lead_magnet(tmp_path)
    registry.register_item(
        topic="SQL Window Functions Carousel",
        category="SQL",
        pillar="Data Engineering",
        content_format="carousel",
        difficulty="beginner",
        learning_objective="Explain SQL joins visually.",
        content_id="CAR_1",
    )
    registry.set_instagram_media_id("CAR_1", "ig_car_1")
    res = handler.process_webhook(_make_webhook("c_car", "ig_car_1"))[0]
    assert res["status"] == "sent" and res["pdf_url"].endswith(".pdf")
    assert ".pdf" in sent_dms[0]["text"]

    registry.register_item(
        topic="SQL Image", category="SQL", pillar="Data Engineering",
        content_format="guide", difficulty="beginner",
        learning_objective="Explain SQL joins visually.", content_id="IMG_1")
    registry.set_instagram_media_id("IMG_1", "ig_img_1")
    res = handler.process_webhook(_make_webhook("c_img", "ig_img_1"))[0]
    assert res["status"] == "rejected" and res["reason"] == "unsupported_format"
    assert len(sent_dms) == 1


def test_6_duplicate_webhook_events_do_not_send_duplicate_dms(tmp_path: Path) -> None:
    _sm, registry, _dh, handler, sent_dms = _setup_lead_magnet(tmp_path)
    _register_reel_with_pdf(registry, "REEL_A", "RAG Architecture", "ig_rag", "G_RAG", "rag-architecture.pdf")

    first = handler.process_webhook(_make_webhook("c_dup_1", "ig_rag"))[0]
    second = handler.process_webhook(_make_webhook("c_dup_1", "ig_rag"))[0]
    assert first["status"] == "sent"
    assert second["status"] == "skipped_duplicate"
    assert len(sent_dms) == 1


def test_7_and_8_invalid_media_id_and_missing_or_generic_pdf_urls(tmp_path: Path) -> None:
    _sm, registry, _dh, handler, sent_dms = _setup_lead_magnet(tmp_path)

    # 7. Invalid/unknown media ID
    res_unknown = handler.process_webhook(_make_webhook("c_unk", "ig_does_not_exist"))[0]
    assert res_unknown["status"] == "rejected"
    assert res_unknown["reason"] == "unknown_media_id"

    # 8. Missing or generic PDF URL blocked
    try:
        validate_direct_pdf_url("https://dataaimentor.github.io/guides/")
        assert False, "Generic collection URL must be rejected"
    except InvalidPDFURLError:
        pass

    registry.register_item(
        topic="Broken PDF Reel",
        category="Airflow",
        pillar="Data Engineering",
        content_format="reel",
        difficulty="intermediate",
        learning_objective="Explain Airflow DAGs safely.",
        content_id="REEL_BAD_URL",
    )
    registry.update_item("REEL_BAD_URL", lead_magnet_enabled=True, comment_trigger_enabled=True, associated_pdf_url=None)
    registry.set_instagram_media_id("REEL_BAD_URL", "ig_bad_url")

    res_bad = handler.process_webhook(_make_webhook("c_badurl", "ig_bad_url"))[0]
    assert res_bad["status"] == "failed"
    assert res_bad["reason"] == "invalid_pdf_url"
    assert sent_dms == []


def test_9_failed_meta_api_requests_handled_safely(tmp_path: Path) -> None:
    _sm, registry, dh, handler, _sent = _setup_lead_magnet(tmp_path, fail_comment_ids={"c_fail_500"})
    _register_reel_with_pdf(registry, "REEL_A", "Airflow Fundamentals", "ig_af", "G_AF", "airflow-guide.pdf")

    res = handler.process_webhook(_make_webhook("c_fail_500", "ig_af"))[0]
    assert res["status"] == "failed"
    assert res["reason"] == "meta_api_error"
    assert dh.list_deliveries(status="failed")[0]["comment_id"] == "c_fail_500"


def test_10_concurrent_comments_on_different_reels_resolve_correct_pdfs(tmp_path: Path) -> None:
    _sm, registry, _dh, handler, sent_dms = _setup_lead_magnet(tmp_path)
    _register_reel_with_pdf(registry, "REEL_1", "Topic 1", "ig_1", "G1", "guide-1.pdf")
    _register_reel_with_pdf(registry, "REEL_2", "Topic 2", "ig_2", "G2", "guide-2.pdf")
    _register_reel_with_pdf(registry, "REEL_3", "Topic 3", "ig_3", "G3", "guide-3.pdf")

    events = [
        _make_webhook("c_conc_1", "ig_1", "u1"),
        _make_webhook("c_conc_2", "ig_2", "u2"),
        _make_webhook("c_conc_3", "ig_3", "u3"),
    ]
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(handler.process_webhook, events))

    flat = [r[0] for r in results]
    assert all(r["status"] == "sent" for r in flat)
    by_cid = {d["comment_id"]: d["text"] for d in sent_dms}
    assert "guide-1.pdf" in by_cid["c_conc_1"]
    assert "guide-2.pdf" in by_cid["c_conc_2"]
    assert "guide-3.pdf" in by_cid["c_conc_3"]


def test_11_and_12_existing_associations_survive_new_gen_and_reel_publish(tmp_path: Path) -> None:
    cfg = load_platform_config()
    sm = StateManager(data_dir=tmp_path, schemas_dir=cfg.resolve_path("schemas_dir"))
    registry = ContentRegistry(sm)
    queue = PublishingQueue(sm)
    pub_history = PublicationHistory(sm)
    events = EventManager(sm)
    locks = ContentLockManager(tmp_path / "locks")

    # Register Reel 1 with PDF 1
    registry.register_item(
        topic="Python Generators",
        category="Python",
        pillar="Data Engineering",
        content_format="reel",
        difficulty="intermediate",
        learning_objective="Stream data lazily with generators.",
        content_id="REEL_1",
    )
    registry.associate_pdf(
        "REEL_1",
        "GUIDE_1",
        "python-generators.pdf",
        "output/guides/python-generators.pdf",
        "https://dataaimentor.github.io/guides/python-generators.pdf",
    )
    queue.enqueue("REEL_1", "reel", "Cap", ["#Python"], [], scheduled_date="2026-11-30T08:00:00+05:30", qa_score=8.0)
    queue.update_item("REEL_1", media_urls=["https://cdn.example.com/reel1.mp4"])
    queue.approve("REEL_1")

    # Generate Reel 2 later
    _register_reel_with_pdf(registry, "REEL_2", "SQL CTEs", "ig_222", "GUIDE_2", "sql-ctes.pdf")

    # Publish REEL_1 via mocked MetaPublishingAdapter
    def transport(method: str, url: str, _h: dict, _d: Any, _t: int) -> tuple[int, dict]:
        if method == "POST" and url.endswith("/media"):
            return 200, {"id": "cont_1"}
        if method == "GET" and "status_code" in url:
            return 200, {"status_code": "FINISHED"}
        if method == "POST" and url.endswith("/media_publish"):
            return 200, {"id": "ig_published_111"}
        if method == "GET" and "permalink" in url:
            return 200, {"id": "ig_published_111", "permalink": "https://instagram.com/reel/111/", "timestamp": "2026-11-30T08:00:00+0530"}
        return 400, {"error": {"message": "Bad"}}

    meta = MetaPublishingAdapter("178414", "tok", transport=transport, sleep_fn=lambda _s: None)
    scheduler = PublishingScheduler(queue, events, meta_adapter=meta, history=pub_history, lock_manager=locks, registry=registry)
    from datetime import datetime
    from content_platform.publishing.scheduler import IST

    scheduler.run_once(now_ist=datetime(2026, 11, 30, 8, 5, tzinfo=IST), auto_publish=True, assign_slots=False)

    reel1 = registry.get_item("REEL_1")
    assert reel1["instagram_media_id"] == "ig_published_111"
    assert reel1["associated_guide_id"] == "GUIDE_1"
    assert reel1["associated_pdf_url"] == "https://dataaimentor.github.io/guides/python-generators.pdf"


def test_13_and_14_disabled_lead_magnets_or_comment_automation_blocks_dm(tmp_path: Path) -> None:
    _sm, reg1, _dh1, h_no_lm, sent1 = _setup_lead_magnet(tmp_path / "a", comment_enabled=True, lm_enabled=False)
    _register_reel_with_pdf(reg1, "REEL_R1", "Topic", "ig_1", "G1", "g1.pdf")
    assert h_no_lm.process_webhook(_make_webhook("c1", "ig_1"))[0]["status"] == "skipped_disabled"
    assert sent1 == []

    _sm2, reg2, _dh2, h_no_ca, sent2 = _setup_lead_magnet(tmp_path / "b", comment_enabled=False, lm_enabled=True)
    _register_reel_with_pdf(reg2, "REEL_R2", "Topic", "ig_2", "G2", "g2.pdf")
    assert h_no_ca.process_webhook(_make_webhook("c2", "ig_2"))[0]["status"] == "skipped_disabled"
    assert sent2 == []


def test_15_delivery_history_separate_from_pub_history_and_webhook_security_and_dashboard(tmp_path: Path) -> None:
    sm, registry, dh, handler, _sent = _setup_lead_magnet(tmp_path)
    pub_hist = PublicationHistory(sm)
    _register_reel_with_pdf(registry, "REEL_1", "Python Decorators", "ig_1", "G1", "python-decorators.pdf")

    handler.process_webhook(_make_webhook("c_ok", "ig_1", "dev_user"))
    assert len(dh.list_deliveries()) == 1
    assert len(pub_hist.list_events()) == 0  # Completely separate stores

    # Webhook challenge & HMAC signature verification
    ok, challenge = verify_webhook_challenge("subscribe", "my_verify_tok", "12345", expected_token="my_verify_tok")
    assert ok and challenge == "12345"

    raw = json.dumps(_make_webhook("c_sig", "ig_1")).encode("utf-8")
    sig = "sha256=" + hmac.new(b"app_secret_xyz", raw, hashlib.sha256).hexdigest()
    assert verify_webhook_signature(raw, sig, app_secret="app_secret_xyz") is True
    assert verify_webhook_signature(raw, "sha256=deadbeef", app_secret="app_secret_xyz") is False

    # Dashboard backend compatibility
    rows = get_lead_magnet_dashboard_rows(registry, dh, comment_automation_enabled=True)
    assert len(rows) == 1
    assert rows[0]["reel_title"] == "Python Decorators"
    assert rows[0]["associated_pdf_filename"] == "python-decorators.pdf"
    assert rows[0]["successful_deliveries"] == 1


def _gate_setup(tmp_path: Path, following: list):
    """Webhook handler + poller sharing one gate state; sender records all DMs."""
    from content_platform.lead_magnet.catalog import LeadMagnetCatalog
    from content_platform.lead_magnet.comment_poller import CommentKeywordPoller, StateFile

    sent: list[dict[str, Any]] = []

    def transport(_m: str, _u: str, _h: dict, body: dict[str, Any], _t: int) -> tuple[int, dict]:
        sent.append(body)
        return 200, {"message_id": f"mid_{len(sent)}", "recipient_id": "ig_user_99"}

    cfg = load_platform_config()
    sm = StateManager(data_dir=tmp_path, schemas_dir=cfg.resolve_path("schemas_dir"))
    registry = ContentRegistry(sm)
    client = MetaMessagingClient(access_token="tok", transport=transport,
                                 max_retries=1, sleep_fn=lambda _s: None)
    client.is_following = lambda _igsid: following.pop(0) if following else None  # type: ignore[method-assign]
    poller = CommentKeywordPoller(
        LeadMagnetCatalog.load(), StateFile(tmp_path / "private_replies.json"),
        "1784", lambda url: {"data": []}, client,
        url_check=lambda u: True, sleep_fn=lambda s: None, log=lambda m: None)
    handler = CommentToDMHandler(
        registry=registry, delivery_history=LeadMagnetDeliveryHistory(sm),
        messaging_client=client, template_renderer=DMTemplateRenderer(),
        comment_automation_enabled=True, lead_magnet_enabled=True,
        gate_poller=poller)  # follow_gate unset: default ON
    return registry, handler, poller, sent


def _tap(comment_id: str, action: str, title: str) -> dict[str, Any]:
    return {"object": "instagram", "entry": [{"id": "1784", "messaging": [{
        "sender": {"id": "ig_user_99"}, "timestamp": 1_800_000_000_000,
        "message": {"mid": f"tap-{action}-{comment_id}", "text": title,
                    "quick_reply": {"payload": f"FOLLOW_GATE:{action}:{comment_id}"}}}]}]}


def test_webhook_gate_default_no_pdf_until_follow(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("FOLLOW_GATE", raising=False)
    registry, handler, poller, sent = _gate_setup(tmp_path, [False, True])
    _register_reel_with_pdf(registry, "REEL_A", "SQL Window Functions", "ig_101",
                            "GUIDE_A", "sql-window-functions.pdf")

    res = handler.process_webhook(_make_webhook("c_gate", "ig_101"))[0]
    assert res["status"] == "pending_access" and res["follow_gate"] is True
    assert ".pdf" not in sent[0]["message"]["text"]  # no bypass
    assert sent[0]["message"]["quick_replies"] == [{
        "content_type": "text", "title": "Send me the access",
        "payload": "FOLLOW_GATE:ACCESS:c_gate"}]
    rec = poller.state.get("c_gate")
    assert rec["status"] == "pending_access" and rec["recipient_id"] == "ig_user_99"
    assert rec["pdf_url"].endswith("sql-window-functions.pdf")
    # Duplicate webhook: never a second private reply.
    assert handler.process_webhook(_make_webhook("c_gate", "ig_101"))[0]["status"] == "skipped_duplicate"
    assert len(sent) == 1

    # Access tap, not following -> follow prompt loop, still no PDF.
    out = handler.process_message_webhook(_tap("c_gate", "ACCESS", "Send me the access"))[0]
    assert out["status"] == "awaiting_follow"
    assert "not following me yet" in sent[-1]["message"]["text"]
    assert ".pdf" not in sent[-1]["message"]["text"]
    assert [q["title"] for q in sent[-1]["message"]["quick_replies"]] == [
        "Visit Profile", "I'm following ✅"]

    # Following tap -> PDF delivered through the same state machine.
    out = handler.process_message_webhook(_tap("c_gate", "FOLLOWING", "I'm following ✅"))[0]
    assert out["status"] == "delivered" and out["fallback_used"] is False
    assert "sql-window-functions.pdf" in sent[-1]["message"]["text"]
    assert poller.state.get("c_gate")["status"] == "delivered"


def test_webhook_gate_fallback_delivers_when_profile_unavailable(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("FOLLOW_GATE", raising=False)
    registry, handler, poller, sent = _gate_setup(tmp_path, [None, None])
    _register_reel_with_pdf(registry, "REEL_A", "Airflow DAGs", "ig_101",
                            "GUIDE_A", "airflow.pdf")
    assert handler.process_webhook(_make_webhook("c_fb", "ig_101"))[0]["status"] == "pending_access"
    out = handler.process_message_webhook(_tap("c_fb", "ACCESS", "Send me the access"))[0]
    assert out["status"] == "awaiting_follow"  # asked once, no PDF yet
    assert ".pdf" not in sent[-1]["message"]["text"]
    out = handler.process_message_webhook(_tap("c_fb", "FOLLOWING", "I'm following ✅"))[0]
    assert out["status"] == "delivered" and out["fallback_used"] is True
    assert "airflow.pdf" in sent[-1]["message"]["text"]


def test_webhook_carousel_gated_by_default(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("FOLLOW_GATE", raising=False)
    registry, handler, poller, sent = _gate_setup(tmp_path, [True])
    registry.register_item(topic="SQL Window Functions Carousel", category="SQL",
                           pillar="Data Engineering", content_format="carousel",
                           difficulty="beginner",
                           learning_objective="Explain SQL joins visually.",
                           content_id="CAR_1")
    registry.set_instagram_media_id("CAR_1", "ig_car_1")
    res = handler.process_webhook(_make_webhook("c_car", "ig_car_1"))[0]
    assert res["status"] == "pending_access"
    assert ".pdf" not in sent[0]["message"]["text"]
    assert poller.state.get("c_car")["pdf_url"].endswith(".pdf")
    out = handler.process_message_webhook(_tap("c_car", "ACCESS", "Send me the access"))[0]
    assert out["status"] == "delivered" and ".pdf" in sent[-1]["message"]["text"]


def test_caption_keyword_first_line_reel_and_carousel() -> None:
    from content_platform.generators.caption_generator import CaptionGenerator

    gen = CaptionGenerator()
    carousel = gen.generate({"topic": "SQL Window Functions", "slides": [{}]},
                            category="SQL")
    assert carousel["caption"].splitlines()[2].startswith("📘 Comment ")
    assert " and I'll DM you the free " in carousel["caption"].splitlines()[2]
    assert carousel["lead_magnet"]["keyword"] in carousel["caption"].splitlines()[2]
    reel = gen.generate(
        {"topic": "SQL Window Functions"},
        per_reel={"keyword": "RANK", "title": "Rank Guide", "pages": 6,
                  "url": "https://example.com/reel-rank.pdf"})
    assert reel["caption"].splitlines()[2] == (
        "📘 Comment RANK and I'll DM you the free 6-page Rank Guide PDF.")
