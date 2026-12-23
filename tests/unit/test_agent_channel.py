"""Agent channel + daily standup (part B): routing, minutes, TTS script."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from content_platform.agent_channel import (
    AgentChannel,
    generate_standup,
    synthesize_audio,
    write_minutes,
)
from content_platform.agent_channel.channel import MONITOR_AGENTS


@pytest.fixture()
def channel(tmp_path: Path) -> AgentChannel:
    return AgentChannel(tmp_path / "channel.jsonl")


def test_post_read_thread_and_mentions(channel: AgentChannel) -> None:
    root = channel.post_message(
        "hook_agent", "Hook locked for today. @scriptwriter please check structure")
    assert root["mentions"] == ["scriptwriter"]
    assert root["thread_id"] == root["id"]
    assert root["type"] == "message" and root["status"] == "posted"

    reply = channel.reply(root["thread_id"], "scriptwriter",
                          "Structure ok, promise == delivered. @hook_agent")
    decision = channel.post_message(
        "fact_check", "Claim verified against official docs.",
        type="decision", thread_id=root["thread_id"])

    thread = channel.read_channel(thread=root["thread_id"])
    assert [m["id"] for m in thread] == [root["id"], reply["id"], decision["id"]]
    assert [m["id"] for m in channel.read_channel(mention="hook_agent")] == [reply["id"]]
    assert [m["id"] for m in channel.read_channel(since=root["id"])] == [
        reply["id"], decision["id"]]
    assert len(channel.read_channel(limit=2)) == 2
    with pytest.raises(ValueError):
        channel.post_message("hook_agent", "bad type", type="memo")


def test_corrupt_lines_are_tolerated(channel: AgentChannel) -> None:
    channel.post_message("topic_scout", "Archetype ranked.")
    with open(channel.path, "a", encoding="utf-8") as fh:
        fh.write("{not json\n\n[1,2,3]\n")
    channel.post_message("topic_scout", "Second update.")
    assert [m["body"] for m in channel.read_channel()] == [
        "Archetype ranked.", "Second update."]


def test_task_create_and_claim(channel: AgentChannel) -> None:
    task = channel.create_task("motion_agent", "Add >=3 motions per scene",
                               due="2026-12-24T18:00:00+05:30",
                               author="palette_agent")
    assert task["type"] == "task" and task["owner"] == "motion_agent"
    assert task["status"] == "open"
    assert [t["id"] for t in channel.open_tasks()] == [task["id"]]

    claimed = channel.claim_task(task["id"], "motion_agent")
    assert claimed["status"] == "claimed" and claimed["owner"] == "motion_agent"
    assert channel.open_tasks(owner="motion_agent")[0]["status"] == "claimed"
    # The claim is an appended event in the task thread, history intact.
    events = channel.read_channel(thread=task["thread_id"])
    assert events[-1]["meta"]["event"] == "claim"
    with pytest.raises(KeyError):
        channel.claim_task("nope", "motion_agent")


def test_blocker_routed_to_mentioned_owner_and_resolved(channel: AgentChannel) -> None:
    blocker = channel.create_blocker(
        "caption_cta",
        "Keyword PDF link 404s; @pdf_agent the registry entry is stale",
        meta={"severity": "high"})
    routed = channel.route_blockers()
    assert routed["assigned"] == [{
        "blocker_id": blocker["id"], "owner": "pdf_agent",
        "reason": "mentioned agent owns it", "body": blocker["body"],
    }]
    assert routed["escalated_ceo"] == []  # high != critical, fresh != >24h
    assert channel.open_blockers()[0]["owner"] == "pdf_agent"
    # Idempotent: a second routing pass assigns/escalates nothing new.
    assert channel.route_blockers()["assigned"] == []

    resolved = channel.resolve_blocker(
        blocker["id"], "Registry regenerated; PDF URL live again.",
        by="pdf_agent")
    assert resolved["status"] == "resolved"
    assert resolved["resolved_by"] == "pdf_agent"
    assert channel.open_blockers() == []
    thread = channel.read_channel(thread=blocker["thread_id"])
    assert thread[-1]["meta"]["event"] == "resolve"


def test_blocker_routed_to_department_monitor_and_critical_escalates(
        channel: AgentChannel) -> None:
    old = datetime.now(timezone.utc) - timedelta(hours=30)
    stale = channel.create_blocker(
        "storyboard_agent", "Shot recipe missing for outro beat",
        meta={"department": "editing"}, ts=old)
    critical = channel.create_blocker(
        "qa_critic", "Unverified stat would ship @fact_check",
        meta={"severity": "critical"})
    routed = channel.route_blockers()
    owners = {a["blocker_id"]: a["owner"] for a in routed["assigned"]}
    assert owners[stale["id"]] == "palette_agent"  # editing monitor
    assert owners[critical["id"]] == "fact_check"  # mentioned agent
    ceo = {e["blocker_id"]: e for e in routed["escalated_ceo"]}
    assert set(ceo) == {stale["id"], critical["id"]}
    assert ">24h" in ceo[stale["id"]]["reason"]
    assert ceo[critical["id"]]["reason"] == "severity=critical"
    # Escalation is appended once only.
    channel.route_blockers()
    escalations = [m for m in channel.read_channel()
                   if m["meta"].get("event") == "escalate_ceo"]
    assert len(escalations) == 2


def test_standup_has_20_agents_managers_actions_and_meet_placeholder(
        channel: AgentChannel, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MEET_LINK", raising=False)
    channel.create_task("hook_agent", "Ship 3 hook candidates",
                        due="2026-12-24T12:00:00+05:30", author="fact_check")
    blocker = channel.create_blocker(
        "caption_cta", "PDF link stale @pdf_agent", meta={"severity": "high"})

    standup = generate_standup("2026-12-24", channel)
    assert standup["date"] == "2026-12-24" and standup["time"] == "16:00 IST"
    assert len(standup["agents"]) == 20
    assert len({a["id"] for a in standup["agents"]}) == 20
    for agent in standup["agents"]:
        assert agent["target"] and agent["yesterday"] and agent["today"]
        assert agent["needs"] and isinstance(agent["blockers"], list)
    hook = next(a for a in standup["agents"] if a["id"] == "hook_agent")
    assert "Ship 3 hook candidates" in hook["today"]
    pdf = next(a for a in standup["agents"] if a["id"] == "pdf_agent")
    assert blocker["id"] in pdf["open_blocker_ids"]

    assert [m["agent"] for m in standup["managers"]] == list(MONITOR_AGENTS)
    assert len(standup["action_items"]) == 1
    item = standup["action_items"][0]
    assert item["owner"] == "pdf_agent" and item["deadline"]
    assert item["monitor"] == "community_agent"
    assert standup["ceo_decisions"] == []  # nothing critical

    md = standup["markdown"]
    assert "MEET_LINK" in md and "16:00 IST" in md
    assert "## Managers (monitors)" in md
    assert "## CEO decisions needed (critical only)" in md
    assert "pdf_agent" in md

    voices = {line["voice"] for line in standup["tts_script"]}
    assert "am_michael" in voices and "af_heart" in voices
    assert {line["agent"] for line in standup["tts_script"]} >= {
        a["id"] for a in standup["agents"]}


def test_standup_meet_link_env_and_critical_ceo_section(
        channel: AgentChannel, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MEET_LINK", "https://meet.example.com/standup")
    channel.create_blocker("qa_critic", "False claim risk @fact_check",
                           meta={"severity": "critical"})
    standup = generate_standup("2026-12-24", channel)
    assert standup["meet_link"] == "https://meet.example.com/standup"
    assert "https://meet.example.com/standup" in standup["markdown"]
    assert len(standup["ceo_decisions"]) == 1
    assert standup["ceo_decisions"][0]["owner"] == "fact_check"


def test_write_minutes_files(channel: AgentChannel, tmp_path: Path) -> None:
    channel.post_message("topic_scout", "Archetype: trap format today.")
    analytics = tmp_path / "analytics_history.json"
    analytics.write_text(json.dumps({"records": [{"views": 10}]}),
                         encoding="utf-8")
    standup = generate_standup("2026-12-24", channel,
                               analytics_history=analytics)
    paths = write_minutes(tmp_path / "out", standup)
    md = Path(paths["markdown"])
    assert md.name == "standup-2026-12-24.md" and md.exists()
    assert "Agent standup — 2026-12-24" in md.read_text(encoding="utf-8")
    payload = json.loads(Path(paths["json"]).read_text(encoding="utf-8"))
    assert len(payload["agents"]) == 20
    assert payload["state_sources"]["analytics_history"]["records"] == 1
    tts = json.loads(Path(paths["tts_script"]).read_text(encoding="utf-8"))
    assert tts and all({"agent", "voice", "text"} <= set(line) for line in tts)


def test_synthesize_audio_is_graceful_without_kokoro(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("KOKORO_MODEL", str(tmp_path / "missing.onnx"))
    monkeypatch.setenv("KOKORO_VOICES", str(tmp_path / "missing.bin"))
    result = synthesize_audio(
        [{"agent": "hook_agent", "voice": "am_michael", "text": "Hello."}],
        tmp_path / "audio")
    # Either kokoro-onnx is absent or its model files are: never a crash,
    # never a paid call. (If a full local Kokoro exists, "ok" is fine too.)
    assert result["status"] in {"unavailable", "ok"}
    if result["status"] == "unavailable":
        assert result["files"] == [] and result["reason"]
