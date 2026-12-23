import pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_private_channel_no_public_post_or_data():
    h = (ROOT / "dashboard/channel.html").read_text()
    assert "msgs.map(m=>msgHTML" in h  # flat: thread replies not dropped
    assert "roots=msgs.filter" not in h
    assert 'id="showing"' in h
    # Pages read-only restored until private host live verified: no lock,
    # raw channel fetch, CEO directive buttons, no POST/token on Pages.
    assert 'location.hostname.endsWith("github.io")' in h
    assert "Agent Channel is private" not in h
    assert "privateBanner" in h and "Private host pending" in h
    assert "raw.githubusercontent" in h and "loadStatic" in h
    assert "ceoIssue" in h
    assert 'id="token"' not in h
    assert "ceoToken" not in h
    assert "setInterval(()=>refresh(false),30000)" in h
    assert "new EventSource" in h
