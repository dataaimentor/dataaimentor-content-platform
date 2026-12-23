"""Poster maker/critic department pair (deterministic, no LLM needed).

PosterMakerAgent renders a candidate 1s poster with tools.render_poster;
PosterCriticAgent scores it (thumbnail readability + WCAG contrast +
hook/keyword/handle/safe-zone rules). The loop revises -- shortening an
over-long hook, swapping to a guaranteed-contrast palette, rotating the
cover style, scaling the headline -- for at most 3 candidate renders,
stopping early once the critic score reaches 70, and always keeping
the best candidate as the final file.

Prompt/skill files (referenced, not required at runtime):
- prompts/poster_maker.md   / skills/poster-design/SKILL.md
- prompts/poster_critic.md  / skills/poster-critique/SKILL.md
An LLM-backed variant can be driven from those prompts later; this
deterministic pair is the free, Actions/local-safe baseline.
"""
from __future__ import annotations

import copy
import re
import shutil
import tempfile
from pathlib import Path

from . import tools

_REPO_ROOT = Path(__file__).resolve().parents[3]
MAKER_PROMPT = "prompts/poster_maker.md"
CRITIC_PROMPT = "prompts/poster_critic.md"
MAKER_SKILL = "skills/poster-design/SKILL.md"
CRITIC_SKILL = "skills/poster-critique/SKILL.md"
ACCEPT_SCORE = 70.0
MAX_REVISIONS = 3  # candidate renders, initial included

_WARNING_WORDS = ("stop", "never", "mistake", "warning", "wrong", "don't",
                  "dont", "avoid", "trap", "fail")


def _prompt_ref(relative: str) -> dict:
    return {"path": relative, "exists": (_REPO_ROOT / relative).is_file()}


def choose_style(spec: dict) -> str:
    """Deterministic style pick from spec content when none is given."""
    if spec.get("style"):
        style = str(spec["style"]).lower()
        return {"number": "stat", "negative": "icon"}.get(style, style)
    if spec.get("left") or spec.get("right") or spec.get("versus"):
        return "versus"
    if spec.get("stat") or spec.get("number") or spec.get("value"):
        return "stat"
    hook = str(spec.get("hook") or spec.get("headline") or "")
    if hook.strip().endswith("?"):
        return "question"
    if any(word in hook.lower() for word in _WARNING_WORDS):
        return "warning"
    return "icon"


def shorten_hook(hook: str, limit: int = tools.MAX_HOOK_CHARS) -> str:
    """Cut an over-long hook at a word boundary (never mid-word)."""
    hook = " ".join(str(hook).split())
    if len(hook) <= limit:
        return hook
    cut = hook[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return cut or hook[:limit]


class PosterMakerAgent:
    """Design maker: spec -> rendered 1s poster candidate."""

    name = "poster_maker"
    prompt_file = MAKER_PROMPT
    skill_file = MAKER_SKILL

    def prepare(self, spec: dict) -> dict:
        """Fill deterministic defaults (style, palette, keyword, handle)."""
        prepared = copy.deepcopy(spec or {})
        hook = str(prepared.get("hook") or prepared.get("headline") or
                   prepared.get("title") or "").strip()
        if not hook:
            raise ValueError("poster spec needs a hook")
        prepared["hook"] = hook
        prepared["style"] = choose_style(prepared)
        if not prepared.get("palette"):
            prepared["palette"] = tools.suggest_palette(
                prepared.get("seed") or hook, prepared.get("topic"))
        if prepared.get("keyword"):
            prepared["keyword"] = re.sub(
                r"[^A-Za-z0-9]", "", str(prepared["keyword"])).upper()
        prepared.setdefault("handle", tools.HANDLE)
        return prepared

    def make(self, spec: dict, out_path) -> dict:
        prepared = self.prepare(spec)
        meta = tools.render_poster(prepared, out_path)
        return {"agent": self.name, "prompt": _prompt_ref(self.prompt_file),
                "skill": _prompt_ref(self.skill_file),
                "spec": prepared, "meta": meta, "path": meta["path"]}

    def run(self, spec: dict, out_path=None,
            max_revisions: int = MAX_REVISIONS) -> dict:
        """Maker/critic loop: <=3 renders, accept at score>=70, keep best."""
        return design_poster(spec, out_path, max_revisions=max_revisions)


class PosterCriticAgent:
    """Design critic: thumbnail + contrast + hook rules -> 0-100 score."""

    name = "poster_critic"
    prompt_file = CRITIC_PROMPT
    skill_file = CRITIC_SKILL

    def critique(self, spec: dict, meta: dict | None = None,
                 image_path=None) -> dict:
        spec = spec or {}
        hook = str(spec.get("hook") or spec.get("headline") or "")
        issues: list[str] = []
        suggestions: list[str] = []

        # Hook rules (15 pts).
        hook_score = 15.0
        if not hook:
            hook_score, issues = 0.0, issues + ["hook missing"]
        elif len(hook) > tools.MAX_HOOK_CHARS:
            hook_score = 0.0
            issues.append(f"hook {len(hook)} chars > {tools.MAX_HOOK_CHARS}")
            suggestions.append("shorten hook to <=46 chars, one claim")
        elif len(hook) > 40:
            hook_score = 11.0
            suggestions.append("hook near limit; shorter reads faster at 1s")
        if hook and len(hook.split()) < 2:
            hook_score = min(hook_score, 8.0)
            issues.append("hook is a single word, not a claim")

        # Keyword pill + handle (10 pts).
        funnel_score = 0.0
        if spec.get("keyword"):
            funnel_score += 6.0
        else:
            issues.append("no keyword pill (comment-to-DM funnel missing)")
            suggestions.append("add per-Reel keyword pill")
        if str(spec.get("handle") or tools.HANDLE) == tools.HANDLE:
            funnel_score += 4.0
        else:
            issues.append("handle is not @dataaimentor")

        # Contrast (15 pts) from rendered meta or the spec palette.
        palette = (meta or {}).get("palette") or spec.get("palette") or {}
        if palette.get("foreground") and palette.get("background"):
            contrast = tools.palette_contrast(palette["foreground"],
                                              palette["background"])
        elif meta and meta.get("contrast"):
            contrast = {"ratio": meta["contrast"],
                        "pass": meta["contrast"] >= 4.5}
        else:
            contrast = {"ratio": 0.0, "pass": False}
        contrast_score = 15.0 if contrast["pass"] else \
            max(0.0, 15.0 * (contrast["ratio"] / 4.5))
        if not contrast["pass"]:
            issues.append(f"contrast {contrast['ratio']} < 4.5 (WCAG AA)")
            suggestions.append("swap to a suggest_palette() palette")

        # Safe zones (10 pts) from render meta.
        zones = (meta or {}).get("safe_zones") or {}
        safe_score = 10.0 if zones == {"top": tools.SAFE_TOP,
                                       "bottom": tools.SAFE_BOTTOM,
                                       "sides": tools.SAFE_SIDES} else 0.0
        if meta and not safe_score:
            issues.append("safe zones not honoured (top210/bottom360/sides64)")

        # Thumbnail readability (50 pts).
        path = image_path or (meta or {}).get("path")
        thumb = tools.thumbnail_score(path) if path else \
            {"available": False, "score": 0, "issues": ["no image rendered"]}
        thumb_score = 50.0 * float(thumb.get("score") or 0) / 100.0
        issues.extend(thumb.get("issues") or [])
        if float(thumb.get("score") or 0) < ACCEPT_SCORE:
            suggestions.append("bigger headline/focal object, fewer elements, "
                               "stronger palette contrast")

        score = round(hook_score + funnel_score + contrast_score +
                      safe_score + thumb_score, 1)
        return {
            "agent": self.name, "prompt": _prompt_ref(self.prompt_file),
            "skill": _prompt_ref(self.skill_file),
            "score": score, "accepted": score >= ACCEPT_SCORE,
            "verdict": "accept" if score >= ACCEPT_SCORE else "revise",
            "issues": issues, "suggestions": suggestions,
            "breakdown": {"hook": hook_score, "funnel": funnel_score,
                          "contrast": round(contrast_score, 1),
                          "safe_zones": safe_score,
                          "thumbnail": round(thumb_score, 1)},
            "contrast": contrast, "thumbnail": thumb,
            "hook_chars": len(hook),
        }


def _revise(spec: dict, critique: dict, attempt: int) -> dict:
    """Deterministic fix-ups for the next candidate."""
    revised = copy.deepcopy(spec)
    hook = str(revised.get("hook") or "")
    if len(hook) > tools.MAX_HOOK_CHARS:
        revised["hook"] = shorten_hook(hook)
    # Guaranteed-contrast palette seeded by the (possibly new) hook.
    revised["palette"] = tools.suggest_palette(
        f"{revised.get('hook')}|rev{attempt}", revised.get("topic"))
    if attempt >= 2:
        # Rotate cover style + scale headline up for thumbnail punch.
        styles = tools.COVER_STYLES
        current = choose_style(revised)
        revised["style"] = styles[(styles.index(current) + 1) % len(styles)] \
            if current in styles else "icon"
        if len(str(revised.get("hook") or "")) > 38:
            revised["hook"] = shorten_hook(str(revised["hook"]), 38)
    revised["font_scale"] = round(
        float(revised.get("font_scale") or 1.0) * 1.15, 3)
    return revised


def design_poster(spec: dict, out_path=None,
                  max_revisions: int = MAX_REVISIONS) -> dict:
    """Full maker/critic loop. Returns report with every revision.

    At most ``max_revisions`` candidate renders (default 3); stops as
    soon as the critic accepts (score>=70); the best-scoring candidate
    is copied to ``out_path`` even if none reaches the bar.
    """
    maker, critic = PosterMakerAgent(), PosterCriticAgent()
    if out_path is None:
        out_path = str(Path(tempfile.mkdtemp(prefix="poster-")) / "poster.png")
    out = Path(out_path)
    attempts = max(1, min(int(max_revisions), MAX_REVISIONS))
    current = copy.deepcopy(spec or {})
    revisions: list[dict] = []
    best: dict | None = None

    for attempt in range(1, attempts + 1):
        candidate_path = out.with_name(f"{out.stem}.rev{attempt}{out.suffix}")
        try:
            made = maker.make(current, candidate_path)
        except ValueError as exc:
            # e.g. hook too long: critic records it, maker revises.
            critique = critic.critique(maker.prepare(current)
                                       if current.get("hook") else current)
            critique["issues"].append(str(exc))
            critique["score"] = min(critique["score"], 40.0)
            critique["accepted"], critique["verdict"] = False, "revise"
            revisions.append({"revision": attempt, "rendered": False,
                              "error": str(exc), "critique": critique,
                              "score": critique["score"]})
            if attempt == attempts:
                raise
            current = _revise(maker.prepare(current), critique, attempt)
            continue
        critique = critic.critique(made["spec"], made["meta"])
        entry = {"revision": attempt, "rendered": True,
                 "path": made["path"], "style": made["meta"]["style"],
                 "meta": made["meta"], "critique": critique,
                 "score": critique["score"]}
        revisions.append(entry)
        if best is None or entry["score"] > best["score"]:
            best = entry
        if critique["accepted"]:
            break
        if attempt < attempts:
            current = _revise(made["spec"], critique, attempt)

    assert best is not None  # attempts>=1 and failures re-raise above
    out.parent.mkdir(parents=True, exist_ok=True)
    if Path(best["path"]) != out:
        shutil.copyfile(best["path"], out)
    return {
        "ok": True, "accepted": best["score"] >= ACCEPT_SCORE,
        "score": best["score"], "path": str(out),
        "best_revision": best["revision"], "best": best,
        "revisions": revisions, "revision_count": len(revisions),
        "max_revisions": attempts, "accept_score": ACCEPT_SCORE,
        "agents": [maker.name, critic.name],
        "prompts": [_prompt_ref(MAKER_PROMPT), _prompt_ref(CRITIC_PROMPT)],
        "skills": [_prompt_ref(MAKER_SKILL), _prompt_ref(CRITIC_SKILL)],
        "outro_note": "Last 1s outro: repo logo + Follow @dataaimentor + "
                      "Comment KEYWORD for the free PDF (see poster_maker.md).",
    }
