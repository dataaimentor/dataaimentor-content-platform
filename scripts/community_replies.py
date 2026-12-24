#!/usr/bin/env python3
"""Reply publicly to comments on our own Instagram posts (see auto_reply.py)."""
import json, os, sys
from pathlib import Path
sys.path.insert(0, "src")
from content_platform.community.auto_reply import AutoReplier
from content_platform import trap_series

token, ig = os.getenv("META_ACCESS_TOKEN", ""), os.getenv("META_IG_USER_ID", "")
if not (token and ig):
    print("META_ACCESS_TOKEN / META_IG_USER_ID not set; nothing to do"); sys.exit(0)
reg = Path("data/lead_magnet/registry.json")
keywords = {e.get("keyword", "").upper() for e in
            (json.loads(reg.read_text()).get("entries", []) if reg.exists() else [])} - {""}
try:
    import json as _j
    items = _j.loads(Path("data/registry/content_registry.json").read_text()).get("items", [])
    nxt = trap_series.next_trap(items)
    next_n = nxt["n"] if nxt else 8
except Exception:
    next_n = 2
send = os.getenv("COMMUNITY_REPLIES", "true").lower() != "false" and "--send" in sys.argv
r = AutoReplier(ig, token, Path("data/community/public_replies.json"), keywords, next_trap=next_n)
for row in r.run(send=send):
    print(row)
