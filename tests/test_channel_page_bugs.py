import pathlib
ROOT=pathlib.Path(__file__).resolve().parents[1]
def test_static_mode_no_post_no_token_all_messages():
    h=(ROOT/"dashboard/channel.html").read_text()
    assert "msgs.map(m=>msgHTML" in h  # flat: thread replies not dropped
    assert "roots=msgs.filter" not in h
    assert 'id="showing"' in h
    assert "ceoIssue" in h and "ceo-directive.yml" in h
    assert 'if(!API){ // GitHub Pages is static' in h
    assert 'serverComposer").remove()' in h
    assert "if(API)try{const es=new EventSource" in h
    assert 'alert(r.ok?action+" recorded in channel":"Failed: "+(await r.text()))' not in h
