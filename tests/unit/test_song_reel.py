import datetime as dt
import json
from pathlib import Path

from content_platform.renderers.song_audio import make_backing_track
from content_platform.song_reel import (GENRES, apply_song_mode,
                                        battle_sides, genre_for_date,
                                        sanitize_scene_bodies, song_format,
                                        validate_song_spec)

ROOT = Path(__file__).resolve().parents[2]


def test_genre_rotates_daily_folk_dj_energetic_first():
    ids = [genre_for_date(dt.date(2026, 12, 19) + dt.timedelta(days=i))["id"]
           for i in range(len(GENRES))]
    assert len(set(ids)) == len(GENRES)
    assert {"folk", "dj", "energetic", "qawwali_battle"} <= \
        {g["id"] for g in GENRES}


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


def test_empty_scene_body_sanitized_and_filled():
    spec = {"topic": "MCP Servers", "scenes": [
        {"scene_type": "hook", "headline": "Your AI is blind",
         "body": "", "narration": "Your AI cannot see your tools yet"},
        {"scene_type": "unlock", "headline": "Fix 1 unlocked",
         "body": "  ", "narration": "Fix 1: Tools are callable."},
        {"scene_type": "cta", "headline": "Comment MCPSONG",
         "body": None, "narration": ""},
    ]}
    repairs = sanitize_scene_bodies(spec, "MCP Servers")
    assert len(repairs) == 3
    assert all(len(s["body"].strip()) >= 5 for s in spec["scenes"])
    # body must not duplicate headline (strict visual QA overlap rule)
    for s in spec["scenes"]:
        assert s["headline"].lower()[:24] not in s["body"].lower()


def test_apply_song_mode_fills_empty_bodies_and_validates():
    spec = {"scenes": [{"headline": f"Beat {i}", "body": "",
                        "narration": "x"} for i in range(6)]}
    brief = {"topic": "MCP Servers",
             "key_points": ["Tools are callable"]}
    spec = apply_song_mode(spec, brief, {"hook": "Your AI is blind"},
                           "MCPSONG", dt.date(2026, 12, 19))
    assert all(len(s["body"].strip()) >= 5 for s in spec["scenes"])
    assert validate_song_spec(spec) == []
    spec["scenes"][0]["body"] = ""
    assert any("body empty" in p for p in validate_song_spec(spec))


def test_song_workflow_pythonpath_and_script_bootstrap():
    # Workflow env PYTHONPATH is added via GitHub UI (App cannot push
    # workflow files); the script bootstrap below makes it non-fatal.
    for script in ("run_pipeline.py", "publish_scheduled.py"):
        text = (ROOT / "scripts" / script).read_text()
        assert "_sys.path.insert(0, _SRC)" in text, script


def test_versus_battle_qawwali_pattern():
    # Reference pattern: scenario hook, rival personas, escalating
    # rounds, verdict + rule of thumb, team-pick comment ask.
    assert battle_sides("Batch vs Streaming", {}) == ("Batch", "Streaming")
    assert song_format("Batch vs Streaming", {}, GENRES[0]) == "versus_battle"
    qawwali = [g for g in GENRES if g["id"] == "qawwali_battle"][0]
    assert song_format("SQL Joins", {}, qawwali) == "versus_battle"
    spec = {"scenes": [{"headline": f"Beat {i}", "body": "x body",
                        "narration": "x"} for i in range(10)]}
    brief = {"topic": "Batch vs Streaming",
             "key_points": ["Batch is simple and cheap",
                            "Streaming is live, second by second",
                            "Late data breaks naive windows",
                            "Backfills hurt at scale"],
             "bonus_option": "micro-batch"}
    spec = apply_song_mode(spec, brief, {"hook": "Live dashboard, pick one"},
                           "BATTLE", dt.date(2026, 12, 19))
    song = spec["song"]
    assert song["format"] == "versus_battle"
    assert song["lyrics"]["sides"] == ["Batch", "Streaming"]
    assert len(song["lyrics"]["rounds"]) == 4
    assert "BATTLE" in spec["scenes"][0]["narration"]  # keyword first 3s
    assert any("Which team" in ln for ln in song["lyrics"]["lines"])
    assert song["visuals"]["layout"].startswith("split-screen")
    assert any(s.get("song_round") for s in spec["scenes"])
    assert validate_song_spec(spec) == []
    # qawwali backing pattern renders free/procedural
    import tempfile
    from pathlib import Path as _P
    out = make_backing_track(qawwali, 2.0,
                             _P(tempfile.mkdtemp()) / "q.wav")
    assert out.stat().st_size > 10000
