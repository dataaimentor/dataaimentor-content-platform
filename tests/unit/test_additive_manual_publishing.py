"""Comprehensive tests for additive manual publishing, per-content isolation, and schedule preservation."""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from content_platform.core.event_manager import EventManager
from content_platform.core.state_manager import StateManager
from content_platform.publishing.content_lock import ContentLockError, ContentLockManager
from content_platform.publishing.manual_publisher import ManualPublisher, ScheduledConflictError
from content_platform.publishing.meta_adapter import MetaPublishError, MetaPublishingAdapter
from content_platform.publishing.publication_history import PublicationHistory
from content_platform.publishing.publishing_queue import PublishingQueue
from content_platform.publishing.scheduler import IST, PublishingScheduler
from content_platform.utils.config_loader import load_platform_config


def _build_env(tmp_path: Path, fail_ids: set[str] | None = None, slow_ms: float = 0.0):
    cfg = load_platform_config()
    sm = StateManager(data_dir=tmp_path, schemas_dir=cfg.resolve_path("schemas_dir"))
    events = EventManager(sm)
    queue = PublishingQueue(sm)
    history = PublicationHistory(sm)
    locks = ContentLockManager(tmp_path / "locks")
    published_calls: list[str] = []
    containers_created: list[str] = []
    call_lock = threading.Lock()
    fail_set = fail_ids or set()

    def transport(method: str, url: str, _h: dict, data: Any, _t: int) -> tuple[int, dict]:
        if slow_ms > 0:
            time.sleep(slow_ms / 1000.0)
        if method == "POST" and url.endswith("/media"):
            media_url = str(data.get("video_url") or data.get("image_url") or "")
            for fid in fail_set:
                if fid in media_url:
                    return 500, {"error": {"message": f"Simulated failure for {fid}", "code": 1}}
            with call_lock:
                containers_created.append(media_url or "carousel_parent")
                cid = f"cont_{len(containers_created)}"
            return 200, {"id": cid}
        if method == "GET" and "fields=status_code" in url:
            return 200, {"status_code": "FINISHED"}
        if method == "POST" and url.endswith("/media_publish"):
            cr_id = data["creation_id"]
            with call_lock:
                published_calls.append(cr_id)
            return 200, {"id": f"ig_{cr_id}"}
        if method == "GET" and "permalink" in url:
            return 200, {"id": "ig_1", "permalink": "https://instagram.com/p/OK/", "timestamp": "2026-11-30T10:30:00+0530"}
        return 400, {"error": {"message": "Unexpected"}}

    meta = MetaPublishingAdapter(
        ig_user_id="17841400000",
        access_token="tok",
        transport=transport,
        sleep_fn=lambda _s: None,
    )
    manual = ManualPublisher(queue, history, events, locks, meta_adapter=meta)
    scheduler = PublishingScheduler(queue, events, meta_adapter=meta, history=history, lock_manager=locks)
    return queue, history, locks, manual, scheduler, published_calls, containers_created


def _add_item(
    queue: PublishingQueue,
    cid: str,
    fmt: str = "reel",
    scheduled_at: str | None = None,
    urls: list[str] | None = None,
) -> dict[str, Any]:
    queue.enqueue(cid, fmt, f"Caption {cid}", ["#DataAIMentor"], [], scheduled_date=scheduled_at, qa_score=8.0)
    default_urls = (
        [f"https://cdn.example.com/{cid}_1.png", f"https://cdn.example.com/{cid}_2.png"]
        if fmt == "carousel"
        else [f"https://cdn.example.com/{cid}.mp4" if fmt == "reel" else f"https://cdn.example.com/{cid}.jpg"]
    )
    queue.update_item(cid, media_urls=urls or default_urls, scheduled_at=scheduled_at, scheduled_date=scheduled_at)
    return queue.approve(cid, reviewer="owner")


def test_1_exact_1030am_manual_vs_11am_2pm_7pm_scheduled_scenario(tmp_path: Path) -> None:
    queue, history, _locks, manual, scheduler, _pub, _cont = _build_env(tmp_path)

    _add_item(queue, "REEL_A", "reel", "2026-11-30T11:00:00+05:30")
    _add_item(queue, "REEL_B", "reel", "2026-11-30T11:00:00+05:30")
    _add_item(queue, "CAROUSEL_C", "carousel", "2026-11-30T14:00:00+05:30")
    _add_item(queue, "REEL_D", "reel", "2026-11-30T19:00:00+05:30")
    _add_item(queue, "REEL_X", "reel", None)

    # 10:30 AM: Manual Publish Now for REEL_X
    t_1030 = datetime(2026, 11, 30, 10, 30, tzinfo=IST)
    res_x = manual.publish_now("REEL_X", auto_publish=True, now_ist=t_1030)
    assert res_x["status"] == "ok"

    # Original 4 scheduled items remain untouched
    assert queue.get_item("REEL_A")["publishing_status"] == "pending"
    assert queue.get_item("REEL_A")["scheduled_at"] == "2026-11-30T11:00:00+05:30"
    assert queue.get_item("REEL_B")["publishing_status"] == "pending"
    assert queue.get_item("CAROUSEL_C")["publishing_status"] == "pending"
    assert queue.get_item("REEL_D")["publishing_status"] == "pending"

    # 11:00 AM: Scheduler publishes REEL_A and REEL_B independently
    t_1100 = datetime(2026, 11, 30, 11, 0, tzinfo=IST)
    res_11 = scheduler.run_once(now_ist=t_1100, auto_publish=True, assign_slots=False)
    assert [r["content_id"] for r in res_11["results"]] == ["REEL_A", "REEL_B"]
    assert queue.get_item("CAROUSEL_C")["publishing_status"] == "pending"
    assert queue.get_item("REEL_D")["publishing_status"] == "pending"

    # 2:00 PM: CAROUSEL_C publishes
    t_1400 = datetime(2026, 11, 30, 14, 0, tzinfo=IST)
    res_14 = scheduler.run_once(now_ist=t_1400, auto_publish=True, assign_slots=False)
    assert [r["content_id"] for r in res_14["results"]] == ["CAROUSEL_C"]

    # 7:00 PM: REEL_D publishes
    t_1900 = datetime(2026, 11, 30, 19, 0, tzinfo=IST)
    res_19 = scheduler.run_once(now_ist=t_1900, auto_publish=True, assign_slots=False)
    assert [r["content_id"] for r in res_19["results"]] == ["REEL_D"]

    # Final result: 5 independent publication events
    all_events = history.list_events()
    assert len(all_events) == 5
    assert len(history.list_events(publication_mode="manual")) == 1
    assert len(history.list_events(publication_mode="scheduled")) == 4


def test_2_and_3_manual_carousel_and_image_preserve_scheduled(tmp_path: Path) -> None:
    queue, history, _locks, manual, scheduler, _pub, _cont = _build_env(tmp_path)

    _add_item(queue, "CAR_SCHED", "carousel", "2026-11-30T14:00:00+05:30")
    _add_item(queue, "IMG_SCHED", "image", "2026-11-30T15:00:00+05:30")
    _add_item(queue, "CAR_NOW", "carousel", None)
    _add_item(queue, "IMG_NOW", "image", None)

    assert manual.publish_now("CAR_NOW", auto_publish=True)["status"] == "ok"
    assert manual.publish_now("IMG_NOW", auto_publish=True)["status"] == "ok"
    assert queue.get_item("CAR_SCHED")["publishing_status"] == "pending"
    assert queue.get_item("IMG_SCHED")["publishing_status"] == "pending"

    res = scheduler.run_once(now_ist=datetime(2026, 11, 30, 16, 0, tzinfo=IST), auto_publish=True, assign_slots=False)
    assert [r["content_id"] for r in res["results"]] == ["CAR_SCHED", "IMG_SCHED"]
    assert len(history.list_events()) == 4


def test_4_manual_publish_does_not_modify_unrelated_records(tmp_path: Path) -> None:
    queue, _h, _l, manual, _s, _p, _c = _build_env(tmp_path)
    _add_item(queue, "SCHED_1", "reel", "2026-11-30T11:00:00+05:30")
    _add_item(queue, "SCHED_2", "carousel", "2026-11-30T14:00:00+05:30")
    _add_item(queue, "MANUAL_1", "reel", None)

    before_1 = dict(queue.get_item("SCHED_1"))
    before_2 = dict(queue.get_item("SCHED_2"))

    manual.publish_now("MANUAL_1", auto_publish=True)

    assert queue.get_item("SCHED_1") == before_1
    assert queue.get_item("SCHED_2") == before_2


def test_5_manual_publish_at_exact_due_time_of_another_item(tmp_path: Path) -> None:
    queue, _h, _l, manual, scheduler, _p, _c = _build_env(tmp_path)
    _add_item(queue, "DUE_1100", "reel", "2026-11-30T11:00:00+05:30")
    _add_item(queue, "MANUAL_1100", "reel", None)

    exact_1100 = datetime(2026, 11, 30, 11, 0, tzinfo=IST)
    assert manual.publish_now("MANUAL_1100", auto_publish=True, now_ist=exact_1100)["status"] == "ok"
    res = scheduler.run_once(now_ist=exact_1100, auto_publish=True, assign_slots=False)
    assert [r["content_id"] for r in res["results"]] == ["DUE_1100"]


def test_6_and_8_publish_scheduled_early_prevents_duplicate_at_scheduled_time(tmp_path: Path) -> None:
    queue, history, _l, manual, scheduler, _p, _c = _build_env(tmp_path)
    _add_item(queue, "REEL_A", "reel", "2026-11-30T11:00:00+05:30")

    # Calling publish_now without explicit choice raises ScheduledConflictError
    with pytest.raises(ScheduledConflictError):
        manual.publish_now("REEL_A", auto_publish=True)

    # Option A: Publish early at 10:30 AM
    t_1030 = datetime(2026, 11, 30, 10, 30, tzinfo=IST)
    res = manual.publish_scheduled_early("REEL_A", auto_publish=True, now_ist=t_1030)
    assert res["status"] == "ok"

    item = queue.get_item("REEL_A")
    assert item["publishing_status"] == "published"
    assert item["published_early"] is True
    assert item["scheduled_at"] == "2026-11-30T11:00:00+05:30"  # Original scheduled timestamp preserved

    ev = history.list_events(content_id="REEL_A")[0]
    assert ev["scheduled_timestamp"] == "2026-11-30T11:00:00+05:30"
    assert ev["actual_execution_timestamp"] == t_1030.isoformat()

    # At 11:00 AM, scheduler must NOT re-publish REEL_A
    res_1100 = scheduler.run_once(now_ist=datetime(2026, 11, 30, 11, 0, tzinfo=IST), auto_publish=True, assign_slots=False)
    assert res_1100["due_count"] == 0
    assert len(history.list_events(content_id="REEL_A")) == 1


def test_7_duplicate_and_publish_now_preserves_original_schedule(tmp_path: Path) -> None:
    queue, history, _l, manual, scheduler, _p, _c = _build_env(tmp_path)
    _add_item(queue, "REEL_A", "reel", "2026-11-30T11:00:00+05:30")

    # Option B: Duplicate & Publish Now at 10:30 AM
    res = manual.duplicate_and_publish_now(
        "REEL_A",
        auto_publish=True,
        now_ist=datetime(2026, 11, 30, 10, 30, tzinfo=IST),
        new_content_id="REEL_A_COPY",
    )
    assert res["status"] == "ok"
    assert res["content_id"] == "REEL_A_COPY"

    # Original REEL_A remains pending for 11:00 AM
    orig = queue.get_item("REEL_A")
    assert orig["publishing_status"] == "pending"
    assert orig["scheduled_at"] == "2026-11-30T11:00:00+05:30"

    # At 11:00 AM, scheduler publishes original REEL_A
    res_1100 = scheduler.run_once(now_ist=datetime(2026, 11, 30, 11, 0, tzinfo=IST), auto_publish=True, assign_slots=False)
    assert [r["content_id"] for r in res_1100["results"]] == ["REEL_A"]
    assert len(history.list_events()) == 2


def test_9_10_11_per_content_locks_and_concurrency(tmp_path: Path) -> None:
    queue, _h, locks, manual, _s, _p, _c = _build_env(tmp_path, slow_ms=80.0)
    _add_item(queue, "SAME_ID", "reel", None)
    _add_item(queue, "DIFF_1", "reel", None)
    _add_item(queue, "DIFF_2", "reel", None)

    # 9. Lock on ID1 does not block ID2
    with locks.acquire("ID1"):
        with pytest.raises(ContentLockError):
            with locks.acquire("ID1"):
                pass
        with locks.acquire("ID2"):
            pass

    # 10. Two concurrent attempts for SAME_ID -> 1 succeeds, 1 raises ContentLockError
    def run_same():
        try:
            return manual.publish_now("SAME_ID", auto_publish=True)
        except ContentLockError as exc:
            return {"status": "locked", "error": str(exc)}

    with ThreadPoolExecutor(max_workers=2) as pool:
        r1, r2 = list(pool.map(lambda _: run_same(), range(2)))
    statuses = sorted([r1["status"], r2["status"]])
    assert statuses == ["locked", "ok"]

    # 11. Two concurrent attempts for DIFF_1 and DIFF_2 -> both succeed
    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(manual.publish_now, "DIFF_1", True)
        f2 = pool.submit(manual.publish_now, "DIFF_2", True)
        assert f1.result()["status"] == "ok"
        assert f2.result()["status"] == "ok"


def test_12_and_13_failed_manual_and_scheduler_recovery(tmp_path: Path) -> None:
    queue, history, _l, manual, scheduler, _p, _c = _build_env(tmp_path, fail_ids={"FAIL_MANUAL"})
    _add_item(queue, "FAIL_MANUAL", "reel", None)
    _add_item(queue, "SCHED_OK", "reel", "2026-11-30T11:00:00+05:30")

    fail_res = manual.publish_now("FAIL_MANUAL", auto_publish=True)
    assert fail_res["status"] == "failed"
    assert queue.get_item("SCHED_OK")["publishing_status"] == "pending"

    sched_res = scheduler.run_once(now_ist=datetime(2026, 11, 30, 11, 0, tzinfo=IST), auto_publish=True, assign_slots=False)
    assert [r["content_id"] for r in sched_res["results"]] == ["SCHED_OK"]
    assert queue.get_item("SCHED_OK")["publishing_status"] == "published"
    assert len(history.list_events()) == 2


def test_14_uncertain_meta_response_reconciles_safely(tmp_path: Path) -> None:
    queue, history, _l, _m, scheduler, pub_calls, cont_created = _build_env(tmp_path)
    _add_item(queue, "REEL_UNC", "reel", "2026-11-30T11:00:00+05:30")
    queue.update_item("REEL_UNC", publishing_status="uncertain", creation_id="cont_saved_88")

    res = scheduler.run_once(now_ist=datetime(2026, 11, 30, 11, 0, tzinfo=IST), auto_publish=True, assign_slots=False)
    assert res["results"][0]["status"] == "ok"
    assert cont_created == []  # Did NOT create a duplicate container
    assert pub_calls == ["cont_saved_88"]
    ev = history.list_events(content_id="REEL_UNC")[0]
    assert ev["retry_reconciliation_history"][0]["action"] == "reconcile_container"
    assert ev["retry_reconciliation_history"][0]["status_code"] == "FINISHED"
