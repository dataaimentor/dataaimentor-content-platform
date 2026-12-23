"""Direct GitHub connection for the private agent channel server.

Stdlib only. The server (never the browser) holds ``GITHUB_TOKEN`` — a
fine-grained token scoped to this one repo with Contents + Issues
read/write. Reads channel.jsonl / Actions runs / CEO-directive issues
live from the GitHub API (no stale static snapshot); CEO posts create a
directive issue and commit the new channel messages back to the repo.

Transport is injectable for tests: ``transport(method, url, headers,
json_body) -> (status, headers, body_bytes)``.
"""
from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.request
from typing import Any, Callable

Transport = Callable[[str, str, dict, Any], "tuple[int, dict, bytes]"]

API = "https://api.github.com"


def _urllib_transport(method: str, url: str, headers: dict,
                      body: Any) -> tuple[int, dict, bytes]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers or {}), exc.read()


class GitHubError(RuntimeError):
    pass


class GitHubChannelClient:
    def __init__(self, repo: str | None = None, token: str | None = None,
                 branch: str | None = None,
                 channel_path: str = "data/agent_channel/channel.jsonl",
                 transport: Transport | None = None) -> None:
        self.repo = repo or os.environ.get(
            "GITHUB_REPO", "dataaimentor/dataaimentor-content-platform")
        self.token = (os.environ.get("GITHUB_TOKEN", "")
                      if token is None else token)
        self.branch = branch or os.environ.get("GITHUB_BRANCH", "main")
        self.channel_path = channel_path
        self.transport = transport or _urllib_transport
        self._etags: dict[str, str] = {}

    @property
    def configured(self) -> bool:
        return bool(self.repo)

    def _call(self, method: str, path: str, body: Any = None,
              *, etag: bool = False) -> tuple[int, Any]:
        headers = {"Accept": "application/vnd.github+json",
                   "X-GitHub-Api-Version": "2022-11-28",
                   "User-Agent": "dataaimentor-channel-web"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if body is not None:
            headers["Content-Type"] = "application/json"
        url = path if path.startswith("http") else f"{API}{path}"
        if etag and url in self._etags:
            headers["If-None-Match"] = self._etags[url]
        status, resp_headers, raw = self.transport(method, url, headers, body)
        if etag and resp_headers.get("ETag"):
            self._etags[url] = resp_headers["ETag"]
        if status == 304:
            return status, None
        try:
            parsed = json.loads(raw or b"null")
        except Exception:
            parsed = {"raw": (raw or b"").decode("utf-8", "replace")[:500]}
        if status >= 400:
            msg = parsed.get("message") if isinstance(parsed, dict) else parsed
            raise GitHubError(f"GitHub {method} {path} -> {status}: {msg}")
        return status, parsed

    # -- reads ----------------------------------------------------------
    def channel_file(self) -> tuple[list[dict[str, Any]], str | None]:
        """(messages, blob_sha) for channel.jsonl at branch head, live."""
        _, data = self._call(
            "GET",
            f"/repos/{self.repo}/contents/{self.channel_path}"
            f"?ref={self.branch}")
        if not isinstance(data, dict) or "content" not in data:
            return [], None
        text = base64.b64decode(data["content"]).decode("utf-8", "replace")
        messages = []
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except Exception:
                continue
            if isinstance(msg, dict) and msg.get("id"):
                messages.append(msg)
        return messages, data.get("sha")

    def list_runs(self, per_page: int = 8) -> list[dict[str, Any]]:
        _, data = self._call(
            "GET", f"/repos/{self.repo}/actions/runs?per_page={per_page}")
        runs = (data or {}).get("workflow_runs", []) if isinstance(
            data, dict) else []
        return [{"name": r.get("name"), "status": r.get("status"),
                 "conclusion": r.get("conclusion"),
                 "run_number": r.get("run_number"),
                 "html_url": r.get("html_url"),
                 "created_at": r.get("created_at"),
                 "head_branch": r.get("head_branch")} for r in runs]

    def list_directive_issues(self, per_page: int = 20) -> list[dict[str, Any]]:
        _, data = self._call(
            "GET", f"/repos/{self.repo}/issues?state=open"
                   f"&labels=ceo-directive&per_page={per_page}")
        issues = data if isinstance(data, list) else []
        return [{"number": i.get("number"), "title": i.get("title"),
                 "html_url": i.get("html_url"),
                 "created_at": i.get("created_at"),
                 "user": (i.get("user") or {}).get("login")}
                for i in issues if "pull_request" not in i]

    # -- writes (server-side token only) --------------------------------
    def create_directive_issue(self, title: str, body: str) -> dict[str, Any]:
        if not self.token:
            raise GitHubError("GITHUB_TOKEN unset: cannot create issue")
        _, data = self._call(
            "POST", f"/repos/{self.repo}/issues",
            {"title": title[:240], "body": body,
             "labels": ["ceo-directive"]})
        return {"number": data.get("number"),
                "html_url": data.get("html_url")}

    def append_messages(self, new_messages: list[dict[str, Any]],
                        *, message: str = "channel: CEO post") -> dict[str, Any]:
        """Append messages to channel.jsonl in one commit via Contents API."""
        if not self.token:
            raise GitHubError("GITHUB_TOKEN unset: cannot commit channel")
        if not new_messages:
            return {"committed": 0}
        existing, sha = self.channel_file()
        known = {m["id"] for m in existing}
        fresh = [m for m in new_messages if m.get("id") not in known]
        if not fresh:
            return {"committed": 0, "already_present": len(new_messages)}
        lines = [json.dumps(m, ensure_ascii=False) for m in existing + fresh]
        payload: dict[str, Any] = {
            "message": message, "branch": self.branch,
            "content": base64.b64encode(
                ("\n".join(lines) + "\n").encode()).decode()}
        if sha:
            payload["sha"] = sha
        _, data = self._call(
            "PUT", f"/repos/{self.repo}/contents/{self.channel_path}",
            payload)
        commit = (data or {}).get("commit", {}) if isinstance(data, dict) else {}
        return {"committed": len(fresh), "commit_sha": commit.get("sha"),
                "commit_url": commit.get("html_url")}
