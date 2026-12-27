"""Build-and-earn pillar (25 Dec 2026, owner's ask)."""
import json

from content_platform import build_earn as B
from content_platform import explainer as E
from content_platform import trap_series as T
from content_platform.explainer.spec import validate as validate_explainer
from content_platform.guides_lesson.contract import validate as validate_lesson


def test_builds_prove_their_numbers_by_running_code():
    builds = B.builds()
    assert len(builds) >= 4
    for b in builds:
        bug, fix = T.prove(b)
        assert bug != fix
        lesson = T.build_lesson(b, b["keyword"])
        assert not validate_lesson(lesson)
        assert f"{bug} \u2192 {fix}" in [s.stat for s in lesson.scenes]


def test_explainers_pass_the_explainer_contract():
    for e in B.explainers():
        assert not validate_explainer(E.build(e)), e["title"]


def test_no_income_promises_anywhere():
    for e in B.builds() + B.explainers():
        assert not B.claims_problems(e), (e["title"], B.claims_problems(e))
        assert e.get("checklist") and len(e["checklist"]) >= 5


def test_keywords_are_unique_across_all_series():
    kws = [t["keyword"] for t in T.load()] + [e["keyword"] for e in E.load()]
    assert len(kws) == len(set(kws))


def test_about_one_in_three_per_slot():
    for nxt, pool in ((T.next_trap, T.load()), (E.next_explainer, E.load())):
        items, picks = [], []
        for _ in range(12):
            e = nxt(items, share=0.33)
            picks.append(e.get("pillar") == B.PILLAR)
            items.append({"topic": e["title"]})
        assert 3 <= sum(picks) <= 4 and picks[:3].count(True) <= 1


def test_off_switch_and_fallback(monkeypatch):
    monkeypatch.setenv("BUILD_EARN", "off")
    assert not B.builds() and not B.explainers()
    assert all(t.get("pillar") is None for t in T.load())
    monkeypatch.delenv("BUILD_EARN")
    core = [{"n": 1, "title": "a"}]
    extra = [{"n": 1, "title": "b", "pillar": B.PILLAR}]
    assert B.pick(extra, core, 0.0)["title"] == "b"          # core used up -> pillar
    assert B.pick(core, [], 1.0)["title"] == "a"             # pillar empty -> core


def test_share_follows_reach(monkeypatch):
    kw = sorted(B.keywords())[0]
    ours = [{"keyword": kw, "reach": 200.0}] * 3
    rest = [{"keyword": "OTHER", "reach": 100.0}] * 3
    assert B.share(ours + rest) == 0.6           # pillar doing better: more of it
    assert B.share([{**r, "reach": 20.0} for r in ours] + rest) == 0.2
    assert B.share(rest) == 0.33                 # not enough data yet
    monkeypatch.setenv("BUILD_EARN_SHARE", "0.5")
    assert B.share(ours + rest) == 0.5


def test_pdf_is_action_first():
    e = B.explainers()[1]
    secs = B.explainer_pdf_sections(e)
    assert secs[0][0].startswith("Do this today") and secs[0][1][0].startswith("[ ] 1.")
    assert T.pdf_sections(B.builds()[0])[0][0].startswith("Do this today")


def test_each_reel_routes_to_its_book_and_no_dead_link(tmp_path):
    from content_platform.lead_magnet import books
    assert books.book_for(T.load()[0]["title"]) == "sql-traps"
    py = next(t for t in T.load() if t.get("category") == "Python" and not t.get("pillar"))
    assert books.book_for(py["title"]) == "python-data-traps"
    assert books.book_for(B.builds()[0]["title"]) == "build-and-earn"
    assert books.book_for(B.explainers()[0]["title"]) == "build-and-earn"
    assert books.book_for(E.load()[0]["title"]) == "data-ai-explained"
    assert books.book_for("Some topic-bank reel") == "data-engineering-field-guide"
    cfg = json.loads(books.CONFIG.read_text())
    # 27 Dec 2026: the four trap books already live in the shop are reused; the rest are not live yet
    live = {k for k, b in cfg["books"].items() if b.get("gumroad_url")}
    assert live == {"sql-traps", "python-data-traps", "ml-traps", "data-cleaning-traps"}
    assert all(books.live_url(cfg["books"][k]) for k in live)
    assert books.section(T.load()[0]["title"]) is not None
    assert books.section(E.load()[0]["title"]) is None
    for b in cfg["books"].values():
        assert "vol" not in b["title"].lower() and not any(ch.isdigit() for ch in b["title"])
    for url, shown in (("https://dataaimentor.gumroad.com/l/sql", True),
                       ("http://dataaimentor.gumroad.com/l/x", False),
                       ("https://evil.example/gumroad.com", False)):
        cfg["books"]["sql-traps"]["gumroad_url"] = url
        p = tmp_path / "books.json"; p.write_text(json.dumps(cfg))
        sec = books.section(T.load()[0]["title"], path=p)
        assert (sec is not None) is shown
        if shown:
            assert sec[0] == "Go deeper: SQL Traps That Break Real Reports" and url in sec[1][-2]


def test_every_pdf_has_logo_pages_clickable_accounts_and_follow_line(monkeypatch, tmp_path):
    from content_platform.lead_magnet import premium_pdf
    from content_platform.lead_magnet.per_reel import render_guide_pdf
    from content_platform.quality.media_checks import check_pdf_media
    for style in ("premium", "classic"):
        monkeypatch.setenv("PDF_STYLE", style)
        pdf = render_guide_pdf("Agent loop", "AGENTLOOP", [("A", ["one", "two"])])
        assert premium_pdf.brand_problems(pdf) == [], style
        p = tmp_path / f"{style}.pdf"; p.write_bytes(pdf)
        assert check_pdf_media(p, {}) == []
    bare = b"%PDF-1.4\n" + b"x" * 6000
    probs = premium_pdf.brand_problems(bare)
    assert any("@dataaimentor" in x for x in probs) and any("@dataainews" in x for x in probs)
    assert any("logo" in x for x in probs)
    (tmp_path / "bare.pdf").write_bytes(bare)
    assert any("brand rule" in b for b in check_pdf_media(tmp_path / "bare.pdf", {}))


def test_long_guide_html_carries_logo_and_links():
    from pathlib import Path
    from content_platform.renderers.pdf_renderer import PDFRenderer
    html = PDFRenderer(Path("templates/guides/guide_template.html")).render_html(
        {"title": "T", "subtitle": "S", "difficulty": "beginner", "learning_objective": "L",
         "sections": [], "exercises": [], "summary": [], "references": []})
    assert html.count("data:image/png;base64,") == 2
    assert "https://www.instagram.com/dataaimentor/" in html and "https://www.instagram.com/dataainews/" in html
    assert "Follow our accounts" in html
