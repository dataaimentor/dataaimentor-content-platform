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
