"""Channel website: API state, CEO post -> directive task, auth."""
import json
import sys
import threading
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from content_platform.agent_channel.channel import AgentChannel  # noqa: E402
from content_platform.channel_web.server import (  # noqa: E402
    ChannelWeb, make_handler)


def _app(tmp_path, token="secret", public=True):
    channel = AgentChannel(tmp_path / "channel.jsonl")
    return ChannelWeb(channel, root=tmp_path, token=token,
                      public_readonly=public), channel


def test_state_lists_agents_messages_and_open_items(tmp_path):
    app, channel = _app(tmp_path)
    channel.post_message("hook_agent", "Strategy: pain hook first",
                         type="strategy")
    channel.create_blocker("qa_critic", "Poster text clipped",
                           owner="visual_director")
    state = app.state()
    assert len(state["agents"]) >= 21  # 20 agents + CEO (+ monitor)
    assert state["agents"][0]["id"] == "ceo"
    assert state["messages"][0]["department"] == "script"
    assert len(state["open_blockers"]) == 1
    assert app.state(type="strategy")["messages"][0]["type"] == "strategy"
    assert app.state(q="clipped")["messages"][0]["author"] == "qa_critic"


def test_ceo_post_writes_member_message_and_routes_directive(tmp_path):
    app, channel = _app(tmp_path)
    result = app.ceo_message(
        "@hook_agent fix the opening hook by tomorrow, priority")
    assert result["message"]["author"] == "ceo"
    assert result["directives"][0]["owner"] == "hook_agent"
    tasks = channel.open_tasks(owner="hook_agent")
    assert tasks and tasks[0]["meta"]["priority"] == "ceo"
    assert any(m["author"] == "ceo" for m in channel.read_channel())


def test_ceo_task_approve_escalate(tmp_path):
    app, channel = _app(tmp_path)
    task = app.ceo_task("visual_director", "Redo poster")["task"]
    app.ceo_action("approve", task["id"], note="Approved, ship it")
    assert not channel.open_tasks(owner="visual_director")
    blocker = channel.create_blocker("qa_critic", "Copyright risk",
                                     owner="scriptwriter")
    app.ceo_action("escalate", blocker["id"])
    critical = [b for b in channel.open_blockers()
                if b["meta"].get("severity") == "critical"]
    assert critical and critical[0]["author"] == "ceo"


def test_http_auth_and_ceo_post(tmp_path):
    app, _ = _app(tmp_path, public=False)
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        try:
            urllib.request.urlopen(base + "/api/state", timeout=5)
            raise AssertionError("unauthenticated read should fail")
        except urllib.error.HTTPError as exc:
            assert exc.code == 401
        req = urllib.request.Request(
            base + "/api/ceo/message",
            data=json.dumps(
                {"body": "@qa_critic check poster by tomorrow"}).encode(),
            headers={"Authorization": "Bearer secret",
                     "Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=5) as resp:
            payload = json.loads(resp.read())
        assert resp.status == 201
        assert payload["directives"][0]["owner"] == "qa_critic"
        bad = urllib.request.Request(
            base + "/api/ceo/message", data=b'{"body":"hi"}',
            headers={"Authorization": "Bearer wrong",
                     "Content-Type": "application/json"}, method="POST")
        try:
            urllib.request.urlopen(bad, timeout=5)
            raise AssertionError("bad token should fail")
        except urllib.error.HTTPError as exc:
            assert exc.code == 401
    finally:
        server.shutdown()
