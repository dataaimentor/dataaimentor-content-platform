"""Autonomous company (part C): loop gates, learning, Meet bot + MCP.

All fakes injected; no network, no model call, no GitHub write, no
live Meet join. Free/open-source only, no Muse inference.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from content_platform.autonomy import loop as autonomy
from content_platform.autonomy import meet_bot
from content_platform.autonomy.loop import (
    FallbackChannel,
    create_tasks_for_failures,
    detect_failures,
    execute_standup_actions,
    load_weights,
    propose_fix,
    read_outcomes,
    record_outcome,
    run_autonomy_cycle,
    run_fix_loop,
    verify_standup_actions,
)
from content_platform.autonomy.meet_bot import (
    DEFAULT_MEET_LINK,
    TOOLS,
    MeetSession,
    TurnQueue,
    build_standup_script,
    call_tool,
    extract_and_post_minutes,
    extract_minutes,
    list_tools,
    synthesize_turn,
    transcribe_audio,
    virtual_mic_commands,
)


@pytest.fixture()
def channel(tmp_path: Path) -> FallbackChannel:
    return FallbackChannel(tmp_path / "channel.jsonl")


@pytest.fixture()
def outcomes(tmp_path: Path) -> Path:
    return tmp_path / "autonomy" / "outcomes.jsonl"


def _analytics(skip: float = 94.0, follows: int = 0) -> list[dict]:
    return [{"views": 120, "skip_rate": skip, "follows": follows}
            for _ in range(6)]


# ------------------------------------------------------------- detection
def test_failure_detection_creates_assigned_task(channel, outcomes):
    failures = detect_failures(analytics_history=_analytics(),
                               channel=channel)
    classes = {f["failure_class"] for f in failures}
    assert "hook_skip_high" in classes
    assert "follows_flat" in classes
    hook = next(f for f in failures if f["failure_class"] == "hook_skip_high")
    assert hook["owner"] == "hook_agent"
    assert hook["manager"] == "fact_check"
    assert hook["severity"] == "critical"  # median skip 94%

    tasks = create_tasks_for_failures(channel, failures)
    assert all(t["task_id"] for t in tasks)
    open_tasks = channel.open_tasks()
    assert {t["owner"] for t in open_tasks} >= {"hook_agent", "caption_cta"}
    # Dedupe: same failures again -> existing tasks, no duplicates.
    again = create_tasks_for_failures(channel, failures)
    assert all(t["task_status"] == "existing" for t in again)
    assert len(channel.open_tasks()) == len(open_tasks)


def test_ops_alerts_and_channel_blockers_detected(channel, tmp_path):
    alerts = tmp_path / "alerts.jsonl"
    alerts.write_text(
        json.dumps({"category": "render_timeout", "severity": "high",
                    "summary": "Remotion render timed out", "run_id": 7})
        + "\n"
        + json.dumps({"category": "tts", "status": "resolved",
                      "summary": "old tts"}) + "\n",
        encoding="utf-8")
    channel.post_message("caption_cta", "Keyword PDF link 404s @pdf_agent",
                         type="blocker", owner="pdf_agent",
                         meta={"severity": "high"})
    failures = detect_failures(ops_alerts=alerts, channel=channel)
    by_class = {f["failure_class"]: f for f in failures}
    assert by_class["render_timeout"]["owner"] == "motion_agent"
    assert "tts" not in by_class  # resolved alerts ignored
    assert by_class["pdf"]["owner"] == "pdf_agent"  # blocker owner kept
    assert by_class["pdf"]["source"] == "agent_channel"


def test_agent_channel_integration_when_importable(tmp_path):
    agent_channel = pytest.importorskip("content_platform.agent_channel")
    channel = agent_channel.AgentChannel(tmp_path / "channel.jsonl")
    report = run_autonomy_cycle(channel=channel,
                                analytics_history=_analytics(),
                                dry_run=False, run_fixes=False)
    assert report["tasks"]
    assert channel.open_tasks(owner="hook_agent")


# ------------------------------------------------------------------ gates
def _hook_failure() -> dict:
    return detect_failures(analytics_history=_analytics())[0]


def test_fix_loop_test_fail_blocks_merge(channel, outcomes):
    pr_calls = []
    result = run_fix_loop(
        _hook_failure(), channel=channel,
        model_fn=lambda failure, feedback="": "Rewrite frame-1 hook",
        test_runner=lambda proposal, failure=None: {"ok": False,
                                                    "output": "1 failed"},
        pr_fn=lambda proposal, failure=None: pr_calls.append(proposal)
        or {"ok": True, "merged": True},
        max_iterations=2, outcomes_path=outcomes)
    assert result["verified"] is False
    assert result["state"] == "test_failed"
    assert pr_calls == []  # merge gate never reached
    assert len(result["history"]) == 2  # looped with feedback
    assert read_outcomes(outcomes)[-1]["state"] == "test_failed"


def test_fix_loop_pass_merges_and_verifies(channel, outcomes):
    failure = _hook_failure()
    task = create_tasks_for_failures(channel, [failure])[0]
    result = run_fix_loop(
        failure, channel=channel, task_id=task["task_id"],
        model_fn=lambda failure, feedback="": None,  # playbook fix
        test_runner=lambda proposal, failure=None: True,
        pr_fn=lambda proposal, failure=None: {
            "ok": True, "merged": True, "pr_url": "https://example/pr/1"},
        verify_fn=lambda proposal, failure=None: {
            "ok": True, "qa_pass": True, "published": True},
        outcomes_path=outcomes)
    assert result["verified"] is True
    assert result["state"] == "verified"
    assert result["history"][-1]["gates"] == [
        "proposed", "tested", "pr_open", "merged", "verified"]
    # Task completed in channel; playbook fallback used (no model_fn
    # credential in test env may still answer -- accept either source).
    assert autonomy.task_status(channel, task["task_id"])["status"] == "done"
    assert result["proposal"]["action"]


def test_fix_loop_default_pr_is_dry_and_never_merges(outcomes):
    result = run_fix_loop(
        _hook_failure(),
        model_fn=lambda failure, feedback="": {"action": "Fix hook"},
        test_runner=lambda proposal, failure=None: {"ok": True},
        outcomes_path=outcomes)  # default pr_fn: no GitHub write
    assert result["state"] == "pr_open"
    assert result["verified"] is False
    assert result["pr"]["dry_run"] is True
    assert result["pr"]["merged"] is False


def test_verify_failure_loops_until_qa_passes(outcomes):
    verdicts = iter([{"ok": False, "qa_pass": False},
                     {"ok": True, "qa_pass": True}])
    result = run_fix_loop(
        _hook_failure(),
        model_fn=lambda failure, feedback="": "Fix hook",
        test_runner=lambda proposal, failure=None: True,
        pr_fn=lambda proposal, failure=None: {"ok": True, "merged": True},
        verify_fn=lambda proposal, failure=None: next(verdicts),
        max_iterations=3, outcomes_path=outcomes)
    assert result["verified"] is True
    assert len(result["history"]) == 2


def test_propose_fix_playbook_fallback_when_model_unavailable():
    failure = _hook_failure()

    def broken_model(f, feedback=""):
        raise RuntimeError("no free credential")

    proposal = propose_fix(failure, model_fn=broken_model)
    assert proposal["source"] == "playbook"
    assert proposal["playbook_id"] in {
        "hook_first_frame", "hook_formula_rotate"}
    assert proposal["action"]


# --------------------------------------------------------------- learning
def test_learning_weights_update(outcomes):
    weights = record_outcome(
        {"kind": "fix_loop", "playbook_id": "hook_first_frame",
         "verified": True}, outcomes)
    assert weights["hook_first_frame"] == pytest.approx(1.1)
    weights = record_outcome(
        {"kind": "fix_loop", "playbook_id": "hook_first_frame",
         "verified": False}, outcomes)
    assert weights["hook_first_frame"] == pytest.approx(1.0)
    weights = record_outcome(
        {"kind": "fix_loop", "playbook_id": "hook_formula_rotate",
         "verified": True}, outcomes)
    assert weights["hook_formula_rotate"] == pytest.approx(1.1)
    # Persisted next to outcomes and reloadable; higher weight wins.
    loaded = load_weights(outcomes.parent / "playbook_weights.json")
    assert loaded == weights
    proposal = propose_fix(_hook_failure(),
                           model_fn=lambda f, feedback="": None,
                           weights=loaded)
    assert proposal["playbook_id"] == "hook_formula_rotate"
    assert len(read_outcomes(outcomes)) == 3


# --------------------------------------------------------- standup actions
def test_standup_action_execution_and_next_day_verify(channel, outcomes):
    standup = {"action_items": [
        {"owner": "pdf_agent", "monitor": "community_agent",
         "action": "Regenerate stale keyword PDF",
         "deadline": "2026-12-25T16:00:00+05:30", "blocker_id": "b1"},
        {"owner": "hook_agent", "monitor": "fact_check",
         "action": "Ship 3 new hook candidates",
         "deadline": "2026-12-25T16:00:00+05:30", "blocker_id": "b2"},
    ]}
    executed = execute_standup_actions(standup, channel,
                                       outcomes_path=outcomes)
    assert len(executed) == 2
    assert all(e["status"] == "claimed" for e in executed)
    # Idempotent re-execution.
    assert len(execute_standup_actions(standup, channel,
                                       outcomes_path=outcomes)) == 2
    assert len(channel.open_tasks()) == 2

    # Next day: one done, one still claimed.
    channel.complete_task(executed[0]["task_id"], "pdf_agent",
                          note="PDF regenerated, URL live.")
    report = verify_standup_actions(executed, channel,
                                    outcomes_path=outcomes)
    verdicts = {r["owner"]: r["verification"] for r in report}
    assert verdicts == {"pdf_agent": "verified", "hook_agent": "failed"}
    # Verification posted to the channel.
    standup_msgs = [m for m in channel.read_channel()
                    if m["type"] == "standup"]
    assert standup_msgs and "verified" in standup_msgs[-1]["body"]


def test_dry_run_cycle_writes_nothing(channel, outcomes):
    report = run_autonomy_cycle(channel=channel,
                                analytics_history=_analytics(),
                                outcomes_path=outcomes, dry_run=True)
    assert report["dry_run"] is True
    assert report["failures"]
    assert all(t["task_status"] == "would_create" for t in report["tasks"])
    assert channel.open_tasks() == []
    assert not outcomes.exists()


# --------------------------------------------------------------- meet bot
def test_turn_queue_blocker_priority_and_ceo_interrupt():
    queue = TurnQueue()
    queue.enqueue("hook_agent", "Hook update")
    queue.enqueue("scriptwriter", "Script update")
    queue.blocker("pdf_agent", "PDF link is down")
    assert queue.next_turn().agent == "pdf_agent"  # blocker jumps queue
    assert queue.next_turn().agent == "hook_agent"

    queue.enqueue("motion_agent", "Motion update")
    queue.ceo_interrupt("CEO: focus on hooks today")
    assert queue.paused is True
    ceo = queue.next_turn()
    assert ceo.agent == "ceo" and ceo.kind == "ceo_interrupt"
    assert queue.paused is False  # resumes after CEO turn
    assert [t.agent for t in queue.drain()] == [
        "scriptwriter", "motion_agent"]


def test_dry_run_script_has_20_agents_chat_lines_and_meet_link(monkeypatch):
    monkeypatch.delenv("MEET_LINK", raising=False)
    script = build_standup_script(date="2026-12-24")
    assert script["dry_run"] is True
    assert script["agent_count"] == 20
    assert script["meet_link"] == DEFAULT_MEET_LINK
    assert DEFAULT_MEET_LINK in script["chat_messages"][0] or \
        DEFAULT_MEET_LINK in script["turns"][0]["text"]
    assert "16:00" in script["schedule"]
    agent_turns = [t for t in script["turns"]
                   if t["agent"] in meet_bot.AGENT_IDS]
    assert len(agent_turns) == 20
    assert len({t["voice"] for t in agent_turns}) == 20  # distinct voices
    for turn in agent_turns:
        assert turn["chat"].startswith(f"[{turn['name']}] update:")
    assert script["bot_name"] == "Data AI Mentor Agents"
    assert any("20 browsers" in note for note in script["notes"])


def test_stt_tts_graceful_unavailable(tmp_path, monkeypatch):
    assert transcribe_audio(None, backend="none")["status"] == "unavailable"
    missing = transcribe_audio(tmp_path / "nope.wav")
    assert missing["status"] == "unavailable" and missing["reason"]
    monkeypatch.setenv("KOKORO_MODEL", str(tmp_path / "missing.onnx"))
    monkeypatch.setenv("KOKORO_VOICES", str(tmp_path / "missing.bin"))
    tts = synthesize_turn("Hello standup", "am_michael",
                          tmp_path / "turn.wav")
    assert tts["status"] == "unavailable" and tts["reason"]
    commands = virtual_mic_commands("turn.wav")
    flat = [" ".join(c) for c in commands]
    assert any("module-null-sink" in c for c in flat)
    assert any(c.startswith("ffmpeg") and "pulse" in c for c in flat)


# -------------------------------------------------------------- MCP tools
def test_mcp_tool_dispatch_dry_run(channel):
    session = MeetSession()  # dry-run default
    joined = call_tool("meet_join", {}, session=session)
    assert joined["status"] == "joined" and joined["dry_run"] is True
    assert joined["host_admission"] == "simulated_dry_run"
    assert joined["meet_link"] == DEFAULT_MEET_LINK

    spoken = call_tool("meet_speak",
                       {"agent": "hook_agent", "text": "Hook locked."},
                       session=session)
    assert spoken["status"] == "ok" and spoken["voice"] == "am_adam"
    assert spoken["chat"] == "[HookAgent] update: Hook locked."

    posted = call_tool("meet_chat_post",
                       {"agent": "pdf_agent", "text": "PDF live."},
                       session=session)
    assert posted["status"] == "ok" and posted["dry_run"] is True
    read = call_tool("meet_chat_read", {}, session=session)
    assert read["total"] == 2
    assert read["messages"][0]["message"].startswith("[HookAgent] update:")

    heard = call_tool("meet_listen_transcript",
                      {"speaker": "ceo",
                       "text": "Decision: hooks first. "
                               "Action: @hook_agent ship 3 hooks"},
                      session=session)
    assert heard["status"] == "ok" and heard["transcript"]

    presented = call_tool(
        "meet_present",
        {"board_html": "<title>Standup board</title><h1>Today</h1>"},
        session=session)
    assert presented["status"] == "presented"
    assert presented["title"] == "Standup board"

    events = call_tool("meet_events", {}, session=session)
    kinds = [e["event"] for e in events["events"]]
    assert "participant_joined" in kinds
    assert "speaker_started" in kinds and "chat_posted" in kinds
    assert "presented" in kinds

    minutes = call_tool("meet_minutes", {"post_to_channel": False},
                        session=session)
    assert minutes["status"] == "ok"
    assert minutes["minutes"]["decisions"] == ["hooks first."]
    assert minutes["minutes"]["action_items"][0]["owner"] == "hook_agent"

    left = call_tool("meet_leave", {}, session=session)
    assert left["status"] == "left" and left["was_joined"] is True

    unknown = call_tool("meet_dance", {}, session=session)
    assert unknown["status"] == "error" and "unknown tool" in unknown["reason"]
    bad_args = call_tool("meet_speak", {"agent": "hook_agent"},
                         session=session)
    assert bad_args["status"] == "error"

    names = {t["name"] for t in list_tools()}
    assert {"meet_join", "meet_speak", "meet_chat_post", "meet_chat_read",
            "meet_listen_transcript", "meet_present", "meet_leave"} <= names
    assert set(TOOLS) == names


def test_minutes_extraction_posts_to_channel(channel):
    session = MeetSession()
    call_tool("meet_join", {}, session=session)
    call_tool("meet_speak",
              {"agent": "caption_cta",
               "text": "Caption shipped. Blocker: PDF link stale. "
                       "Action: @pdf_agent regenerate the PDF"},
              session=session)
    minutes = extract_minutes(session)
    assert minutes["action_items"][0]["owner"] == "pdf_agent"
    assert minutes["blockers"]

    result = extract_and_post_minutes(session, channel=channel)
    assert result["posted"] is True
    assert len(result["task_ids"]) == 1
    tasks = channel.open_tasks(owner="pdf_agent")
    assert tasks and tasks[0]["status"] == "claimed"
    assert any(m["type"] == "standup" for m in channel.read_channel())
