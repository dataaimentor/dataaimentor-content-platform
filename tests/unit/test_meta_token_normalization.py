from content_platform.publishing.meta_adapter import MetaPublishingAdapter


def test_meta_access_token_strips_optional_bearer_prefix() -> None:
    adapter = MetaPublishingAdapter(
        ig_user_id="17841400000",
        access_token="  Bearer EAAB-test-token  ",
    )
    assert adapter._access_token == "EAAB-test-token"


def test_meta_access_token_keeps_raw_token_unchanged() -> None:
    adapter = MetaPublishingAdapter(
        ig_user_id="17841400000",
        access_token="EAAB-test-token",
    )
    assert adapter._access_token == "EAAB-test-token"


def test_unified_login_uses_facebook_graph_host_and_v27() -> None:
    adapter = MetaPublishingAdapter(
        ig_user_id="17841400000",
        access_token="unified-system-user-token",
        login_flow="unified_login",
    )
    assert adapter.base_url == "https://graph.facebook.com/v27.0"


def test_unified_login_validates_assigned_instagram_account() -> None:
    calls = []

    def fake_transport(method, url, headers, data, timeout):
        calls.append((method, url, headers))
        if url.endswith("/me?fields=id"):
            return 200, {"id": "system-user-123"}
        if url.endswith("/me/assigned_instagram_accounts"):
            return 200, {"data": [{"id": "17841400000", "username": "dataaimentor"}]}
        raise AssertionError(f"Unexpected Meta API request: {url}")

    adapter = MetaPublishingAdapter(
        ig_user_id="17841400000",
        access_token="unified-system-user-token",
        login_flow="unified_login",
        transport=fake_transport,
    )
    result = adapter.validate_credentials()

    assert result["id"] == "17841400000"
    assert result["username"] == "dataaimentor"
    assert result["system_user_id"] == "system-user-123"
    assert [call[1].split("/v27.0/")[-1] for call in calls] == ["me?fields=id", "me/assigned_instagram_accounts"]
    assert all(call[2]["Authorization"] == "Bearer unified-system-user-token" for call in calls)