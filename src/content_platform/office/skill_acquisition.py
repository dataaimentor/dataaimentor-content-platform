"""Skill acquisition / self-redevelopment pipeline.

Gap in channel -> research open-source skill/tool/font/asset -> licence +
security QA (allowlist, provenance/hash, NO arbitrary code execution without
sandbox+tests) -> PR branch skills/ or assets/ with tests -> manager merge
gate -> agents use in design/edit/render -> outcome learning, rollback if
worse. CEO can drop a skill/link via CEO directive (same intake).
Open-source/free only, no Muse inference runtime, guides untouched.
"""
from __future__ import annotations
import hashlib, json, re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from .office_os import _append, route_owner

LICENCE_ALLOWLIST = {"mit", "apache-2.0", "bsd-2-clause", "bsd-3-clause", "isc",
                     "cc0-1.0", "cc-by-4.0", "cc-by-sa-4.0", "ofl-1.1", "unlicense",
                     "public-domain", "mpl-2.0"}
BLOCKED = {"gpl-3.0", "agpl-3.0", "cc-by-nc-4.0", "cc-by-nd-4.0", "proprietary", "unknown", ""}
KINDS = {"skill", "tool", "font", "asset", "prompt", "mcp"}

def _now() -> str: return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

def detect_gap(channel_path, agent: str, gap: str) -> dict[str, Any]:
    owner = route_owner(gap)
    return _append(channel_path, {
        "id": f"skill-gap-{int(datetime.now().timestamp())}", "ts": _now(),
        "author": agent, "type": "blocker", "thread_id": None,
        "mentions": ["topic_scout", owner],
        "body": f"Capability gap: {gap}. @topic_scout research open-source skill/tool/font/asset, licence+security QA, PR with tests.",
        "status": "open", "owner": "topic_scout", "due": None,
        "meta": {"source": "skill_gap", "requester": agent, "consumer": owner}})

def vet_candidate(c: dict[str, Any]) -> dict[str, Any]:
    """Licence/security gate. Never executes candidate code here."""
    licence = str(c.get("licence", "")).strip().lower()
    kind = str(c.get("kind", "skill")).lower()
    issues = []
    if licence in BLOCKED or licence not in LICENCE_ALLOWLIST:
        issues.append(f"licence {licence or 'unknown'} not in allowlist")
    if kind not in KINDS: issues.append(f"kind {kind} not allowed")
    if not str(c.get("source_url", "")).startswith("https://"):
        issues.append("source_url must be https provenance")
    if c.get("executes_code") and not c.get("sandbox_tests"):
        issues.append("arbitrary code execution banned without sandbox+tests")
    if re.search(r"(curl|wget)\s+[^|]*\|\s*(sh|bash)|eval\(|exec\(", str(c.get("install", "")), re.I):
        issues.append("install script pipes remote code to shell / eval")
    digest = hashlib.sha256(json.dumps(c, sort_keys=True).encode()).hexdigest()
    return {"ok": not issues, "issues": issues, "licence": licence, "kind": kind,
            "provenance_hash": digest, "source_url": c.get("source_url")}

def propose_skill(channel_path, candidate: dict[str, Any],
                  registry_path: str | Path = "skills/registry.json") -> dict[str, Any]:
    vet = vet_candidate(candidate)
    name = re.sub(r"[^a-z0-9_-]+", "-", str(candidate.get("name", "skill")).lower()).strip("-")
    dest = f"{'assets' if candidate.get('kind') in {'font','asset'} else 'skills'}/{name}/"
    entry = {"name": name, "kind": candidate.get("kind"), "licence": vet["licence"],
             "source_url": candidate.get("source_url"), "provenance_hash": vet["provenance_hash"],
             "destination": dest, "status": "proposed" if vet["ok"] else "rejected",
             "tests_required": True, "sandbox_required": bool(candidate.get("executes_code")),
             "manager_gate": "palette_agent" if candidate.get("kind") in {"font", "asset"}
                             else "analytics_feedback"}
    if vet["ok"]:
        p = Path(registry_path); p.parent.mkdir(parents=True, exist_ok=True)
        reg = json.loads(p.read_text()) if p.exists() else {"skills": []}
        reg["skills"] = [s for s in reg["skills"] if s["name"] != name] + [entry]
        p.write_text(json.dumps(reg, indent=2) + "\n")
    _append(channel_path, {
        "id": f"skill-{name}-{int(datetime.now().timestamp())}", "ts": _now(),
        "author": "topic_scout", "type": "action" if vet["ok"] else "blocker",
        "thread_id": None, "mentions": [entry["manager_gate"]],
        "body": (f"Skill candidate {name} ({entry['kind']}, {vet['licence']}) -> {dest} "
                 f"via PR branch with tests; manager @{entry['manager_gate']} merge gate. "
                 f"Provenance {vet['provenance_hash'][:12]} {candidate.get('source_url')}"
                 if vet["ok"] else
                 f"Skill candidate {name} REJECTED by licence/security QA: {'; '.join(vet['issues'])}"),
        "status": "open" if vet["ok"] else "posted", "owner": entry["manager_gate"],
        "due": None, "meta": {"source": "skill_acquisition", **entry}})
    return {**entry, "vet": vet}

def outcome(channel_path, name: str, *, before: float, after: float,
            metric: str = "skip_rate") -> dict[str, Any]:
    """Outcome learning: keep if better, rollback task if worse.
    skip_rate lower=better; other metrics higher=better."""
    better = after < before if metric == "skip_rate" else after > before
    _append(channel_path, {
        "id": f"skill-outcome-{name}-{int(datetime.now().timestamp())}", "ts": _now(),
        "author": "analytics_feedback", "type": "strategy" if better else "task",
        "thread_id": None, "mentions": ["analytics_feedback"],
        "body": (f"Skill {name} outcome {metric} {before}->{after}: "
                 + ("KEEP, agents use in design/edit/render." if better
                    else "WORSE, rollback skill via revert PR, manager verifies.")),
        "status": "posted" if better else "open",
        "owner": None if better else "analytics_feedback", "due": None,
        "meta": {"source": "skill_outcome", "skill": name, "metric": metric,
                 "before": before, "after": after, "keep": better}})
    return {"skill": name, "keep": better, "rollback": not better}
