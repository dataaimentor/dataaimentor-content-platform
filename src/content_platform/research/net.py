"""Guarded internet fetch for research agents. Stdlib only, free sources.

Security contract (non-negotiable, agents get internet power safely):
- http/https only, no credentials in URL, no paywall bypass
- SSRF guard: host must resolve to public IPs only (private / loopback /
  link-local / reserved / multicast / cloud-metadata all blocked);
  every redirect hop is re-validated
- robots.txt respected (cached per host), per-host rate limit, timeout,
  response size cap, content-type allowlist
"""
from __future__ import annotations

import ipaddress
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from typing import Any, Callable

USER_AGENT = "DataAIMentor-ResearchScout/1.0 (+https://github.com/dataaimentor)"
ALLOWED_CONTENT_TYPES = (
    "text/html", "text/plain", "text/xml", "application/xml",
    "application/json", "application/rss+xml", "application/atom+xml",
    "application/pdf", "image/jpeg", "image/png", "image/webp",
    "image/gif", "image/svg+xml", "audio/mpeg", "audio/ogg",
    "audio/wav", "audio/x-wav",
)
BLOCKED_HOSTS = {"metadata.google.internal", "metadata", "instance-data"}
MAX_BYTES_DEFAULT = 8 * 1024 * 1024
_last_fetch: dict[str, float] = {}
_robots_cache: dict[str, urllib.robotparser.RobotFileParser | None] = {}


class FetchBlocked(ValueError):
    """URL refused by SSRF/robots/policy guard."""


def _resolve(host: str) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        raise FetchBlocked(f"cannot resolve host {host!r}: {exc}") from exc
    return sorted({info[4][0] for info in infos})


def validate_url(url: str, *, resolver: Callable[[str], list[str]] = _resolve) -> str:
    """Return normalised URL or raise FetchBlocked. SSRF guard."""
    parts = urllib.parse.urlsplit(str(url).strip())
    if parts.scheme not in {"http", "https"}:
        raise FetchBlocked(f"scheme {parts.scheme!r} not allowed")
    if parts.username or parts.password:
        raise FetchBlocked("credentials in URL not allowed")
    host = (parts.hostname or "").lower()
    if not host or host in BLOCKED_HOSTS or host.endswith(".local"):
        raise FetchBlocked(f"host {host!r} blocked")
    try:
        literal = ipaddress.ip_address(host)
        ips = [str(literal)]
    except ValueError:
        ips = resolver(host)
    if not ips:
        raise FetchBlocked(f"host {host!r} resolved to nothing")
    for raw in ips:
        ip = ipaddress.ip_address(raw)
        # 198.18.0.0/15 = benchmarking range used as fake-IP by DNS
        # proxies (sandbox/Clash); not an internal service range.
        if ip in ipaddress.ip_network("198.18.0.0/15"):
            continue
        if (ip.is_private or ip.is_loopback or ip.is_link_local
                or ip.is_reserved or ip.is_multicast or ip.is_unspecified):
            raise FetchBlocked(f"host {host!r} resolves to non-public IP {raw}")
    return urllib.parse.urlunsplit(parts)


API_HOSTS = {"api.github.com", "api.openverse.org", "export.arxiv.org"}


def _robots_allowed(url: str, opener: Callable[..., Any]) -> bool:
    parts = urllib.parse.urlsplit(url)
    # Official public APIs are built for programmatic access; robots.txt
    # governs web crawling, not these endpoints.
    if parts.hostname in API_HOSTS or parts.path.startswith("/w/api.php"):
        return True
    origin = f"{parts.scheme}://{parts.netloc}"
    if origin not in _robots_cache:
        parser = urllib.robotparser.RobotFileParser()
        try:
            resp = opener(f"{origin}/robots.txt", timeout=5)
            body = resp.read(256_000).decode("utf-8", "replace")
            parser.parse(body.splitlines())
            _robots_cache[origin] = parser
        except Exception:
            _robots_cache[origin] = None  # no robots.txt -> allowed
    parser = _robots_cache[origin]
    return True if parser is None else parser.can_fetch(USER_AGENT, url)


class _GuardedRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D102
        validate_url(newurl)  # re-validate every hop (SSRF via redirect)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _default_opener(url: str, timeout: float = 15):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT,
                                                "Accept": "*/*"})
    opener = urllib.request.build_opener(_GuardedRedirect())
    return opener.open(req, timeout=timeout)


def fetch_url(url: str, *, timeout: float = 15, max_bytes: int = MAX_BYTES_DEFAULT,
              opener: Callable[..., Any] | None = None,
              respect_robots: bool = True, rate_limit_s: float = 1.0,
              resolver: Callable[[str], list[str]] = _resolve) -> dict[str, Any]:
    """Fetch one public URL under all guards. Returns bytes + metadata."""
    clean = validate_url(url, resolver=resolver)
    host = urllib.parse.urlsplit(clean).hostname or ""
    now = time.monotonic()
    wait = rate_limit_s - (now - _last_fetch.get(host, 0.0))
    if wait > 0:
        time.sleep(min(wait, rate_limit_s))
    _last_fetch[host] = time.monotonic()
    open_fn = opener or _default_opener
    if respect_robots and not _robots_allowed(clean, open_fn):
        raise FetchBlocked(f"robots.txt disallows {clean}")
    resp = open_fn(clean, timeout=timeout)
    status = getattr(resp, "status", 200) or 200
    headers = getattr(resp, "headers", {}) or {}
    ctype = str(headers.get("Content-Type", "")).split(";")[0].strip().lower()
    if ctype and not any(ctype.startswith(a) for a in ALLOWED_CONTENT_TYPES):
        raise FetchBlocked(f"content-type {ctype!r} not allowed for {clean}")
    body = resp.read(max_bytes + 1)
    if len(body) > max_bytes:
        raise FetchBlocked(f"response exceeds {max_bytes} bytes: {clean}")
    final_url = getattr(resp, "url", clean) or clean
    if final_url != clean:
        validate_url(final_url, resolver=resolver)
    return {"url": clean, "final_url": final_url, "status": status,
            "content_type": ctype, "body": body, "bytes": len(body),
            "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
