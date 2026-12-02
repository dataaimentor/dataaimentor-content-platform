from pathlib import Path
from typing import Any

import pytest

from content_platform.core.event_manager import EventManager
from content_platform.core.state_manager import StateManager
from content_platform.publishing.publishing_queue import PublishingQueue
from content_platform.publishing.scheduler import PublishingScheduler
from content_platform.utils.config_loader import load_platform_config


def _setup_queue(tmp_path: Path) -> tuple[StateManager, EventManager, PublishingQueue]:
    cfg = load_platform_config()
    sm = StateManager(data_dir=tmp_path, schemas_dir=cfg.resolve_path("schemas_dir"))
    return sm, EventManager(sm), PublishingQueue(sm)


def test_drain_queue_uses_priority_and_preserves_future_items(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _sm, events, queue = _setup_queue(tmp_path)
    queue.enqueue("cnt-low", "reel", "Low", ["#AI"], [], qa_score=8.1, priority=50)
    queue.enqueue("cnt-high", "reel", "High", ["#AI"], [], qa_score=9.2, priority=90)
    queue.enqueue(
        "cnt-future",
        "reel",
        "Future",
        ["#AI"],
        [],
        scheduled_date="2099-01-01T08:00:00+05:30",
        qa_score=9.9,
        priority=100,
    )

    published: list[str] = []

    def fake_publish(**kwargs: Any) -> dict[str, Any]:
        published.append(kwargs["content_id"])
        return {"content_id": kwargs["content_id"], "status": "ok"}

    monkeypatch.setattr("content_platform.publishing.scheduler.execute_single_publish", fake_publish)
    scheduler = PublishingScheduler(queue=queue, events=events)
    result = scheduler.drain_queue(auto_publish=True)

    assert result["queued_count"] == 2
    assert published == ["cnt-high", "cnt-low"]
