from scripts.resolve_json_merge_conflicts import merge_values


def test_json_state_merge_preserves_distinct_content_records() -> None:
    left = {"items": [{"content_id": "a", "assets": ["video.mp4"]}]}
    right = {"items": [{"content_id": "b", "assets": ["slide_01.png"]}]}
    merged = merge_values(left, right)
    assert {item["content_id"] for item in merged["items"]} == {"a", "b"}


def test_json_state_merge_unions_assets_for_same_content_record() -> None:
    left = {"reels": [{"content_id": "a", "assets": ["video.mp4"], "title": "Old"}]}
    right = {"reels": [{"content_id": "a", "assets": ["cover.png"], "title": "Updated"}]}
    merged = merge_values(left, right)
    assert len(merged["reels"]) == 1
    assert set(merged["reels"][0]["assets"]) == {"video.mp4", "cover.png"}
    assert merged["reels"][0]["title"] == "Updated"
