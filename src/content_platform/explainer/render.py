"""Simple explainer renderer (25 Dec 2026, owner's ask): a Data & AI idea
told with an everyday picture, with object animation every frame.

Studied before building (competitor snapshot + his reel references):
@elevatedecodes "TCP vs UDP: Explained" (62k views): calm object-led motion,
one object on stage, pill labels, hand-drawn notes. @ultra.skills: curiosity
question hook, hero object 60-90% of the width, something moves every
0.4-0.8 s. @makstudiohq "9 data modelling concepts, one picture each":
one picture per idea. Our own drawings and words, nothing copied.

Scene kinds: question, mess, sort, flow, versus, map, stat, recap.
Same 1 s poster / 1 s outro / safe zones / caption band as the lesson
renderer, so the same frame QA and publishing path apply.
"""
from __future__ import annotations

import json
import math
import random
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from content_platform.guides_lesson.contract import CANVAS, CAPTION_BAND, OUTRO_SECONDS, POSTER_SECONDS, SAFE
from content_platform.guides_lesson.renderer import _blend, _on_accent, _pal, draw_outro, draw_poster
from content_platform.utils.ffmpeg_bin import ffmpeg as _ffmpeg_bin

from .icons import sprite

W, H = CANVAS
FPS = 24
FONTS = Path(__file__).resolve().parents[3] / "fonts"
ITEM_COLOURS = [(255, 122, 89), (255, 196, 61), (45, 212, 191), (96, 165, 250),
                (167, 139, 250), (163, 230, 53), (244, 114, 182)]
GOOD, BAD, INK = (52, 211, 153), (248, 113, 113), (245, 247, 255)
PANEL_TOP, PANEL_BOT = 560, 1170


def _f(size: int, kind: str = "bold") -> ImageFont.FreeTypeFont:
    name = {"bold": "Poppins-Bold.ttf", "medium": "Poppins-Medium.ttf",
            "hand": "Caveat.ttf"}[kind]
    p = FONTS / name
    try:
        f = ImageFont.truetype(str(p), size)
        if kind == "hand":
            try:
                f.set_variation_by_axes([700])
            except Exception:  # noqa: BLE001 - static font
                pass
        return f
    except OSError:
        return ImageFont.load_default(size=size)  # type: ignore[arg-type]


def ease(t: float) -> float:
    t = min(max(t, 0.0), 1.0)
    return 1 - (1 - t) ** 3


def ease_io(t: float) -> float:
    t = min(max(t, 0.0), 1.0)
    return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


def _wrap(d, text, font, max_w):
    lines, cur = [], ""
    for w in text.split():
        t = f"{cur} {w}".strip()
        if d.textlength(t, font=font) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur); cur = w
    return lines + ([cur] if cur else [])


def _centre(d, text, y, font, fill):
    d.text(((W - d.textlength(text, font=font)) / 2, y), text, font=font, fill=fill)


def _pill(d, x, y, text, bg, font, centre=False):
    tw = d.textlength(text, font=font)
    pw, ph = tw + 56, font.size + 34
    if centre:
        x = (W - pw) / 2
    d.rounded_rectangle([x, y, x + pw, y + ph], radius=ph / 2, fill=bg)
    d.text((x + 28, y + 12), text, font=font, fill=_on_accent(bg))
    return pw


def _paste(img, name, cx, cy, s, colour, angle=0.0, alpha=1.0):
    sp = sprite(name, int(s), colour, angle)
    if alpha < 1:
        a = sp.split()[3].point(lambda v: int(v * alpha))
        sp.putalpha(a)
    img.paste(sp, (int(cx - sp.width / 2), int(cy - sp.height / 2)), sp)


def _arrow(d, a, b, colour, width=8, p=1.0):
    (x0, y0), (x1, y1) = a, b
    xe, ye = x0 + (x1 - x0) * p, y0 + (y1 - y0) * p
    d.line([(x0, y0), (xe, ye)], fill=colour, width=width)
    if p > 0.9:
        ang = math.atan2(ye - y0, xe - x0)
        for s in (-0.5, 0.5):
            d.line([(xe, ye), (xe - 30 * math.cos(ang + s), ye - 30 * math.sin(ang + s))], fill=colour, width=width)


def _items(v: dict, seed: str):
    """Deterministic item set: icon, colour group, size, messy pose."""
    rnd = random.Random(seed)
    n = int(v.get("count", 15))
    groups = int(v.get("groups", 3))
    icons = v.get("icons") or [v.get("icon", "book")]
    out = []
    for i in range(n):
        g = i % groups
        out.append({"icon": icons[g % len(icons)], "g": g, "size": rnd.choice([0.8, 1.0, 1.2]),
                    "mx": rnd.uniform(140, W - 140), "my": rnd.uniform(PANEL_TOP + 90, PANEL_BOT - 90),
                    "ma": rnd.uniform(-60, 60), "ph": rnd.uniform(0, 6.28)})
    return out


def _sorted_pos(items, left=330, right=W - 130):
    """Grid: one shelf per group, sorted by size inside the shelf; the
    left column (x < left) is kept for the shelf labels."""
    groups = sorted({it["g"] for it in items})
    shelf_h = (PANEL_BOT - PANEL_TOP - 60) / max(len(groups), 1)
    pos = {}
    for gi, g in enumerate(groups):
        row = sorted([i for i, it in enumerate(items) if it["g"] == g], key=lambda i: -items[i]["size"])
        gap = min(130, (right - left) / max(len(row), 1))
        x = left + gap / 2
        y = PANEL_TOP + 30 + shelf_h * (gi + 0.5)
        for k, i in enumerate(row):
            pos[i] = (x + k * gap, y)
    return pos, shelf_h


def draw_scene(spec, scene, t: float, idx: int) -> Image.Image:
    pal = _pal(spec)
    bg = pal["bg"]
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img, "RGBA")
    # soft glow behind the stage + drifting dots (motion every frame, decorative)
    for k in range(8):
        r = 560 - k * 50
        d.ellipse([W / 2 - r, 860 - r, W / 2 + r, 860 + r], fill=pal["accent"] + (5,))
    rnd = random.Random(f"{spec.keyword}{idx}")
    for k in range(18):
        x = (rnd.uniform(0, W) + 30 * t * (1 + k % 3)) % W
        y = rnd.uniform(SAFE["top"] + 120, CAPTION_BAND[0] - 40)
        rr = 3 + k % 4
        d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=INK + (30,))
    x0, x1 = SAFE["left"], W - SAFE["right"]
    d.text((x0, SAFE["top"] + 18), "@dataaimentor", font=_f(34, "medium"), fill=pal["muted"])
    pf = _f(30)
    pill = f"Comment {spec.keyword}"
    pw = d.textlength(pill, font=pf) + 48
    d.rounded_rectangle([x1 - pw, SAFE["top"] + 8, x1, SAFE["top"] + 64], radius=28, fill=pal["accent"])
    d.text((x1 - pw + 24, SAFE["top"] + 14), pill, font=pf, fill=_on_accent(pal["accent"]))
    # headline
    rise = int(40 * (1 - ease(t * 2.4)))
    hf = _f(80 if idx == 0 else 68)
    lines = _wrap(d, scene.headline, hf, x1 - x0)
    if len(lines) > 2:
        hf = _f(58); lines = _wrap(d, scene.headline, hf, x1 - x0)
    y = 320 + rise
    for ln in lines[:3]:
        _centre(d, ln, y, hf, pal["ink"]); y += int(hf.size * 1.18)
    if scene.body:
        _centre(d, scene.body, y + 6, _f(40, "medium"), pal["muted"])
    v = getattr(scene, "visual", {}) or {}
    KINDS[scene.type](img, d, v, t, pal, spec, idx)
    # caption band: the words being said now
    words = scene.narration.split()
    chunk = max(1, math.ceil(len(words) / 3))
    part = min(2, int(t * 3))
    cap = " ".join(words[part * chunk:(part + 1) * chunk])
    cf = _f(44)
    cl = _wrap(d, cap, cf, x1 - x0 - 80)[:2]
    d.rounded_rectangle([x0, CAPTION_BAND[0], x1 - 90, CAPTION_BAND[0] + 44 + 58 * len(cl)], radius=28,
                        fill=(0, 0, 0, 190))
    cy = CAPTION_BAND[0] + 22
    for ln in cl:
        d.text((x0 + 36, cy), ln, font=cf, fill=INK); cy += 58
    return img


# ---- scene kinds ----------------------------------------------------------

def k_question(img, d, v, t, pal, spec, idx):
    cx, cy = W / 2, (PANEL_TOP + PANEL_BOT) / 2 + 30
    bob = 16 * math.sin(t * 6.28 * 1.4)
    s = 330 * (0.85 + 0.15 * ease(t * 3))
    d.ellipse([cx - 260, cy - 260 + bob / 2, cx + 260, cy + 260 + bob / 2], fill=pal["panel"])
    _paste(img, v.get("icon", "book"), cx, cy + bob, s, ITEM_COLOURS[v.get("colour", 0) % 7], angle=6 * math.sin(t * 5))
    hf = _f(150, "hand")
    for k, (qx, qy) in enumerate([(cx - 330, cy - 170), (cx + 300, cy - 230), (cx + 330, cy + 120)]):
        p = ease(t * 3 - k * 0.35)
        if p > 0:
            d.text((qx, qy - 30 * (1 - p)), "?", font=hf, fill=pal["accent"] + (int(255 * p),))


def k_mess(img, d, v, t, pal, spec, idx):
    items = _items(v, spec.keyword)
    d.rounded_rectangle([x := 80, PANEL_TOP, W - 80, PANEL_BOT], radius=40, fill=pal["panel"])
    for i, it in enumerate(items):
        wob = 10 * math.sin(t * 9 + it["ph"])
        _paste(img, it["icon"], it["mx"] + wob, it["my"] + wob / 2, 120 * it["size"],
               ITEM_COLOURS[it["g"] % 7], angle=it["ma"] + wob)
    if v.get("badge"):
        p = ease(t * 2 - 0.5)
        if p > 0:
            _pill(d, 0, PANEL_BOT - 60 + 40 * (1 - p), v["badge"], BAD, _f(42), centre=True)
    if v.get("note"):
        d.text((x + 40, PANEL_TOP + 20), v["note"], font=_f(70, "hand"), fill=pal["accent"])


def k_sort(img, d, v, t, pal, spec, idx):
    items = _items(v, spec.keyword)
    pos, shelf_h = _sorted_pos(items)
    d.rounded_rectangle([80, PANEL_TOP, W - 80, PANEL_BOT], radius=40, fill=pal["panel"])
    labels = v.get("labels") or []
    groups = sorted({it["g"] for it in items})
    for gi, g in enumerate(groups):
        sy = PANEL_TOP + 30 + shelf_h * (gi + 1) - 14
        d.rounded_rectangle([120, sy, W - 120, sy + 12], radius=6, fill=_blend(pal["panel"], pal["ink"], 0.35))
        if gi < len(labels):
            lf = _f(34)
            for j, ln in enumerate(_wrap(d, labels[gi], lf, 190)[:2]):
                d.text((120, sy - shelf_h / 2 - 30 + j * 42), ln, font=lf, fill=ITEM_COLOURS[g % 7])
    pick = int(v.get("pick", 0)) % len(items)
    for i, it in enumerate(items):
        p = ease_io(t * 1.6 - (i % 5) * 0.06)
        tx, ty = pos[i]
        x = it["mx"] + (tx - it["mx"]) * p
        y = it["my"] + (ty - it["my"]) * p
        a = it["ma"] * (1 - p)
        lift = 0.0
        if i == pick and t > 0.65:
            lift = 70 * ease((t - 0.65) * 4)
            d.ellipse([x - 90, y - lift - 90, x + 90, y - lift + 90], fill=GOOD + (60,))
        _paste(img, it["icon"], x, y - lift, min(104 * it["size"], shelf_h * 0.78),
               ITEM_COLOURS[it["g"] % 7], angle=a)
    if v.get("badge") and t > 0.7:
        p = ease((t - 0.7) * 4)
        _pill(d, 0, PANEL_BOT - 40 + 30 * (1 - p), v["badge"], GOOD, _f(42), centre=True)


def k_flow(img, d, v, t, pal, spec, idx):
    stations = v.get("stations", [])[:4]
    icons = v.get("icons", ["fruit"] * (len(stations) + 1))
    n = len(stations)
    belt_y = (PANEL_TOP + PANEL_BOT) / 2 + 120
    d.rounded_rectangle([60, belt_y + 70, W - 60, belt_y + 100], radius=15, fill=_blend(pal["panel"], pal["ink"], 0.3))
    for k in range(14):  # moving belt marks
        bx = 60 + ((k * 80 + t * 240) % (W - 120))
        d.line([(bx, belt_y + 74), (bx + 24, belt_y + 96)], fill=pal["bg"], width=5)
    xs = [W * (k + 1) / (n + 1) for k in range(n)]
    for k, (sx, label) in enumerate(zip(xs, stations)):
        p = ease(t * 3 - k * 0.3)
        d.rounded_rectangle([sx - 120, PANEL_TOP + 20 + 40 * (1 - p), sx + 120, PANEL_TOP + 230 + 40 * (1 - p)],
                            radius=30, fill=ITEM_COLOURS[(k + 2) % 7] + (int(230 * p),))
        lf = _f(34)
        for j, ln in enumerate(_wrap(d, label, lf, 210)[:2]):
            tw = d.textlength(ln, font=lf)
            d.text((sx - tw / 2, PANEL_TOP + 80 + j * 44 + 40 * (1 - p)), ln, font=lf, fill=(15, 15, 25, int(255 * p)))
        d.line([(sx, PANEL_TOP + 240), (sx, belt_y - 20)], fill=pal["muted"] + (90,), width=4)
    for j in range(3):  # three items travel, changing at each station
        u = (t * 1.1 + j / 3) % 1.0
        x = 40 + u * (W - 80)
        stage = sum(1 for sx in xs if x > sx)
        name = icons[min(stage, len(icons) - 1)]
        _paste(img, name, x, belt_y - 10, 150, ITEM_COLOURS[(stage + 1) % 7],
               angle=6 * math.sin(t * 12 + j))


def k_versus(img, d, v, t, pal, spec, idx):
    left, right = v.get("left", {}), v.get("right", {})
    for side, data, col, delay in ((0, left, BAD, 0.0), (1, right, GOOD, 0.35)):
        p = ease(t * 2.4 - delay * 2)
        if p <= 0:
            continue
        px0 = 70 if side == 0 else W / 2 + 15
        px1 = W / 2 - 15 if side == 0 else W - 70
        off = 60 * (1 - p) * (-1 if side == 0 else 1)
        d.rounded_rectangle([px0 + off, PANEL_TOP, px1 + off, PANEL_BOT], radius=36,
                            fill=_blend(pal["panel"], col, 0.12), outline=col, width=4)
        # drawn cross / tick badge (the fonts have no such glyphs)
        bx, by = px0 + off + 50, PANEL_TOP + 52
        d.ellipse([bx - 24, by - 24, bx + 24, by + 24], fill=col)
        if side == 0:
            d.line([(bx - 10, by - 10), (bx + 10, by + 10)], fill=(20, 20, 30), width=6)
            d.line([(bx - 10, by + 10), (bx + 10, by - 10)], fill=(20, 20, 30), width=6)
        else:
            d.line([(bx - 11, by + 1), (bx - 3, by + 10), (bx + 12, by - 9)], fill=(20, 20, 30), width=6)
        tf = _f(36)
        lines = _wrap(d, data.get("label", ""), tf, px1 - px0 - 110)[:2]
        for j, ln in enumerate(lines):
            d.text((px0 + off + 88, PANEL_TOP + 30 + j * 46), ln, font=tf, fill=col)
        icon, cnt = data.get("icon", "box"), int(data.get("count", 1))
        cxm = (px0 + px1) / 2 + off
        for k in range(cnt):
            gx = cxm + (k % 3 - (min(cnt, 3) - 1) / 2) * 120
            gy = (PANEL_TOP + PANEL_BOT) / 2 + 20 + (k // 3 - (cnt - 1) // 3 / 2) * 130
            jit = (8 * math.sin(t * 10 + k)) if side == 0 and data.get("shake") else 0
            _paste(img, icon, gx + jit, gy, 140 if cnt > 1 else 240, ITEM_COLOURS[(k + side * 2) % 7],
                   angle=(15 * math.sin(k * 2.1)) if side == 0 and data.get("shake") else 0)
        if data.get("note"):
            nf = _f(36, "medium")
            for j, ln in enumerate(_wrap(d, data["note"], nf, px1 - px0 - 50)[:2]):
                d.text((px0 + off + 28, PANEL_BOT - 110 + j * 46), ln, font=nf, fill=pal["ink"])


def k_map(img, d, v, t, pal, spec, idx):
    pairs = v.get("pairs", [])[:4]
    n = max(len(pairs), 1)
    row_h = (PANEL_BOT - PANEL_TOP) / n
    lf, rf = _f(36, "medium"), _f(38)
    for k, (a, b, *rest) in enumerate(pairs):
        p = ease(t * 2.2 - k * 0.3)
        if p <= 0:
            continue
        y = PANEL_TOP + row_h * (k + 0.5)
        icon = rest[0] if rest else None
        d.rounded_rectangle([70, y - 62, 470, y + 62], radius=30, fill=pal["panel"])
        tx = 100
        if icon:
            _paste(img, icon, 130, y, 86, ITEM_COLOURS[k % 7]); tx = 185
        for j, ln in enumerate(_wrap(d, a, lf, 470 - tx - 20)[:2]):
            d.text((tx, y - 26 * (len(_wrap(d, a, lf, 470 - tx - 20)[:2])) + j * 50 + 4), ln, font=lf, fill=pal["ink"])
        _arrow(d, (490, y), (600, y), pal["accent"], p=min(1.0, p * 1.4))
        if p > 0.6:
            q = ease((p - 0.6) * 2.5)
            d.rounded_rectangle([620 + 30 * (1 - q), y - 62, W - 70, y + 62], radius=30, fill=ITEM_COLOURS[k % 7])
            for j, ln in enumerate(_wrap(d, b, rf, W - 70 - 660)[:2]):
                d.text((650 + 30 * (1 - q), y - 26 * len(_wrap(d, b, rf, W - 730)[:2]) + j * 50 + 4), ln,
                       font=rf, fill=(15, 15, 25))


def k_stat(img, d, v, t, pal, spec, idx):
    raw = str(v.get("value", "10x"))
    num = "".join(ch for ch in raw if ch.isdigit() or ch == ".")
    shown = raw
    if num:
        val = float(num) * ease(t * 1.8)
        shown = raw.replace(num, f"{val:.0f}" if "." not in num else f"{val:.1f}", 1)
    f = _f(260)
    _centre(d, shown, PANEL_TOP + 70, f, pal["accent"])
    lf = _f(48, "medium")
    for j, ln in enumerate(_wrap(d, v.get("label", ""), lf, W - 200)[:2]):
        _centre(d, ln, PANEL_TOP + 400 + j * 62, lf, pal["ink"])
    bw = (W - 240) * ease(t * 1.5)
    d.rounded_rectangle([120, PANEL_BOT - 70, 120 + bw, PANEL_BOT - 40], radius=15, fill=GOOD)


def k_recap(img, d, v, t, pal, spec, idx):
    p = ease(t * 2)
    d.rounded_rectangle([80, PANEL_TOP + 40 * (1 - p), W - 80, PANEL_TOP + 330 + 40 * (1 - p)], radius=40,
                        fill=pal["accent"])
    rf = _f(54)
    lines = _wrap(d, v.get("rule", ""), rf, W - 260)[:3]
    y = PANEL_TOP + (330 - len(lines) * 68) / 2 + 40 * (1 - p)
    for ln in lines:
        _centre(d, ln, y, rf, _on_accent(pal["accent"])); y += 68
    icons = v.get("icons", ["star"])
    for k, name in enumerate(icons[:4]):
        q = ease(t * 2.5 - 0.4 - k * 0.15)
        if q > 0:
            x = W / 2 + (k - (len(icons[:4]) - 1) / 2) * 200
            _paste(img, name, x, PANEL_TOP + 470 + 20 * math.sin(t * 6 + k), 130 * q, ITEM_COLOURS[k % 7])


KINDS = {"question": k_question, "mess": k_mess, "sort": k_sort, "flow": k_flow,
         "versus": k_versus, "map": k_map, "stat": k_stat, "recap": k_recap}


def render(spec, out_dir: Path, audio_path: Path, scene_seconds: float = 5.0, poster_path=None) -> dict:
    from .spec import validate
    blockers = validate(spec)
    if blockers:
        raise ValueError("explainer blockers: " + "; ".join(blockers))
    if not audio_path.exists() or audio_path.stat().st_size < 10_000:
        raise FileNotFoundError(f"voice audio missing/small: {audio_path} (fail-closed)")
    out_dir.mkdir(parents=True, exist_ok=True)
    frames = out_dir / "frames"; frames.mkdir(exist_ok=True)
    total = 0

    def emit(im):
        nonlocal total
        im.save(frames / f"{total:05d}.jpg", quality=88); total += 1
    poster_img = None
    if poster_path and Path(poster_path).exists():
        with Image.open(poster_path) as p:
            poster_img = p.convert("RGB").resize((W, H))
    for f in range(int(POSTER_SECONDS * FPS)):
        emit(poster_img.copy() if poster_img is not None else draw_poster(spec, f / FPS))
    for idx, scene in enumerate(spec.scenes):
        n = int(scene_seconds * FPS)
        for f in range(n):
            emit(draw_scene(spec, scene, f / max(n - 1, 1), idx))
    for f in range(int(OUTRO_SECONDS * FPS)):
        emit(draw_outro(spec, f / FPS))
    cover = out_dir / "cover.jpg"
    (poster_img if poster_img is not None else draw_poster(spec, 0.25)).save(cover, quality=92)
    video = out_dir / "reel.mp4"
    cmd = [_ffmpeg_bin(), "-y", "-framerate", str(FPS), "-i", str(frames / "%05d.jpg"), "-i", str(audio_path),
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "aac", "-shortest",
           "-movflags", "+faststart", str(video)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not video.exists():
        raise RuntimeError(f"ffmpeg failed: {r.stderr[-800:]}")
    meta = {"renderer": spec.renderer, "cover": str(cover), "video": str(video), "thumb_offset_ms": 250,
            "share_to_feed": True, "poster_seconds": POSTER_SECONDS, "outro_seconds": OUTRO_SECONDS,
            "poster_source": "poster_maker_critic" if poster_img is not None else "renderer_default",
            "duration_seconds": POSTER_SECONDS + OUTRO_SECONDS + scene_seconds * len(spec.scenes),
            **spec.tags()}
    (out_dir / "render_meta.json").write_text(json.dumps(meta, indent=2))
    return meta
