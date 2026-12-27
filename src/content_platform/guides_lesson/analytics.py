"""Analytics closed loop: ingest Graph insights, kill failing formats.

Env: META_IG_USER_ID, META_ACCESS_TOKEN, META_LOGIN_FLOW, META_API_VERSION.
Token never logged/stored. Windsor not required (user 2026-12-24).
Graph has no per-Reel follows/profile_visits; follows stays None.
"""
from __future__ import annotations
import json, os, re, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from typing import Any, Callable

METRICS = ["views", "reach", "likes", "comments", "shares", "saved",
           "total_interactions", "ig_reels_avg_watch_time",
           "ig_reels_video_view_total_time", "reels_skip_rate"]
HOSTS = {"instagram_login": "https://graph.instagram.com",
         "facebook_login": "https://graph.facebook.com",
         "unified_login": "https://graph.facebook.com"}

def _get(url: str, token: str) -> dict:
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as exc:  # surface Graph error body, not bare 400
        body = exc.read().decode(errors="replace")[:300]
        raise RuntimeError(f"Graph HTTP {exc.code}: {body}") from exc

def fetch_insights(limit: int = 50, get: Callable[[str, str], dict] = _get,
                   env: dict | None = None) -> list[dict[str, Any]]:
    env = env if env is not None else os.environ
    uid, token = env.get("META_IG_USER_ID", ""), env.get("META_ACCESS_TOKEN", "")
    if not uid or not token:
        raise RuntimeError("META_IG_USER_ID/META_ACCESS_TOKEN not set; "
                           "analytics ingestion cannot run (loud, not silent)")
    base = f"{HOSTS.get(env.get('META_LOGIN_FLOW', 'unified_login'), HOSTS['unified_login'])}/{env.get('META_API_VERSION', 'v27.0')}"
    q = urllib.parse.urlencode({"fields": "id,caption,permalink,timestamp,media_type,media_product_type", "limit": limit})
    media = get(f"{base}/{uid}/media?{q}", token).get("data", [])
    out = []
    for m in media:
        if m.get("media_type") not in ("REELS", "VIDEO", None) and m.get("media_product_type") != "REELS":
            continue
        mq = urllib.parse.urlencode({"metric": ",".join(METRICS)})
        try:
            ins = get(f"{base}/{m['id']}/insights?{mq}", token).get("data", [])
        except Exception as exc:
            out.append({"media_id": m.get("id"), "permalink": m.get("permalink"),
                        "timestamp": m.get("timestamp"),
                        "insights_error": str(exc)[:200]})
            continue
        vals = {i["name"]: (i.get("values") or [{}])[0].get("value") for i in ins}
        out.append(normalize(m, vals))
    return out

def caption_hook(caption: str) -> str:
    """First non-empty caption line that isn't the PDF keyword CTA.

    24 Dec 2026: the old rule read line 2, which is blank in CTA-first
    captions, so 47 of 48 reels were tagged "statement" and the hook
    weights could never choose. Works for CTA-first and hook-first captions.
    """
    for line in (caption or "").splitlines():
        line = line.strip()
        if line and not line.startswith("📘 Comment"):
            return line
    return ""


def normalize(media: dict, vals: dict) -> dict[str, Any]:
    def num(k):
        v = vals.get(k)
        return float(v) if isinstance(v, (int, float)) else None
    skip = num("reels_skip_rate")
    if skip is not None and skip <= 1:
        skip *= 100
    cap = (media.get("caption") or "").strip()
    hook = caption_hook(cap)
    # Viral families first (27 Dec 2026): their hooks also contain digits
    # and stop/wrong, so generic rules would mis-tag them and the formula
    # weights would never populate. Caption hook is line 2 (keyword CTA
    # line 1); caption_hook() already skips the CTA line.
    hp = ("worst_advice" if re.search(r"worst|bad .*advice|advice is wrong", hook, re.I) else
          "stopped_habit" if re.search(r"stopped|quit|30 days|without this .*habit", hook, re.I) else
          "start_over" if re.search(r"start|restart|from zero|day 1|from scratch", hook, re.I) else
          "result_no_extra" if re.search(r"without|no extra|0 extra|same .*result", hook, re.I) else
          "question" if "?" in hook else
          "number" if re.search(r"\b\d+\b", hook) else
          "negative" if re.search(r"\b(stop|never|wrong|mistake|break)\b", hook, re.I) else
          "versus" if re.search(r"\bvs\.?\b|versus", hook, re.I) else "statement")
    return {"media_id": media.get("id"), "permalink": media.get("permalink"),
            "hook_pattern": hp, "format": "reel", "archetype": "reel",
            "timestamp": media.get("timestamp"), "views": num("views"),
            "reach": num("reach"), "likes": num("likes"),
            "comments": num("comments") or 0, "shares": num("shares"),
            "saves": num("saved"), "avg_watch_ms": num("ig_reels_avg_watch_time"),
            "watch_total_ms": num("ig_reels_video_view_total_time"),
            "total_interactions": num("total_interactions"),
            "skip_rate": skip, "follows": None, "profile_visits": None,
            "source": "meta_graph"}

def fetch_account_snapshot(get: Callable[[str, str], dict] = _get,
                           env: dict | None = None) -> dict[str, Any]:
    """Account follows/profile visits (Graph has no per-Reel values)."""
    from datetime import datetime, timezone
    env = env if env is not None else os.environ
    uid, token = env.get("META_IG_USER_ID", ""), env.get("META_ACCESS_TOKEN", "")
    if not uid or not token:
        raise RuntimeError("META_IG_USER_ID/META_ACCESS_TOKEN not set; "
                           "analytics ingestion cannot run (loud, not silent)")
    base = f"{HOSTS.get(env.get('META_LOGIN_FLOW', 'unified_login'), HOSTS['unified_login'])}/{env.get('META_API_VERSION', 'v27.0')}"
    snap: dict[str, Any] = {"ts": datetime.now(timezone.utc).isoformat(),
                            "source": "meta_graph"}
    try:
        node = get(f"{base}/{uid}?fields=followers_count,media_count", token)
        snap["followers_count"] = node.get("followers_count")
        snap["media_count"] = node.get("media_count")
    except Exception as exc:
        snap["account_error"] = str(exc)[:200]
    # Separate calls: follower_count is invalid for <100-follower accounts
    # and profile_views needs metric_type=total_value on current Graph;
    # combined call 400s and loses both. Each metric fails independently.
    for metric, extra in (("profile_views", {"metric_type": "total_value"}),
                          ("follower_count", {})):
        try:
            q = urllib.parse.urlencode(
                {"metric": metric, "period": "day", **extra})
            for i in get(f"{base}/{uid}/insights?{q}", token).get("data", []):
                if isinstance(i.get("total_value"), dict):
                    snap[i["name"]] = i["total_value"].get("value")
                else:
                    vals = i.get("values") or []
                    snap[i["name"]] = vals[-1].get("value") if vals else None
        except Exception as exc:
            snap[f"{metric}_error"] = str(exc)[:200]
    if "profile_views" not in snap and "follower_count" not in snap:
        snap["account_insights_error"] = snap.get(
            "profile_views_error", "account insights unavailable")
    return snap

def merge_history(path: Path, fresh: list[dict], publish_tags: dict[str, dict],
                  account_snapshot: dict | None = None) -> list[dict]:
    doc = json.loads(path.read_text()) if path.exists() else {}
    old = doc.get("records", [])
    snapshots = doc.get("account_snapshots", [])
    by_id = {r["media_id"]: r for r in old if r.get("media_id")}
    for r in fresh:
        mid = r.get("media_id") or r.get("id")
        if not mid:
            continue
        merged = {**by_id.get(mid, {}), **r, "media_id": mid}
        merged.update(publish_tags.get(str(mid), {}))
        by_id[mid] = merged
    records = sorted(by_id.values(), key=lambda r: r.get("timestamp") or "")
    if account_snapshot:
        prev = snapshots[-1].get("followers_count") if snapshots else None
        cur = account_snapshot.get("followers_count")
        if isinstance(prev, (int, float)) and isinstance(cur, (int, float)):
            account_snapshot["follows_delta"] = cur - prev
        snapshots.append(account_snapshot)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": "2.0", "source": "meta_graph",
        "records": records, "account_snapshots": snapshots[-90:]}, indent=2))
    return records

def is_underperformer(r: dict) -> bool:
    if r.get("insights_error"):
        return False
    skip = r.get("skip_rate")
    if skip is not None and skip > 90:
        return True
    return (r.get("comments") or 0) == 0 and (r.get("views") or 0) >= 50 and (skip or 0) > 85

def killed(records: list[dict], key: str, streak: int = 3) -> set[str]:
    groups: dict[str, list[dict]] = {}
    for r in records:
        if r.get(key):
            groups.setdefault(str(r[key]), []).append(r)
    dead = set()
    for name, rows in groups.items():
        rows = sorted(rows, key=lambda r: r.get("timestamp") or "")
        if len(rows) >= streak and all(is_underperformer(r) for r in rows[-streak:]):
            dead.add(name)
    return dead

def pattern_weights(records: list[dict]) -> dict[str, float]:
    dead = killed(records, "hook_pattern")
    agg: dict[str, list[float]] = {}
    for r in records:
        p = r.get("hook_pattern")
        if not p or p in dead or r.get("insights_error"):
            continue
        views = max(r.get("views") or 1, 1)
        # hold: average watch time against a 30 s reel (FB/IG retention
        # showed people leaving by 4 s; watch time is the hold signal)
        hold = min((r.get("avg_watch_ms") or 0) / 30000, 1.0)
        # Judged on skip + comments + follows (27 Dec 2026), saves/shares
        # secondary. Graph has no per-Reel follows today (None -> 0); if a
        # record ever carries follows it outweighs a comment.
        score = ((100 - (r.get("skip_rate") or 90)) / 100
                 + hold
                 + 8 * (r.get("follows") or 0) / views * 100
                 + 5 * (r.get("comments") or 0) / views * 100
                 + 3 * (r.get("saves") or 0) / views * 100
                 + 3 * (r.get("shares") or 0) / views * 100)
        agg.setdefault(p, []).append(score)
    return {p: round(sum(v) / len(v), 4) for p, v in agg.items() if len(v) >= 2}

def archetype_scores(records: list[dict]) -> dict[str, float]:
    dead = killed(records, "archetype") | killed(records, "format")
    scores: dict[str, float] = {}
    for r in records:
        a = r.get("archetype") or r.get("format")
        if a and a not in dead and (r.get("views") or 0) > 0 and not r.get("insights_error"):
            scores[a] = scores.get(a, 0.0) + ((r.get("comments") or 0) + (r.get("saves") or 0)) / r["views"] * 1000
    return scores
