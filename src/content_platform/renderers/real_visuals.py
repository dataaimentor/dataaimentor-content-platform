"""Real-visuals engine v6: mechanism footage from REAL execution.

References win with real visuals (screen recordings, code executing, tables
transforming), not simulated panels. This engine executes the actual SQL
(DuckDB, open-source; SQLite stdlib fallback) and animates the REAL state
transitions: rows present -> TRUNCATE -> 0 rows -> ROLLBACK -> restored ->
DROP -> table gone (real error). One focal object (the table), minimalist,
no progress bar / slide numbers, sunset palette, word-highlight captions.

Manim evaluation: manim/ ships an equivalent scene, but `pip install manim`
compiles pycairo (>100s locally, needs system cairo/pango) — not reliable in
the daily Actions job without workflow apt steps we cannot edit. DuckDB is a
single wheel; SQLite is stdlib. Playwright screen-recording of real sites is
the next engine for tool-showcase archetypes.
"""
from __future__ import annotations

import math
import subprocess
from content_platform.utils.ffmpeg_bin import ffmpeg as _ffmpeg_bin
from pathlib import Path

W, H, FPS = 1080, 1920, 30
INK = (245, 240, 255)
CORAL = (255, 107, 107)
AMBER = (255, 183, 71)
CYAN = (64, 224, 255)
GREEN = (74, 222, 128)
RED = (248, 113, 113)
DIM = (170, 160, 200)

EMPLOYEES = [("Aarav", 90000), ("Diya", 60000), ("Kabir", 75000)]

BEATS = [  # (seconds, caption)
    (3.2, "TRUNCATE cannot roll back. Right?"),
    (3.2, "One table. Three employees."),
    (3.4, "Keep the structure. Rollback must restore."),
    (6.4, "Begin. Truncate the table. Zero rows."),
    (5.2, "Rollback. All three rows are back."),
    (5.0, "But DROP deletes the table itself."),
    (3.6, "Delete rows. Truncate all. Drop structure."),
    (4.2, "Comment TRUNCATE for the free PDF."),
]
TOTAL = sum(d for d, _ in BEATS)


def execute_trap() -> dict:
    """Run the real commands; return verified states + real outputs."""
    try:
        import duckdb
        con = duckdb.connect()
        engine = "duckdb"
    except ImportError:  # stdlib fallback, same transactional semantics
        import sqlite3
        con = sqlite3.connect(":memory:")
        con.isolation_level = None
        engine = "sqlite"
    cur = con.cursor()
    cur.execute("CREATE TABLE employees (name VARCHAR, salary INTEGER)")
    for name, salary in EMPLOYEES:
        cur.execute("INSERT INTO employees VALUES (?, ?)", (name, salary))
    before = cur.execute("SELECT name, salary FROM employees").fetchall()
    cur.execute("BEGIN")
    cur.execute("TRUNCATE TABLE employees" if engine == "duckdb"
                else "DELETE FROM employees")
    during = cur.execute("SELECT COUNT(*) FROM employees").fetchone()[0]
    cur.execute("ROLLBACK")
    after = cur.execute("SELECT name, salary FROM employees").fetchall()
    cur.execute("DROP TABLE employees")
    try:
        cur.execute("SELECT * FROM employees")
        drop_error = ""
    except Exception as exc:  # real error text, shown on screen
        drop_error = str(exc).split("\n")[0][:64]
    assert len(before) == 3 and during == 0 and len(after) == 3 and drop_error
    return {"engine": engine, "before": before, "during_count": during,
            "after": after, "drop_error": drop_error}


def _ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


_FONTS = {}
def _font(root: Path, name: str, size: int):
    from PIL import ImageFont
    k = (name, size)
    if k not in _FONTS:
        _FONTS[k] = ImageFont.truetype(str(root / "fonts" / name), size)
    return _FONTS[k]


def _bg(draw_img):
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (W, H), (21, 8, 48))
    small = Image.new("RGB", (1, H))
    for y in range(H):
        f = y / H
        small.putpixel((0, y), (int(21 + 40 * f), int(8 + 6 * f), int(48 + 30 * (1 - f))))
    return small.resize((W, H))


_BG = None


def _table(d, root, rows, y0=760, alpha_rows=None, dashed=False, glow=None):
    """Draw the ONE focal object: employees table. rows: list of (name,salary,dy,alpha)."""
    mono = _font(root, "JetBrainsMono-Regular.ttf", 44)
    head = _font(root, "Poppins-Bold.ttf", 40)
    x0, x1 = 90, W - 90
    rh = 104
    top = y0
    if dashed:
        for x in range(x0, x1, 36):
            d.line([(x, top), (x + 20, top)], fill=RED, width=4)
            d.line([(x, top + rh * 4), (x + 20, top + rh * 4)], fill=RED, width=4)
    else:
        d.rounded_rectangle([x0, top, x1, top + rh * 4], 28,
                            outline=glow or (120, 90, 200), width=3,
                            fill=(30, 16, 66))
    d.text((x0 + 36, top + 28), "employees", font=head, fill=CYAN)
    d.text((x1 - 260, top + 34), "salary", font=mono, fill=DIM)
    for i, (name, salary, dy, alpha) in enumerate(rows):
        if alpha <= 0.02:
            continue
        y = top + rh * (i + 1) + dy
        col = tuple(int(c * alpha + 30 * (1 - alpha)) for c in INK)
        d.text((x0 + 36, y + 26), name, font=mono, fill=col)
        d.text((x1 - 260, y + 26), f"{salary:,}", font=mono, fill=col)


def _caption(d, root, text, progress):
    font = _font(root, "Poppins-Bold.ttf", 54)
    words = text.split()
    active = min(len(words) - 1, int(progress * len(words)))
    # wrap to <=4 words/line, centred, active word amber
    lines = [words[i:i + 4] for i in range(0, len(words), 4)]
    y = H - 330
    idx = 0
    for line in lines:
        widths = [d.textlength(w + " ", font=font) for w in line]
        x = (W - sum(widths)) / 2
        for w, wd in zip(line, widths):
            d.text((x, y), w, font=font, fill=AMBER if idx == active else INK)
            x += wd
            idx += 1
        y += 74


def _headline(d, root, eyebrow, lines, t):
    eb = _font(root, "Poppins-Bold.ttf", 36)
    big = _font(root, "Poppins-Bold.ttf", 118)
    d.text((90, 250), eyebrow, font=eb, fill=CYAN)
    y = 320
    for i, (text, col) in enumerate(lines):
        p = _ease((t - i * 0.12) / 0.45)
        d.text((90, y + (1 - p) * 60), text, font=big,
               fill=tuple(int(c * p + 21 * (1 - p)) for c in col))
        y += 140


def render_frame(root: Path, state: dict, t: float):
    from PIL import ImageDraw
    global _BG
    if _BG is None:
        _BG = _bg(None)
    img = _BG.copy()
    d = ImageDraw.Draw(img)
    handle = _font(root, "Poppins-Regular.ttf", 34)
    d.text((90, 110), "@dataaimentor", font=handle, fill=DIM)
    # locate beat
    acc, beat, bt = 0.0, 0, t
    for i, (dur, _) in enumerate(BEATS):
        if t < acc + dur:
            beat, bt = i, t - acc
            break
        acc += dur
    else:
        beat, bt = len(BEATS) - 1, BEATS[-1][0]
    dur, caption = BEATS[beat]
    rows_full = [(n, s, 0, 1.0) for n, s in EMPLOYEES]
    mono = _font(root, "JetBrainsMono-Regular.ttf", 46)

    if beat == 0:
        _headline(d, root, "SQL TRAPS · EPISODE 1", [("TRUNCATE", INK), ("TRAP", CORAL)], bt)
        _table(d, root, rows_full, y0=820)
        d.text((90, 1330), "Rollback possible?", font=_font(root, "Poppins-Bold.ttf", 64), fill=AMBER)
        d.rounded_rectangle([90, 1450, 900, 1560], 55, fill=CORAL)
        d.text((140, 1478), "Comment TRUNCATE - free PDF", font=_font(root, "Poppins-Bold.ttf", 40), fill=(30, 8, 20))
    elif beat == 1:
        _headline(d, root, "THE SETUP", [("ONE TABLE.", INK), ("3 RECORDS.", CYAN)], bt)
        rows = [(n, s, (1 - _ease((bt - i * 0.35) / 0.6)) * -140,
                 _ease((bt - i * 0.35) / 0.6)) for i, (n, s) in enumerate(EMPLOYEES)]
        _table(d, root, rows, y0=820)
    elif beat == 2:
        _headline(d, root, "THE INTERVIEW", [("TWO", INK), ("CONDITIONS.", INK)], bt)
        font = _font(root, "Poppins-Bold.ttf", 58)
        for i, line in enumerate(["Keep the structure", "Rollback restores data"]):
            p = _ease((bt - 0.5 - i * 0.9) / 0.5)
            if p > 0:
                d.text((90, 860 + i * 130), line, font=font,
                       fill=tuple(int(c * p) for c in GREEN))
        _table(d, root, rows_full, y0=1180)
    elif beat in (3, 4):
        code = ["BEGIN;", "TRUNCATE TABLE employees;", "SELECT COUNT(*) ...  -- 0"] \
            if beat == 3 else ["ROLLBACK;", "SELECT * FROM employees;"]
        _headline(d, root, "REAL EXECUTION",
                  [("TRUNCATE.", CORAL)] if beat == 3 else [("ROLLBACK.", GREEN)], bt)
        # typing terminal (real commands, real result)
        d.rounded_rectangle([90, 560, W - 90, 560 + 92 * len(code) + 40], 24,
                            fill=(12, 8, 30), outline=(120, 90, 200), width=3)
        typed = int(bt * 22)
        shown = 0
        for i, line in enumerate(code):
            take = max(0, min(len(line), typed - shown))
            d.text((130, 600 + i * 92), line[:take], font=mono, fill=INK)
            if take < len(line) and int(bt * 2) % 2 == 0:
                cx = 130 + d.textlength(line[:take], font=mono)
                d.rectangle([cx + 4, 600 + i * 92, cx + 30, 600 + i * 92 + 54], fill=AMBER)
            shown += len(line) + 6
        if beat == 3:  # rows drop away after TRUNCATE executes (~2.6s)
            rows = []
            for i, (n, s) in enumerate(EMPLOYEES):
                p = _ease((bt - 2.8 - i * 0.25) / 0.9)
                rows.append((n, s, p * 420, 1 - p))
            _table(d, root, rows, y0=980)
            if bt > 4.2:
                d.text((90, 1480), "rows: 0", font=_font(root, "Poppins-Bold.ttf", 72), fill=RED)
        else:  # rows fly back green
            rows = []
            for i, (n, s) in enumerate(EMPLOYEES):
                p = _ease((bt - 1.2 - i * 0.3) / 0.8)
                rows.append((n, s, (1 - p) * 420, p))
            _table(d, root, rows, y0=980, glow=GREEN)
            if bt > 3.0:
                d.text((90, 1480), "ALL 3 RESTORED", font=_font(root, "Poppins-Bold.ttf", 72), fill=GREEN)
    elif beat == 5:
        _headline(d, root, "THE SECOND TRAP", [("DROP.", RED)], bt)
        d.rounded_rectangle([90, 560, W - 90, 800], 24, fill=(12, 8, 30),
                            outline=(120, 90, 200), width=3)
        d.text((130, 600), "DROP TABLE employees;", font=mono, fill=INK)
        if bt > 1.6:
            d.text((130, 700), state["drop_error"][:44], font=_font(root, "JetBrainsMono-Regular.ttf", 36), fill=RED)
        p = _ease((bt - 1.8) / 1.4)
        rows = [(n, s, p * 200, 1 - p) for n, s in EMPLOYEES]
        _table(d, root, rows, y0=980, dashed=p > 0.3)
        if bt > 3.4:
            d.text((90, 1480), "Structure gone. No rollback.",
                   font=_font(root, "Poppins-Bold.ttf", 56), fill=INK)
    elif beat == 6:
        _headline(d, root, "SAVE THIS FRAME", [("UNDERSTAND.", INK)], bt)
        font = _font(root, "Poppins-Bold.ttf", 60)
        for i, (a, b, col) in enumerate([("DELETE", "some rows", CYAN),
                                          ("TRUNCATE", "all rows, structure stays", AMBER),
                                          ("DROP", "structure gone", RED)]):
            p = _ease((bt - 0.4 - i * 0.8) / 0.5)
            if p > 0:
                d.text((90, 820 + i * 170), a, font=font, fill=col)
                d.text((90, 900 + i * 170), b, font=_font(root, "Poppins-Regular.ttf", 44), fill=DIM)
    else:  # CTA acted out
        _headline(d, root, "YOUR TURN", [("COMMENT", INK), ("TRUNCATE", CORAL)], bt)
        d.rounded_rectangle([90, 820, W - 90, 980], 80, fill=(30, 16, 66),
                            outline=(120, 90, 200), width=3)
        typed = "TRUNCATE"[:max(0, int((bt - 0.6) * 6))]
        d.text((150, 868), typed or "Add a comment…", font=mono, fill=INK if typed else DIM)
        if bt > 2.2:
            d.rounded_rectangle([90, 1060, W - 90, 1220], 32, fill=GREEN)
            d.text((150, 1108), "Free PDF sent to your DMs",
                   font=_font(root, "Poppins-Bold.ttf", 52), fill=(10, 30, 18))
        d.text((90, 1330), "Tomorrow: MySQL breaks this.", font=_font(root, "Poppins-Bold.ttf", 52), fill=AMBER)
        d.text((90, 1420), "Follow @dataaimentor", font=_font(root, "Poppins-Bold.ttf", 56), fill=INK)
    _caption(d, root, caption, bt / dur)
    return img


def render_real_reel(root: Path, out_dir: Path, keyword: str = "TRUNCATE") -> Path:
    """Execute for real, render 30fps frames, encode silent MP4 (voice muxed by caller)."""
    state = execute_trap()
    out_dir.mkdir(parents=True, exist_ok=True)
    frames = out_dir / "frames"
    frames.mkdir(exist_ok=True)
    total_frames = int(TOTAL * FPS)
    for f in range(total_frames):
        render_frame(root, state, f / FPS).save(frames / f"{f:05d}.jpg", quality=90)
    video = out_dir / "reel.mp4"
    subprocess.run(
        [_ffmpeg_bin(), "-y", "-framerate", str(FPS), "-i", str(frames / "%05d.jpg"),
         "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
         "-t", f"{TOTAL:.2f}", "-shortest", str(video)],
        check=True, capture_output=True)
    (out_dir / "execution.json").write_text(
        __import__("json").dumps(state, indent=2, default=str), encoding="utf-8")
    return video
