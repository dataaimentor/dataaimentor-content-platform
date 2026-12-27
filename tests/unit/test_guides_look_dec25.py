"""Guides' look in content platform (25 Dec 2026, owner's ask)."""
from pathlib import Path

from content_platform import explainer as E
from content_platform import trap_series as T
from content_platform.guides_engine import design as D
from content_platform.guides_engine.render import FONTS, LOGO, MASCOT, TEMPLATE, choose_design, page_spec, timings
from content_platform.guides_engine.scenes import to_guides

GUIDES_TYPES = {"hook", "title", "points", "code", "terminal", "flow", "compare", "replace", "scenario",
                "stat", "quiz", "recap", "cover"}


def _trap():
    trap = next(t for t in T.load() if not t.get("pillar"))
    return T.build_lesson(trap, "TRAP")


def test_assets_ship_with_the_repo():
    assert TEMPLATE.exists() and LOGO.exists() and MASCOT.exists()
    for files in D.FONT_PAIRS.values():
        for f in files:
            assert (FONTS / D.FONT_FILES[f]).exists(), f


def test_every_trap_maps_to_guides_scenes():
    for trap in T.load():
        plan = to_guides(T.build_lesson(trap, "KW"))
        assert plan[0]["type"] == "cover" and plan[0]["mascot"] == "big"
        assert plan[-1]["type"] == "recap" and "Comment" in plan[-1]["content"]["cta"]
        assert {p["type"] for p in plan} <= GUIDES_TYPES
        for p in plan:
            assert p["narration"].strip()
            if p["type"] == "code":
                assert p["content"]["lines"] and p["mascot"] == "none"


def test_every_explainer_maps_to_guides_scenes():
    for entry in E.load():
        plan = to_guides(E.build(entry, "KW"), explainer=True)
        assert plan[0]["type"] == "cover" and plan[0]["content"]["style"] == "question"
        assert plan[-1]["type"] == "recap"
        assert {p["type"] for p in plan} <= GUIDES_TYPES
        for p in plan:
            if p["type"] in ("points", "recap"):
                assert p["content"]["items"]
            if p["type"] == "compare":
                assert p["content"]["rows"]


def test_designs_vary_and_pass_contrast():
    recent, seen = [], set()
    for i in range(6):
        d = choose_design(f"topic-{i}", recent)
        assert min(d["palette"]["checks"].values()) >= 4.5
        fp = D.fingerprint(d)
        assert fp["layout"] != (recent[-1]["layout"] if recent else None)
        seen.add(D.fingerprint_id(fp))
        recent.append(fp)
    assert len(seen) == 6


def test_scenes_follow_their_lines():
    lesson = _trap()
    narr = [s.narration for s in lesson.scenes]
    tms = timings(narr, 40.0)
    assert tms[0]["start"] == 0 and tms[-1]["end"] == 40.0
    assert all(a["end"] == b["start"] for a, b in zip(tms, tms[1:]))
    longest = max(range(len(narr)), key=lambda i: len(narr[i]))
    shortest = min(range(len(narr)), key=lambda i: len(narr[i]))
    dur = [t["end"] - t["start"] for t in tms]
    assert dur[longest] > dur[shortest]


def test_page_spec_is_complete():
    lesson = _trap()
    plan = to_guides(lesson)
    d = choose_design("x", [])
    spec = page_spec(lesson, plan, timings([p["narration"] for p in plan], 30.0), 30.0, d, [], False)
    assert spec["series_label"].startswith(("SQL Trap", "Data Trap", "Build Trap"))
    assert spec["logo"].startswith("data:image/png;base64,") and spec["mascot"]
    assert len(spec["scenes"]) == len(plan) and spec["safe"]["top"] == 210
    for url in spec["design"]["font_urls"].values():
        assert Path(url.replace("file://", "")).exists()
