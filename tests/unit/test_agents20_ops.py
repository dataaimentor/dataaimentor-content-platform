"""20-agent roster, audit trail, warn-not-block, ops monitor/playbooks."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from content_platform.agents.motion_studio import MotionStudio, contrast_ratio
from content_platform.agents.registry import AGENTS
from content_platform.ops.monitor import (
    CATEGORIES, classify_failure, decide_action, load_playbooks,
    monitor_once, playbook_for,
)

ROOT = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)


def make_spec(**over):
    spec = {
        "topic": "Spark OOM", "archetype": "motion_tutorial",
        "hook": "Spark OOM? More memory won't fix it.",
        "references": ["https://spark.apache.org"],
        "voiceover_script": "one two three",
        "scenes": [
            {"scene_type": t, "headline": "Fix it now",
             "narration": "words here", "duration_sec": 3.5,
             "keyword": "SPARKOOM" if t == "cta" else ""}
            for t in ["hook", "promise", "unlock", "mechanism", "unlock",
                      "mechanism", "unlock", "mechanism", "payoff", "cta"]],
    }
    spec.update(over)
    return spec


# --- registry -----------------------------------------------------------
def test_exactly_20_agents_with_skills_and_fallbacks():
    assert len(AGENTS) == 20
    assert len({a.id for a in AGENTS}) == len({a.name for a in AGENTS}) == 20
    skills = {s["id"] for s in json.loads(
        (ROOT / "skills/registry.json").read_text())["skills"]}
    for agent in AGENTS:
        assert agent.skill in skills, agent
        assert (ROOT / "skills" / agent.skill / "SKILL.md").exists(), agent
        assert agent.role and agent.inputs and agent.outputs and agent.fallback
        assert agent.implementation in {"real", "wrapper", "scaffold"}


def test_motion_studio_invokes_all_20_with_audit():
    out = MotionStudio().run(make_spec(), {})
    ms = out["motion_studio"]
    assert [e["agent"] for e in ms["agent_audit"]] == [a.id for a in AGENTS]
    assert all(e["skill"] and e["status"] in
               {"ok", "warn", "fallback", "blocked_catastrophic"}
               for e in ms["agent_audit"])
    assert ms["blockers"] == []  # clean spec publishes


def test_warn_not_block_and_catastrophic_fact_check():
    # Clutter/structure problems -> warnings only, no blockers.
    spec = make_spec()
    spec["scenes"][0]["headline"] = " ".join(["word"] * 30)
    ms = MotionStudio().run(spec, {})["motion_studio"]
    assert ms["warnings"] and ms["blockers"] == []
    # Unsupported claim -> catastrophic blocker recorded (QualityGate enforces).
    bad = make_spec(hook="This runs 10x faster than Spark")
    ms = MotionStudio().run(bad, {})["motion_studio"]
    assert ms["blockers"]
    entry = next(e for e in ms["agent_audit"] if e["agent"] == "fact_check")
    assert entry["status"] == "blocked_catastrophic"


def test_agent_failure_falls_back_not_raises(monkeypatch):
    studio = MotionStudio()
    monkeypatch.setattr(studio.palette_agent, "review",
                        lambda spec: (_ for _ in ()).throw(RuntimeError("boom")))
    ms = studio.run(make_spec(), {})["motion_studio"]
    entry = next(e for e in ms["agent_audit"] if e["agent"] == "palette_agent")
    assert entry["status"] == "fallback" and "boom" in entry["warnings"][0]
    assert len(ms["agent_audit"]) == 20


def test_palette_contrast_math():
    assert contrast_ratio("#ffffff", "#000000") == 21.0
    assert contrast_ratio("nope", "#000000") is None


# --- ops classifier / playbooks ----------------------------------------
def test_classifier_known_categories():
    cases = {
        "model_id": "Error: model google/gemini-x not found (400)",
        "font_fetch": "urlretrieve failed for SpaceGrotesk.ttf font fetch",
        "render_timeout": "Remotion render timed out after 900s",
        "qa_block": "item qa_blocked by quality gate",
        "publish_meta": "Meta publish failed: media container error",
        "disk": "OSError: No space left on device",
        "tts": "edge-tts close code 1006, no audio produced",
        "unknown": "something entirely new exploded",
    }
    for expected, text in cases.items():
        assert classify_failure(text) == expected, text
    assert set(cases) == set(CATEGORIES)


def test_playbooks_cover_all_categories():
    playbooks = load_playbooks()
    for category in CATEGORIES:
        pb = playbook_for(category, playbooks)
        assert pb["max_attempts"] >= 1 and "auto_fix" in pb
    assert playbook_for("qa_block", playbooks)["rerun"] is False


def test_decide_action_backoff_and_exhaustion():
    pb = playbook_for("render_timeout")  # max 2, backoff 600s
    fresh = {"run_attempt": 1, "updated_at": NOW.isoformat()}
    d = decide_action(fresh, "render_timeout", pb, now=NOW)
    assert d["rerun"] is False and d["defer_seconds"] > 0
    old = {"run_attempt": 1,
           "updated_at": (NOW - timedelta(hours=2)).isoformat()}
    assert decide_action(old, "render_timeout", pb, now=NOW)["rerun"] is True
    exhausted = {"run_attempt": 2, "updated_at": old["updated_at"]}
    d = decide_action(exhausted, "render_timeout", pb, now=NOW)
    assert d["rerun"] is False and d["issue"] is True


class FakeClient:
    repo = "dataaimentor/dataaimentor-content-platform"

    def __init__(self, runs, jobs_text=""):
        self.runs, self.jobs_text = runs, jobs_text
        self.reruns, self.issues = [], []

    def list_runs(self, per_page=30):
        return self.runs

    def list_jobs(self, run_id):
        return [{"name": self.jobs_text, "conclusion": "failure", "steps": []}]

    def fetch_log_text(self, run_id, cap_bytes=2_000_000):
        return self.jobs_text

    def rerun_failed_jobs(self, run_id):
        self.reruns.append(run_id)

    def find_open_issue(self, marker):
        return None

    def create_issue(self, title, body):
        self.issues.append(title)
        return {"html_url": "https://example.invalid/issues/1"}


def _run(run_id, attempt=1, name="Daily Standard Reels"):
    return {"id": run_id, "name": name, "conclusion": "failure",
            "run_attempt": attempt, "html_url": f"https://x/{run_id}",
            "created_at": (NOW - timedelta(hours=3)).isoformat(),
            "updated_at": (NOW - timedelta(hours=3)).isoformat()}


def test_monitor_reruns_then_issues_and_alerts(tmp_path):
    alerts = tmp_path / "alerts.jsonl"
    client = FakeClient([_run(1)], "Remotion render timed out")
    report = monitor_once(client, alerts_path=alerts, now=NOW)
    assert client.reruns == [1] and client.issues == []
    assert report["actions"][0]["category"] == "render_timeout"
    assert json.loads(alerts.read_text().splitlines()[0])["run_id"] == 1

    exhausted = FakeClient([_run(2, attempt=2)], "Remotion render timed out")
    monitor_once(exhausted, alerts_path=alerts, now=NOW)
    assert exhausted.reruns == [] and len(exhausted.issues) == 1

    dry = FakeClient([_run(3)], "No space left on device")
    monitor_once(dry, dry_run=True, alerts_path=alerts, now=NOW)
    assert dry.reruns == [] and dry.issues == []


def test_monitor_skips_itself_and_successes(tmp_path):
    client = FakeClient([_run(9, name="Ops Monitor (self-healing)"),
                         {**_run(10), "conclusion": "success"}],
                        "No space left on device")
    report = monitor_once(client, alerts_path=tmp_path / "a.jsonl", now=NOW)
    assert report["actions"] == [] and client.reruns == []


def test_ensure_fonts_fallback_copies_committed(tmp_path, monkeypatch):
    from content_platform.renderers import remotion_renderer as rr
    fonts = tmp_path / "fonts"
    fonts.mkdir()
    (fonts / "Poppins-Bold.ttf").write_bytes(b"x" * 20000)
    (fonts / "Poppins-Regular.ttf").write_bytes(b"x" * 20000)
    (fonts / "JetBrainsMono-Regular.ttf").write_bytes(b"x" * 20000)
    monkeypatch.setattr(rr.urllib.request, "urlretrieve",
                        lambda url, dest: (_ for _ in ()).throw(OSError("net down")))
    fell_back = rr.ensure_fonts(tmp_path, retries=1)
    assert set(fell_back) == set(rr._FONT_URLS)
    assert (fonts / "SpaceGrotesk.ttf").stat().st_size == 20000
