import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("post_guardian", Path(__file__).resolve().parents[1] / "scripts" / "post_guardian.py")
pg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pg)


def test_reel_on_instagram_means_nothing_to_do():
    assert pg.decide([{"id": "1"}], [{"status": "completed", "conclusion": "failure", "event": "schedule"}])[0] == "ok"


def test_waits_while_a_run_is_going():
    assert pg.decide([], [{"status": "in_progress", "event": "schedule"}])[0] == "wait"


def test_retries_once_after_a_failed_run_then_opens_an_issue():
    sched = {"status": "completed", "conclusion": "failure", "event": "schedule"}
    assert pg.decide([], [sched])[0] == "retry"
    assert pg.decide([], [])[0] == "retry"
    retry = {"status": "completed", "conclusion": "success", "event": "workflow_dispatch"}
    assert pg.decide([], [retry, sched])[0] == "issue"
