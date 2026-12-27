"""21 Dec 2026 thrice-weekly review: hook retention + topic dedupe.

Evidence: followers flat at 62, recent 7 reels 0 follows, median 3s
skip 89.6% (COSTTRAP 95.5%). Root causes fixed here: 1s poster over
the hook, scene-1 narration without spoken keyword passing a
tautological QA check, and parallel standard+song runs deterministically
picking the same topic (CLICKSTREAM x2).
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from content_platform.core.autonomous_loop import (
    ensure_opening_cta, strict_visual_blockers)
from content_platform.intelligence.topic_discovery import TopicDiscovery

ROOT = Path(__file__).resolve().parents[2]


def _spec(narration="Your cloud bill grows while you sleep."):
    return {
        "keyword": "COSTTRAP", "hook": "Your cloud bill grows nightly",
        "scenes": [
            {"scene_type": "hook", "headline": "Your cloud bill grows nightly",
             "body": "Three traps.", "narration": narration,
             "keyword": "COSTTRAP", "pill": "Comment COSTTRAP"},
            {"scene_type": "cta", "headline": "Comment COSTTRAP",
             "body": "Free PDF in your DMs. Follow @dataaimentor.",
             "narration": "Comment COSTTRAP. Follow @dataaimentor."},
        ],
        "outro": {"text": "Follow @dataaimentor Comment COSTTRAP"},
    }


def test_opening_cta_adds_spoken_keyword_after_claim():
    out = ensure_opening_cta(_spec(), "COSTTRAP")
    narr = out["scenes"][0]["narration"]
    assert narr == ("Your cloud bill grows while you sleep. "
                    "Comment COSTTRAP for the free PDF.")
    assert out["poster"]["duration_sec"] == 0.4


def test_opening_cta_idempotent_and_song_line_untouched():
    once = ensure_opening_cta(_spec(), "COSTTRAP")
    twice = ensure_opening_cta(once, "COSTTRAP")
    assert twice["scenes"][0]["narration"] == once["scenes"][0]["narration"]
    assert len(twice.get("qa_repairs", [])) == len(once.get("qa_repairs", []))
    song = _spec("Tumbling windows close on time, comment WINDOW now!")
    song["keyword"] = "WINDOW"
    song["scenes"][0]["song_line"] = True
    out = ensure_opening_cta(song, "WINDOW")
    assert out["scenes"][0]["narration"].startswith("Tumbling windows")


def test_strict_qa_keyword_field_no_longer_satisfies_opening():
    # COSTTRAP regression: keyword/pill keys present, narration bare.
    blockers = strict_visual_blockers(_spec())
    assert any("not spoken in scene-1 narration" in b for b in blockers)
    fixed = ensure_opening_cta(_spec(), "COSTTRAP")
    assert not [b for b in strict_visual_blockers(fixed)
                if "keyword" in b.lower()]


def test_strict_qa_hook_over_8_words_and_long_poster_block():
    spec = _spec("Comment COSTTRAP for the free PDF right now today.")
    spec["hook"] = "One two three four five six seven eight nine"
    spec["poster"] = {"headline": "x", "keyword": "COSTTRAP",
                      "duration_sec": 1.0}
    blockers = " | ".join(strict_visual_blockers(spec))
    assert ">8" in blockers and "poster" in blockers


def test_parallel_slots_pick_different_topics():
    discovery = TopicDiscovery()
    standard = discovery.next_topic([], offset=0)
    song = discovery.next_topic([], offset=1)
    assert standard and song
    assert standard["topic"] != song["topic"]
    # Sequential: morning archived -> song offset still fresh, and the
    # skipped candidate[0] is next standard pick (nothing wasted).
    after = [{"topic": standard["topic"],
              "learning_objective": standard["learning_objective"]}]
    assert discovery.next_topic(after, offset=0)["topic"] == song["topic"]


def test_exclude_topics_guard():
    discovery = TopicDiscovery()
    first = discovery.next_topic([], offset=0)
    picked = discovery.next_topic([], offset=0,
                                  exclude_topics=[first["topic"]])
    assert picked["topic"] != first["topic"]


def test_caption_no_topic_restatement_line():
    from content_platform.generators.caption_generator import CaptionGenerator
    out = CaptionGenerator().generate(
        {"topic": "Why Your LLM Bill Keeps Growing",
         "hook": "Why your LLM bill keeps growing.",
         "learning_objective": "Cache repeated prompts and cap context."},
        category="LLM Engineering",
        per_reel={"keyword": "TOKENS", "title": "LLM Bill Guide",
                  "pages": 10, "url": "https://example.com/t.pdf"})
    lines = out["caption"].splitlines()
    assert lines[0].startswith("📘 Comment TOKENS")  # 27 Dec caption order
    assert not any(line.startswith("📌") for line in lines)
    assert out["caption"].count("LLM bill keeps growing") == 1


def test_poller_already_replied_is_done_not_failed(tmp_path):
    from content_platform.lead_magnet.catalog import LeadMagnetCatalog
    from content_platform.lead_magnet.comment_poller import (
        CommentKeywordPoller, StateFile, is_already_replied)
    from content_platform.lead_magnet.meta_messaging_client import (
        MetaMessagingError)

    assert is_already_replied(
        MetaMessagingError("comment already has a reply"))
    now = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
    ts = (now - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S+0000")
    post = {"id": "p1", "timestamp": ts, "comments_count": 1,
            "caption": "📘 Comment SQL and I'll DM you the free PDF."}
    comments = {"p1": [{"id": "c1", "text": "SQL", "timestamp": ts,
                        "from": {"id": "u1"}}]}

    def graph(url):
        if "/media?" in url:
            return {"data": [post]}
        return {"data": comments["p1"]}

    class Sender:
        def send_private_reply(self, comment_id, text, quick_replies=None):
            raise MetaMessagingError(
                "(#100) This comment already has a reply")

    poller = CommentKeywordPoller(
        LeadMagnetCatalog.load(), StateFile(tmp_path / "s.json"), "1784",
        graph, Sender(), url_check=lambda u: True, now=now,
        sleep_fn=lambda s: None, log=lambda m: None, follow_gate=False)
    res = poller.run(send=True)
    assert res.failed == 0
    assert poller.state.get("c1")["status"] == "already_replied"
    # Second run does not retry it.
    assert poller.run(send=True).failed == 0


def test_config_motion_majority_and_two_slots():
    strategy = json.loads(
        (ROOT / "config" / "content_strategy.json").read_text())
    archetypes = strategy["reel_archetypes"]
    assert archetypes.count("motion_tutorial") >= 6
    assert len(archetypes) == 12
    assert strategy["daily_reels_target"] == 2


def test_poster_overlay_capped_in_remotion():
    tsx = (ROOT / "remotion" / "src" / "Reel.tsx").read_text()
    assert "durationInFrames={Math.min(12, totalFrames)}" in tsx
    poster = tsx[tsx.index("const Poster"):tsx.index("const Outro")]
    assert "words(scene.headline, 10)" in poster
    assert "<Presenter" not in poster
