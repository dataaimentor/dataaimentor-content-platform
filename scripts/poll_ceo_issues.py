#!/usr/bin/env python3
"""Poll GitHub Issues labelled ceo-directive into the agent channel.

Free/static-compatible CEO input: CEO opens an issue from the channel
page link (no hosted server/token needed); this poller (Actions cron or
local) appends it to data/agent_channel/channel.jsonl as author=ceo and
routes it through autonomy.ceo when available. Dedupe by issue number
recorded in meta.ceo_issue. Uses GITHUB_TOKEN env if present (Actions
provides it); public repo reads work unauthenticated, rate-limited.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

REPO = os.environ.get("GITHUB_REPOSITORY", "dataaimentor/dataaimentor-content-platform")
CHANNEL = Path(os.environ.get("AGENT_CHANNEL_PATH", "data/agent_channel/channel.jsonl"))


def fetch_issues() -> list[dict]:
    url = f"https://api.github.com/repos/{REPO}/issues?labels=ceo-directive&state=open&per_page=50"
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json"})
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 - fixed GitHub API host
        return [i for i in json.load(resp) if "pull_request" not in i]


def seen_numbers() -> set[int]:
    seen: set[int] = set()
    if CHANNEL.exists():
        for line in CHANNEL.read_text(encoding="utf-8").splitlines():
            try:
                meta = json.loads(line).get("meta") or {}
            except json.JSONDecodeError:
                continue
            if meta.get("ceo_issue"):
                seen.add(int(meta["ceo_issue"]))
    return seen


def main() -> int:
    seen = seen_numbers()
    added = 0
    CHANNEL.parent.mkdir(parents=True, exist_ok=True)
    with CHANNEL.open("a", encoding="utf-8") as fh:
        for issue in fetch_issues():
            num = int(issue["number"])
            if num in seen:
                continue
            body = (issue.get("body") or issue.get("title") or "").strip()
            msg = {
                "author": "ceo",
                "body": body,
                "due": None,
                "id": f"ceo-issue-{num}",
                "mentions": [w[1:] for w in body.split() if w.startswith("@")],
                "meta": {"ceo_issue": num, "source": "github_issue", "url": issue["html_url"]},
                "owner": None,
                "status": "posted",
                "thread_id": f"ceo-issue-{num}",
                "ts": issue.get("created_at") or datetime.now(timezone.utc).isoformat(),
                "type": "decision",
            }
            fh.write(json.dumps(msg) + "\n")
            added += 1
            # Route through autonomy CEO handling when importable.
            try:
                sys.path.insert(0, "src")
                from content_platform.autonomy import ceo as ceo_mod  # type: ignore

                handler = getattr(ceo_mod, "handle_ceo_message", None) or getattr(
                    ceo_mod, "route_directive", None
                )
                if handler:
                    handler(body, channel_path=str(CHANNEL))
            except Exception as exc:  # routing failure must not lose the message
                print(f"ceo routing deferred for issue #{num}: {exc}")
    print(f"ceo-directive issues added to channel: {added}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
