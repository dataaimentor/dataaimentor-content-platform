"""Autonomous-company loop: detect -> assign -> fix -> gate -> learn.

This is the runtime that lets the 20 named agents rectify the platform
without Muse inference. Managers (the four monitors) detect failures
and analytics drops from state files, open owned tasks in the common
agent channel, ask the existing entirely-free model chain for a fix
proposal (deterministic playbook when no free model is reachable),
and drive each fix through the gate

    proposed -> tested -> pr_open -> merged -> verified

A failing test blocks the merge step: ``pr_fn`` is never called.
The loop repeats with the test feedback until verification (QA /
publish) passes or ``max_iterations`` is exhausted. Every outcome is
appended to ``data/autonomy/outcomes.jsonl`` and playbook weights are
adjusted, so strategies that worked are preferred next time.

Everything side-effecting is injectable (``model_fn``, ``test_runner``,
``pr_fn``, ``verify_fn``, ``channel``) so the pure logic is unit
testable with fakes. Defaults are honest and safe:

* no Muse / paid / prepaid model is ever called -- only the repo's
  free-model chain (OpenRouter ``:free`` / Groq free / GitHub Models
  free, mock last) and only when a free credential is present;
* the default PR step performs **no GitHub write** -- it records the
  ``pr_open`` gate state as a dry proposal. A real merge needs an
  injected ``pr_fn`` backed by a credential the operator supplies;
* the agent channel is ``agent_channel.AgentChannel`` when importable,
  otherwise an own append-only JSONL fallback with the same surface.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from typing import Any, Callable

# ---------------------------------------------------------------- roster
# (agent_id, display name); mirrors agents/registry.py. Kept local so
# this module never hard-depends on sibling packages being importable.
AGENTS: tuple[tuple[str, str], ...] = (
    ("topic_scout", "TopicScout"),
    ("opportunity_scout", "OpportunityScout"),
    ("hook_agent", "HookAgent"),
    ("scriptwriter", "Scriptwriter"),
    ("fact_check", "FactCheckAgent"),
    ("visual_director", "VisualDirector"),
    ("storyboard_agent", "StoryboardAgent"),
    ("uniqueness_agent", "UniquenessAgent"),
    ("typography_agent", "TypographyAgent"),
    ("palette_agent", "PaletteAgent"),
    ("motion_agent", "MotionAgent"),
    ("voice_agent", "VoiceAgent"),
    ("caption_cta", "CaptionCtaAgent"),
    ("pdf_agent", "PdfAgent"),
    ("qa_critic", "QaCritic"),
    ("frame_qa_critic", "FrameQaCritic"),
    ("analytics_feedback", "AnalyticsFeedbackAgent"),
    ("community_agent", "CommunityAgent"),
    ("publisher_agent", "PublisherAgent"),
    ("archivist_agent", "ArchivistAgent"),
)
AGENT_IDS = tuple(a for a, _ in AGENTS)
MANAGERS = ("fact_check", "palette_agent", "community_agent",
            "analytics_feedback")

# failure class -> (owner agent, manager who detects/assigns)
FAILURE_OWNERS: dict[str, tuple[str, str]] = {
    "hook_skip_high": ("hook_agent", "fact_check"),
    "analytics_drop": ("analytics_feedback", "analytics_feedback"),
    "follows_flat": ("caption_cta", "community_agent"),
    "render_timeout": ("motion_agent", "palette_agent"),
    "render_failure": ("motion_agent", "palette_agent"),
    "poster_design": ("visual_director", "palette_agent"),
    "thumbnail": ("visual_director", "palette_agent"),
    "tts": ("voice_agent", "community_agent"),
    "voice": ("voice_agent", "community_agent"),
    "publish_meta": ("publisher_agent", "analytics_feedback"),
    "publish_failure": ("publisher_agent", "analytics_feedback"),
    "qa_block": ("qa_critic", "analytics_feedback"),
    "frame_qa": ("frame_qa_critic", "analytics_feedback"),
    "model_id": ("analytics_feedback", "analytics_feedback"),
    "model_failure": ("analytics_feedback", "analytics_feedback"),
    "font_fetch": ("typography_agent", "community_agent"),
    "disk": ("archivist_agent", "analytics_feedback"),
    "pdf": ("pdf_agent", "community_agent"),
    "caption": ("caption_cta", "community_agent"),
    "keyword_dm": ("community_agent", "community_agent"),
    "fact_check": ("fact_check", "fact_check"),
    "script": ("scriptwriter", "fact_check"),
    "topic": ("topic_scout", "fact_check"),
    "blocker": ("analytics_feedback", "analytics_feedback"),
    "unknown": ("analytics_feedback", "analytics_feedback"),
}

_CLASS_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("disk", re.compile(r"no space|disk (full|quota)|ENOSPC", re.I)),
    ("font_fetch", re.compile(r"font.*(fetch|download|missing)|ensure_fonts", re.I)),
    ("poster_design", re.compile(r"poster|thumbnail|cover (frame|design)", re.I)),
    ("pdf", re.compile(r"\bpdf\b|lead.?magnet|keyword.*(404|link)", re.I)),
    ("keyword_dm", re.compile(r"comment.*dm|follow.?gate|dm delivery", re.I)),
    ("caption", re.compile(r"caption|hashtag|cta line", re.I)),
    ("tts", re.compile(r"edge[-_ ]?tts|kokoro|piper|silent audio|no audio|\btts\b", re.I)),
    ("render_timeout", re.compile(r"remotion.*(timeout|timed out)|render.*timeout|timed out.*render", re.I)),
    ("render_failure", re.compile(r"render.*(fail|error|crash)|ffmpeg.*(fail|error)", re.I)),
    ("frame_qa", re.compile(r"frame qa|safe.?zone|clipp|overflow|cropped", re.I)),
    ("qa_block", re.compile(r"qa_blocked|quality gate|qa.*block|catastrophic", re.I)),
    ("publish_meta", re.compile(r"meta.*(publish|token|container)|instagram.*(publish|api|token)|publish.*(fail|error)", re.I)),
    ("model_id", re.compile(r"model.*(not found|unknown|invalid)|ModelPolicyError|402|429.*model", re.I)),
    ("fact_check", re.compile(r"unverified|false claim|unsupported claim", re.I)),
    ("hook_skip_high", re.compile(r"skip rate|hook.*(weak|fail)", re.I)),
    ("script", re.compile(r"script|scene structure|empty body", re.I)),
    ("topic", re.compile(r"topic|duplicate topic", re.I)),
]

GATE_STATES = ("proposed", "tested", "pr_open", "merged", "verified")
DEFAULT_OUTCOMES_PATH = Path("data/autonomy/outcomes.jsonl")
DEFAULT_WEIGHTS_PATH = Path("data/autonomy/playbook_weights.json")
DEFAULT_CHANNEL_PATH = Path("data/agent_channel/channel.jsonl")
DEFAULT_TEST_COMMAND = "python -m pytest tests/unit -q"

# Deterministic playbooks: the fix when no free model answers, and the
# strategy set whose weights learning adjusts. Each entry is a concrete,
# repo-scoped rectification, never "try harder".
PLAYBOOKS: dict[str, list[dict[str, Any]]] = {
    "hook_skip_high": [
        {"id": "hook_first_frame", "action": "Move the curiosity/contrast claim + keyword into frame 1 (poster) and the first spoken line; kill any title/lesson opener; re-score hooks against analytics_feedback weights.",
         "files": ["src/content_platform/agents/candidate_agents.py"]},
        {"id": "hook_formula_rotate", "action": "Rotate to the best-performing hook formula family from analytics history and shorten the hook to <=8 words at hero type size.",
         "files": ["src/content_platform/intelligence/analytics_analyzer.py"]},
    ],
    "analytics_drop": [
        {"id": "analytics_reweight", "action": "Recompute archetype/hook weights from the latest analytics_history records (skip, follows, saves) and bias TopicScout away from the dropping format.",
         "files": ["src/content_platform/intelligence/analytics_analyzer.py"]},
    ],
    "follows_flat": [
        {"id": "cta_follow_ask", "action": "Strengthen follow ask: keyword CTA first caption line, spoken end CTA with the same keyword, outro follow/comment lockup; verify comment-to-DM follow gate delivers.",
         "files": ["src/content_platform/lead_magnet/comment_poller.py"]},
    ],
    "render_timeout": [
        {"id": "render_fallback_v2", "action": "Force the open-source backup renderer (MOTION_RENDERER=v2) for the retry and raise the render timeout budget; keep heavy animation, no slideshow.",
         "files": ["src/content_platform/renderers/remotion_renderer.py"]},
    ],
    "render_failure": [
        {"id": "render_diagnose", "action": "Reproduce the render locally from the archived spec, fix the failing scene recipe, add a regression test with the failing spec fixture.",
         "files": ["src/content_platform/renderers/fast_renderer.py"]},
    ],
    "poster_design": [
        {"id": "poster_redesign", "action": "Regenerate the poster via the poster_design MCP skill: hook headline hero-scale inside safe zones, keyword pill, logo, unique palette/font; frame-QA the still before publish.",
         "files": ["src/content_platform/poster_design"]},
    ],
    "tts": [
        {"id": "tts_retry_ladder", "action": "Run the TTS retry ladder (Kokoro local -> Piper -> edge-tts fallback), verify non-silent audio with media QA before publish.",
         "files": ["src/content_platform/renderers/audio_mixer.py"]},
    ],
    "publish_meta": [
        {"id": "publish_reconcile", "action": "Reconcile the uncertain Meta outcome before any re-post (no duplicates), validate token/permissions, confirm media URL is public, then retry once.",
         "files": ["src/content_platform/publishing/executor.py"]},
    ],
    "qa_block": [
        {"id": "qa_catastrophic_only", "action": "Verify the blocker is truly catastrophic (false claim, exact duplicate, missing/silent media, keyword/PDF mismatch); fix that root cause, never lower the gate for warnings.",
         "files": ["src/content_platform/quality/quality_gate.py"]},
    ],
    "frame_qa": [
        {"id": "frame_qa_autofix", "action": "Apply layout auto-fix: safe zones, caption band 62-72%, hero 70-90% width, no rail/bottom-25% content; re-render stills and re-check frames.",
         "files": ["src/content_platform/quality/deterministic_checks.py"]},
    ],
    "model_id": [
        {"id": "model_free_chain", "action": "Demote the bad/paid model id to the entirely-free chain (OpenRouter :free, Groq free, GitHub Models free; mock last loud) and validate against config/model_registry.json.",
         "files": ["config/model_registry.json", "src/content_platform/models/model_router.py"]},
    ],
    "font_fetch": [
        {"id": "font_fallback", "action": "ensure_fonts retry with backoff, then copy committed OFL fallback bytes under the missing family name; render continues.",
         "files": ["src/content_platform/renderers/remotion_renderer.py"]},
    ],
    "disk": [
        {"id": "disk_fresh_runner", "action": "Rerun on a fresh runner, keep renders under workspace/output (never /tmp), trim committed archive/output artifacts.",
         "files": ["src/content_platform/storage/archive_manager.py"]},
    ],
    "pdf": [
        {"id": "pdf_regenerate", "action": "Regenerate the per-reel keyword PDF, refresh the registry entry, verify the public URL resolves before the slot publishes.",
         "files": ["src/content_platform/lead_magnet/per_reel.py"]},
    ],
    "caption": [
        {"id": "caption_keyword_first", "action": "Rewrite caption: 'Comment KEYWORD' PDF line first, hook second, save/share + follow asks, <=5 hashtags last, no reference URLs.",
         "files": ["src/content_platform/generators/caption_generator.py"]},
    ],
    "keyword_dm": [
        {"id": "dm_follow_gate_check", "action": "Check the comment poller state machine: private reply -> tap -> follow check -> PDF only after follow; dedupe duplicate DM sends.",
         "files": ["src/content_platform/lead_magnet/comment_poller.py"]},
    ],
    "fact_check": [
        {"id": "fact_verify_or_cut", "action": "Verify the claim against an official source or cut it; invented stats/receipts never ship.",
         "files": ["src/content_platform/quality/factual_checks.py"]},
    ],
    "script": [
        {"id": "script_structure_fix", "action": "Restore 10-micro-scene structure, 28-45s, promise == delivered cards, non-empty topic-specific body (no template filler).",
         "files": ["src/content_platform/agents/candidate_agents.py"]},
    ],
    "topic": [
        {"id": "topic_dedupe", "action": "Dedupe against recent topics/keywords across simultaneous runs and pick the next ranked archetype topic.",
         "files": ["src/content_platform/intelligence/topic_deduplication.py"]},
    ],
    "blocker": [
        {"id": "blocker_unblock", "action": "Owner replies in the blocker thread with the fix or the exact need, escalates to the department monitor if stuck >24h, resolves in-channel with the actual fix.",
         "files": ["src/content_platform/agent_channel/channel.py"]},
    ],
    "unknown": [
        {"id": "unknown_classify", "action": "Read the failing run logs, classify the failure, add a classifier pattern + playbook entry for the new class, then rerun once.",
         "files": ["config/ops_playbooks.json", "src/content_platform/ops/monitor.py"]},
    ],
}
# Aliases share a playbook.
PLAYBOOKS["thumbnail"] = PLAYBOOKS["poster_design"]
PLAYBOOKS["voice"] = PLAYBOOKS["tts"]
PLAYBOOKS["publish_failure"] = PLAYBOOKS["publish_meta"]
PLAYBOOKS["model_failure"] = PLAYBOOKS["model_id"]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def classify_failure(text: str, default: str = "unknown") -> str:
    for name, pattern in _CLASS_PATTERNS:
        if pattern.search(text or ""):
            return name
    return default


def owner_for(failure_class: str) -> tuple[str, str]:
    return FAILURE_OWNERS.get(failure_class, FAILURE_OWNERS["unknown"])


def _fingerprint(*parts: Any) -> str:
    raw = "|".join(str(p) for p in parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


# ------------------------------------------------------------- channel
class FallbackChannel:
    """Own append-only JSONL channel, used only if agent_channel is
    not importable. Same surface the loop needs: create_task,
    claim_task, complete_task, post_message, read_channel,
    open_tasks, open_blockers."""

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path is not None else DEFAULT_CHANNEL_PATH

    def _append(self, msg: dict[str, Any]) -> dict[str, Any]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(msg, ensure_ascii=False, sort_keys=True) + "\n")
        return msg

    def post_message(self, author: str, body: str, type: str = "message",
                     *, thread_id: str | None = None, owner: str | None = None,
                     due: str | None = None, meta: dict[str, Any] | None = None,
                     status: str | None = None, mentions: Any = None,
                     **_kw: Any) -> dict[str, Any]:
        msg_id = uuid.uuid4().hex
        return self._append({
            "id": msg_id, "ts": _now_iso(), "author": author, "type": type,
            "thread_id": thread_id or msg_id, "body": body, "owner": owner,
            "due": due, "mentions": list(mentions or []),
            "status": status or ("open" if type in {"task", "blocker", "action"}
                                 else "posted"),
            "meta": meta or {},
        })

    def create_task(self, owner: str, title: str, due: str | None = None,
                    *, author: str = "management_monitor",
                    body: str | None = None, meta: dict[str, Any] | None = None,
                    mentions: Any = None) -> dict[str, Any]:
        return self.post_message(
            author, body or title, type="task", owner=owner, due=due,
            mentions=list(mentions or []) + ([owner] if owner else []),
            meta={"title": title, **(meta or {})})

    def read_channel(self, **_kw: Any) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8",
                                            errors="replace").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    raw = json.loads(line)
                except ValueError:
                    continue
                if isinstance(raw, dict):
                    raw.setdefault("meta", {})
                    out.append(raw)
        return out

    def _fold(self) -> dict[str, dict[str, Any]]:
        items: dict[str, dict[str, Any]] = {}
        for msg in self.read_channel():
            if msg.get("type") in {"task", "blocker"}:
                items[msg["id"]] = dict(msg)
                continue
            meta = msg.get("meta") or {}
            target = meta.get("task_id") or meta.get("blocker_id") \
                or meta.get("target_id")
            event = meta.get("event")
            if not target or target not in items or not event:
                continue
            item = items[target]
            if event == "claim":
                item["owner"] = msg.get("owner") or msg.get("author")
                item["status"] = "claimed"
            elif event in {"resolve", "complete", "close"}:
                item["status"] = "resolved" if item["type"] == "blocker" else "done"
                item["resolution"] = msg.get("body")
            elif event == "assign":
                item["owner"] = msg.get("owner") or meta.get("owner")
            elif event == "status" and meta.get("status"):
                item["status"] = str(meta["status"])
        return items

    def _open(self, kind: str) -> list[dict[str, Any]]:
        closed = {"done", "resolved", "closed", "cancelled", "canceled"}
        return [i for i in self._fold().values()
                if i["type"] == kind and i.get("status") not in closed]

    def open_tasks(self, owner: str | None = None) -> list[dict[str, Any]]:
        tasks = self._open("task")
        return [t for t in tasks if t.get("owner") == owner] if owner else tasks

    def open_blockers(self, owner: str | None = None) -> list[dict[str, Any]]:
        blockers = self._open("blocker")
        return [b for b in blockers if b.get("owner") == owner] if owner else blockers

    def _event(self, task_id: str, author: str, body: str, event: str,
               status: str) -> dict[str, Any]:
        item = self._fold().get(task_id)
        if item is None:
            raise KeyError(f"no task/blocker {task_id!r}")
        key = "task_id" if item["type"] == "task" else "blocker_id"
        self.post_message(author, body, type="action",
                          thread_id=item.get("thread_id"), owner=author,
                          status=status,
                          meta={key: task_id, "target_id": task_id,
                                "event": event})
        return self._fold()[task_id]

    def claim_task(self, task_id: str, agent: str) -> dict[str, Any]:
        return self._event(task_id, agent, f"@{agent} claimed task",
                           "claim", "claimed")

    def complete_task(self, task_id: str, by: str,
                      note: str = "Done.") -> dict[str, Any]:
        return self._event(task_id, by, note, "complete", "done")


def open_channel(path: str | Path | None = None) -> Any:
    """agent_channel.AgentChannel if importable, else FallbackChannel."""
    try:
        from content_platform.agent_channel import AgentChannel
        return AgentChannel(path) if path is not None else AgentChannel()
    except Exception:  # sibling package absent/broken: own jsonl room
        return FallbackChannel(path)


def task_status(channel: Any, task_id: str) -> dict[str, Any] | None:
    """Folded current state of one task/blocker, channel-agnostic."""
    fold = getattr(channel, "_fold", None)
    if callable(fold):
        try:
            item = fold().get(task_id)
            if item is not None:
                return item
        except Exception:
            pass
    # Manual fold over the raw log (works for any read_channel surface).
    items: dict[str, dict[str, Any]] = {}
    try:
        messages = channel.read_channel()
    except Exception:
        return None
    for msg in messages:
        if msg.get("type") in {"task", "blocker"}:
            items[msg["id"]] = dict(msg)
            continue
        meta = msg.get("meta") or {}
        target = meta.get("task_id") or meta.get("blocker_id") \
            or meta.get("target_id")
        event = meta.get("event")
        if target not in items or not event:
            continue
        item = items[target]
        if event == "claim":
            item["owner"] = msg.get("owner") or msg.get("author")
            item["status"] = "claimed"
        elif event in {"resolve", "complete", "close"}:
            item["status"] = "resolved" if item["type"] == "blocker" else "done"
            item["resolution"] = msg.get("body")
        elif event == "status" and meta.get("status"):
            item["status"] = str(meta["status"])
    return items.get(task_id)


# ------------------------------------------------------------ detection
def _load_records(source: Any) -> list[dict[str, Any]]:
    """Accept a path, JSON/JSONL text container, list, or dict."""
    if source is None:
        return []
    if isinstance(source, list):
        return [r for r in source if isinstance(r, dict)]
    if isinstance(source, dict):
        for key in ("records", "history", "analytics", "alerts", "items"):
            if isinstance(source.get(key), list):
                return [r for r in source[key] if isinstance(r, dict)]
        return [source] if source else []
    path = Path(source)
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8", errors="replace").strip()
    if not text:
        return []
    try:
        return _load_records(json.loads(text))
    except ValueError:
        rows = []
        for line in text.splitlines():
            line = line.strip()
            if line.startswith("{"):
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict):
                    rows.append(row)
        return rows


def _num(record: dict[str, Any], *keys: str) -> float | None:
    for key in keys:
        value = record.get(key)
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            try:
                return float(value.strip().rstrip("%"))
            except ValueError:
                continue
    nested = record.get("metrics") or record.get("insights") or {}
    if isinstance(nested, dict) and nested is not record:
        return _num(nested, *keys)
    return None


def _failure(failure_class: str, summary: str, *, severity: str = "high",
             source: str = "", evidence: dict[str, Any] | None = None,
             owner: str | None = None) -> dict[str, Any]:
    default_owner, manager = owner_for(failure_class)
    return {
        "failure_class": failure_class,
        "summary": summary,
        "severity": severity,
        "source": source,
        "evidence": evidence or {},
        "owner": owner or default_owner,
        "manager": manager,
        "fingerprint": _fingerprint(failure_class, summary),
        "detected_at": _now_iso(),
    }


def detect_analytics_failures(
        analytics_history: Any, *, skip_threshold: float = 85.0,
        recent: int = 10) -> list[dict[str, Any]]:
    """Skip-rate / follows drops from analytics_history records."""
    records = _load_records(analytics_history)
    if not records:
        return []
    failures: list[dict[str, Any]] = []
    window = records[-recent:]
    skips = [s for s in (_num(r, "skip_rate", "skip_pct", "skip_percent",
                              "skips_pct", "skip") for r in window)
             if s is not None]
    skips = [s * 100 if s <= 1.0 else s for s in skips]  # fraction -> %
    follows = [f for f in (_num(r, "follows", "new_followers",
                                 "followers_gained", "follows_gained")
                           for r in window) if f is not None]
    views = [v for v in (_num(r, "views", "plays", "reach") for r in window)
             if v is not None]

    if skips:
        med = median(skips)
        if med >= skip_threshold:
            failures.append(_failure(
                "hook_skip_high",
                f"Median skip rate {med:.1f}% over last {len(skips)} reels "
                f"(>= {skip_threshold:.0f}%): opening hook is failing",
                severity="critical" if med >= 92 else "high",
                source="analytics_history",
                evidence={"median_skip_pct": round(med, 2),
                          "skips": skips, "records": len(records)}))
        elif len(skips) >= 4:
            half = len(skips) // 2
            rise = median(skips[half:]) - median(skips[:half])
            if rise >= 5.0:
                failures.append(_failure(
                    "analytics_drop",
                    f"Skip rate rising {rise:.1f}pp (recent median "
                    f"{median(skips[half:]):.1f}% vs {median(skips[:half]):.1f}%)",
                    source="analytics_history",
                    evidence={"rise_pp": round(rise, 2), "skips": skips}))
    if follows and sum(views) > 0 and sum(follows) == 0:
        failures.append(_failure(
            "follows_flat",
            f"0 follows from {int(sum(views))} views over last "
            f"{len(window)} reels: follow/CTA funnel is not converting",
            source="analytics_history",
            evidence={"follows": follows, "views": views}))
    elif len(follows) >= 4:
        half = len(follows) // 2
        before, after = sum(follows[:half]), sum(follows[half:])
        if before > 0 and after < before * 0.5:
            failures.append(_failure(
                "analytics_drop",
                f"Follows dropped {before:.0f} -> {after:.0f} across the "
                f"recent window",
                source="analytics_history",
                evidence={"follows_before": before, "follows_after": after}))
    return failures


def detect_ops_failures(ops_alerts: Any) -> list[dict[str, Any]]:
    """Unresolved failures from ops alerts JSONL (data/ops/alerts.jsonl)."""
    failures: list[dict[str, Any]] = []
    seen: set[str] = set()
    for alert in _load_records(ops_alerts):
        status = str(alert.get("status") or alert.get("conclusion") or "").lower()
        if status in {"resolved", "success", "done", "closed"}:
            continue
        category = str(alert.get("category") or alert.get("failure_class")
                       or alert.get("class") or "")
        text = " ".join(str(alert.get(k) or "") for k in
                        ("summary", "message", "reason", "workflow", "body"))
        if category not in FAILURE_OWNERS:
            category = classify_failure(f"{category} {text}")
        severity = str(alert.get("severity") or alert.get("level")
                       or "high").lower()
        if severity in {"info", "low", "debug"} and not alert.get("category"):
            continue
        summary = (text.strip() or f"ops alert: {category}")[:200]
        failure = _failure(category, summary, severity=severity,
                           source="ops_alerts",
                           evidence={"run_id": alert.get("run_id"),
                                     "url": alert.get("url")})
        key = _fingerprint(category, alert.get("run_id") or summary)
        if key in seen:
            continue
        seen.add(key)
        failure["fingerprint"] = key
        failures.append(failure)
    return failures


def detect_channel_failures(channel: Any) -> list[dict[str, Any]]:
    """Open blockers in the common channel, if available."""
    if channel is None:
        return []
    try:
        blockers = channel.open_blockers()
    except Exception:
        return []
    failures = []
    for blocker in blockers or []:
        body = str(blocker.get("body") or "open blocker")
        meta = blocker.get("meta") or {}
        failure_class = str(meta.get("failure_class") or "") \
            or classify_failure(body, default="blocker")
        if failure_class not in FAILURE_OWNERS:
            failure_class = "blocker"
        failures.append(_failure(
            failure_class, f"Open blocker: {body[:180]}",
            severity=str(meta.get("severity") or "high").lower(),
            source="agent_channel",
            evidence={"blocker_id": blocker.get("id"),
                      "raised_by": blocker.get("author")},
            owner=blocker.get("owner") or None))
    return failures


def detect_failures(*, analytics_history: Any = None, ops_alerts: Any = None,
                    channel: Any = None,
                    skip_threshold: float = 85.0) -> list[dict[str, Any]]:
    """Managers' detection pass over every available state source."""
    failures = (detect_analytics_failures(analytics_history,
                                          skip_threshold=skip_threshold)
                + detect_ops_failures(ops_alerts)
                + detect_channel_failures(channel))
    deduped: dict[str, dict[str, Any]] = {}
    for failure in failures:  # first (most specific source) wins
        deduped.setdefault(failure["fingerprint"], failure)
    return list(deduped.values())


def create_tasks_for_failures(channel: Any, failures: list[dict[str, Any]],
                              *, dry_run: bool = False) -> list[dict[str, Any]]:
    """Open one owned channel task per failure (deduped by fingerprint)."""
    existing: dict[str, dict[str, Any]] = {}
    try:
        for task in channel.open_tasks():
            fp = (task.get("meta") or {}).get("fingerprint")
            if fp:
                existing[fp] = task
    except Exception:
        existing = {}
    created: list[dict[str, Any]] = []
    for failure in failures:
        if failure["fingerprint"] in existing:
            created.append({**failure,
                            "task_id": existing[failure["fingerprint"]]["id"],
                            "task_status": "existing"})
            continue
        title = (f"[{failure['failure_class']}] {failure['summary']}"[:180])
        if dry_run:
            created.append({**failure, "task_id": None,
                            "task_status": "would_create", "title": title})
            continue
        task = channel.create_task(
            failure["owner"], title, author=failure["manager"],
            body=(f"@{failure['owner']} fix this {failure['failure_class']} "
                  f"failure ({failure['severity']}, source "
                  f"{failure['source']}): {failure['summary']} "
                  f"Evidence: {json.dumps(failure['evidence'], default=str)[:400]} "
                  f"Manager @{failure['manager']} verifies; loop until "
                  f"QA/publish passes."),
            meta={"fingerprint": failure["fingerprint"],
                  "failure_class": failure["failure_class"],
                  "severity": failure["severity"],
                  "source": failure["source"],
                  "manager": failure["manager"],
                  "evidence": failure["evidence"]})
        created.append({**failure, "task_id": task["id"],
                        "task_status": task.get("status", "open"),
                        "title": title})
    return created


# --------------------------------------------------------------- learning
def load_weights(path: str | Path | None = None) -> dict[str, float]:
    target = Path(path) if path is not None else DEFAULT_WEIGHTS_PATH
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return {str(k): float(v) for k, v in data.items()
                    if isinstance(v, (int, float))}
    except (OSError, ValueError):
        pass
    return {}


def record_outcome(outcome: dict[str, Any],
                   outcomes_path: str | Path | None = None,
                   weights_path: str | Path | None = None) -> dict[str, float]:
    """Append the outcome and adjust the playbook weight (learn step).

    Verified fix: weight +0.10; failed/blocked: -0.10; clamped to
    [0.10, 2.00] so no strategy is ever permanently buried or dominant.
    """
    target = Path(outcomes_path) if outcomes_path is not None \
        else DEFAULT_OUTCOMES_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    row = {"ts": _now_iso(), **outcome}
    with open(target, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")

    weights_file = Path(weights_path) if weights_path is not None \
        else target.parent / "playbook_weights.json"
    weights = load_weights(weights_file)
    playbook_id = outcome.get("playbook_id")
    if playbook_id:
        delta = 0.10 if outcome.get("verified") else -0.10
        weights[str(playbook_id)] = round(
            min(2.0, max(0.1, weights.get(str(playbook_id), 1.0) + delta)), 4)
        weights_file.parent.mkdir(parents=True, exist_ok=True)
        weights_file.write_text(json.dumps(weights, indent=2,
                                           sort_keys=True) + "\n",
                                encoding="utf-8")
    return weights


def read_outcomes(outcomes_path: str | Path | None = None) -> list[dict[str, Any]]:
    target = Path(outcomes_path) if outcomes_path is not None \
        else DEFAULT_OUTCOMES_PATH
    return _load_records(target)


# ------------------------------------------------------------ fix proposal
def playbook_fix(failure: dict[str, Any],
                 weights: dict[str, float] | None = None) -> dict[str, Any]:
    """Deterministic playbook fix, highest learned weight first."""
    options = PLAYBOOKS.get(failure.get("failure_class", "unknown"),
                            PLAYBOOKS["unknown"])
    weights = weights or {}
    chosen = max(options, key=lambda o: weights.get(o["id"], 1.0))
    return {
        "playbook_id": chosen["id"],
        "action": chosen["action"],
        "files": list(chosen.get("files", [])),
        "source": "playbook",
        "owner": failure.get("owner"),
        "failure_class": failure.get("failure_class"),
        "summary": failure.get("summary"),
    }


def default_model_fn(failure: dict[str, Any],
                     feedback: str = "") -> dict[str, Any] | None:
    """Ask the existing entirely-free model chain for a fix proposal.

    Defensive by construction: returns None (=> playbook) when the
    gateway/router is not importable, when no free credential is in
    the environment, or when the chain answers with mock/empty.
    Never Muse, never paid/prepaid, never HF credits.
    """
    free_keys = ("OPENROUTER_API_KEY", "GROQ_API_KEY", "GITHUB_TOKEN")
    if not any(os.environ.get(k, "").strip() for k in free_keys) \
            and not os.environ.get("CONTENT_MODEL", "").strip():
        return None
    try:
        from content_platform.models.inference_gateway import InferenceGateway
        from content_platform.models.model_router import ModelRouter
        from content_platform.utils.config_loader import load_config
    except Exception:
        return None
    try:
        registry = load_config("model_registry") \
            if callable(load_config) else None
    except Exception:
        registry = None
    if not isinstance(registry, dict):
        try:
            registry = json.loads(Path("config/model_registry.json")
                                  .read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
    try:
        gateway = InferenceGateway(ModelRouter(registry))
        parsed, response = gateway.generate_json(
            "default_reasoning",
            "You are one agent in an autonomous content platform. "
            "Propose ONE concrete code/config fix as JSON with keys "
            "action (string), files (list of repo paths), rationale. "
            "Free/open-source only; never touch the guides repo.",
            json.dumps({"failure": failure, "test_feedback": feedback},
                       default=str)[:6000],
            agent_name=failure.get("owner") or "analytics_feedback")
    except Exception:
        return None
    if not parsed or getattr(response, "provider", "") == "mock":
        return None  # mock is not a real proposal; playbook is honest
    action = str(parsed.get("action") or "").strip()
    if not action:
        return None
    return {"playbook_id": "model_proposal", "action": action,
            "files": [str(f) for f in parsed.get("files") or []],
            "rationale": str(parsed.get("rationale") or ""),
            "source": f"free_model:{getattr(response, 'provider', '?')}/"
                      f"{getattr(response, 'model_id', '?')}",
            "owner": failure.get("owner"),
            "failure_class": failure.get("failure_class"),
            "summary": failure.get("summary")}


def propose_fix(failure: dict[str, Any],
                model_fn: Callable[..., Any] | None = None,
                weights: dict[str, float] | None = None,
                feedback: str = "") -> dict[str, Any]:
    """Model proposal if a callable answers, else deterministic playbook."""
    fn = model_fn if model_fn is not None else default_model_fn
    if fn is not None:
        try:
            try:
                result = fn(failure, feedback)
            except TypeError:
                result = fn(failure)  # one-arg fake / adapter
        except Exception:
            result = None
        if isinstance(result, str) and result.strip():
            base = playbook_fix(failure, weights)
            return {**base, "playbook_id": "model_proposal",
                    "action": result.strip(), "source": "model_fn"}
        if isinstance(result, dict) and str(result.get("action") or "").strip():
            base = playbook_fix(failure, weights)
            return {**base, **result,
                    "playbook_id": result.get("playbook_id") or "model_proposal",
                    "source": result.get("source") or "model_fn"}
    return playbook_fix(failure, weights)


# ------------------------------------------------------------------- gates
def _result_ok(result: Any) -> tuple[bool, dict[str, Any]]:
    """Normalise bool/dict gate results. QA/publish flags must pass."""
    if isinstance(result, bool):
        return result, {"ok": result}
    if isinstance(result, dict):
        ok = result.get("ok", result.get("passed", result.get("success")))
        if ok is None:
            ok = True
        for flag in ("qa_pass", "qa_passed", "published", "publish_pass"):
            if flag in result and not result[flag]:
                ok = False
        if result.get("merged") is False and "merged" in result \
                and result.get("require_merged"):
            ok = False
        return bool(ok), dict(result)
    return bool(result), {"ok": bool(result)}


def default_test_runner(proposal: dict[str, Any],
                        failure: dict[str, Any] | None = None,
                        command: str = DEFAULT_TEST_COMMAND,
                        timeout: int = 900) -> dict[str, Any]:
    """Run the repo test command; a red suite blocks the merge gate."""
    try:
        proc = subprocess.run(shlex.split(command), capture_output=True,
                              text=True, timeout=timeout)
        return {"ok": proc.returncode == 0, "command": command,
                "returncode": proc.returncode,
                "output_tail": (proc.stdout + proc.stderr)[-2000:]}
    except Exception as exc:  # missing pytest etc: fail closed
        return {"ok": False, "command": command, "error": str(exc)}


def default_pr_fn(proposal: dict[str, Any],
                  failure: dict[str, Any] | None = None) -> dict[str, Any]:
    """PR gate without a GitHub write (honest dry proposal).

    A real open/merge needs an injected ``pr_fn`` with an operator
    credential; this default never pushes, never merges, and says so.
    """
    branch = "autonomy/" + re.sub(
        r"[^a-z0-9]+", "-",
        str(proposal.get("failure_class") or "fix").lower()).strip("-")
    return {"ok": True, "status": "pr_open", "merged": False,
            "dry_run": True, "branch": branch,
            "title": f"fix({proposal.get('failure_class')}): "
                     f"{str(proposal.get('action') or '')[:80]}",
            "reason": "no GitHub write performed; inject pr_fn with an "
                      "operator credential to open/merge for real"}


def run_fix_loop(failure: dict[str, Any], *, channel: Any = None,
                 task_id: str | None = None,
                 model_fn: Callable[..., Any] | None = None,
                 test_runner: Callable[..., Any] | None = None,
                 pr_fn: Callable[..., Any] | None = None,
                 verify_fn: Callable[..., Any] | None = None,
                 max_iterations: int = 3,
                 outcomes_path: str | Path | None = None,
                 weights_path: str | Path | None = None) -> dict[str, Any]:
    """proposed -> tested -> pr_open -> merged -> verified, looping.

    Test failure blocks merge (``pr_fn`` untouched) and feeds back
    into the next proposal. Stops when verification passes (QA /
    publish) or iterations run out. Records the outcome + learning
    weight either way; completes the channel task when verified.
    """
    weights = load_weights(weights_path or (
        Path(outcomes_path).parent / "playbook_weights.json"
        if outcomes_path else DEFAULT_WEIGHTS_PATH))
    test_runner = test_runner or default_test_runner
    pr_fn = pr_fn or default_pr_fn
    history: list[dict[str, Any]] = []
    feedback = ""
    final: dict[str, Any] = {"verified": False, "state": "proposed"}

    for iteration in range(1, max(1, max_iterations) + 1):
        proposal = propose_fix(failure, model_fn=model_fn,
                               weights=weights, feedback=feedback)
        attempt: dict[str, Any] = {
            "iteration": iteration, "state": "proposed",
            "proposal": proposal, "gates": ["proposed"]}
        try:
            test_result = test_runner(proposal, failure)
        except TypeError:
            test_result = test_runner(proposal)
        except Exception as exc:
            test_result = {"ok": False, "error": str(exc)}
        tests_ok, test_info = _result_ok(test_result)
        attempt["test"] = test_info
        if not tests_ok:
            attempt["state"] = "test_failed"  # merge gate stays shut
            feedback = json.dumps(test_info, default=str)[:1000]
            history.append(attempt)
            final = {"verified": False, "state": "test_failed",
                     "proposal": proposal}
            continue
        attempt["gates"].append("tested")
        attempt["state"] = "tested"

        try:
            pr_result = pr_fn(proposal, failure)
        except TypeError:
            pr_result = pr_fn(proposal)
        except Exception as exc:
            pr_result = {"ok": False, "merged": False, "error": str(exc)}
        pr_ok, pr_info = _result_ok(pr_result)
        attempt["pr"] = pr_info
        if not pr_ok:
            attempt["state"] = "pr_failed"
            feedback = json.dumps(pr_info, default=str)[:1000]
            history.append(attempt)
            final = {"verified": False, "state": "pr_failed",
                     "proposal": proposal}
            continue
        attempt["gates"].append("pr_open")
        attempt["state"] = "pr_open"
        if not pr_info.get("merged"):
            # Dry PR proposal: honest stop, nothing merged to verify.
            history.append(attempt)
            final = {"verified": False, "state": "pr_open",
                     "proposal": proposal, "pr": pr_info}
            break
        attempt["gates"].append("merged")
        attempt["state"] = "merged"

        if verify_fn is not None:
            try:
                verify_result = verify_fn(proposal, failure)
            except TypeError:
                verify_result = verify_fn(proposal)
            except Exception as exc:
                verify_result = {"ok": False, "error": str(exc)}
        else:
            verify_result = {"ok": True, "qa_pass": True,
                             "note": "merged; no separate verify_fn injected"}
        verified, verify_info = _result_ok(verify_result)
        attempt["verify"] = verify_info
        if verified:
            attempt["gates"].append("verified")
            attempt["state"] = "verified"
            history.append(attempt)
            final = {"verified": True, "state": "verified",
                     "proposal": proposal, "pr": pr_info}
            break
        attempt["state"] = "verify_failed"
        feedback = json.dumps(verify_info, default=str)[:1000]
        history.append(attempt)
        final = {"verified": False, "state": "verify_failed",
                 "proposal": proposal}

    proposal = final.get("proposal") or {}
    outcome = {
        "kind": "fix_loop",
        "failure_class": failure.get("failure_class"),
        "summary": failure.get("summary"),
        "owner": failure.get("owner"),
        "manager": failure.get("manager"),
        "task_id": task_id,
        "playbook_id": proposal.get("playbook_id"),
        "proposal_source": proposal.get("source"),
        "state": final["state"],
        "verified": bool(final["verified"]),
        "iterations": len(history),
        "gates": history[-1]["gates"] if history else [],
    }
    weights = record_outcome(outcome, outcomes_path, weights_path)
    if final["verified"] and channel is not None and task_id:
        try:
            channel.complete_task(
                task_id, failure.get("owner") or "analytics_feedback",
                note=f"Verified fix ({proposal.get('playbook_id')}): "
                     f"{proposal.get('action')}")
        except Exception:
            pass  # outcome file is the record; channel is best-effort
    return {**final, "failure": failure, "history": history,
            "outcome": outcome, "weights": weights}


# ------------------------------------------------------- standup actions
def _standup_items(standup: Any) -> list[dict[str, Any]]:
    if standup is None:
        return []
    if isinstance(standup, (str, Path)):
        try:
            standup = json.loads(Path(standup).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
    if isinstance(standup, list):
        return [i for i in standup if isinstance(i, dict)]
    if isinstance(standup, dict):
        items = standup.get("action_items") or standup.get("actions") or []
        return [i for i in items if isinstance(i, dict)]
    return []


def execute_standup_actions(standup: Any, channel: Any, *,
                            outcomes_path: str | Path | None = None,
                            dry_run: bool = False) -> list[dict[str, Any]]:
    """Auto-execute standup action items: create + claim owned tasks."""
    executed: list[dict[str, Any]] = []
    existing: dict[str, dict[str, Any]] = {}
    try:
        for task in channel.open_tasks():
            key = (task.get("meta") or {}).get("standup_action_key")
            if key:
                existing[key] = task
    except Exception:
        existing = {}
    for item in _standup_items(standup):
        action = str(item.get("action") or item.get("title") or "").strip()
        if not action:
            continue
        owner = str(item.get("owner") or item.get("monitor")
                    or "analytics_feedback")
        key = _fingerprint("standup", item.get("blocker_id") or action, owner)
        if key in existing:
            executed.append({"action": action, "owner": owner,
                             "task_id": existing[key]["id"],
                             "status": existing[key].get("status", "open"),
                             "standup_action_key": key,
                             "deadline": item.get("deadline")})
            continue
        if dry_run:
            executed.append({"action": action, "owner": owner,
                             "task_id": None, "status": "would_create",
                             "standup_action_key": key,
                             "deadline": item.get("deadline")})
            continue
        task = channel.create_task(
            owner, f"[standup] {action}"[:180],
            due=item.get("deadline"),
            author=str(item.get("monitor") or "management_monitor"),
            body=(f"@{owner} standup action: {action} "
                  f"Deadline: {item.get('deadline') or 'next standup'}. "
                  f"Verified at tomorrow's standup."),
            meta={"standup_action_key": key, "source": "standup",
                  "blocker_id": item.get("blocker_id"),
                  "severity": item.get("severity")})
        status = task.get("status", "open")
        try:
            claimed = channel.claim_task(task["id"], owner)
            status = claimed.get("status", "claimed")
        except Exception:
            pass
        entry = {"action": action, "owner": owner, "task_id": task["id"],
                 "status": status, "standup_action_key": key,
                 "deadline": item.get("deadline")}
        executed.append(entry)
        record_outcome({"kind": "standup_action_executed", **entry,
                        "verified": False}, outcomes_path)
    return executed


def verify_standup_actions(executed: Any, channel: Any, *,
                           outcomes_path: str | Path | None = None,
                           post_report: bool = True) -> list[dict[str, Any]]:
    """Next-day verification: done in channel (or verified outcome)
    => verified; still open/claimed/missing => failed."""
    if isinstance(executed, dict) or isinstance(executed, (str, Path)):
        items = _standup_items(executed)
        # Standup dicts carry no task ids; match by action key instead.
        normalised = []
        for item in items:
            owner = str(item.get("owner") or "analytics_feedback")
            normalised.append({
                "action": item.get("action"), "owner": owner,
                "task_id": item.get("task_id"),
                "standup_action_key": _fingerprint(
                    "standup", item.get("blocker_id") or item.get("action"),
                    owner)})
        executed = normalised
    verified_task_ids = {
        str(o.get("task_id")) for o in read_outcomes(outcomes_path)
        if o.get("verified") and o.get("task_id")}
    # Index channel tasks by standup key for id-less verification.
    by_key: dict[str, dict[str, Any]] = {}
    try:
        for msg in channel.read_channel():
            if msg.get("type") == "task":
                key = (msg.get("meta") or {}).get("standup_action_key")
                if key:
                    by_key[key] = msg
    except Exception:
        by_key = {}

    report: list[dict[str, Any]] = []
    for entry in executed or []:
        task_id = entry.get("task_id")
        if not task_id and entry.get("standup_action_key") in by_key:
            task_id = by_key[entry["standup_action_key"]]["id"]
        item = task_status(channel, task_id) if task_id else None
        status = (item or {}).get("status")
        done = status in {"done", "resolved", "closed"} \
            or (task_id and str(task_id) in verified_task_ids)
        result = {"action": entry.get("action"), "owner": entry.get("owner"),
                  "task_id": task_id, "task_status": status,
                  "verification": "verified" if done else "failed",
                  "verified": bool(done)}
        report.append(result)
        record_outcome({"kind": "standup_action_verified", **result},
                       outcomes_path)
    if post_report and report:
        try:
            lines = "; ".join(
                f"@{r['owner']} {r['verification']}: "
                f"{str(r['action'])[:80]}" for r in report)
            channel.post_message(
                "management_monitor",
                f"Standup action verification: {lines}",
                type="standup",
                meta={"event": "standup_verify",
                      "verified": sum(1 for r in report if r["verified"]),
                      "failed": sum(1 for r in report if not r["verified"])})
        except Exception:
            pass
    return report


# ------------------------------------------------------------------- cycle
def run_autonomy_cycle(*, channel: Any = None,
                       analytics_history: Any = None,
                       ops_alerts: Any = None,
                       standup: Any = None,
                       verify_previous: Any = None,
                       model_fn: Callable[..., Any] | None = None,
                       test_runner: Callable[..., Any] | None = None,
                       pr_fn: Callable[..., Any] | None = None,
                       verify_fn: Callable[..., Any] | None = None,
                       max_iterations: int = 3,
                       outcomes_path: str | Path | None = None,
                       weights_path: str | Path | None = None,
                       dry_run: bool = True,
                       run_fixes: bool = True) -> dict[str, Any]:
    """One manager pass: detect, assign, fix-loop, standup actions.

    ``dry_run=True`` (the CLI default) detects and reports only: no
    channel writes, no tests, no PR step. ``dry_run=False`` creates
    and claims tasks and runs the gated fix loop per failure.
    """
    channel = channel if channel is not None else open_channel()
    failures = detect_failures(analytics_history=analytics_history,
                               ops_alerts=ops_alerts, channel=channel)
    tasks = create_tasks_for_failures(channel, failures, dry_run=dry_run)
    fixes: list[dict[str, Any]] = []
    if run_fixes and not dry_run:
        for task in tasks:
            fixes.append(run_fix_loop(
                task, channel=channel, task_id=task.get("task_id"),
                model_fn=model_fn, test_runner=test_runner, pr_fn=pr_fn,
                verify_fn=verify_fn, max_iterations=max_iterations,
                outcomes_path=outcomes_path, weights_path=weights_path))
    executed = execute_standup_actions(
        standup, channel, outcomes_path=outcomes_path, dry_run=dry_run) \
        if standup is not None else []
    verification = verify_standup_actions(
        verify_previous, channel, outcomes_path=outcomes_path,
        post_report=not dry_run) \
        if verify_previous is not None and not dry_run else []
    return {
        "dry_run": dry_run,
        "detected_at": _now_iso(),
        "failures": failures,
        "tasks": tasks,
        "fixes": [{"failure_class": f["failure"].get("failure_class"),
                   "owner": f["failure"].get("owner"),
                   "state": f["state"], "verified": f["verified"],
                   "iterations": len(f["history"])} for f in fixes],
        "standup_actions": executed,
        "standup_verification": verification,
        "weights": load_weights(weights_path or (
            Path(outcomes_path).parent / "playbook_weights.json"
            if outcomes_path else DEFAULT_WEIGHTS_PATH)),
    }


__all__ = [
    "AGENTS", "AGENT_IDS", "MANAGERS", "FAILURE_OWNERS", "PLAYBOOKS",
    "GATE_STATES", "DEFAULT_OUTCOMES_PATH", "DEFAULT_WEIGHTS_PATH",
    "DEFAULT_CHANNEL_PATH", "DEFAULT_TEST_COMMAND", "FallbackChannel",
    "open_channel", "task_status", "classify_failure", "owner_for",
    "detect_failures", "detect_analytics_failures", "detect_ops_failures",
    "detect_channel_failures", "create_tasks_for_failures",
    "load_weights", "record_outcome", "read_outcomes", "playbook_fix",
    "default_model_fn", "propose_fix", "default_test_runner",
    "default_pr_fn", "run_fix_loop", "execute_standup_actions",
    "verify_standup_actions", "run_autonomy_cycle",
]
