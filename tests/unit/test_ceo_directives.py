from content_platform.agent_channel.channel import AgentChannel
from content_platform.autonomy.ceo import (parse_ceo_directives,
                                           run_ceo_directive_flow)


def test_parse_ceo_directive_owner_deadline_override():
    directives = parse_ceo_directives(
        "@hook_agent urgent: ship 3 pain hooks by tomorrow. "
        "Nice work everyone.",
        known_agents={"hook_agent", "pdf_agent"})
    assert len(directives) == 1
    assert directives[0]["owner"] == "hook_agent"
    assert directives[0]["priority"] == "ceo"
    assert directives[0]["override"] is True
    assert directives[0]["due"]


def test_ceo_directive_task_execution_verified_report(tmp_path):
    channel = AgentChannel(tmp_path / "channel.jsonl")
    result = run_ceo_directive_flow(
        channel, "@pdf_agent regenerate the stale PDF by tomorrow",
        executor=lambda item: {"pdf": "reel-hooks.pdf", "pages": 12},
        verifier=lambda item, out: out["pages"] > 0,
        known_agents={"pdf_agent"})
    assert result["verified"] == 1 and result["blocked"] == 0
    messages = channel.read_channel()
    assert any(m["type"] == "task" and m["owner"] == "pdf_agent"
               and m["meta"].get("priority") == "ceo" for m in messages)
    assert any("done + verified" in m["body"] for m in messages)


def test_ceo_directive_failure_reports_blocker(tmp_path):
    channel = AgentChannel(tmp_path / "channel.jsonl")
    result = run_ceo_directive_flow(
        channel, "@hook_agent fix the opening hook",
        executor=lambda item: (_ for _ in ()).throw(RuntimeError("render down")),
        known_agents={"hook_agent"})
    assert result["blocked"] == 1
    assert any("Blocker: CEO directive" in m["body"]
               for m in channel.read_channel())
