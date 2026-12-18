"""ReelStudio runs the editing agents over a generated reel spec, in order, before rendering.

Order and why:
  1. Performance Analyst  - weights hook patterns from measured reach (falls back to insights).
  2. Topic Guard          - removes the offline model's placeholder and off-topic text.
  3. Hook Writer          - drafts hooks in several patterns (curated hook first).
  4. Hook Critic          - scores them: short, on topic, no unchecked numbers, not reused lately.
  5. Code Reviewer        - only short, valid, on-topic code.
  6. Retention Editor     - hook as the big line in the first second, with an open loop.
  7. On-screen Text Editor- short headlines and bodies; lists become bullet points.
  8. Lead Magnet Matcher  - CTA asks for this Reel's own per-Reel PDF keyword.
  9. Brand Guard          - forbidden claims and wrong brand names out.
 10. Voiceover Editor     - narration the voice reads cleanly; rebuilds the script.
 11. Pacing Editor        - each scene lasts as long as its narration (no cut-off voice).
 12. Chief Editor         - checklist; if it fails, the editing agents run again (max 2 rounds).

Set the repo variable REEL_STUDIO=off (or settings.json "reel_studio": {"enabled": false})
to skip the studio and render the generator's spec unchanged.
"""

from __future__ import annotations

import copy
import json
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from content_platform.reel_studio.agents import (
    Agent,
    BrandGuard,
    ChiefEditor,
    CodeReviewer,
    HookCritic,
    HookWriter,
    LeadMagnetMatcher,
    OnScreenTextEditor,
    PacingEditor,
    PerformanceAnalyst,
    RetentionEditor,
    StudioContext,
    TopicGuard,
    VoiceoverEditor,
    load_json_list,
)

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[3]
HOOK_HISTORY_KEEP = 60


@dataclass
class StudioReport:
    agents: list[str] = field(default_factory=list)
    notes: list[tuple[str, str]] = field(default_factory=list)
    checklist: dict[str, bool] = field(default_factory=dict)
    rounds: int = 0
    hook: str = ""
    hook_pattern: str = ""
    hook_candidates: list[dict[str, Any]] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return bool(self.checklist) and all(self.checklist.values())

    def as_dict(self) -> dict[str, Any]:
        return {
            "agents": self.agents,
            "rounds": self.rounds,
            "hook": self.hook,
            "hook_pattern": self.hook_pattern,
            "checklist": self.checklist,
            "notes": [f"{a}: {n}" for a, n in self.notes],
        }


def studio_enabled(settings: dict[str, Any] | None = None) -> bool:
    env = os.environ.get("REEL_STUDIO", "").strip().lower()
    if env in ("off", "false", "0", "no", "disabled"):
        return False
    return bool(((settings or {}).get("reel_studio") or {}).get("enabled", True))


class ReelStudio:
    """Runs the reel editing agents over a ReelSpec and returns an edited copy."""

    def __init__(
        self,
        data_dir: Path | None = None,
        forbidden_phrases: list[str] | None = None,
        catalog: Any = None,
    ) -> None:
        self.data_dir = Path(data_dir) if data_dir else REPO_ROOT / "data"
        self.forbidden_phrases = forbidden_phrases if forbidden_phrases is not None else self._load_forbidden()
        self.catalog = catalog
        self.analyst = PerformanceAnalyst()
        self.writers: list[Agent] = [TopicGuard(), HookWriter(), HookCritic()]
        self.editors: list[Agent] = [
            CodeReviewer(),
            RetentionEditor(),
            OnScreenTextEditor(),
            LeadMagnetMatcher(),
            BrandGuard(),
            VoiceoverEditor(),
            PacingEditor(),
        ]
        self.chief = ChiefEditor()

    @property
    def team(self) -> list[Agent]:
        return [self.analyst, *self.writers, *self.editors, self.chief]

    @staticmethod
    def _load_forbidden() -> list[str]:
        try:
            rules = json.loads((REPO_ROOT / "config" / "quality_rules.json").read_text(encoding="utf-8"))
            return list(rules.get("factual_integrity", {}).get("forbidden_unverified_phrases", []))
        except (OSError, ValueError):
            return []

    @property
    def hook_history_path(self) -> Path:
        return self.data_dir / "registry" / "hook_history.json"

    def recent_hooks(self) -> list[str]:
        return [str(h.get("hook", "")) for h in load_json_list(self.hook_history_path, "hooks") if h.get("hook")]

    def _guide_for(self, topic: str, category: str, spec: dict[str, Any] | None = None) -> Any:
        """This Reel's per-Reel offer (keyword + title), not a generic catalog guide.

        The pipeline/reel generator already chose the keyword and put it in the CTA
        scene; preserve it so scene, caption and PDF agree. Derive one only when
        the spec carries none.
        """
        from types import SimpleNamespace

        from content_platform.lead_magnet.catalog import LeadMagnetCatalog
        from content_platform.lead_magnet.per_reel import derive_keyword

        keyword = None
        for scene in (spec or {}).get("scenes", []):
            if scene.get("scene_type") == "cta":
                keyword = LeadMagnetCatalog.keyword_from_caption(
                    f"{scene.get('headline', '')} {scene.get('body', '')}"
                )
        keyword = keyword or derive_keyword(topic, str((spec or {}).get("hook") or ""))
        title = topic if "guide" in topic.lower() else f"{topic} Guide"
        return SimpleNamespace(id=f"reel-{keyword.lower()}", keyword=keyword, title=title)

    @staticmethod
    def _curated_for(topic: str, entry: dict[str, Any] | None) -> dict[str, Any]:
        """Playbook hook and question, plus the topic bank's lesson when the playbook has none."""
        curated = dict(entry or {})
        if not curated.get("learning_objective"):
            from content_platform.intelligence.topic_discovery import TOPIC_BANK

            key = topic.strip().casefold()
            for t in TOPIC_BANK:
                if t["topic"].strip().casefold() == key and t.get("learning_objective"):
                    curated["learning_objective"] = t["learning_objective"]
                    break
        return curated

    def run(self, spec: dict[str, Any], brief: dict[str, Any], strategy: dict[str, Any] | None = None) -> tuple[dict[str, Any], StudioReport]:
        from content_platform.intelligence.growth_playbook import playbook_entry

        topic = str(spec.get("topic", ""))
        ctx = StudioContext(
            spec=copy.deepcopy(spec),
            brief=brief or {},
            strategy=strategy or {},
            curated=self._curated_for(topic, playbook_entry(topic)),
            forbidden_phrases=self.forbidden_phrases,
            recent_hooks=self.recent_hooks(),
            analytics_records=load_json_list(self.data_dir / "registry" / "analytics_history.json", "records"),
            guide=self._guide_for(topic, str(brief.get("category", "") if brief else ""), spec),
        )
        report = StudioReport(agents=[a.name for a in self.team])
        self.analyst.run(ctx)
        for agent in self.writers:
            agent.run(ctx)
        for round_no in range(1, 3):
            report.rounds = round_no
            for agent in self.editors:
                agent.run(ctx)
            self.chief.run(ctx)
            report.checklist = self.chief.checklist(ctx)
            if report.passed:
                break
        report.notes = ctx.notes
        report.hook = str(ctx.spec.get("hook", ""))
        report.hook_pattern = ctx.hook_pattern
        report.hook_candidates = ctx.hook_candidates
        ctx.spec["studio"] = {"hook_pattern": ctx.hook_pattern, "checklist_passed": report.passed}
        return ctx.spec, report

    def remember_hook(self, content_id: str, topic: str, hook: str, pattern: str) -> None:
        """Keep the last hooks so the critic avoids repeating an opening the audience just saw."""
        path = self.hook_history_path
        hooks = load_json_list(path, "hooks")
        hooks.append({
            "content_id": content_id,
            "topic": topic,
            "hook": hook,
            "hook_pattern": pattern,
            "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        })
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"version": 1, "hooks": hooks[-HOOK_HISTORY_KEEP:]}, indent=2) + "\n", encoding="utf-8")
