import importlib.util
import json
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("release_books", Path(__file__).resolve().parents[2] / "scripts" / "release_books.py")


def load(tmp_path, books, responses, monkeypatch):
    mod = importlib.util.module_from_spec(SPEC)
    SPEC.loader.exec_module(mod)
    q = tmp_path / "schedule.json"
    q.write_text(json.dumps({"books": books}))
    monkeypatch.setattr(mod, "QUEUE", q)
    monkeypatch.setattr(mod, "LOG", tmp_path / "log.md")
    calls = []

    def fake(method, pid, suffix=""):
        calls.append((method, pid, suffix))
        return responses[(method, pid)]
    monkeypatch.setattr(mod, "call", fake)
    monkeypatch.setattr("sys.argv", ["release_books.py"])
    return mod, q, calls


def book(slug, pid, attached=False):
    return {"slug": slug, "title": slug, "permalink": slug, "product_id": pid, "price_inr": 79,
            "pdf_attached": attached, "released": None}


def test_never_publishes_without_pdf(tmp_path, monkeypatch):
    mod, q, calls = load(tmp_path, [book("a", "A"), book("b", "B", attached=True)],
                         {("GET", "A"): {"success": True, "product": {"published": False, "file_info": {}}},
                          ("GET", "B"): {"success": True, "product": {"published": False}},
                          ("PUT", "B"): {"success": True}}, monkeypatch)
    mod.main()
    assert ("PUT", "A", "/enable") not in calls
    assert ("PUT", "B", "/enable") in calls
    out = json.loads(q.read_text())["books"]
    assert out[0]["released"] is None and out[1]["released"]


def test_one_per_run_and_skips_missing_draft(tmp_path, monkeypatch):
    mod, q, calls = load(tmp_path, [book("x", None), book("a", "A", True), book("b", "B", True)],
                         {("GET", "A"): {"success": True, "product": {"published": False}},
                          ("PUT", "A"): {"success": True}}, monkeypatch)
    mod.main()
    assert [c for c in calls if c[0] == "PUT"] == [("PUT", "A", "/enable")]


def test_already_live_is_marked_not_republished(tmp_path, monkeypatch):
    mod, q, calls = load(tmp_path, [book("a", "A", True)],
                         {("GET", "A"): {"success": True, "product": {"published": True}}}, monkeypatch)
    mod.main()
    assert not [c for c in calls if c[0] == "PUT"]
    assert json.loads(q.read_text())["books"][0]["released"]
