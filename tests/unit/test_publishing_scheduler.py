"""Comprehensive tests for Meta API adapter, Zapier adapter, IST scheduler, and monitoring."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from content_platform.core.event_manager import EventManager
from content_platform.core.state_manager import StateManager
from content_platform.publishing.executor import _reconcile_uncertain_meta
from content_platform.publishing.manual_publisher import ManualPublisher
from content_platform.publishing.meta_adapter import (
    MetaAuthError,
    MetaMediaProcessingError,
    MetaPublishError,
    MetaPublishingAdapter,
    MetaRateLimitError,
)
from content_platform.publishing.monitor import build_publication_report
from content_platform.publishing.publishing_queue import PublishingQueue
from content_platform.publishing.publishing_safety import PublishingBlockedError
from content_platform.publishing.scheduler import IST, PublishingScheduler
from content_platform.publishing.zapier_adapter import ZapierPublishingAdapter, ZapierWebhookError
from content_platform.storage.media_url_resolver import MediaURLResolver, MediaURLUnavailableError
from content_platform.utils.config_loader import load_platform_config


def _setup_queue(tmp_path: Path) -> tuple[StateManager, EventManager, PublishingQueue]:
    cfg = load_platform_config()
    sm = StateManager(data_dir=tmp_path, schemas_dir=cfg.resolve_path("schemas_dir"))
    return sm, EventManager(sm), PublishingQueue(sm)


def test_meta_invalid_and_expired_tokens() -> None:
    def expired_transport(_m: str, _u: str, _h: dict, _d: Any, _t: int) -> tuple[int, dict]:
        return 400, {"error": {"message": "Error validating access token: Session has expired", "code": 190}}

    adapter = MetaPublishingAdapter(
        ig_user_id="17841400000",
        access_token="expired_tok_123",
        transport=expired_transport,
    )
    with pytest.raises(MetaAuthError) as exc_info:
        adapter.validate_credentials()
    assert "expired_tok_123" not in str(exc_info.value)

    missing_adapter = MetaPublishingAdapter(ig_user_id="", access_token="")
    with pytest.raises(MetaAuthError):
        missing_adapter.validate_credentials()


def test_invalid_media_urls(tmp_path: Path) -> None:
    resolver = MediaURLResolver(tmp_path, public_base_url="")
    with pytest.raises(MediaURLUnavailableError):
        resolver.resolve("http://example.com/video.mp4")
    with pytest.raises(MediaURLUnavailableError):
        resolver.resolve("https://localhost/video.mp4")

    local_vid = tmp_path / "reel.mp4"
    local_vid.write_bytes(b"mp4")
    with pytest.raises(MediaURLUnavailableError):
        resolver.resolve(str(local_vid))

    valid_resolver = MediaURLResolver(tmp_path, public_base_url="https://cdn.dataaimentor.com/media")
    assert valid_resolver.resolve(str(local_vid)) == "https://cdn.dataaimentor.com/media/reel.mp4"


def test_meta_reel_processing_delays_and_publish() -> None:
    calls: list[tuple[str, str]] = []
    poll_count = {"n": 0}

    def mock_transport(method: str, url: str, _h: dict, data: Any, _t: int) -> tuple[int, dict]:
        calls.append((method, url))
        if method == "POST" and url.endswith("/media"):
            assert data["media_type"] == "REELS"
            return 200, {"id": "cont_reel_1"}
        if method == "GET" and "cont_reel_1" in url:
            poll_count["n"] += 1
            if poll_count["n"] < 3:
                return 200, {"status_code": "IN_PROGRESS"}
            return 200, {"status_code": "FINISHED"}
        if method == "POST" and url.endswith("/media_publish"):
            assert data["creation_id"] == "cont_reel_1"
            return 200, {"id": "ig_media_999"}
        if method == "GET" and "ig_media_999" in url:
            return 200, {
                "id": "ig_media_999",
                "permalink": "https://www.instagram.com/reel/ABC123/",
                "timestamp": "2026-11-30T02:30:00+0000",
            }
        return 404, {"error": {"message": "Unexpected"}}

    adapter = MetaPublishingAdapter(
        ig_user_id="17841400000",
        access_token="valid_tok",
        poll_interval_seconds=0.0,
        transport=mock_transport,
        sleep_fn=lambda _s: None,
    )
    res = adapter.publish_reel("https://cdn.dataaimentor.com/reel.mp4", "Test Reel")
    assert poll_count["n"] == 3
    assert res["creation_id"] == "cont_reel_1"
    assert res["instagram_media_id"] == "ig_media_999"
    assert res["permalink"] == "https://www.instagram.com/reel/ABC123/"


def test_meta_rate_limits_and_failed_container() -> None:
    def rate_limit_transport(_m: str, _u: str, _h: dict, _d: Any, _t: int) -> tuple[int, dict]:
        return 429, {"error": {"message": "Application request limit reached", "code": 4}}

    rl_adapter = MetaPublishingAdapter(
        ig_user_id="17841400000",
        access_token="tok",
        transport=rate_limit_transport,
    )
    with pytest.raises(MetaRateLimitError) as rl_exc:
        rl_adapter.create_container({"media_type": "REELS", "video_url": "https://cdn.example.com/v.mp4"})
    assert rl_exc.value.transient is True

    def err_status_transport(method: str, url: str, _h: dict, _d: Any, _t: int) -> tuple[int, dict]:
        if method == "POST":
            return 200, {"id": "cont_err"}
        return 200, {"status_code": "ERROR", "status": "Video codec unsupported"}

    err_adapter = MetaPublishingAdapter(
        ig_user_id="17841400000",
        access_token="tok",
        transport=err_status_transport,
        sleep_fn=lambda _s: None,
    )
    with pytest.raises(MetaMediaProcessingError):
        err_adapter.publish_reel("https://cdn.example.com/v.mp4", "Cap")


def test_meta_carousel_child_and_parent_containers() -> None:
    created: list[dict[str, Any]] = []

    def carousel_transport(method: str, url: str, _h: dict, data: Any, _t: int) -> tuple[int, dict]:
        if method == "POST" and url.endswith("/media"):
            created.append(dict(data))
            return 200, {"id": f"cont_{len(created)}"}
        if method == "GET" and "fields=status_code" in url:
            return 200, {"status_code": "FINISHED"}
        if method == "POST" and url.endswith("/media_publish"):
            return 200, {"id": "ig_car_1"}
        if method == "GET" and "ig_car_1" in url:
            return 200, {"id": "ig_car_1", "permalink": "https://www.instagram.com/p/CAR1/", "timestamp": "2026-11-30T08:00:00+0530"}
        return 400, {"error": {"message": "Bad"}}

    adapter = MetaPublishingAdapter(
        ig_user_id="17841400000",
        access_token="tok",
        transport=carousel_transport,
        sleep_fn=lambda _s: None,
    )
    res = adapter.publish_carousel(
        ["https://cdn.example.com/s1.png", "https://cdn.example.com/s2.png"],
        "Carousel caption",
    )
    assert res["child_container_ids"] == ["cont_1", "cont_2"]
    assert res["creation_id"] == "cont_3"
    assert created[0]["is_carousel_item"] == "true"
    assert created[2]["media_type"] == "CAROUSEL"
    assert created[2]["children"] == "cont_1,cont_2"


def test_zapier_webhook_delivery_and_failures() -> None:
    def ok_hook(url: str, payload: dict[str, Any], _t: int) -> tuple[int, str]:
        assert url == "https://hooks.zapier.com/hooks/catch/123/abc"
        assert payload["content_id"] == "cnt-z1"
        assert payload["idempotency_key"] == "pub-cnt-z1"
        return 200, '{"status": "success"}'

    zap = ZapierPublishingAdapter(
        webhook_url="https://hooks.zapier.com/hooks/catch/123/abc",
        transport=ok_hook,
    )
    item = {
        "content_id": "cnt-z1",
        "idempotency_key": "pub-cnt-z1",
        "format": "reel",
        "provider": "zapier",
        "qa_status": "passed",
        "caption": "Hello",
        "media_urls": ["https://cdn.example.com/r.mp4"],
        "scheduled_at": "2026-11-30T08:00:00+05:30",
        "approval_status": "approved",
        "publishing_status": "pending",
    }
    res = zap.publish(item, auto_publish=True)
    # Webhook delivery is distinct from actual Instagram publication
    assert res["webhook_delivery_status"] == "delivered"
    assert res["publishing_status"] == "webhook_delivered"
    assert res["instagram_media_id"] is None

    # Cannot use Zapier on a Meta-assigned item
    with pytest.raises(PublishingBlockedError):
        zap.publish({**item, "provider": "meta"}, auto_publish=True)

    # Zapier HTTP 500 raises transient ZapierWebhookError
    fail_zap = ZapierPublishingAdapter(
        webhook_url="https://hooks.zapier.com/hooks/catch/123/abc",
        transport=lambda _u, _p, _t: (500, "Server Error"),
    )
    with pytest.raises(ZapierWebhookError) as z_exc:
        fail_zap.publish(item, auto_publish=True)
    assert z_exc.value.transient is True


def test_scheduler_due_posts_dedup_retry_and_reconciliation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _sm, events, queue = _setup_queue(tmp_path)

    # 1. Unapproved item must NEVER be published
    queue.enqueue("cnt-unapproved", "reel", "Cap", ["#AI"], ["https://cdn.example.com/u.mp4"])
    queue.update_item("cnt-unapproved", approval_status="awaiting_approval")

    # 2. Approved item due at 08:00 IST
    e1 = queue.enqueue("cnt-due", "reel", "Cap 1", ["#AI"], [])
    queue.update_item("cnt-due", media_urls=["https://cdn.example.com/1.mp4"])
    queue.approve("cnt-due", reviewer="founder")

    # 3. Uncertain item with existing creation_id -> should reconcile, NOT create duplicate container
    queue.enqueue("cnt-uncertain", "reel", "Cap 2", ["#AI"], [])
    queue.update_item(
        "cnt-uncertain",
        media_urls=["https://cdn.example.com/2.mp4"],
        scheduled_at="2026-11-30T08:00:00+05:30",
        publishing_status="uncertain",
        creation_id="cont_existing_77",
    )
    queue.approve("cnt-uncertain", reviewer="founder")

    created_containers: list[str] = []

    def sched_transport(method: str, url: str, _h: dict, data: Any, _t: int) -> tuple[int, dict]:
        if method == "POST" and url.endswith("/media"):
            created_containers.append(data["video_url"])
            return 200, {"id": "cont_new_1"}
        if method == "GET" and "fields=status_code" in url:
            return 200, {"status_code": "FINISHED"}
        if method == "POST" and url.endswith("/media_publish"):
            cid = data["creation_id"]
            return 200, {"id": f"ig_{cid}"}
        if method == "GET" and "permalink" in url:
            return 200, {"id": "ig_1", "permalink": "https://instagram.com/reel/X/", "timestamp": "2026-11-30T08:01:00+0530"}
        return 400, {"error": {"message": "Bad"}}

    meta = MetaPublishingAdapter(
        ig_user_id="17841400000",
        access_token="tok",
        transport=sched_transport,
        sleep_fn=lambda _s: None,
    )
    scheduler = PublishingScheduler(queue=queue, events=events, meta_adapter=meta)

    # First: AUTO_PUBLISH=false blocks execution
    now_morning = datetime(2026, 11, 30, 8, 5, tzinfo=IST)
    dry = scheduler.run_once(now_ist=now_morning, auto_publish=False)
    assert dry["executed"] is False

    # Note: cnt-due was auto-assigned 19:00 IST because 08:00 was already past 08:05;
    # set cnt-due to 08:00 IST to test due execution, and run at 08:05 IST
    queue.update_item("cnt-due", scheduled_at="2026-11-30T08:00:00+05:30")
    monkeypatch.setenv("AUTO_PUBLISH", "true")
    res = scheduler.run_once(now_ist=now_morning, auto_publish=True)
    assert res["executed"] is True
    assert res["due_count"] == 2
    # Only cnt-due created a new container; cnt-uncertain reconciled cont_existing_77!
    assert created_containers == ["https://cdn.example.com/1.mp4"]

    assert queue.get_item("cnt-due")["publishing_status"] == "published"
    assert queue.get_item("cnt-uncertain")["instagram_media_id"] == "ig_cont_existing_77"
    assert queue.get_item("cnt-unapproved")["publishing_status"] == "blocked_storage"

    # Re-running scheduler immediately does NOT duplicate publish
    res2 = scheduler.run_once(now_ist=now_morning, auto_publish=True)
    assert res2["due_count"] == 0

    report = build_publication_report(queue)
    assert report["published_posts"] == 2
    assert report["pending_approvals"] == 0
    assert report["active_provider"] == "meta"
    assert report["remaining_approved_buffer"]["buffer_healthy"] is False


def test_manual_publisher_respects_explicit_global_kill_switch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AUTO_PUBLISH", "false")
    assert ManualPublisher._effective_auto(auto_publish=True) is False

    monkeypatch.setenv("AUTO_PUBLISH", "true")
    assert ManualPublisher._effective_auto(auto_publish=False) is True

    monkeypatch.delenv("AUTO_PUBLISH")
    assert ManualPublisher._effective_auto(auto_publish=True) is True
    assert ManualPublisher._effective_auto(auto_publish=False) is False



@pytest.mark.parametrize("status_code", ["PUBLISHED", "UNKNOWN"])
def test_uncertain_meta_container_never_creates_a_duplicate_on_unresolved_status(
    tmp_path: Path, status_code: str
) -> None:
    _sm, _events, queue = _setup_queue(tmp_path)
    item = queue.enqueue("cnt-uncertain-status", "reel", "Caption", ["#AI"], [])
    queue.update_item(
        "cnt-uncertain-status",
        media_urls=["https://cdn.example.com/reel.mp4"],
        creation_id="container-already-created",
        publishing_status="uncertain",
    )

    class StatusOnlyMeta:
        def get_container_status(self, _creation_id: str) -> dict[str, str]:
            return {"status_code": status_code}

        def publish_container(self, _creation_id: str) -> str:
            pytest.fail("A new publish must never be attempted for an unresolved container.")

    with pytest.raises(MetaMediaProcessingError, match="Refusing to create another container"):
        _reconcile_uncertain_meta(
            item={**item, "creation_id": "container-already-created"},
            queue=queue,
            meta_adapter=StatusOnlyMeta(),
            reconciliation_log=[],
        )
