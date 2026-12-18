"""Ops/autonomous workflow monitor: classify -> playbook -> self-heal.

Polls GitHub Actions runs (stdlib urllib, GITHUB_TOKEN env), classifies
failures into known categories, applies config/ops_playbooks.json:
rerun failed jobs with exponential backoff up to max_attempts, append an
alert to data/ops/alerts.jsonl always, and open a GitHub issue (deduped
by run id) when self-heal is exhausted or unsafe — where the token
permits; permission failures are recorded, never raised.

Runs three ways, no new workflow required:
  * scripts/workflow_monitor.py            (manual / cron / Actions)
  * OPS_MONITOR=1 scripts/run_pipeline.py  (hooked into pipeline entry)
  * .github/workflows/ops_monitor.yml      (if/when workflow push allowed)

Honesty: auto_fix entries in playbooks that live in render/pipeline code
(font fallback, model mock fallback, v2 render, QA warn) execute there;
this monitor's own executed actions are rerun + issue + alert + the
local font/model checks in apply_local_playbook().
"""
from __future__ import annotations

import io
import json
import os
import re
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[3]
PLAYBOOKS_PATH = ROOT / "config" / "ops_playbooks.json"
ALERTS_PATH = ROOT / "data" / "ops" / "alerts.jsonl"
STATE_PATH = ROOT / "data" / "ops" / "state.json"
API = "https://api.github.com"

# Ordered: specific before generic. First match wins.
_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("disk", re.compile(r"no space left|disk (full|quota)|ENOSPC", re.I)),
    ("font_fetch", re.compile(
        r"font.*(fetch|download|missing|not found)|urlretrieve.*font|"
        r"SpaceGrotesk|Archivo\.ttf|Sora\.ttf|Manrope\.ttf|IBMPlexMono|"
        r"failed to load.*font|FontFace", re.I)),
    ("model_id", re.compile(
        r"model.*(not found|unknown|invalid|does not exist)|unknown model|"
        r"INSTAGRAM_CONTENT_MODEL|ModelPolicyError|invalid model id|"
        r"400.*model|model.*400", re.I)),
    ("tts", re.compile(
        r"edge[-_ ]?tts|piper|text.to.speech|\bTTS\b|no audio|silent audio|"
        r"close code 1006", re.I)),
    ("render_timeout", re.compile(
        r"remotion.*(timeout|timed out)|render.*(timeout|timed out)|"
        r"timed out.*(render|ffmpeg|playwright)|TimeoutExpired|"
        r"job.*cancelled.*time|exceeded.*maximum execution time", re.I)),
    ("qa_block", re.compile(
        r"qa_blocked|quality gate.*(block|reject)|QA blocked|"
        r"catastrophic.*blocker|exact duplicate reel", re.I)),
    ("publish_meta", re.compile(
        r"meta.*(publish|token|container)|instagram.*(publish|api|token)|"
        r"graph\.facebook|publish.*(failed|error)|media container", re.I)),
]
CATEGORIES = [c for c, _ in _PATTERNS] + ["unknown"]


def classify_failure(text: str, workflow_name: str = "") -> str:
    """Map log/job text to a playbook category ('unknown' if no match)."""
    haystack = f"{workflow_name}\n{text or ''}"
    for category, pattern in _PATTERNS:
        if pattern.search(haystack):
            return category
    return "unknown"


def load_playbooks(path: Path | None = None) -> dict[str, Any]:
    try:
        return json.loads((path or PLAYBOOKS_PATH).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"categories": {}}


def playbook_for(category: str, playbooks: dict[str, Any] | None = None) -> dict[str, Any]:
    cats = (playbooks or load_playbooks()).get("categories", {})
    return dict(cats.get(category) or cats.get("unknown") or
                {"rerun": True, "max_attempts": 2, "backoff_base_seconds": 300,
                 "issue": True, "auto_fix": [], "manual_steps": []})


def backoff_seconds(playbook: dict[str, Any], attempt: int) -> int:
    base = int(playbook.get("backoff_base_seconds", 300))
    return min(base * (2 ** max(0, attempt - 1)), 3600) if base else 0


def decide_action(run: dict[str, Any], category: str,
                  playbook: dict[str, Any], now: datetime | None = None) -> dict[str, Any]:
    """Pure decision: rerun / defer (backoff) / issue / alert-only."""
    now = now or datetime.now(timezone.utc)
    attempt = int(run.get("run_attempt") or 1)
    max_attempts = int(playbook.get("max_attempts", 2))
    decision: dict[str, Any] = {"category": category, "attempt": attempt,
                                "max_attempts": max_attempts, "rerun": False,
                                "defer_seconds": 0, "issue": False,
                                "reason": ""}
    if not playbook.get("rerun"):
        decision["issue"] = bool(playbook.get("issue"))
        decision["reason"] = "playbook: no rerun (same input would fail again)"
        return decision
    if attempt >= max_attempts:
        decision["issue"] = bool(playbook.get("issue"))
        decision["reason"] = f"self-heal exhausted ({attempt}/{max_attempts} attempts)"
        return decision
    wait = backoff_seconds(playbook, attempt)
    updated = _parse_ts(run.get("updated_at"))
    if updated and wait:
        elapsed = (now - updated).total_seconds()
        if elapsed < wait:
            decision["defer_seconds"] = int(wait - elapsed)
            decision["reason"] = f"backoff: retry in {decision['defer_seconds']}s"
            return decision
    decision["rerun"] = True
    decision["reason"] = f"rerun failed jobs (attempt {attempt + 1}/{max_attempts})"
    return decision


def _parse_ts(value: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None


class GitHubClient:
    """Minimal Actions/Issues client. opener injectable for tests."""

    def __init__(self, token: str, repo: str,
                 opener: Callable[..., Any] | None = None) -> None:
        self.token, self.repo = token, repo
        self._open = opener or urllib.request.urlopen

    def _request(self, method: str, path: str,
                 payload: dict[str, Any] | None = None) -> Any:
        req = urllib.request.Request(
            f"{API}/repos/{self.repo}{path}", method=method,
            data=json.dumps(payload).encode() if payload is not None else None,
            headers={"Authorization": f"Bearer {self.token}",
                     "Accept": "application/vnd.github+json",
                     "X-GitHub-Api-Version": "2022-11-28",
                     "Content-Type": "application/json"})
        with self._open(req, timeout=30) as resp:
            body = resp.read()
        return json.loads(body) if body else {}

    def list_runs(self, per_page: int = 30) -> list[dict[str, Any]]:
        data = self._request("GET", f"/actions/runs?per_page={per_page}")
        return list(data.get("workflow_runs", []))

    def list_jobs(self, run_id: int) -> list[dict[str, Any]]:
        data = self._request("GET", f"/actions/runs/{run_id}/jobs")
        return list(data.get("jobs", []))

    def rerun_failed_jobs(self, run_id: int) -> None:
        self._request("POST", f"/actions/runs/{run_id}/rerun-failed-jobs", {})

    def fetch_log_text(self, run_id: int, cap_bytes: int = 2_000_000) -> str:
        """Run logs arrive as a zip; extract text capped, '' on any failure."""
        req = urllib.request.Request(
            f"{API}/repos/{self.repo}/actions/runs/{run_id}/logs",
            headers={"Authorization": f"Bearer {self.token}",
                     "Accept": "application/vnd.github+json"})
        try:
            with self._open(req, timeout=60) as resp:
                blob = resp.read(cap_bytes)
            texts = []
            with zipfile.ZipFile(io.BytesIO(blob)) as zf:
                for name in zf.namelist()[:20]:
                    texts.append(zf.read(name)[:cap_bytes].decode(
                        "utf-8", "replace"))
            return "\n".join(texts)[:cap_bytes]
        except Exception:  # noqa: BLE001 - classification falls back to jobs
            return ""

    def find_open_issue(self, marker: str) -> dict[str, Any] | None:
        data = self._request("GET", "/issues?state=open&labels=ops&per_page=50")
        for issue in data if isinstance(data, list) else []:
            if marker in str(issue.get("title", "")):
                return issue
        return None

    def create_issue(self, title: str, body: str) -> dict[str, Any]:
        return self._request("POST", "/issues",
                             {"title": title, "body": body, "labels": ["ops"]})


def append_alert(alert: dict[str, Any], path: Path | None = None) -> None:
    target = path or ALERTS_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(alert, ensure_ascii=False) + "\n")


def apply_local_playbook(category: str, repo_root: Path | None = None) -> list[str]:
    """Executed local fixes (cheap, safe); recommendations otherwise."""
    root = repo_root or ROOT
    actions: list[str] = []
    if category == "font_fetch":
        try:
            from content_platform.renderers.remotion_renderer import ensure_fonts
            fell_back = ensure_fonts(root)
            actions.append(f"ensure_fonts ran; fallbacks used: {fell_back or 'none'}")
        except Exception as exc:  # noqa: BLE001
            actions.append(f"ensure_fonts failed ({exc}); v2 renderer fallback applies")
    elif category == "model_id":
        model = os.environ.get("INSTAGRAM_CONTENT_MODEL", "")
        try:
            registry = json.loads(
                (root / "config" / "model_registry.json").read_text(encoding="utf-8"))
            known = set(registry.get("aliases", {})) | set(registry.get("models", {}))
        except (OSError, ValueError):
            known = set()
        if model and model not in known and "/" in model:
            actions.append(f"model {model!r} is a raw vendor/model id: ModelRouter "
                           "accepts it with mock fallback; verify it exists at provider")
        elif model and model not in known:
            actions.append(f"model {model!r} not in registry: unset "
                           "INSTAGRAM_CONTENT_MODEL to use workflow default/mock")
        else:
            actions.append("model id resolves in registry; failure likely provider-side")
    elif category == "render_timeout":
        actions.append("fallback chain in code: Remotion -> v2 frames; "
                       "set MOTION_RENDERER=v2 or raise REMOTION_TIMEOUT_SEC if repeats")
    elif category == "qa_block":
        actions.append("QA is warn-not-block except catastrophic; verify blocker "
                       "class in archive qa_report before changing thresholds")
    elif category == "tts":
        actions.append("renderer TTS retry ladder + fallback WAV already applied; "
                       "consider TTS_BACKEND=piper")
    elif category == "disk":
        actions.append("rerun lands on fresh runner; keep renders in workspace, not /tmp")
    elif category == "publish_meta":
        actions.append("executor reconciles uncertain Meta outcomes; validate token "
                       "with publish_scheduled.py --validate-meta if repeats")
    return actions


def monitor_once(client: GitHubClient, *, dry_run: bool = False,
                 lookback_hours: int = 48, alerts_path: Path | None = None,
                 playbooks: dict[str, Any] | None = None,
                 now: datetime | None = None,
                 fetch_logs: bool = True) -> dict[str, Any]:
    """One poll: classify recent failed runs, self-heal, alert, issue."""
    now = now or datetime.now(timezone.utc)
    playbooks = playbooks or load_playbooks()
    report: dict[str, Any] = {"checked_at": now.isoformat(), "repo": client.repo,
                              "dry_run": dry_run, "runs_seen": 0, "actions": []}
    cutoff = now - timedelta(hours=lookback_hours)
    for run in client.list_runs():
        report["runs_seen"] += 1
        if run.get("conclusion") not in ("failure", "timed_out", "cancelled"):
            continue
        if "ops" in str(run.get("name", "")).lower() and \
                "monitor" in str(run.get("name", "")).lower():
            continue  # never heal ourselves into a loop
        created = _parse_ts(run.get("created_at"))
        if created and created < cutoff:
            continue
        run_id = int(run["id"])
        text = ""
        try:
            jobs = client.list_jobs(run_id)
            text = "\n".join(
                f"{j.get('name')} {j.get('conclusion')} " +
                " ".join(f"{s.get('name')} {s.get('conclusion')}"
                         for s in j.get("steps", []) or [])
                for j in jobs)
        except Exception as exc:  # noqa: BLE001
            text = f"jobs fetch failed: {exc}"
        if fetch_logs:
            text += "\n" + client.fetch_log_text(run_id)
        category = classify_failure(text, str(run.get("name", "")))
        playbook = playbook_for(category, playbooks)
        decision = decide_action(run, category, playbook, now=now)
        action: dict[str, Any] = {
            "run_id": run_id, "workflow": run.get("name"),
            "url": run.get("html_url"), "conclusion": run.get("conclusion"),
            **decision, "auto_fix": playbook.get("auto_fix", []),
            "local_actions": apply_local_playbook(category) if not dry_run else [],
            "executed": []}
        if decision["rerun"] and not dry_run:
            try:
                client.rerun_failed_jobs(run_id)
                action["executed"].append("rerun_failed_jobs")
            except Exception as exc:  # noqa: BLE001 - token may lack actions:write
                action["executed"].append(f"rerun_failed: {exc}")
                decision["issue"] = bool(playbook.get("issue", True))
        if decision["issue"] and not dry_run:
            marker = f"[ops:{category}] run {run_id}"
            try:
                if client.find_open_issue(marker):
                    action["executed"].append("issue_exists")
                else:
                    issue = client.create_issue(
                        f"{marker} {run.get('name')} failed",
                        f"Workflow run {run.get('html_url')} classified "
                        f"`{category}`.\n\nDecision: {decision['reason']}\n\n"
                        f"Auto-fix playbook: {playbook.get('auto_fix')}\n\n"
                        f"Manual steps: {playbook.get('manual_steps')}\n\n"
                        "Opened by ops workflow monitor (self-heal exhausted/unsafe).")
                    action["executed"].append(f"issue_created: {issue.get('html_url')}")
            except Exception as exc:  # noqa: BLE001 - token may lack issues:write
                action["executed"].append(f"issue_failed: {exc}")
        report["actions"].append(action)
        if not dry_run:
            append_alert({"ts": now.isoformat(), **action}, alerts_path)
    return report


def monitor_from_env(dry_run: bool = False) -> dict[str, Any]:
    """Env entry: GITHUB_TOKEN + GITHUB_REPOSITORY (Actions) or OPS_REPO."""
    token = os.environ.get("GITHUB_TOKEN", "")
    repo = (os.environ.get("OPS_REPO") or os.environ.get("GITHUB_REPOSITORY")
            or load_playbooks().get("default_repo", ""))
    if not token:
        return {"skipped": "GITHUB_TOKEN not set", "actions": []}
    return monitor_once(GitHubClient(token, repo), dry_run=dry_run,
                        lookback_hours=int(os.environ.get("OPS_LOOKBACK_HOURS", "48")))
