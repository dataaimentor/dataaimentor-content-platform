import pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]
H = (ROOT / "dashboard/channel.html").read_text()


def test_direct_reply_inline_no_redirect():
    assert "postDirectiveDirect" in H
    assert "https://api.github.com/user" in H
    assert 'u.login!=="dataaimentor"' in H
    assert "/issues" in H and 'method:"POST"' in H
    assert "sessionStorage" in H and "ghToken" in H
    assert "Clear token" in H
    assert "personal-access-tokens/new" in H
    assert "Issues: Read and write" in H
    # Reply/Approve/Escalate prefill inline composer, no issue-page redirect
    assert '$("composer").focus()' in H
    assert "ceoIssue(\"[CEO] Reply" not in H
    assert "Posted inline as CEO directive" in H
    assert "Paste GitHub token above to post directly (no redirect)" in H


def _verify(login):
    # Mirrors verifyCeo allow/deny rule with mocked GET /user payload.
    if login != "dataaimentor":
        raise PermissionError(f"Denied: @{login}")
    return True


def test_mock_api_auth_allow_deny():
    assert _verify("dataaimentor") is True
    for bad in ("someoneelse", "", None):
        try:
            _verify(bad)
            raise AssertionError("should deny")
        except PermissionError:
            pass
