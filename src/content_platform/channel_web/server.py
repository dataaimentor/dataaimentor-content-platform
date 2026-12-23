"""Private agent channel: CEO-only GitHub OAuth, direct GitHub sync.

GitHub Pages is public and cannot authenticate, so it serves only a
locked landing page with no channel data. This server runs on a host
the CEO controls: GitHub OAuth allowlist (default @dataaimentor only),
signed HttpOnly session cookie, every /api/* route authenticated,
channel/runs/issues read live from GitHub server-side, CEO posts
create a directive issue + commit channel messages back. Polling/SSE
with stale indicator. Stdlib only, open-source/free.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, urlparse

from content_platform.agent_channel.channel import (
    FALLBACK_AGENT_DEPARTMENTS, MONITOR_AGENTS, AgentChannel,
)
from content_platform.channel_web.github_client import (
    GitHubChannelClient, GitHubError,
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



def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sign(secret: str, payload: dict) -> str:
    raw = base64.urlsafe_b64encode(
        json.dumps(payload, separators=(",", ":")).encode()).decode().rstrip("=")
    sig = hmac.new(secret.encode(), raw.encode(), hashlib.sha256).hexdigest()
    return f"{raw}.{sig}"


def _unsign(secret: str, value: str | None) -> dict | None:
    if not secret or not value or "." not in value:
        return None
    raw, sig = value.rsplit(".", 1)
    expect = hmac.new(secret.encode(), raw.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expect):
        return None
    try:
        payload = json.loads(base64.urlsafe_b64decode(
            raw + "=" * (-len(raw) % 4)))
    except Exception:
        return None
    if payload.get("exp", 0) < time.time():
        return None
    return payload


def github_oauth_login(code: str, client_id: str, client_secret: str,
                       redirect_uri: str) -> str:
    """Exchange OAuth code -> GitHub login. Scope read:user only; repo
    access stays with the separate server-side GITHUB_TOKEN."""
    data = urllib.parse.urlencode({
        "client_id": client_id, "client_secret": client_secret,
        "code": code, "redirect_uri": redirect_uri}).encode()
    req = urllib.request.Request(
        "https://github.com/login/oauth/access_token", data=data,
        headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        token = json.loads(resp.read()).get("access_token")
    if not token:
        raise GitHubError("GitHub OAuth token exchange failed")
    req = urllib.request.Request(
        "https://api.github.com/user",
        headers={"Authorization": f"Bearer {token}",
                 "Accept": "application/vnd.github+json",
                 "User-Agent": "dataaimentor-channel-web"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read())["login"]


class ChannelWeb:
    """Testable core: state reads + CEO writes over an AgentChannel."""

    def __init__(self, channel: AgentChannel | None = None,
                 root: Path | None = None, token: str | None = None,
                 public_readonly: bool | None = None,
                 github_client: GitHubChannelClient | None = None,
                 allowed_users: list[str] | None = None,
                 oauth_exchange=None, session_secret: str | None = None,
                 github_ttl: float | None = None) -> None:
        self.channel = channel or AgentChannel(
            os.environ.get("AGENT_CHANNEL_PATH") or None)
        self.root = root or ROOT
        self.token = (os.environ.get("CEO_CHANNEL_TOKEN", "")
                      if token is None else token)
        # No public mode: Pages cannot authenticate and only the CEO
        # account may access/post. CHANNEL_PUBLIC_READONLY is ignored.
        self.public_readonly = False
        self.allowed_users = [u.strip().lower() for u in (
            allowed_users if allowed_users is not None else
            os.environ.get("CHANNEL_ALLOWED_GITHUB_USERS",
                           "dataaimentor").split(",")) if u.strip()]
        self.oauth_client_id = os.environ.get("GITHUB_OAUTH_CLIENT_ID", "")
        self.oauth_client_secret = os.environ.get(
            "GITHUB_OAUTH_CLIENT_SECRET", "")
        self.session_secret = (
            os.environ.get("CHANNEL_SESSION_SECRET", "")
            if session_secret is None else session_secret)
        self.oauth_exchange = oauth_exchange or github_oauth_login
        self.github = github_client
        if self.github is None and (
                os.environ.get("GITHUB_TOKEN")
                or os.environ.get("CHANNEL_GITHUB_SYNC") == "1"):
            self.github = GitHubChannelClient()
        self.github_ttl = (float(os.environ.get("CHANNEL_GITHUB_TTL", "15"))
                           if github_ttl is None else github_ttl)
        self._github_cache: tuple[float, dict] | None = None

    # -- auth -----------------------------------------------------------
    @property
    def oauth_configured(self) -> bool:
        return bool(self.oauth_client_id and self.oauth_client_secret
                    and self.session_secret)

    def health(self) -> tuple[int, dict[str, Any]]:
        """Honest health: 503 until CEO can actually sign in.
        (Previously /healthz returned 200 with no OAuth configured, so
        Docker reported a locked-out channel as healthy.)"""
        missing = []
        if not self.oauth_client_id: missing.append("GITHUB_OAUTH_CLIENT_ID")
        if not self.oauth_client_secret: missing.append("GITHUB_OAUTH_CLIENT_SECRET")
        if not self.session_secret: missing.append("CHANNEL_SESSION_SECRET")
        ok = self.oauth_configured or bool(self.token)
        return (200 if ok else 503), {
            "ok": ok, "oauth_configured": self.oauth_configured,
            "token_fallback": bool(self.token),
            "github_connected": self.github is not None,
            "allowed_users": self.allowed_users, "missing": missing}

    def session_user(self, cookie_header: str | None) -> str | None:
        for part in (cookie_header or "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == "channel_session":
                payload = _unsign(self.session_secret, value)
                login = (payload or {}).get("login", "")
                if login.lower() in self.allowed_users:
                    return login
        return None

    def make_session_cookie(self, login: str, *, secure: bool) -> str:
        value = _sign(self.session_secret, {
            "login": login, "exp": int(time.time()) + 7 * 24 * 3600})
        return (f"channel_session={value}; Path=/; HttpOnly; "
                f"SameSite=Lax; Max-Age={7 * 24 * 3600}"
                + ("; Secure" if secure else ""))

    def can_read(self, supplied: str | None,
                 cookie_header: str | None = None) -> bool:
        return bool(self.session_user(cookie_header)
                    or self._token_ok(supplied))

    def can_post(self, supplied: str | None,
                 cookie_header: str | None = None) -> bool:
        return self.can_read(supplied, cookie_header)

    def _token_ok(self, supplied: str | None) -> bool:
        return bool(self.token and supplied
                    and hmac.compare_digest(supplied, self.token))

    # -- reads ----------------------------------------------------------
    def _github_snapshot(self, *, force: bool = False) -> dict[str, Any]:
        """Live GitHub data with short TTL cache; errors surfaced, not hidden."""
        if self.github is None:
            return {"messages": [], "runs": [], "issues": [],
                    "source": "local", "fetched_at": _now_iso(),
                    "error": None}
        now = time.time()
        if (not force and self._github_cache
                and now - self._github_cache[0] < self.github_ttl):
            return self._github_cache[1]
        snap: dict[str, Any] = {"messages": [], "runs": [], "issues": [],
                                "source": "github", "fetched_at": _now_iso(),
                                "error": None}
        try:
            snap["messages"], _ = self.github.channel_file()
            snap["runs"] = self.github.list_runs()
            snap["issues"] = self.github.list_directive_issues()
        except Exception as exc:  # stale-but-honest: keep last good + error
            snap["error"] = str(exc)
            if self._github_cache:
                snap = {**self._github_cache[1], "error": str(exc),
                        "fetched_at": self._github_cache[1]["fetched_at"]}
        self._github_cache = (now, snap)
        return snap

    def state(self, *, limit: int = 300, type: str | None = None,
              q: str | None = None, author: str | None = None,
              mention: str | None = None,
              refresh: bool = False) -> dict[str, Any]:
        snap = self._github_snapshot(force=refresh)
        merged: dict[str, dict] = {}
        for msg in snap["messages"] + self.channel.read_channel():
            if isinstance(msg, dict) and msg.get("id"):
                merged[msg["id"]] = {**merged.get(msg["id"], {}), **msg}
        messages = sorted(merged.values(),
                          key=lambda m: str(m.get("ts") or ""))
        if type:
            messages = [m for m in messages if m.get("type") == type]
        if author:
            messages = [m for m in messages if m.get("author") == author]
        if mention:
            messages = [m for m in messages
                        if mention in (m.get("mentions") or [])]
        if q:
            needle = q.lower()
            messages = [m for m in messages
                        if needle in str(m.get("body", "")).lower()
                        or needle in str(m.get("author", "")).lower()]
        messages = messages[-limit:]
        for msg in messages:
            msg["department"] = _dept(str(msg.get("author", "")))
        last_ts = max((str(m.get("ts")) for m in merged.values()
                       if m.get("ts")), default=None)
        stale_seconds = None
        if last_ts:
            try:
                parsed = datetime.fromisoformat(
                    last_ts.replace("Z", "+00:00"))
                stale_seconds = max(0, int(
                    (datetime.now(timezone.utc) - parsed).total_seconds()))
            except Exception:
                pass
        return {
            "messages": messages,
            "agents": agents(),
            "open_tasks": [m for m in merged.values()
                           if m.get("type") == "task"
                           and m.get("status") == "open"],
            "open_blockers": [m for m in merged.values()
                              if m.get("type") == "blocker"
                              and m.get("status") == "open"],
            "reports": _reports(self.root),
            "local_runs": _local_runs(self.root),
            "github_runs": snap["runs"],
            "directive_issues": snap["issues"],
            "meta": {
                "source": snap["source"],
                "fetched_at": snap["fetched_at"],
                "last_message_ts": last_ts,
                "stale_seconds": stale_seconds,
                "is_stale": bool(stale_seconds is not None
                                 and stale_seconds > 3600),
                "github_error": snap["error"],
                "poll_seconds": 10,
            },
            "config": {
                "public_readonly": False,
                "auth": "github_oauth" if self.oauth_configured
                        else "token_or_oauth_setup_needed",
                "allowed_users": self.allowed_users,
                "ceo_posting_enabled": True,
                "github_connected": self.github is not None,
                "meet_link": MEET_LINK,
                "standup": "Daily 16:00-16:30 IST",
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
        before = {m["id"] for m in self.channel.read_channel()}
        msg = self.channel.post_message(
            "ceo", body, type=type, thread_id=thread_id,
            mentions=mentions, meta={"source": "channel_web", "role": "ceo"})
        known = [a["id"] for a in agents()]
        directives = parse_ceo_directives(body, known_agents=known)
        assigned = assign_directives(self.channel, directives) \
            if directives else []
        new_messages = [m for m in self.channel.read_channel()
                        if m["id"] not in before]
        github_sync: dict[str, Any] = {"enabled": self.github is not None}
        if self.github is not None:
            # Direct GitHub connection: directive issue + channel commit.
            # Failures are reported, never silently swallowed; the local
            # channel write above already succeeded.
            try:
                github_sync["issue"] = self.github.create_directive_issue(
                    f"[CEO] {body.splitlines()[0][:120]}",
                    body + "\n\n---\nPosted from private agent channel. "
                           "Agents: route to owner, execute, verify, "
                           "report in channel.")
            except Exception as exc:
                github_sync["issue_error"] = str(exc)
            try:
                github_sync["commit"] = self.github.append_messages(
                    new_messages, message="channel: CEO post + routed tasks")
                self._github_cache = None  # next poll is fresh
            except Exception as exc:
                github_sync["commit_error"] = str(exc)
        return {"message": msg, "directives": assigned,
                "github": github_sync}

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



LOCKED_HTML = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Agent Channel · Private</title></head>
<body style="font-family:system-ui;max-width:520px;margin:12vh auto;padding:24px">
<h1>🔒 Agent Channel is private</h1>
<p>Only the CEO GitHub account can access or post. No channel data is
served before sign-in.</p>
<p><a href="/auth/github/login"><button>Sign in with GitHub</button></a></p>
</body></html>"""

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
                  ctype: str = "application/json",
                  extra: dict | None = None) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            origin = os.environ.get("CHANNEL_CORS_ORIGIN", "")
            if origin and self.headers.get("Origin") == origin:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Allow-Credentials", "true")
                self.send_header("Access-Control-Allow-Headers",
                                 "Authorization, X-CEO-Token, Content-Type")
                self.send_header("Access-Control-Allow-Methods", "GET, POST")
            for key, value in (extra or {}).items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)

        def _authed(self) -> bool:
            return app.can_read(self._token(), self.headers.get("Cookie"))

        def _secure(self) -> bool:
            return (self.headers.get("X-Forwarded-Proto") == "https"
                    or os.environ.get("CHANNEL_COOKIE_SECURE") == "1")

        def _redirect(self, location: str, cookie: str | None = None):
            extra = {"Location": location}
            if cookie:
                extra["Set-Cookie"] = cookie
            return self._send(302, b"", extra=extra)

        def _json(self, code: int, obj: Any) -> None:
            self._send(code, json.dumps(obj).encode())

        def do_OPTIONS(self):  # CORS preflight for Pages UI -> API host
            self._send(204, b"")

        def do_GET(self):
            parsed = urlparse(self.path)
            qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            if parsed.path == "/healthz":
                code, payload = app.health()
                return self._json(code, payload)
            if parsed.path == "/auth/github/login":
                if not app.oauth_configured:
                    return self._json(503, {"error":
                        "GitHub OAuth not configured: set "
                        "GITHUB_OAUTH_CLIENT_ID/SECRET + "
                        "CHANNEL_SESSION_SECRET (docs/CHANNEL_WEB.md)"})
                state = secrets.token_urlsafe(24)
                redirect_uri = os.environ.get(
                    "GITHUB_OAUTH_REDIRECT_URI",
                    f"http://{self.headers.get('Host', '127.0.0.1')}"
                    "/auth/github/callback")
                url = ("https://github.com/login/oauth/authorize?"
                       + urllib.parse.urlencode({
                           "client_id": app.oauth_client_id,
                           "redirect_uri": redirect_uri,
                           "scope": "read:user", "state": state}))
                cookie = (f"oauth_state={_sign(app.session_secret, {'state': state, 'exp': int(time.time()) + 600})}; "
                          "Path=/auth; HttpOnly; SameSite=Lax; Max-Age=600"
                          + ("; Secure" if self._secure() else ""))
                return self._redirect(url, cookie)
            if parsed.path == "/auth/github/callback":
                cookies = dict(part.strip().split("=", 1) for part in
                               self.headers.get("Cookie", "").split(";")
                               if "=" in part)
                saved = _unsign(app.session_secret,
                                cookies.get("oauth_state"))
                if not saved or saved.get("state") != qs.get("state"):
                    return self._json(400, {"error": "bad OAuth state"})
                redirect_uri = os.environ.get(
                    "GITHUB_OAUTH_REDIRECT_URI",
                    f"http://{self.headers.get('Host', '127.0.0.1')}"
                    "/auth/github/callback")
                try:
                    login = app.oauth_exchange(
                        qs.get("code", ""), app.oauth_client_id,
                        app.oauth_client_secret, redirect_uri)
                except Exception as exc:
                    return self._json(502, {"error": f"OAuth failed: {exc}"})
                if login.lower() not in app.allowed_users:
                    return self._send(403, (
                        f"<h1>Access denied</h1><p>@{login} is not on the "
                        f"allowlist. Only "
                        f"{', '.join('@' + u for u in app.allowed_users)} "
                        f"can access this channel.</p>").encode(),
                        "text/html; charset=utf-8")
                return self._redirect("/channel.html", app.make_session_cookie(
                    login, secure=self._secure()))
            if parsed.path == "/auth/logout":
                return self._redirect("/channel.html",
                    "channel_session=; Path=/; HttpOnly; SameSite=Lax; "
                    "Max-Age=0")
            if parsed.path == "/api/me":
                login = app.session_user(self.headers.get("Cookie"))
                if not login and not app._token_ok(self._token()):
                    return self._json(401, {"error": "login required",
                                            "login_url": "/auth/github/login"})
                return self._json(200, {"login": login or "ceo-token",
                                        "allowed_users": app.allowed_users})
            if parsed.path in ("/", "/channel.html", "/index.html"):
                if not self._authed():
                    # Locked landing: no channel data, no messages.
                    return self._send(200, LOCKED_HTML.encode(),
                                      "text/html; charset=utf-8")
                page = app.root / "dashboard" / (
                    "index.html" if parsed.path == "/index.html"
                    else "channel.html")
                if page.exists():
                    return self._send(200, page.read_bytes(),
                                      "text/html; charset=utf-8")
                return self._json(404, {"error": "dashboard missing"})
            if parsed.path == "/api/state":
                if not self._authed():
                    return self._json(401, {"error": "token required"})
                return self._json(200, app.state(
                    limit=int(qs.get("limit", 300)), type=qs.get("type"),
                    q=qs.get("q"), author=qs.get("author"),
                    mention=qs.get("mention"),
                    refresh=qs.get("refresh") == "1"))
            if parsed.path == "/api/stream":
                if not self._authed():
                    return self._json(401, {"error": "token required"})
                return self._stream()
            if parsed.path == "/api/file":
                if not self._authed():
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
            self.end_headers()
            seen = ""
            try:
                for _ in range(120):  # ~10 min, client reconnects
                    snap = app._github_snapshot()
                    msgs = snap["messages"] or app.channel.read_channel(limit=1)
                    last = msgs[-1]["id"] if msgs else ""
                    marker = last + "|" + snap["fetched_at"]
                    if marker != seen:
                        seen = marker
                        payload = json.dumps({
                            "last_id": last,
                            "fetched_at": snap["fetched_at"],
                            "source": snap["source"]})
                        self.wfile.write(
                            f"event: channel\ndata: {payload}\n\n".encode())
                        self.wfile.flush()
                    time.sleep(5)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def do_POST(self):
            parsed = urlparse(self.path)
            if not app.can_post(self._token(), self.headers.get("Cookie")):
                return self._json(401, {
                    "error": "login required: only allowlisted GitHub "
                             "account can post",
                    "login_url": "/auth/github/login"})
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
    if os.environ.get("CHANNEL_REQUIRE_OAUTH") == "1" and not app.oauth_configured:
        raise SystemExit("CHANNEL_REQUIRE_OAUTH=1 but OAuth env missing: "
                         + ", ".join(app.health()[1]["missing"])
                         + " (docs/CHANNEL_WEB.md)")
    server = ThreadingHTTPServer((host, port), make_handler(app))
    print(f"Private agent channel: http://{host}:{port}/channel.html "
          f"(OAuth {'on' if app.oauth_configured else 'NOT CONFIGURED'}, "
          f"allowlist {app.allowed_users}, "
          f"GitHub {'connected' if app.github else 'local only'})")
    server.serve_forever()


if __name__ == "__main__":
    serve(os.environ.get("CHANNEL_WEB_HOST", "127.0.0.1"),
          int(os.environ.get("CHANNEL_WEB_PORT", "8765")))
