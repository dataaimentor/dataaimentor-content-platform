#!/usr/bin/env python3
"""Weekly competitor intel: Business Discovery -> brief -> channel.

Secrets: META_IG_USER_ID, META_ACCESS_TOKEN (instagram_basic +
instagram_manage_insights + pages_read_engagement, Facebook/Unified login).
Usage: python3 scripts/competitor_intel.py [--share] [--limit 25]
"""
import argparse, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from content_platform.competitor_intel import call_tool  # noqa: E402

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--share", action="store_true")
    ap.add_argument("--limit", type=int, default=25)
    ap.add_argument("--followers", type=int, default=None)
    a = ap.parse_args()
    tool = "share_competitor_brief" if a.share else "competitor_brief"
    out = call_tool(tool, {"limit": a.limit, "followers": a.followers})
    root = Path(__file__).resolve().parents[1]
    dest = root / "data/competitor_intel/latest.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(
        {k: out[k] for k in ("analyses", "errors", "own")}, indent=2))
    print(out["brief"])
    return 0 if out["analyses"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
