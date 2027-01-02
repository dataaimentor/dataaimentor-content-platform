import json
from datetime import date

import pytest

from content_platform.ai_playbook import render, research, writer

TOOLS = [{**t, "checked": True, "checked_on": "2027-01-02", "domain": research.domain(t["url"])}
         for t in research.load_config()["tools"]]


def _idea(name, tools):
    return {"name": name, "short": name[:20], "tag": "People need this.", "who": "Local shops",
            "steps": ["Pick one niche.", "Build a demo.", "Show it to five owners."],
            "tools": tools, "watch": "Keep logins in the client's accounts."}


def _post(n=5, **over):
    post = {"title": "you can start this year", "highlight": "start", "keyword": "TESTBIZ",
            "ideas": [_idea(f"Idea number {i}", ["n8n", "Canva"]) for i in range(n)],
            "hook": "Two focused hours at night is enough.", "guide_week": ["Do a thing"] * 7,
            "first_message": "Hi, I made a free sample for you.", "question": "Which one?"}
    post.update(over)
    return post


def test_valid_post_passes_and_orders_tools():
    p = writer.validate(_post(), TOOLS, 5, {"posts": []})
    assert [t["name"] for t in p["tools_used"]] == ["n8n", "Canva"]


def test_unknown_tool_is_rejected():
    bad = _post()
    bad["ideas"][0]["tools"] = ["MadeUpAI"]
    with pytest.raises(writer.PostError, match="not on today's checked list"):
        writer.validate(bad, TOOLS, 5, {"posts": []})


@pytest.mark.parametrize("text", ["Earn ₹50,000 a month", "make 2 lakh", "passive income forever",
                                  "guaranteed clients", "charge $99"])
def test_income_and_price_claims_are_rejected(text):
    bad = _post(hook=text)
    with pytest.raises(writer.PostError):
        writer.validate(bad, TOOLS, 5, {"posts": []})


def test_reused_keyword_is_rejected():
    with pytest.raises(writer.PostError, match="keyword"):
        writer.validate(_post(), TOOLS, 5, {"posts": [{"keyword": "TESTBIZ", "angle": "x"}]})


def test_write_post_retries_then_succeeds():
    calls = []

    def chat(system, user):
        calls.append(user)
        return json.dumps(_post(n=0)) if len(calls) == 1 else json.dumps(_post(n=n_wanted))

    day = date(2027, 1, 2)
    import random
    n_wanted = random.Random("n" + day.isoformat()).randint(*research.load_config()["ideas_per_post"])
    post = writer.write_post(day, TOOLS, {"posts": []}, chat=chat)
    assert len(calls) == 2 and "rejected" in calls[1]
    assert post["n"] == n_wanted and post["angle"]


def test_angles_do_not_repeat_until_all_used():
    hist = {"posts": []}
    seen = set()
    for k in range(len(research.load_config()["angles"])):
        a = writer.pick_angle(hist, date(2027, 1, 1 + k % 28))
        assert a not in seen
        seen.add(a)
        hist["posts"].append({"angle": a, "keyword": f"K{k}X"})


def test_caption_leads_with_keyword_and_has_no_income_promise():
    p = writer.validate(_post(), TOOLS, 5, {"posts": []})
    p.update(n=5, year=2027)
    cap = writer.caption(p)
    assert cap.splitlines()[0].startswith("📘 Comment TESTBIZ")
    assert not writer.BANNED.search(cap)


def test_looks_differ_from_recent_posts():
    recent = []
    for k in range(15):
        lk = render.pick_look(f"seed{k}", recent)
        assert lk.key not in recent[-12:]
        for prev in recent[-3:]:
            pal, _, lay, obj = prev.split("|")
            assert lk.palette != pal and lk.layout != lay and lk.obj != obj
        recent.append(lk.key)


@pytest.mark.parametrize("layout,obj", list(zip(render.LAYOUTS, render.OBJECTS)))
def test_cover_and_slides_stay_in_safe_area(layout, obj, tmp_path):
    p = writer.validate(_post(n=8), TOOLS, 8, {"posts": []})
    p.update(n=8, year=2027)
    look = render.Look("violet-paper", 0, layout, obj)
    art = render.render_all(p, look, tmp_path)
    assert len(art["slides"]) == 10
    assert art["problems"] == []


def test_only_free_models(monkeypatch):
    monkeypatch.setenv("AI_PLAYBOOK_MODEL", "google/gemini-3.8-flash")
    chain = writer.model_chain()
    assert all(m.endswith(":free") or m == "openrouter/free" or p == "groq" for p, m in chain)
    assert ("openrouter", "google/gemini-3.8-flash") not in chain


def test_carousel_slot_is_its_own_post_and_off_until_owner_says_yes(monkeypatch, capsys):
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("runner", Path(__file__).parents[2] / "scripts" / "run_ai_playbook.py")
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    day = date(2027, 1, 3)
    assert runner.folder(day, "reel") == "2027-01-03"
    assert runner.folder(day, "carousel") == "2027-01-03-carousel"
    hist = {"posts": []}
    angles = {writer.pick_angle(hist, date(2027, 1, d), "carousel") != writer.pick_angle(hist, date(2027, 1, d))
              for d in range(1, 11)}
    assert True in angles  # the carousel seed picks its own angle
    assert research.load_config()["carousel_live"] is False
    monkeypatch.setenv("SCHEDULED", "true")
    monkeypatch.setattr("sys.argv", ["run_ai_playbook.py", "build", "--format", "carousel"])
    monkeypatch.setattr(runner, "build", lambda *a, **k: (_ for _ in ()).throw(AssertionError("built")))
    runner.main()
    assert "Carousel slot is off" in capsys.readouterr().out
