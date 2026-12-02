from content_platform.utils.concurrent_json_merge import merge_json_values


def test_merge_json_keeps_distinct_queue_items_and_latest_status() -> None:
    upstream = {
        "version": "1.0",
        "queue": [
            {"content_id": "a", "publishing_status": "published", "updated_at": "2026-12-02T10:00:00+00:00"},
        ],
    }
    local = {
        "version": "1.0",
        "queue": [
            {"content_id": "a", "publishing_status": "pending", "updated_at": "2026-12-02T09:00:00+00:00"},
            {"content_id": "b", "publishing_status": "pending", "updated_at": "2026-12-02T10:01:00+00:00"},
        ],
    }

    merged = merge_json_values(upstream, local)

    assert {item["content_id"] for item in merged["queue"]} == {"a", "b"}
    assert next(item for item in merged["queue"] if item["content_id"] == "a")["publishing_status"] == "published"


def test_merge_json_unions_event_records() -> None:
    merged = merge_json_values(
        {"events": [{"event_id": "e1"}]},
        {"events": [{"event_id": "e2"}]},
    )
    assert [event["event_id"] for event in merged["events"]] == ["e1", "e2"]
