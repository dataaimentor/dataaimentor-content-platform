"""Agent channel website: live runs + common channel + CEO member.

Stdlib only (http.server), open-source/free. Serves dashboard/channel.html
and a JSON/SSE API over data/agent_channel/channel.jsonl. The CEO is a
channel member: posting writes author='ceo' into the same store and runs
autonomy.ceo directive routing (owner + deadline tasks in-channel).

Auth: CEO_CHANNEL_TOKEN env (never hardcoded). Posting is disabled (503)
when the token is unset. Reads are public only when
CHANNEL_PUBLIC_READONLY=1; otherwise the same token is required.

GitHub Pages (deploy-content-os.yml) serves dashboard/ statically: the UI
then reads channel.jsonl from raw GitHub (read-only review) and live runs
from the GitHub API. CEO posting needs this server running somewhere
(local/VPS) because Pages cannot write.
"""
from __future__ import annotations

import hmac
import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from content_platform.agent_channel.channel import (
    FALLBACK_AGENT_DEPARTMENTS, MONITOR_AGENTS, AgentChannel,
)

ROOT = Path(__file__).resolve().parents[3]
MEET_LINK = os.environ.get("MEET_LINK", "https://meet.google.com/hsx-pwio-jyo")
REPORT_DIRS = ("data/agent_channel/standups", "data/research", "data/qa",
               "output", "docs")
REPORT_SUFFIXES = {".md", ".json", ".html", ".txt"}


def agents() -> list[dict[str, Any]]:
    out = [{"id": "ceo", "name": "CEO (you)", "department": "leadership",
            "role": "ceo"}]
    for agent, dept in sorted(FALLBACK_AGENT_DEPARTMENTS.items()):
        out.append({"id": agent, "name": agent.replace("_", " ").title(),
                    "department": dept,
                    "role": "manager" if agent in MONITOR_AGENTS else "agent"})
    out.append({"id": "management_monitor", "name": "Management Monitor",
                "department": "monitor", "role": "manager"})
    return out


def _dept(author: str) -> str:
    if author == "ceo":
        return "leadership"
    return FALLBACK_AGENT_DEPARTMENTS.get(author, "monitor")


def _reports(root: Path) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for rel in REPORT_DIRS:
        base = root / rel
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*"), reverse=True):
            if path.is_file() and path.suffix in REPORT_SUFFIXES:
                kind = ("standup" if "standups" in rel else
                        "research" if "research" in rel else
                        "qa" if "/qa" in rel else
                        "poster" if "poster" in path.name else "report")
                found.append({"name": path.name, "kind": kind,
                              "path": str(path.relative_to(root)),
                              "mtime": int(path.stat().st_mtime)})
            if len(found) >= 60:
                return found
    return found


def _local_runs(root: Path) -> list[dict[str, Any]]:
    runs: list[dict[str, Any]] = []
    for rel in ("data/tasks", "output"):
        base = root / rel
        if not base.is_dir():
            continue
        for path in sorted(base.glob("*.json"), reverse=True)[:20]:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            if isinstance(data, dict):
                runs.append({"name": str(data.get("name") or path.stem),
                             "status": str(data.get("status") or "recorded"),
                             "source": str(path.relative_to(root)),
                             "updated": str(data.get("updated_at")
                                            or data.get("ts") or "")})
    return runs


class ChannelWeb:
    """Testable core: state reads + CEO writes over an AgentChannel."""

    def __init__(self, channel: AgentChannel | None = None,
                 root: Path | None = None,
                 token: str | None = None,
                 public_readonly: bool | None = None) -> None:
        self.channel = channel or AgentChannel(
            os.environ.get("AGENT_CHANNEL_PATH") or None)
        self.root = root or ROOT
        self.token = (os.environ.get("CEO_CHANNEL_TOKEN", "")
                      if token is None else token)
        self.public_readonly = (
            os.environ.get("CHANNEL_PUBLIC_READONLY") == "1"
            if public_readonly is None else public_readonly)

    # -- auth -----------------------------------------------------------
    def can_read(self, supplied: str | None) -> bool:
        return self.public_readonly or self._token_ok(supplied)

    def can_post(self, supplied: str | None) -> bool:
        return bool(self.token) and self._token_ok(supplied)

    def _token_ok(self, supplied: str | None) -> bool:
        return bool(self.token and supplied
                    and hmac.compare_digest(supplied, self.token))

    # -- reads ----------------------------------------------------------
    def state(self, *, limit: int = 300, type: str | None = None,
              q: str | None = None, author: str | None = None,
              mention: str | None = None) -> dict[str, Any]:
        messages = self.channel.read_channel(
            type=type, author=author, mention=mention)
        if q:
            needle = q.lower()
            messages = [m for m in messages
                        if needle in m["body"].lower()
                        or needle in m["author"].lower()]
        messages = messages[-limit:]
        for msg in messages:
            msg["department"] = _dept(msg["author"])
        return {
            "messages": messages,
            "agents": agents(),
            "open_tasks": self.channel.open_tasks(),
            "open_blockers": self.channel.open_blockers(),
            "reports": _reports(self.root),
            "local_runs": _local_runs(self.root),
            "config": {
                "public_readonly": self.public_readonly,
                "ceo_posting_enabled": bool(self.token),
                "meet_link": MEET_LINK,
                "standup": "Daily 16:00-16:30 IST",
                "channel_path": str(self.channel.path),
            },
        }

    # -- CEO writes -----------------------------------------------------
    def ceo_message(self, body: str, *, type: str = "message",
                    thread_id: str | None = None,
                    mentions: list[str] | None = None) -> dict[str, Any]:
        """Post as CEO member; route directives to owner tasks."""
        # Load ceo.py directly: autonomy/__init__ pulls the full loop +
        # Meet bot, which the web server does not need.
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "cp_autonomy_ceo",
            Path(__file__).resolve().parents[1] / "autonomy" / "ceo.py")
        ceo_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ceo_mod)
        assign_directives = ceo_mod.assign_directives
        parse_ceo_directives = ceo_mod.parse_ceo_directives
        if type not in {"message", "decision", "strategy", "task",
                        "blocker"}:
            type = "message"
        msg = self.channel.post_message(
            "ceo", body, type=type, thread_id=thread_id,
            mentions=mentions, meta={"source": "channel_web", "role": "ceo"})
        known = [a["id"] for a in agents()]
        directives = parse_ceo_directives(body, known_agents=known)
        assigned = assign_directives(self.channel, directives) \
            if directives else []
        return {"message": msg, "directives": assigned}

    def ceo_task(self, owner: str, title: str, *,
                 body: str | None = None,
                 due: str | None = None) -> dict[str, Any]:
        task = self.channel.create_task(
            owner, title, due=due, author="ceo", body=body or title,
            meta={"source": "channel_web", "priority": "ceo"})
        return {"task": task}

    def ceo_action(self, action: str, target_id: str, *,
                   note: str = "") -> dict[str, Any]:
        target = self.channel.get(target_id)
        if target is None:
            raise KeyError(f"no message {target_id}")
        if action == "approve":
            msg = self.channel.post_message(
                "ceo", note or f"Approved: {target['body'][:120]}",
                type="decision", thread_id=target["thread_id"],
                mentions=[target["author"]],
                meta={"source": "channel_web", "event": "ceo_approve",
                      "target_id": target_id})
            try:
                if target["type"] == "task":
                    self.channel.complete_task(
                        target_id, "ceo", note or "Approved by CEO.")
                elif target["type"] == "blocker":
                    self.channel.resolve_blocker(
                        target_id, note or "Approved by CEO.", by="ceo")
            except Exception:
                pass
            return {"message": msg, "action": "approve"}
        if action == "escalate":
            msg = self.channel.create_blocker(
                "ceo", note or f"CEO escalation: {target['body'][:160]}",
                owner=target.get("owner") or target["author"],
                mentions=[target["author"], "analytics_feedback"],
                meta={"source": "channel_web", "severity": "critical",
                      "event": "ceo_escalate", "target_id": target_id})
            return {"message": msg, "action": "escalate"}
        raise ValueError(f"unknown action {action!r}")


def make_handler(app: ChannelWeb):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # quiet
            pass

        def _token(self) -> str | None:
            auth = self.headers.get("Authorization", "")
            if auth.lower().startswith("bearer "):
                return auth[7:].strip()
            return self.headers.get("X-CEO-Token")

        def _send(self, code: int, body: bytes,
                  ctype: str = "application/json") -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers",
                             "Authorization, X-CEO-Token, Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, obj: Any) -> None:
            self._send(code, json.dumps(obj).encode())

        def do_OPTIONS(self):  # CORS preflight for Pages UI -> API host
            self._send(204, b"")

        def do_GET(self):
            parsed = urlparse(self.path)
            qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            if parsed.path in ("/", "/channel.html", "/index.html"):
                page = app.root / "dashboard" / (
                    "index.html" if parsed.path == "/index.html"
                    else "channel.html")
                if page.exists():
                    return self._send(200, page.read_bytes(),
                                      "text/html; charset=utf-8")
                return self._json(404, {"error": "dashboard missing"})
            if parsed.path == "/api/state":
                if not app.can_read(self._token()):
                    return self._json(401, {"error": "token required"})
                return self._json(200, app.state(
                    limit=int(qs.get("limit", 300)), type=qs.get("type"),
                    q=qs.get("q"), author=qs.get("author"),
                    mention=qs.get("mention")))
            if parsed.path == "/api/stream":
                if not app.can_read(self._token()):
                    return self._json(401, {"error": "token required"})
                return self._stream()
            if parsed.path == "/api/file":
                if not app.can_read(self._token()):
                    return self._json(401, {"error": "token required"})
                rel = Path(qs.get("path", ""))
                if rel.is_absolute() or ".." in rel.parts or \
                        rel.suffix not in REPORT_SUFFIXES or \
                        not any(str(rel).startswith(d)
                                for d in REPORT_DIRS):
                    return self._json(403, {"error": "path not allowed"})
                target = app.root / rel
                if not target.is_file():
                    return self._json(404, {"error": "not found"})
                return self._send(200, target.read_bytes(),
                                  "text/plain; charset=utf-8")
            return self._json(404, {"error": "not found"})

        def _stream(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            seen = ""
            try:
                for _ in range(120):  # ~2 min, client reconnects
                    msgs = app.channel.read_channel(limit=1)
                    last = msgs[-1]["id"] if msgs else ""
                    if last != seen:
                        seen = last
                        payload = json.dumps({"last_id": last})
                        self.wfile.write(
                            f"event: channel\ndata: {payload}\n\n".encode())
                        self.wfile.flush()
                    time.sleep(1)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def do_POST(self):
            parsed = urlparse(self.path)
            if not app.token:
                return self._json(503, {
                    "error": "CEO posting disabled: set CEO_CHANNEL_TOKEN"})
            if not app.can_post(self._token()):
                return self._json(401, {"error": "invalid CEO token"})
            try:
                length = int(self.headers.get("Content-Length", 0))
                data = json.loads(self.rfile.read(length) or b"{}")
                if parsed.path == "/api/ceo/message":
                    result = app.ceo_message(
                        str(data["body"]), type=data.get("type", "message"),
                        thread_id=data.get("thread_id"),
                        mentions=data.get("mentions"))
                elif parsed.path == "/api/ceo/task":
                    result = app.ceo_task(
                        str(data["owner"]), str(data["title"]),
                        body=data.get("body"), due=data.get("due"))
                elif parsed.path == "/api/ceo/action":
                    result = app.ceo_action(
                        str(data["action"]), str(data["target_id"]),
                        note=str(data.get("note") or ""))
                else:
                    return self._json(404, {"error": "not found"})
            except KeyError as exc:
                return self._json(404, {"error": str(exc)})
            except Exception as exc:
                return self._json(400, {"error": str(exc)})
            return self._json(201, result)

    return Handler


def serve(host: str = "127.0.0.1", port: int = 8765) -> None:
    app = ChannelWeb()
    server = ThreadingHTTPServer((host, port), make_handler(app))
    print(f"Agent channel web: http://{host}:{port}/channel.html "
          f"(posting {'on' if app.token else 'OFF - set CEO_CHANNEL_TOKEN'}, "
          f"public readonly {app.public_readonly})")
    server.serve_forever()


if __name__ == "__main__":
    serve(os.environ.get("CHANNEL_WEB_HOST", "127.0.0.1"),
          int(os.environ.get("CHANNEL_WEB_PORT", "8765")))
