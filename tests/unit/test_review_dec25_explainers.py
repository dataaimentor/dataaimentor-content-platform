"""Simple explainers (25 Dec 2026, owner's ask)."""
import subprocess
from pathlib import Path

import pytest

from content_platform import explainer as ex
from content_platform.explainer.render import KINDS, draw_scene
from content_platform.explainer.spec import validate

PAL = {"background": "#141a3a", "foreground": "#f5f7ff", "muted": "#aeb8dc", "accent": "#ffc43d"}


def test_every_explainer_is_valid_and_unique():
    items = ex.load()
    assert len(items) >= 12
    assert len({e["keyword"] for e in items}) == len(items)
    assert len({e["title"] for e in items}) == len(items)
    for e in items:
        assert validate(ex.build(e)) == [], e["title"]


def test_covers_more_than_sql():
    titles = " ".join(e["title"] for e in ex.load()).lower()
    for word in ("pipeline", "api", "embeddings", "rag", "overfitting", "tokens", "streaming"):
        assert word in titles


def test_next_explainer_skips_used_and_order():
    items = ex.load()
    assert ex.next_explainer([])["n"] == 1
    used = [{"topic": items[0]["title"]}, {"topic": items[1]["title"]}]
    assert ex.next_explainer(used)["n"] == 3
    assert ex.next_explainer([{"topic": e["title"]} for e in items]) is None


def test_off_switch(monkeypatch):
    monkeypatch.setenv("EXPLAINERS", "off")
    assert ex.lesson_for_topic(ex.load()[0]["title"]) is None


def test_validate_catches_problems():
    e = ex.load()[0]
    s = ex.build(e)
    s.scenes[0].type = "recap"
    s.hook = "x" * 60
    b = validate(s)
    assert any("question" in x for x in b) and any("hook" in x for x in b)


@pytest.mark.parametrize("kind", sorted(KINDS))
def test_each_scene_kind_draws_and_moves(kind):
    e = next(e for e in ex.load() if any(sc["kind"] == kind for sc in e["scenes"]))
    s = ex.build(e); s.palette = PAL
    i = next(i for i, sc in enumerate(s.scenes) if sc.type == kind)
    a, b = draw_scene(s, s.scenes[i], 0.2, i), draw_scene(s, s.scenes[i], 0.8, i)
    assert a.size == (1080, 1920)
    assert a.tobytes() != b.tobytes()  # something moves


def test_full_render_passes_frame_qa(tmp_path):
    from content_platform.explainer.render import render
    from content_platform.guides_lesson.qa import qa_video
    from content_platform.utils.ffmpeg_bin import ffmpeg
    audio = tmp_path / "v.wav"
    subprocess.run([ffmpeg(), "-loglevel", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=200:duration=9",
                    str(audio)], check=True)
    s = ex.build(ex.load()[2]); s.palette = PAL
    meta = render(s, tmp_path / "out", audio, scene_seconds=1.4)
    qa = qa_video(Path(meta["video"]), tmp_path / "qa", duration=meta["duration_seconds"])
    assert qa["blockers"] == []
    assert meta["format"] == "simple_explainer"


def test_pipeline_and_slot_wired():
    pipe = Path("src/content_platform/core/pipeline.py").read_text()
    assert "explainer.render import render" in pipe and "lesson_for_topic(topic, reel_keyword)" in pipe
    run = Path("scripts/run_pipeline.py").read_text()
    assert "--explainer" in run and "next_explainer" in run
    wf = Path(".github/workflows/daily_song_reels.yml").read_text()
    assert "--explainer" in wf and "--song-reel" not in wf and "VOICE_REF_B64" in wf
