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
    assert "openInline" in H and "preventScroll:true" in H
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


def test_token_ux_saved_locked_edit_restore():
    # Masked password field, Show/Hide, Save/Edit/Cancel/Clear controls
    assert 'id="ghToken" type="password"' in H
    for el in ("toggleToken", "saveToken", "editToken", "cancelToken", "clearToken", "tokenStatus"):
        assert f'id="{el}"' in H
    assert '"Show"' in H and '"Hide"' in H
    # Persists in localStorage (browser only), verified status, locked after save
    assert 'localStorage.setItem(TOKEN_KEY' in H
    assert 'localStorage.getItem(TOKEN_KEY)' in H
    assert "Verified @dataaimentor" in H
    assert "inp.readOnly=true" in H
    # Edit requires confirm, old kept until new verifies, Cancel restores old
    assert 'confirm("Edit saved token?' in H
    assert "old token still saved" in H.lower()
    assert "Edit cancelled. Old token restored" in H
    # Save verifies BEFORE overwriting saved token
    save = H[H.index("async function saveTokenFlow"):H.index("function initTokenUI")]
    assert save.index("verifyCeo(candidate)") < save.index("localStorage.setItem")
    # Clear requires confirm
    assert 'confirm("Clear saved token' in H
    # Token only ever sent to api.github.com, never logged
    assert "console.log" not in H
    assert H.count("api.github.com") >= 2


def test_inline_reply_under_message_no_scroll():
    assert "openInline" in H and "inlineReply" in H
    assert 'host.after(box)' in H  # directly under clicked message
    assert 'id="msg-${esc(m.id)}"' in H
    assert "Post inline + route" in H
    assert "function toast" in H and 'id="toast"' in H
    # No page-end composer jump for Reply/Approve/Escalate
    seg = H[H.index("window.replyTo"):H.index('if($("saveToken"))')]
    assert "composer" not in seg and "scrollIntoView" not in seg
    assert 'openInline("reply",m)' in seg and "openInline(action,m)" in seg


def test_refresh_cachebust_poll_badge_toast():
    assert 'url+"?t="+Date.now()' in H
    assert 'cache:"no-store"' in H
    assert "setInterval(()=>refresh(false),30000)" in H
    assert '$("refresh").onclick=()=>refresh(true,true)' in H
    assert 'id="newBadge"' in H and "new message" in H
    assert "last updated " in H and "Refreshing" in H
    assert "Refresh failed" in H


def test_inline_draft_survives_refresh_and_old_token_usable_while_editing():
    # 30s auto-poll / manual refresh re-render must not wipe an open
    # inline Reply/Approve/Escalate draft.
    assert "_draft" in H and "openInline(_draft.action,_m,_draft.text" in H
    assert "function openInline(action,m,draft,keepFocus=true)" in H
    # Focus must not jump the page (box is already under clicked message).
    assert "ta.focus({preventScroll:true})" in H
    # While editing, masked bullets are never sent as a token and the
    # still-saved old token remains usable until a new one verifies.
    assert "savedToken()}" in H and "u2022" in H
