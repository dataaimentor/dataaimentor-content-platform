"""Meta Graph API calls that say WHY they failed (25 Dec 2026).

Facebook publishing and the comment poller only logged "HTTP Error 403:
Forbidden", which hides the cause. Graph puts the cause in the response
body (error.code, error_subcode, message). This module reads it, removes any
token from the text, and maps the common codes to the fix a human must make.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request

GRAPH = "https://graph.facebook.com/v27.0"
PERMISSION_CODES = {10, 200, 3, 299}
TOKEN_CODES = {190, 102, 463, 467}

FIXES = {
    10: "the Page token is missing a permission this call needs",
    200: "the Page token is missing a permission this call needs",
    190: "the Page access token expired or was revoked: make a new long-lived Page token",
    368: "Meta has temporarily blocked this Page from this action (spam check): wait 24 h",
    4: "app-wide rate limit reached: wait and retry",
    17: "user rate limit reached: wait and retry",
    32: "Page rate limit reached: wait and retry",
    6000: "Facebook could not process the video upload",
    100: "a parameter or field is wrong for this object",
}


class GraphError(RuntimeError):
    def __init__(self, status: int, code=None, subcode=None, message="", url=""):
        self.status, self.code, self.subcode, self.message = status, code, subcode, message
        self.url = _redact(url)
        fix = FIXES.get(code or -1, "")
        super().__init__(f"HTTP {status} code={code} subcode={subcode}: {message}"
                         + (f" -> {fix}" if fix else ""))

    @property
    def is_permission(self) -> bool:
        return self.code in PERMISSION_CODES or (self.status == 403 and self.code is None)

    @property
    def is_token(self) -> bool:
        return self.code in TOKEN_CODES


def _redact(text: str) -> str:
    return re.sub(r"(access_token=|OAuth )[^&\s\"']+", r"\1***", str(text or ""))


def request(method: str, url: str, data: dict | None = None, headers: dict | None = None,
            timeout: float = 60, body: bytes | None = None):
    if data is not None:
        body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read() or b"{}"
            try:
                return json.loads(raw)
            except ValueError:
                return {"raw": raw[:200].decode("utf-8", "replace")}
    except urllib.error.HTTPError as e:
        try:
            err = json.loads(e.read() or b"{}").get("error", {})
        except Exception:  # noqa: BLE001
            err = {}
        raise GraphError(e.code, err.get("code"), err.get("error_subcode"),
                         _redact(err.get("message") or e.reason), url) from None


def token_report(token: str) -> dict:
    """What the Page token can do (scopes only, never the token)."""
    out: dict = {}
    try:
        d = request("GET", f"{GRAPH}/debug_token?input_token={token}&access_token={token}",
                    timeout=30).get("data", {})
        out = {"valid": d.get("is_valid"), "type": d.get("type"),
               "expires_at": d.get("expires_at"), "scopes": sorted(d.get("scopes", []))}
    except GraphError as e:
        out = {"error": str(e)}
    try:
        me = request("GET", f"{GRAPH}/me?fields=id,name,tasks&access_token={token}", timeout=30)
        out["page"] = {"id": me.get("id"), "name": me.get("name"), "tasks": me.get("tasks")}
    except GraphError as e:
        out["page_error"] = str(e)
    return out


NEEDED = {
    "publish reels": ["pages_show_list", "pages_read_engagement", "pages_manage_posts"],
    "read comments": ["pages_read_engagement", "pages_read_user_content"],
    "private replies": ["pages_messaging", "pages_manage_metadata"],
}


def missing_scopes(report: dict) -> dict:
    have = set(report.get("scopes") or [])
    return {job: [s for s in need if s not in have] for job, need in NEEDED.items()
            if any(s not in have for s in need)} if have else {}
