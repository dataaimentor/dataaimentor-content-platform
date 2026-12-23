"""Private CEO-only channel: OAuth allowlist, GitHub sync, freshness."""
import base64
import json
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from content_platform.agent_channel.channel import AgentChannel  # noqa: E402
from content_platform.channel_web.github_client import (  # noqa: E402
    GitHubChannelClient)
from content_platform.channel_web.server import (  # noqa: E402
    ChannelWeb, make_handler)

SECRET = "test-session-secret"


def _app(tmp_path, login="dataaimentor", github=None):
    channel = AgentChannel(tmp_path / "channel.jsonl")
    app = ChannelWeb(
        channel, root=tmp_path, token="", github_client=github,
        allowed_users=["dataaimentor"], session_secret=SECRET,
        oauth_exchange=lambda code, cid, sec, uri: login)
    app.oauth_client_id = "cid"
    app.oauth_client_secret = "csecret"
    return app, channel


def _serve(app):
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _get(url, headers=None):
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(urllib.request.Request(
                url, headers=headers or {}), timeout=5) as resp:
            return resp.status, dict(resp.headers), resp.read().decode()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read().decode()


def _login_cookie(base):
    status, headers, _ = _get(base + "/auth/github/login")
    assert status == 302
    state_cookie = headers["Set-Cookie"].split(";")[0]
    location = headers["Location"]
    state = location.split("state=")[1].split("&")[0]
    status, headers, _ = _get(
        f"{base}/auth/github/callback?code=x&state={state}",
        {"Cookie": state_cookie})
    assert status == 302, headers
    return headers["Set-Cookie"].split(";")[0]


def test_unauthenticated_gets_locked_page_and_no_api(tmp_path):
    app, channel = _app(tmp_path)
    channel.post_message("hook_agent", "secret strategy")
    server, base = _serve(app)
    try:
        status, _, body = _get(base + "/channel.html")
        assert status == 200 and "private" in body
        assert "secret strategy" not in body
        assert _get(base + "/api/state")[0] == 401
        assert _get(base + "/api/me")[0] == 401
        req = urllib.request.Request(
            base + "/api/ceo/message", data=b'{"body":"hi"}',
            headers={"Content-Type": "application/json"}, method="POST")
        try:
            urllib.request.urlopen(req, timeout=5)
            raise AssertionError("unauthenticated post must fail")
        except urllib.error.HTTPError as exc:
            assert exc.code == 401
    finally:
        server.shutdown()


def test_oauth_allowlist_allows_ceo_denies_others(tmp_path):
    app, _ = _app(tmp_path, login="dataaimentor")
    server, base = _serve(app)
    try:
        cookie = _login_cookie(base)
        status, _, body = _get(base + "/api/me", {"Cookie": cookie})
        assert status == 200 and json.loads(body)["login"] == "dataaimentor"
        assert _get(base + "/api/state", {"Cookie": cookie})[0] == 200
    finally:
        server.shutdown()

    app2, _ = _app(tmp_path, login="someoneelse")
    server, base = _serve(app2)
    try:
        status, headers, _ = _get(base + "/auth/github/login")
        state = headers["Location"].split("state=")[1].split("&")[0]
        status, _, body = _get(
            f"{base}/auth/github/callback?code=x&state={state}",
            {"Cookie": headers["Set-Cookie"].split(";")[0]})
        assert status == 403 and "Access denied" in body
    finally:
        server.shutdown()


def _fake_github():
    calls = []
    remote = [{"id": "m1", "author": "hook_agent", "type": "strategy",
               "body": "remote hook", "ts": "2026-12-24T00:00:00+00:00",
               "status": "posted", "mentions": []}]

    def transport(method, url, headers, body):
        calls.append((method, url, body))
        if "/contents/" in url and method == "GET":
            text = "\n".join(json.dumps(m) for m in remote)
            return 200, {}, json.dumps({
                "sha": "abc", "content": base64.b64encode(
                    text.encode()).decode()}).encode()
        if "/contents/" in url and method == "PUT":
            return 200, {}, json.dumps(
                {"commit": {"sha": "def", "html_url": "https://x/c"}}).encode()
        if "/actions/runs" in url:
            return 200, {}, json.dumps({"workflow_runs": [
                {"name": "CI", "status": "completed", "run_number": 1,
                 "html_url": "https://x/r", "created_at": "2026-12-24",
                 "head_branch": "main"}]}).encode()
        if url.endswith("/issues") and method == "POST":
            return 201, {}, json.dumps(
                {"number": 7, "html_url": "https://x/i/7"}).encode()
        if "/issues?" in url:
            return 200, {}, json.dumps(
                [{"number": 7, "title": "[CEO] x",
                  "html_url": "https://x/i/7"}]).encode()
        return 404, {}, b'{"message":"nope"}'

    client = GitHubChannelClient(repo="dataaimentor/x", token="srv",
                                 transport=transport)
    return client, calls


def test_github_live_state_freshness_and_ceo_sync(tmp_path):
    github, calls = _fake_github()
    app, _ = _app(tmp_path, github=github)
    state = app.state()
    assert state["meta"]["source"] == "github"
    assert state["meta"]["fetched_at"] and "stale_seconds" in state["meta"]
    assert state["github_runs"][0]["name"] == "CI"
    assert any(m["body"] == "remote hook" for m in state["messages"])
    # TTL cache: second state does not re-hit GitHub; refresh forces it.
    before = len(calls)
    app.state()
    assert len(calls) == before
    app.state(refresh=True)
    assert len(calls) > before

    result = app.ceo_message("@hook_agent fix hook by tomorrow")
    assert result["github"]["issue"]["number"] == 7
    assert result["github"]["commit"]["committed"] >= 1
    assert any(m == "POST" and u.endswith("/issues")
               for m, u, _ in calls)
    assert any(m == "PUT" and "/contents/" in u for m, u, _ in calls)


def test_public_pages_readonly_until_private_live():
    html = (Path(__file__).resolve().parents[1]
            / "dashboard/channel.html").read_text()
    assert 'location.hostname.endsWith("github.io")' in html
    assert "Agent Channel is private" not in html
    assert "raw.githubusercontent" in html and "loadStatic" in html
    assert "privateBanner" in html
    assert "setInterval(()=>refresh(false),15000)" in html
    assert 'id="fresh"' in html and "STALE" in html
