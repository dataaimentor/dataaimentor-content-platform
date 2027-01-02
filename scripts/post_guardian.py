"""Reel guardian (owner, 27 Dec 2026): "none of the reels should fail ... at any
cost, all the reels should upload to Instagram".

Runs after the evening slot. If Instagram shows no new reel since the slot,
it looks at today's run of the evening reel workflow:
  * still running            -> nothing yet (the next check looks again)
  * finished but no reel     -> starts the workflow once more (one retry a day)
  * the retry also failed    -> opens one GitHub issue with the run link
It never posts anything itself, so it cannot post a reel twice: a retry is the
normal workflow, which checks what it already published.

Env: META_ACCESS_TOKEN, META_IG_USER_ID, GITHUB_TOKEN, GITHUB_REPOSITORY.
Exit code is always 0 (warn, never block).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from content_platform.crosspost.graph import GRAPH, GraphError, request  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
WORKFLOW = "daily_song_reels.yml"
FALLBACK = "daily_ai_playbook.yml"
SLOT_IST = (19, 30)


def gh(method: str, path: str, data: dict | None = None) -> dict:
    url = f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/{path}"
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, method=method, headers={
        "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
    return json.loads(raw) if raw else {}


def reels_since(since: datetime) -> list[dict]:
    tok, ig = os.environ.get("META_ACCESS_TOKEN", ""), os.environ.get("META_IG_USER_ID", "")
    if not tok or not ig:
        raise RuntimeError("Meta secrets missing")
    q = urllib.parse.urlencode({"fields": "id,timestamp,media_product_type", "limit": 10, "access_token": tok})
    data = request("GET", f"{GRAPH}/{ig}/media?{q}").get("data", [])
    out = []
    for m in data:
        ts = datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
        if ts >= since and m.get("media_product_type") in ("REELS", None):
            out.append(m)
    return out


def decide(reels: list[dict], runs: list[dict]) -> tuple[str, str]:
    """-> (action, reason). action: ok | wait | retry | issue"""
    if reels:
        return "ok", f"{len(reels)} reel(s) on Instagram since the slot"
    if any(r.get("status") != "completed" for r in runs):
        return "wait", "today's reel run is still going"
    retries = [r for r in runs if r.get("event") == "workflow_dispatch"]
    if not runs:
        return "retry", "no reel run started today"
    if not retries:
        return "retry", f"today's run ended '{runs[0].get('conclusion')}' with no reel on Instagram"
    return "issue", "the retry also ended without a reel on Instagram"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    now = datetime.now(IST)
    slot = now.replace(hour=SLOT_IST[0], minute=SLOT_IST[1], second=0, microsecond=0)
    if now < slot:
        print("before today's slot; nothing to check"); return 0
    try:
        reels = reels_since(slot - timedelta(minutes=30))
        day0 = slot.replace(hour=0, minute=0).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        runs = gh("GET", f"actions/workflows/{WORKFLOW}/runs?created=%3E%3D{day0}&per_page=20").get("workflow_runs", [])
    except (GraphError, RuntimeError, OSError) as exc:
        print(f"::warning::guardian could not check ({exc})"); return 0
    action, reason = decide(reels, runs)
    print(f"guardian: {action}: {reason}")
    if a.dry_run or action in ("ok", "wait"):
        return 0
    try:
        if action == "retry":
            gh("POST", f"actions/workflows/{WORKFLOW}/dispatches", {"ref": "main"})
            print("guardian: started the evening reel workflow again")
        else:
            title = f"[guardian] evening reel missing on {now:%d %b %Y}"
            open_ = gh("GET", "issues?state=open&labels=guardian&per_page=20")
            if not any(i.get("title") == title for i in open_ if isinstance(i, dict)):
                body = (f"No reel reached Instagram after the {SLOT_IST[0]}:{SLOT_IST[1]:02d} IST slot, and one "
                        f"retry ran.\n\nRuns today:\n" + "\n".join(f"- {r.get('html_url')} ({r.get('conclusion')})"
                                                             for r in runs))
                gh("POST", "issues", {"title": title, "body": body, "labels": ["guardian"]})
                print("guardian: opened an issue")
            # Owner, 2 Jan 2027: a day must never go empty. Post a stock reel through
            # the AI businesses workflow, once a day; it picks an unposted stock post.
            fb = gh("GET", f"actions/workflows/{FALLBACK}/runs?created=%3E%3D{day0}&event=workflow_dispatch&per_page=5")
            if not fb.get("workflow_runs"):
                gh("POST", f"actions/workflows/{FALLBACK}/dispatches",
                   {"ref": "main", "inputs": {"publish": "true", "format": "reel"}})
                print("guardian: started the stock reel fallback")
    except OSError as exc:
        print(f"::warning::guardian step failed ({exc})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
