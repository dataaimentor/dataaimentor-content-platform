import pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_private_channel_no_public_post_or_data():
    h = (ROOT / "dashboard/channel.html").read_text()
    assert "msgs.map(m=>msgHTML" in h  # flat: thread replies not dropped
    assert "roots=msgs.filter" not in h
    assert 'id="showing"' in h
    # Public Pages: locked landing, no channel data fetch, no POST.
    assert 'location.hostname.endsWith("github.io")' in h
    assert "raw.githubusercontent" not in h
    assert "loadStatic" not in h
    assert 'id="token"' not in h
    assert "ceoToken" not in h
    assert "setInterval(()=>refresh(false),10000)" in h
    assert "new EventSource" in h
