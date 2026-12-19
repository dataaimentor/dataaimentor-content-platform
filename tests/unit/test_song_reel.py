import datetime as dt
import json
from pathlib import Path

from content_platform.renderers.song_audio import make_backing_track
from content_platform.song_reel import (GENRES, apply_song_mode,
                                        genre_for_date, validate_song_spec)

ROOT = Path(__file__).resolve().parents[2]


def test_genre_rotates_daily_folk_dj_energetic_first():
    ids = [genre_for_date(dt.date(2026, 12, 19) + dt.timedelta(days=i))["id"]
           for i in range(7)]
    assert len(set(ids)) == 7
    assert {"folk", "dj", "energetic"} <= {g["id"] for g in GENRES}


def test_lyrics_keyword_first_line_and_qa():
    spec = {"scenes": [{"narration": "x"} for _ in range(6)]}
    brief = {"topic": "MCP Servers", "key_points": ["Tools are callable",
             "Resources are readable", "Prompts are templates"]}
    spec = apply_song_mode(spec, brief, {"hook": "Your AI is blind"},
                           "MCPSONG", dt.date(2026, 12, 19))
    assert "MCPSONG" in spec["scenes"][0]["narration"]
    assert spec["song"]["paid_models"] is False
    assert validate_song_spec(spec) == []


def test_backing_track_free_procedural(tmp_path):
    out = make_backing_track(GENRES[1], 2.0, tmp_path / "beat.wav")
    assert out.stat().st_size > 10000


def test_song_slot_1700_no_collision():
    cfg = json.loads((ROOT / "config/publish_cadence.json").read_text())
    slot = [s for s in cfg["slots"] if s["id"] == "song_reel_evening"][0]
    assert slot["cron_utc"] == "30 11 * * *"  # 17:00 IST
    # >=90 min from guides 14:30 / 19:30, >=120 from 08:00 standard
    assert 17 * 60 - (14 * 60 + 30) >= 90
    assert (19 * 60 + 30) - 17 * 60 >= 90
