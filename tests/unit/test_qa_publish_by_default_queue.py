"""Regression: run #88 (18 Dec 2026) crashed in PublishingQueue.enqueue.

PR #50 made the quality gate publish-by-default (block only catastrophic),
but the queue/safety/scheduler still enforced the old QA > 7.5 hard gate,
so a gate-approved reel with score 4.0 raised ValueError and emptied the slot.
"""
import os

from content_platform.core.state_manager import StateManager
from content_platform.publishing.publishing_queue import PublishingQueue
from content_platform.publishing.publishing_safety import assert_publishing_allowed


def _queue(tmp_path):
    from pathlib import Path
    schemas = Path(__file__).resolve().parents[2] / "schemas"
    return PublishingQueue(StateManager(data_dir=tmp_path, schemas_dir=schemas))


def test_low_qa_score_enqueues(tmp_path):
    q = _queue(tmp_path)
    entry = q.enqueue("cnt-low", "reel", "caption", ["#data"], ["reel.mp4"], qa_score=4.0)
    assert entry["approval_status"] == "approved"
    assert entry["qa_score"] == 4.0


def test_missing_qa_score_enqueues(tmp_path):
    entry = _queue(tmp_path).enqueue("cnt-none", "reel", "c", [], ["r.mp4"])
    assert entry["qa_score"] == 0.0


def test_low_score_passes_publishing_safety(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTO_PUBLISH", "true")
    entry = _queue(tmp_path).enqueue("cnt-low2", "reel", "c", [], ["r.mp4"], qa_score=2.5)
    assert_publishing_allowed(entry, auto_publish_setting=True)  # must not raise


def test_unapproved_still_blocked(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTO_PUBLISH", "true")
    entry = _queue(tmp_path).enqueue("cnt-x", "reel", "c", [], ["r.mp4"], qa_score=9.0)
    entry["approval_status"] = "pending"
    try:
        assert_publishing_allowed(entry, auto_publish_setting=True)
        raise AssertionError("expected PublishingBlockedError")
    except Exception as exc:
        assert "not QA-approved" in str(exc)
