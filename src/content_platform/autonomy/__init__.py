"""Autonomous company: self-rectifying loop + Meet facilitator.

``loop`` detects failures/analytics drops, assigns owned tasks in the
common agent channel, drives gated fixes (proposed -> tested ->
pr_open -> merged -> verified) and learns playbook weights.
``meet_bot`` is the dry-run-default Meet facilitator: one bot speaks
as the 20 named agents in turn, exposed as MCP-callable tools.

Free/open-source only, no Muse inference at runtime. See
``docs/AUTONOMOUS_COMPANY.md`` and ``skills/autonomous-company/``.
"""
from content_platform.autonomy.loop import (
    AGENTS,
    FAILURE_OWNERS,
    GATE_STATES,
    MANAGERS,
    PLAYBOOKS,
    FallbackChannel,
    create_tasks_for_failures,
    detect_failures,
    execute_standup_actions,
    load_weights,
    open_channel,
    propose_fix,
    read_outcomes,
    record_outcome,
    run_autonomy_cycle,
    run_fix_loop,
    task_status,
    verify_standup_actions,
)
from content_platform.autonomy.meet_bot import (
    BOT_NAME,
    DEFAULT_MEET_LINK,
    STANDUP_SCHEDULE,
    TOOLS,
    MeetFacilitator,
    MeetSession,
    TurnQueue,
    build_standup_script,
    call_tool,
    extract_and_post_minutes,
    extract_minutes,
    generate_dry_run,
    list_tools,
    meet_chat_post,
    meet_chat_read,
    meet_join,
    meet_leave,
    meet_listen_transcript,
    meet_present,
    meet_speak,
    transcribe_audio,
    virtual_mic_commands,
)

__all__ = [
    "AGENTS", "FAILURE_OWNERS", "GATE_STATES", "MANAGERS", "PLAYBOOKS",
    "FallbackChannel", "create_tasks_for_failures", "detect_failures",
    "execute_standup_actions", "load_weights", "open_channel",
    "propose_fix", "read_outcomes", "record_outcome",
    "run_autonomy_cycle", "run_fix_loop", "task_status",
    "verify_standup_actions",
    "BOT_NAME", "DEFAULT_MEET_LINK", "STANDUP_SCHEDULE", "TOOLS",
    "MeetFacilitator", "MeetSession", "TurnQueue",
    "build_standup_script", "call_tool", "extract_and_post_minutes",
    "extract_minutes", "generate_dry_run", "list_tools",
    "meet_chat_post", "meet_chat_read", "meet_join", "meet_leave",
    "meet_listen_transcript", "meet_present", "meet_speak",
    "transcribe_audio", "virtual_mic_commands",
]
