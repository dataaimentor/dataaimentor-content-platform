"""24 Dec 2026 review: song slot pause and topic-family spacing."""
import datetime as dt
import importlib.util
from pathlib import Path

from content_platform.intelligence.topic_discovery import (
    TopicDiscovery, recent_families, topic_families)


def _run_pipeline_module():
    path = Path(__file__).resolve().parents[2] / "scripts" / "run_pipeline.py"
    spec = importlib.util.spec_from_file_location("run_pipeline_dec24", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_song_slot_pause_window():
    paused = _run_pipeline_module().song_slot_paused
    assert paused(None, dt.date(2026, 12, 25))
    assert paused(None, dt.date(2026, 12, 31))
    assert not paused(None, dt.date(2027, 1, 1))
    assert not paused("none", dt.date(2026, 12, 25))
    assert not paused("2026-12-26", dt.date(2026, 12, 27))


def test_topic_families():
    assert "file_formats" in topic_families("Parquet vs Avro: compression and schema")
    assert "schema" in topic_families("Parquet vs Avro: compression and schema")
    assert topic_families("Natural Keys vs Surrogate Keys in Warehouses") == set()


def test_recent_family_is_skipped():
    now = dt.datetime.now(dt.timezone.utc)
    items = [{"topic": "Reading CSV vs JSON with Pandas",
              "created_at": (now - dt.timedelta(days=2)).isoformat()}]
    assert "file_formats" in recent_families(items)
    old = [{"topic": "Reading CSV vs JSON with Pandas",
            "created_at": (now - dt.timedelta(days=9)).isoformat()}]
    assert recent_families(old) == set()
    picked = TopicDiscovery().next_topic(items)
    assert picked is not None
    assert "file_formats" not in topic_families(picked["topic"])
