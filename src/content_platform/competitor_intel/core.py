"""Instagram own + competitor intelligence (free/open-source only).

Own analytics: Meta Graph insights (guides_lesson.analytics, primary).
Competitors: Meta Graph Business Discovery -- official, public professional
accounts only, via our own IG user id. No login scraping, no bypass.
Optional public fallbacks (Instaloader/gallery-dl/yt-dlp) are OFF by
default, detection-only here; see docs/COMPETITOR_INTEL.md for ToS limits.
Windsor rejected by user 2026-12-24; Apify/paid scrapers rejected.
"""
from __future__ import annotations
import json, os, re, shutil, statistics, time, urllib.parse, urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

WATCHLIST = ["thepromptshub", "datawithkrishna", "ultra.skills",
             "techinseconds_daily", "wdf_ai", "reach.ai_", "abhi_techhub",
             "githubprojects", "frontend_champs", "sanskarr.tiwari",
             "makstudiohq", "surya_kethepalli", "balasagar.webdesigner",
             "elevatedecodes"]
MEDIA_FIELDS = ("id,caption,permalink,timestamp,media_type,"
                "media_product_type,like_count,comments_count,view_count")
KEYWORD_RE = re.compile(r"comment\s+[\"'“]?([A-Za-z][A-Za-z0-9_]{1,20})", re.I)

def _get(url: str, token: str) -> dict:
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())

def fetch_business_discovery(username: str, limit: int = 25,
                             get: Callable[[str, str], dict] = _get,
                             env: dict | None = None) -> dict[str, Any]:
    """Public professional-account data via Business Discovery.

    Needs Facebook/Unified login (graph.facebook.com), NOT Instagram login.
    Permissions: instagram_basic, instagram_manage_insights,
    pages_read_engagement. Loud failure if secrets missing.
    """
    env = env if env is not None else os.environ
    uid, token = env.get("META_IG_USER_ID", ""), env.get("META_ACCESS_TOKEN", "")
    if not uid or not token:
        raise RuntimeError("META_IG_USER_ID/META_ACCESS_TOKEN not set; "
                           "competitor Business Discovery cannot run (loud)")
    if env.get("META_LOGIN_FLOW") == "instagram_login":
        raise RuntimeError("Business Discovery needs Facebook/Unified login "
                           "(graph.facebook.com), not Instagram login")
    ver = env.get("META_API_VERSION", "v27.0")
    fields = (f"business_discovery.username({username})"
              f"{{username,name,biography,website,followers_count,"
              f"follows_count,media_count,"
              f"media.limit({limit}){{{MEDIA_FIELDS}}}}}")
    url = (f"https://graph.facebook.com/{ver}/{uid}?"
           + urllib.parse.urlencode({"fields": fields}))
    data = get(url, token)
    bd = data.get("business_discovery")
    # Exact-handle guard: Business Discovery can resolve a renamed/nearby
    # account (e.g. sanskarr.tiwari -> sanskarr.ig, 1M followers). Never
    # brief a different account than the reference handle requested.
    got = (bd or {}).get("username", "")
    if bd and got.lower() != username.lower():
        raise RuntimeError(
            f"handle mismatch: requested @{username}, Business Discovery "
            f"returned @{got}; refusing wrong-account data (renamed?)")
    if not bd:
        raise RuntimeError(f"no business_discovery for @{username}: "
                           f"{str(data)[:200]} (personal/age-gated account?)")
    return normalize_account(bd, source="meta_business_discovery")

def hook_of(caption: str) -> str:
    first = (caption or "").strip().splitlines()[0] if (caption or "").strip() else ""
    return first[:140]

def hook_pattern(hook: str) -> str:
    h = hook.lower()
    if "?" in hook: return "question"
    if re.search(r"\b\d+\b", hook): return "number"
    if re.search(r"\b(stop|never|don't|dont|wrong|mistake|break)\b", h): return "negative"
    if re.search(r"\bvs\.?\b|versus", h): return "versus"
    if h.startswith(("how", "why")): return "how_why"
    return "statement"

def normalize_account(bd: dict, source: str = "mock") -> dict[str, Any]:
    posts = []
    for m in (bd.get("media") or {}).get("data", []):
        cap = m.get("caption") or ""
        kw = KEYWORD_RE.search(cap)
        fmt = ("reel" if m.get("media_product_type") == "REELS"
               or m.get("media_type") in ("VIDEO", "REELS")
               else "carousel" if m.get("media_type") == "CAROUSEL_ALBUM"
               else "image")
        posts.append({
            "id": m.get("id"), "permalink": m.get("permalink"),
            "timestamp": m.get("timestamp"), "format": fmt,
            "caption": cap, "hook": hook_of(cap),
            "hook_pattern": hook_pattern(hook_of(cap)),
            "keyword": kw.group(1).upper() if kw else None,
            "hashtags": len(re.findall(r"#\w+", cap)),
            "likes": m.get("like_count"), "comments": m.get("comments_count"),
            "views": m.get("view_count")})
    return {"username": bd.get("username"), "name": bd.get("name"),
            "biography": bd.get("biography"), "website": bd.get("website"),
            "followers": bd.get("followers_count"),
            "follows": bd.get("follows_count"),
            "media_count": bd.get("media_count"), "posts": posts,
            "source": source,
            "fetched_at": datetime.now(timezone.utc).isoformat()}

def _med(vals): 
    v = [x for x in vals if isinstance(x, (int, float))]
    return statistics.median(v) if v else None

def analyze_account(acct: dict) -> dict[str, Any]:
    posts, followers, media = acct["posts"], acct.get("followers"), acct.get("media_count")
    fpp = round(followers / media, 2) if followers and media else None
    stamps = sorted(p["timestamp"] for p in posts if p.get("timestamp"))
    cadence = None
    if len(stamps) >= 2:
        try:
            days = (datetime.fromisoformat(stamps[-1].replace("Z", "+00:00"))
                    - datetime.fromisoformat(stamps[0].replace("Z", "+00:00"))).days or 1
            cadence = round(len(stamps) / days * 7, 2)
        except ValueError:
            pass
    med_views = _med([p["views"] for p in posts])
    outliers = [p for p in posts if med_views and (p.get("views") or 0) >= 3 * med_views]
    patterns: dict[str, int] = {}
    formats: dict[str, int] = {}
    for p in posts:
        patterns[p["hook_pattern"]] = patterns.get(p["hook_pattern"], 0) + 1
        formats[p["format"]] = formats.get(p["format"], 0) + 1
    kw_posts = [p for p in posts if p.get("keyword")]
    return {
        "username": acct["username"], "followers": followers,
        "media_count": media, "followers_per_post": fpp,
        # user flag: ~30 posts but 700+ followers
        "low_posts_high_followers": bool(followers and media
                                         and followers >= 700 and media <= 60),
        "efficiency_outlier": bool(fpp and fpp >= 20),
        "posts_sampled": len(posts), "cadence_per_week": cadence,
        "median_views": med_views,
        "median_likes": _med([p["likes"] for p in posts]),
        "median_comments": _med([p["comments"] for p in posts]),
        "engagement_rate_pct": (round(((_med([p["likes"] for p in posts]) or 0)
                                      + (_med([p["comments"] for p in posts]) or 0))
                                / followers * 100, 3) if followers else None),
        "views_per_follower": (round(med_views / followers, 2)
                               if med_views and followers else None),
        "keyword_cta_rate": round(len(kw_posts) / len(posts), 2) if posts else 0,
        "keywords": sorted({p["keyword"] for p in kw_posts}),
        "hook_patterns": patterns, "formats": formats,
        "outlier_posts": [{"hook": p["hook"], "views": p["views"],
                           "comments": p["comments"], "keyword": p["keyword"],
                           "permalink": p["permalink"]} for p in outliers],
        "top_by_comments": sorted(
            ({"hook": p["hook"], "comments": p["comments"],
              "keyword": p["keyword"], "permalink": p["permalink"]}
             for p in posts), key=lambda x: -(x["comments"] or 0))[:3],
        "source": acct.get("source"), "fetched_at": acct.get("fetched_at")}

def own_summary(records: list[dict], followers: int | None = None) -> dict:
    ok = [r for r in records if not r.get("insights_error")]
    return {"records": len(ok), "followers": followers,
            "median_views": _med([r.get("views") for r in ok]),
            "median_skip_rate": _med([r.get("skip_rate") for r in ok]),
            "median_comments": _med([r.get("comments") for r in ok]),
            "median_saves": _med([r.get("saves") for r in ok]),
            "median_shares": _med([r.get("shares") for r in ok])}

def build_brief(analyses: list[dict], own: dict | None = None) -> str:
    lines = ["# Competitor intelligence brief",
             f"Generated {datetime.now(timezone.utc).isoformat()} "
             "source=Meta Business Discovery (public professional accounts)"]
    if own:
        lines.append(f"\nOWN @dataaimentor: followers={own.get('followers')} "
                     f"records={own['records']} median_views={own['median_views']} "
                     f"median_skip={own['median_skip_rate']} "
                     f"comments={own['median_comments']} saves={own['median_saves']}")
    for a in sorted(analyses, key=lambda x: -(x["followers_per_post"] or 0)):
        flag = " ⚠LOW-POSTS/HIGH-FOLLOWERS" if a["low_posts_high_followers"] else ""
        lines.append(
            f"\n@{a['username']}: followers={a['followers']} posts={a['media_count']} "
            f"followers/post={a['followers_per_post']}{flag} "
            f"cadence/wk={a['cadence_per_week']} median_views={a['median_views']} "
            f"views/follower={a['views_per_follower']} "
            f"engagement%={a['engagement_rate_pct']} "
            f"keyword_cta_rate={a['keyword_cta_rate']} keywords={a['keywords']} "
            f"hooks={a['hook_patterns']} formats={a['formats']}")
        for t in a["top_by_comments"]:
            lines.append(f"  top-comments {t['comments']} kw={t['keyword']} "
                         f"hook={t['hook']!r} {t['permalink']}")
        for o in a["outlier_posts"]:
            lines.append(f"  OUTLIER views={o['views']} hook={o['hook']!r} {o['permalink']}")
    lines.append("\nStrategy tasks: @hook_agent copy winning hook patterns "
                 "(structure only, no verbatim); @scriptwriter keyword-CTA "
                 "topics from outlier posts; @visual_director format mix; "
                 "@analytics_feedback track followers/post vs own weekly.")
    return "\n".join(lines)

def share_to_channel(channel_path: Path, brief: str, analyses: list[dict]) -> dict:
    msg = {"id": f"competitor-intel-{datetime.now(timezone.utc):%Y%m%d%H%M%S}",
           "ts": datetime.now(timezone.utc).isoformat(),
           "author": "analytics_feedback", "type": "strategy",
           "thread_id": "competitor-intel",
           "mentions": ["hook_agent", "scriptwriter", "visual_director",
                        "analytics_feedback", "topic_scout"],
           "text": "@hook_agent @scriptwriter @visual_director "
                   "@analytics_feedback @topic_scout\n" + brief[:3500]}
    channel_path.parent.mkdir(parents=True, exist_ok=True)
    with channel_path.open("a") as f:
        f.write(json.dumps(msg) + "\n")
    return msg

def public_tool_status() -> dict[str, Any]:
    """Fallback scrapers: detection only, OFF unless explicitly enabled.
    No login, no bypass; anonymous IG access is heavily rate-limited and
    automated access may violate Instagram ToS -- Business Discovery first."""
    return {"enabled": os.environ.get("COMPETITOR_PUBLIC_FALLBACK") == "1",
            "instaloader": bool(shutil.which("instaloader")),
            "gallery-dl": bool(shutil.which("gallery-dl")),
            "yt-dlp": bool(shutil.which("yt-dlp")),
            "note": "free/open-source, single public posts only, "
                    "401/429 common on cloud IPs, never login-scrape"}

def fetch_watchlist(usernames: list[str] | None = None, limit: int = 25,
                    get: Callable = _get, env: dict | None = None,
                    sleep_s: float = 1.0) -> tuple[list[dict], list[dict]]:
    accounts, errors = [], []
    for i, u in enumerate(usernames or WATCHLIST):
        if i and sleep_s:
            time.sleep(sleep_s)  # rate-limit politeness
        try:
            accounts.append(fetch_business_discovery(u, limit, get, env))
        except Exception as exc:  # per-account, loud in brief
            errors.append({"username": u, "error": str(exc)[:300]})
    return accounts, errors
