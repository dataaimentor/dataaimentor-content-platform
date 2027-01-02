#!/usr/bin/env python3
"""Publish the next ready book on Gumroad (one per run).

Reads data/book_releases/schedule.json. A book is ready when it has a Gumroad
product_id and its PDF is attached (pdf_attached true in the queue, or Gumroad
reports file info for it). Books already live on Gumroad are marked released
without another call. Nothing is ever published without a file attached.

Needs GUMROAD_ACCESS_TOKEN. --dry-run prints what it would do.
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

ROOT = Path(__file__).resolve().parents[1]
QUEUE = ROOT / "data" / "book_releases" / "schedule.json"
LOG = ROOT / "data" / "book_releases" / "log.md"
API = "https://api.gumroad.com/v2/products/"
IST = timezone(timedelta(hours=5, minutes=30))


def call(method: str, product_id: str, suffix: str = "") -> dict:
    token = os.environ["GUMROAD_ACCESS_TOKEN"]
    url = API + urllib.parse.quote(product_id, safe="") + suffix
    data = None
    if method == "GET":
        url += "?" + urllib.parse.urlencode({"access_token": token})
    else:
        data = urllib.parse.urlencode({"access_token": token}).encode()
    req = urllib.request.Request(url, data=data, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")[:300]
        return {"success": False, "message": f"HTTP {e.code}: {body}"}


def has_file(product: dict) -> bool:
    info = product.get("file_info")
    return bool(info) or bool(product.get("files"))


def note(line: str) -> None:
    stamp = datetime.now(IST).strftime("%Y-%m-%d %H:%M IST")
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"- {stamp}: {line}\n")
    print(line, flush=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--count", type=int, default=1)
    a = ap.parse_args()
    q = json.loads(QUEUE.read_text())
    if not LOG.exists():
        LOG.write_text("# Book release log\n\n", encoding="utf-8")
    done = 0
    skipped = []
    for b in q["books"]:
        if done >= a.count:
            break
        if b.get("released") or not b.get("product_id"):
            if not b.get("product_id") and not b.get("released"):
                skipped.append(f"{b['title']} (no Gumroad draft yet)")
            continue
        got = call("GET", b["product_id"])
        p = got.get("product") or {}
        if not got.get("success"):
            skipped.append(f"{b['title']} (Gumroad: {got.get('message')})")
            continue
        if p.get("published"):
            b["released"] = datetime.now(IST).date().isoformat()
            note(f"{b['title']} was already live ({b['permalink']}); marked released")
            continue
        if not (b.get("pdf_attached") or has_file(p)):
            skipped.append(f"{b['title']} (PDF not attached yet)")
            continue
        if a.dry_run:
            print(f"Would publish {b['title']} https://dataaimentor.gumroad.com/l/{b['permalink']}")
            done += 1
            continue
        res = call("PUT", b["product_id"], "/enable")
        if res.get("success"):
            b["released"] = datetime.now(IST).date().isoformat()
            note(f"Published {b['title']} ₹{b['price_inr']} https://dataaimentor.gumroad.com/l/{b['permalink']}")
            done += 1
        else:
            skipped.append(f"{b['title']} (publish refused: {res.get('message')})")
    if not a.dry_run:
        QUEUE.write_text(json.dumps(q, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    left = [b["title"] for b in q["books"] if not b.get("released")]
    print(f"Published this run: {done}. Still queued: {len(left)}")
    for s in skipped:
        print(f"::warning::Skipped {s}" if os.environ.get("GITHUB_ACTIONS") else f"Skipped {s}")
    if done == 0 and left:
        # Tell the workflow to open a reminder issue.
        Path(os.environ.get("GITHUB_OUTPUT", "/dev/null")).open("a").write("stuck=true\n")
        Path("/tmp/book_release_skips.txt").write_text("\n".join(skipped) or "nothing ready", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
