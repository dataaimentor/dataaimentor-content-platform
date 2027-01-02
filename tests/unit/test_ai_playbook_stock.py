import importlib.util
import json
from datetime import date
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("run_ai_playbook", Path(__file__).resolve().parents[2] / "scripts" / "run_ai_playbook.py")


def mod(tmp_path, monkeypatch):
    m = importlib.util.module_from_spec(SPEC)
    SPEC.loader.exec_module(m)
    monkeypatch.setattr(m, "OUT_ROOT", tmp_path)
    return m


def put(root, d, **kw):
    (root / d).mkdir(parents=True, exist_ok=True)
    (root / d / "manifest.json").write_text(json.dumps({"date": d, "reel": "r.mp4", "published": None, **kw}))


def test_today_first_then_earliest_stock(tmp_path, monkeypatch):
    m = mod(tmp_path, monkeypatch)
    put(tmp_path, "2027-01-05"); put(tmp_path, "2027-01-04"); put(tmp_path, "2027-01-01")
    assert m.pick_manifest(date(2027, 1, 3), "reel").parent.name == "2027-01-04"
    put(tmp_path, "2027-01-03")
    assert m.pick_manifest(date(2027, 1, 3), "reel").parent.name == "2027-01-03"


def test_skips_posted_and_reel_less(tmp_path, monkeypatch):
    m = mod(tmp_path, monkeypatch)
    put(tmp_path, "2027-01-03", published={"format": "reel"})
    put(tmp_path, "2027-01-04", reel=None)
    put(tmp_path, "2027-01-06")
    assert m.pick_manifest(date(2027, 1, 3), "reel").parent.name == "2027-01-06"
    assert m.pick_manifest(date(2027, 1, 3), "carousel").parent.name == "2027-01-04"


def test_never_reposts_the_past(tmp_path, monkeypatch):
    m = mod(tmp_path, monkeypatch)
    put(tmp_path, "2027-01-01")
    assert m.pick_manifest(date(2027, 1, 3), "reel") is None


def test_stock_builds_missing_days_up_to_limit(tmp_path, monkeypatch):
    m = mod(tmp_path, monkeypatch)
    put(tmp_path, "2027-01-04")
    built = []

    def fake_build(d, skip_reel=False):
        if d.day == 6:
            raise SystemExit("tool sites down")
        built.append(d.isoformat()); put(tmp_path, d.isoformat())
    monkeypatch.setattr(m, "build", fake_build)
    assert m.stock(date(2027, 1, 3), ahead=6, most=2) == 2
    assert built == ["2027-01-05", "2027-01-07"]
