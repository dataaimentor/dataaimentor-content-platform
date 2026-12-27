#!/usr/bin/env python3
"""Daily 3x top-post Stories for @dataaimentor (13:00/18:00/21:00 IST).

Picks next top recent (7d) Reel/carousel by insights, no repeat 7d,
renders 1080x1920 JPEG, publishes media_type=STORIES. No native
reshare/link sticker exists in Graph API; CTA drives to profile.
Secrets: META_IG_USER_ID, META_ACCESS_TOKEN (existing repo names).
"""
import argparse, json, os, re, sys, urllib.request, urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
SLOTS = {"13": "13:00", "18": "18:00", "21": "21:00"}
STATE = Path("data/story_state.json")
OUT = Path("output/stories")
GRAPH = "https://graph.facebook.com/v21.0"

def slot_for(now=None):
    now = now or datetime.now(IST)
    h = now.hour
    return "13" if h < 16 else "18" if h < 20 else "21"

def score(m):
    ins = m.get("_insights", {})
    return (ins.get("views", ins.get("reach", 0)) * 1.0 + ins.get("saved", 0) * 20
            + ins.get("shares", 0) * 25 + ins.get("profile_visits", 0) * 10
            + m.get("comments_count", 0) * 15 + m.get("like_count", 0) * 2)

def pick(media, state, today, slot="13"):
    hist = state.get("history", [])
    used7 = {e["media_id"] for e in hist
             if (today - datetime.fromisoformat(e["date"]).date()).days < 7}
    age = lambda m: (today - datetime.fromisoformat(m["timestamp"].replace("Z", "+00:00")).date()).days
    cands = [m for m in media if m["id"] not in used7 and age(m) <= 7]
    if cands:
        return max(cands, key=score)
    if slot != "13":
        return None  # slots 2-3: distinct eligible only (max 3, min 1/day)
    # First slot guarantees >=1/day: widen window, then repeat oldest-used.
    fresh = [m for m in media if m["id"] not in used7]
    if fresh:
        return max(fresh, key=score)
    if not media:
        return None
    last_used = {}
    for e in hist:
        last_used[e["media_id"]] = max(last_used.get(e["media_id"], ""), e["date"])
    return min(media, key=lambda m: (last_used.get(m["id"], "9999"), -score(m)))

def hook_keyword(caption=""):
    lines = [l.strip() for l in caption.splitlines() if l.strip()]
    hook = re.sub(r"[#@]\S+", "", lines[0])[:90] if lines else "Top post today"
    kw = re.search(r"[Cc]omment\s+([A-Z0-9]{3,})", caption)
    return hook.strip(" 📘🔗"), (kw.group(1) if kw else None)

def graph(path, token, params=None, post=False):
    params = dict(params or {}, access_token=token)
    url = f"{GRAPH}/{path}"
    data = urllib.parse.urlencode(params).encode() if post else None
    if not post:
        url += "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=60) as r:
        return json.load(r)

def fetch_media(uid, token):
    fields = "id,caption,media_type,media_product_type,permalink,timestamp,like_count,comments_count,media_url,thumbnail_url"
    media = graph(f"{uid}/media", token, {"fields": fields, "limit": 50}).get("data", [])
    for m in media:
        try:
            d = graph(f"{m['id']}/insights", token,
                      {"metric": "views,reach,saved,shares,profile_visits"}).get("data", [])
            m["_insights"] = {x["name"]: (x.get("values") or [{}])[0].get("value", 0) for x in d}
        except Exception:
            m["_insights"] = {}  # fallback likes/comments in score()
    return media

def render(m, dest):
    from PIL import Image, ImageDraw, ImageFont
    W, H = 1080, 1920
    img = Image.new("RGB", (W, H), (18, 16, 38)); d = ImageDraw.Draw(img)
    url = m.get("thumbnail_url") or m.get("media_url")
    if url:
        try:
            raw = urllib.request.urlopen(url, timeout=30).read()
            p = dest.with_suffix(".src.jpg"); p.write_bytes(raw)
            cover = Image.open(p).convert("RGB"); cover.thumbnail((920, 1150))
            img.paste(cover, ((W - cover.width)//2, 300)); p.unlink()
        except Exception:
            pass
    def font(sz):
        for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",):
            if Path(f).exists(): return ImageFont.truetype(f, sz)
        return ImageFont.load_default()
    hook, kw = hook_keyword(m.get("caption", ""))
    d.text((80, 110), "TOP POST TODAY", font=font(54), fill=(255, 201, 60))
    y = 1520
    for line in [hook[i:i+28] for i in range(0, len(hook), 28)][:3]:
        d.text((80, y), line, font=font(52), fill=(255, 255, 255)); y += 68
    cta = f"Comment {kw} on the post" if kw else "Tap profile to watch"
    d.rounded_rectangle([80, 1740, 1000, 1850], 40, fill=(255, 201, 60))
    d.text((120, 1770), cta[:34], font=font(48), fill=(18, 16, 38))
    dest.parent.mkdir(parents=True, exist_ok=True)
    img.save(dest, "JPEG", quality=90)
    return hook, kw

def load_state():
    return json.loads(STATE.read_text()) if STATE.exists() else {"history": [], "guards": {}}
def save_state(s):
    STATE.parent.mkdir(parents=True, exist_ok=True); STATE.write_text(json.dumps(s, indent=2))

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--slot", choices=SLOTS)
    ap.add_argument("--publish", action="store_true"); ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    now = datetime.now(IST); slot = a.slot or slot_for(now)
    key = f"{now.date()}:story:{slot}"; state = load_state()
    if key in state["guards"]:
        print(json.dumps({"status": "already_published", "key": key})); return
    uid, token = os.environ.get("META_IG_USER_ID"), os.environ.get("META_ACCESS_TOKEN")
    if not uid or not token:
        print("missing META_IG_USER_ID/META_ACCESS_TOKEN", file=sys.stderr); return 2
    if a.publish:
        pend = state.get("pending", {}).get(key)
        if not pend: print("no pending render for", key, file=sys.stderr); return 2
        raw = os.environ["RAW_BASE_URL"].rstrip("/") + "/" + pend["image"]
        c = graph(f"{uid}/media", token, {"media_type": "STORIES", "image_url": raw}, post=True)
        pub = graph(f"{uid}/media_publish", token, {"creation_id": c["id"]}, post=True)
        state["guards"][key] = pub.get("id")
        state["history"].append({"date": str(now.date()), "slot": slot, "media_id": pend["media_id"], "story_id": pub.get("id")})
        state["pending"].pop(key, None); save_state(state)
        print(json.dumps({"status": "published", "key": key, "story_id": pub.get("id")})); return
    m = pick(fetch_media(uid, token), state, now.date(), slot)
    if not m: print(json.dumps({"status": "no_candidate"})); return
    dest = OUT / f"{now.date()}-{slot}.jpg"
    hook, kw = render(m, dest)
    state.setdefault("pending", {})[key] = {"media_id": m["id"], "image": str(dest), "permalink": m.get("permalink"), "hook": hook, "keyword": kw, "score": score(m)}
    if not a.dry_run: save_state(state)
    print(json.dumps({"status": "rendered", "key": key, "media_id": m["id"], "image": str(dest)}))

if __name__ == "__main__":
    sys.exit(main() or 0)
