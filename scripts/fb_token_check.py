#!/usr/bin/env python3
"""Print what the Facebook Page token can do: validity, expiry, scopes and
which permissions are missing for publishing reels, reading comments and
private replies. Never prints the token."""
import json, os, sys
sys.path.insert(0, "src")
from content_platform.crosspost.graph import missing_scopes, token_report

token = os.getenv("FB_PAGE_ACCESS_TOKEN")
if not token:
    print("FB_PAGE_ACCESS_TOKEN not set"); sys.exit(0)
rep = token_report(token)
print(json.dumps(rep, indent=2))
miss = missing_scopes(rep)
for job, scopes in miss.items():
    print(f"::warning::Facebook {job} needs permission(s): {', '.join(scopes)}")
if rep.get("valid") is False:
    print("::warning::Facebook Page token is not valid (expired or revoked)")
