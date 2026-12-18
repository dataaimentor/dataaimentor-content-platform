"""Skills layer: reusable SKILL.md know-how loaded per archetype.

The 'extra skills' on the right frame of the reference system-vs reel are
the point: research/hook/script/visual/motion/caption/PDF/QA rules as
versioned instructions every agent applies, instead of one-off prompts.
Skills live in ``skills/<id>/SKILL.md`` with ``skills/registry.json``
mapping archetypes -> skill ids. Original content from our competitor
analysis; stdlib only, never blocks the pipeline on a missing skill.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def skills_root(repo_root: Path | None = None) -> Path:
    if repo_root is not None:
        return Path(repo_root) / "skills"
    # src/content_platform/agents/skills.py -> repo root is parents[3]
    return Path(__file__).resolve().parents[3] / "skills"


def load_registry(repo_root: Path | None = None) -> dict[str, Any]:
    path = skills_root(repo_root) / "registry.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - skills must never block publishing
        return {"skills": [], "archetype_skills": {}}


def select_skills(archetype: str, repo_root: Path | None = None) -> list[str]:
    registry = load_registry(repo_root)
    mapping = registry.get("archetype_skills", {})
    return list(mapping.get(archetype) or mapping.get("default") or [])


def load_skills(archetype: str, repo_root: Path | None = None) -> list[dict[str, str]]:
    """Return [{id, title, instructions}] for the archetype's skills."""
    root = skills_root(repo_root)
    registry = load_registry(repo_root)
    by_id = {s["id"]: s for s in registry.get("skills", [])}
    loaded = []
    for skill_id in select_skills(archetype, repo_root):
        meta = by_id.get(skill_id, {"id": skill_id, "title": skill_id})
        path = root / skill_id / "SKILL.md"
        try:
            instructions = path.read_text(encoding="utf-8")
        except Exception:  # noqa: BLE001
            instructions = ""
        loaded.append({"id": skill_id, "title": meta.get("title", skill_id),
                       "instructions": instructions})
    return loaded
