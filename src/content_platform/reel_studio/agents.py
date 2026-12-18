"""The reel studio's agents.

Each agent has one job and edits the reel spec in place through a shared StudioContext.
They are deterministic on purpose: Instagram runs on the offline models, so a model call
here would add cost or failure points without adding knowledge. The agents fix what the
Instagram insights showed was hurting reach (a slow, generic opening; placeholder text from
the offline models; narration cut off because scenes were shorter than the voiceover)
without inventing facts.
"""

from __future__ import annotations

import ast
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Text the offline mock research model writes for every topic. It reads as filler on
# screen, so the topic guard swaps it for the curated lesson or drops it.
PLACEHOLDER_PATTERNS = [
    r"is the requested technical subject",
    r"should be understood from the official references",
    r"illustrative example for",
    r"core concepts and architecture of",
    r"how .{3,80} works in production systems",
    r"operational trade-offs and common pitfalls of",
    r"understand how .{3,80} works in production pipelines and when to apply it",
    r"^concrete (implementation example|production pattern)\.?$",
    r"^# example$",
    r"^master these fundamentals before deploying to production:?$",
    r"verify against official docs",
]
_PLACEHOLDER_RE = [re.compile(p, re.IGNORECASE) for p in PLACEHOLDER_PATTERNS]

STOPWORDS = {
    "the", "and", "for", "with", "your", "you", "why", "how", "what", "vs", "versus", "into",
    "explained", "explain", "basics", "using", "from", "this", "that", "are", "is", "its",
    "when", "where", "every", "need", "needs", "keeps", "question", "interview", "design",
    "system", "data", "new", "on", "of", "in", "to", "a", "an", "it", "be",
}

# Hook patterns. Problem-first patterns (mistake, contrarian, myth) opened the reels that
# reached the most people on @dataaimentor (growth_playbook.py has the numbers).
DEFAULT_PATTERN_WEIGHTS = {
    "mistake": 1.25,
    "contrarian": 1.2,
    "myth": 1.15,
    "question": 1.0,
    "challenge": 1.0,
    "stakes": 1.0,
    "statement": 0.8,
}

WORDS_PER_SECOND = 2.6  # en-US-AndrewNeural at +8% speaks about 2.6 to 2.8 words a second.
MIN_SCENE_SEC = {"hook": 2.5, "cta": 3.0, "code": 5.0}
DEFAULT_MIN_SCENE_SEC = 3.0
MAX_SCENE_SEC = 25.0
MIN_REEL_SEC = 13.0  # QA blocks reels under 12 s; keep a margin.


def is_placeholder(text: str) -> bool:
    text = (text or "").strip()
    return bool(text) and any(p.search(text) for p in _PLACEHOLDER_RE)


def words(text: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9_']+", text or "")


def stems(text: str) -> set[str]:
    """Lower-case word stems (first five letters) without stop words."""
    out = set()
    for w in words(text):
        lw = w.lower()
        if len(lw) < 3 or lw in STOPWORDS:
            continue
        out.add(lw[:5])
    return out


def short_topic(topic: str, max_words: int = 5) -> str:
    topic = re.sub(r"\(.*?\)", "", topic).strip()
    topic = re.split(r"[:\-–—]", topic)[0].strip() or topic
    parts = [w for w in topic.split() if w.lower() != "explained"] or topic.split()
    parts = parts[:max_words]
    while len(parts) > 1 and parts[-1].lower() in STOPWORDS:
        parts.pop()
    return " ".join(parts)


def classify_hook(hook: str) -> str:
    h = hook.lower()
    if re.search(r"\bmyth\b", h):
        return "myth"
    if re.search(r"\b(wrong|mistake|break|broke|breaking|slow|slower|slowing|drop|dropping|fail|crash|leak|wreck|bill|lying|guessing)\b", h):
        return "mistake"
    if re.search(r"\b(isn't|is not|not|won't|don't|doesn't|never|stop|rarer|think again)\b", h):
        return "contrarian"
    if re.search(r"\b(can you|could you|explain)\b", h):
        return "challenge"
    if h.rstrip().endswith("?"):
        return "question"
    return "statement"


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", (text or "").strip())
    return [p.strip() for p in parts if p.strip()]


def trim_words(text: str, max_words: int) -> str:
    """Shorten text to whole sentences that fit; else cut at a word boundary."""
    if len(words(text)) <= max_words:
        return text.strip()
    kept: list[str] = []
    for s in sentences(text):
        if len(words(" ".join(kept + [s]))) > max_words:
            break
        kept.append(s)
    if kept:
        return " ".join(kept)
    cut = (text or "").split()[:max_words]
    # Sentence-boundary/word trim only: narration must never trail off
    # with an ellipsis mid-thought.
    trimmed = " ".join(cut).rstrip(",;:…")
    return trimmed if trimmed.endswith((".", "!", "?")) else trimmed + "."


def speak_seconds(text: str) -> float:
    return len(words(text)) / WORDS_PER_SECOND + 0.4


@dataclass
class StudioContext:
    spec: dict[str, Any]
    brief: dict[str, Any]
    strategy: dict[str, Any]
    curated: dict[str, Any]
    forbidden_phrases: list[str]
    recent_hooks: list[str]
    analytics_records: list[dict[str, Any]]
    guide: Any = None
    pattern_weights: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_PATTERN_WEIGHTS))
    hook_candidates: list[dict[str, Any]] = field(default_factory=list)
    hook_pattern: str = "statement"
    notes: list[tuple[str, str]] = field(default_factory=list)

    @property
    def topic(self) -> str:
        return str(self.spec.get("topic", ""))

    @property
    def topic_stems(self) -> set[str]:
        return stems(self.topic)

    def note(self, agent: str, message: str) -> None:
        self.notes.append((agent, message))

    def scenes(self, scene_type: str | None = None) -> list[dict[str, Any]]:
        sc = self.spec.get("scenes", [])
        return [s for s in sc if scene_type is None or s.get("scene_type") == scene_type]

    @property
    def offline_brief(self) -> bool:
        """True when the research came from the offline mock model (its stock sentences show)."""
        b = self.brief
        return any(
            is_placeholder(str(x))
            for x in (b.get("technical_explanation", ""), b.get("learning_objective", ""), *b.get("key_concepts", []))
        )

    def lesson_text(self) -> str:
        """The best on-topic lesson sentence we have: curated first, then the brief."""
        curated = str(self.curated.get("learning_objective", "")).strip()
        if curated:
            return curated
        lo = str(self.brief.get("learning_objective", "")).strip()
        return "" if is_placeholder(lo) else lo


class Agent:
    name = "agent"
    role = ""

    def run(self, ctx: StudioContext) -> None:  # pragma: no cover - interface
        raise NotImplementedError


class PerformanceAnalyst(Agent):
    name = "Performance Analyst"
    role = "Weights hook patterns by how past reels with each pattern performed."

    def run(self, ctx: StudioContext) -> None:
        by_pattern: dict[str, list[float]] = {}
        for rec in ctx.analytics_records:
            pattern = rec.get("hook_pattern")
            reach = rec.get("reach") or (rec.get("metrics") or {}).get("reach")
            if pattern and isinstance(reach, (int, float)):
                by_pattern.setdefault(pattern, []).append(float(reach))
        usable = {p: sum(v) / len(v) for p, v in by_pattern.items() if len(v) >= 3}
        if len(usable) < 2:
            ctx.note(self.name, "Not enough measured reels per hook pattern yet; using the Instagram insight weights (problem-first hooks first).")
            return
        mean = sum(usable.values()) / len(usable)
        for p, avg in usable.items():
            # Blend measured reach into the prior so one lucky reel can't swing it.
            ctx.pattern_weights[p] = round(0.5 * ctx.pattern_weights.get(p, 1.0) + 0.5 * (avg / mean), 3)
        ctx.note(self.name, f"Updated hook weights from {sum(len(v) for v in by_pattern.values())} measured reels.")


class TopicGuard(Agent):
    name = "Topic Guard"
    role = "Removes placeholder or off-topic text so every scene is about the topic."

    CHECKED = ("concept", "comparison", "takeaway")

    def _on_topic(self, ctx: StudioContext, text: str) -> bool:
        return bool(stems(text) & ctx.topic_stems)

    def run(self, ctx: StudioContext) -> None:
        lesson = ctx.lesson_text()
        if is_placeholder(str(ctx.spec.get("learning_objective", ""))) and lesson:
            ctx.spec["learning_objective"] = lesson
        kept: list[dict[str, Any]] = []
        lesson_used = False
        for sc in ctx.scenes():
            st = sc.get("scene_type")
            if sc.get("pillars"):
                pillars = [p for p in sc["pillars"] if not is_placeholder(p)]
                if len(pillars) != len(sc["pillars"]):
                    ctx.note(self.name, f"Dropped placeholder bullet points from the {st} scene.")
                if pillars:
                    sc["pillars"] = pillars
                else:
                    sc.pop("pillars", None)
            if st not in self.CHECKED:
                kept.append(sc)
                continue
            text = f"{sc.get('body', '')} {sc.get('narration', '')}"
            bad = is_placeholder(sc.get("body", "")) or is_placeholder(sc.get("narration", ""))
            # A real model's text may word the topic differently, so the off-topic check
            # only applies to the offline model, whose examples are the same for every topic.
            off = ctx.offline_brief and not self._on_topic(ctx, text) and not sc.get("pillars")
            if not bad and not off:
                kept.append(sc)
                continue
            if lesson and not lesson_used:
                sc["body"] = lesson
                sc["narration"] = lesson
                sc.pop("pillars", None)
                if sc.get("headline", "").lower() in {"core mechanics", "why naive pipelines break", "3 core engineering pillars"}:
                    sc["headline"] = "The fix"
                lesson_used = True
                kept.append(sc)
                ctx.note(self.name, f"Replaced {'placeholder' if bad else 'off-topic'} {st} text with the lesson for this topic.")
            else:
                ctx.note(self.name, f"Removed a {'placeholder' if bad else 'off-topic'} {st} scene.")
        middle = [s for s in kept if s.get("scene_type") not in ("hook", "cta")]
        if not middle:
            # Nothing on-topic to say beyond the hook: keep the generator's scenes rather
            # than publish a two-scene reel. The Chief Editor's checklist flags it.
            ctx.note(self.name, "No on-topic lesson for this topic; kept the generator's scenes.")
            return
        ctx.spec["scenes"] = kept


class HookWriter(Agent):
    name = "Hook Writer"
    role = "Drafts opening lines in several proven patterns."

    def run(self, ctx: StudioContext) -> None:
        short = short_topic(ctx.topic)
        cands: list[dict[str, Any]] = []
        curated = str(ctx.curated.get("hook", "")).strip()
        if curated:
            cands.append({"text": curated, "pattern": classify_hook(curated), "source": "curated"})
        strat = str(ctx.strategy.get("hook", "") or ctx.spec.get("hook", "")).strip()
        if strat and strat != curated and not strat.lower().startswith("why ") and "matters in production" not in strat.lower():
            cands.append({"text": strat, "pattern": classify_hook(strat), "source": "strategy"})
        cands += [
            {"text": f"Most engineers get {short} wrong.", "pattern": "mistake", "source": "pattern"},
            {"text": f"{short} isn't as simple as it looks.", "pattern": "contrarian", "source": "pattern"},
            {"text": f"Do you really understand {short}?", "pattern": "question", "source": "pattern"},
            {"text": f"Explain {short} in one line. Can you?", "pattern": "challenge", "source": "pattern"},
            {"text": f"{short} can quietly break production.", "pattern": "stakes", "source": "pattern"},
        ]
        ctx.hook_candidates = cands
        ctx.note(self.name, f"Drafted {len(cands)} hooks.")


class HookCritic(Agent):
    name = "Hook Critic"
    role = "Scores the hooks and picks the one most likely to stop the scroll."

    def score(self, ctx: StudioContext, cand: dict[str, Any]) -> float:
        text = cand["text"]
        lw = text.lower()
        if any(p.lower() in lw for p in ctx.forbidden_phrases):
            return -100.0
        n = len(words(text))
        s = 3.0 * ctx.pattern_weights.get(cand["pattern"], 1.0)
        s += 2.0 if 4 <= n <= 9 else (0.5 if n <= 12 else -3.0)
        if stems(text) & ctx.topic_stems:
            s += 1.0
        allowed_digits = set(re.findall(r"\d+", ctx.topic + " " + str(ctx.curated.get("hook", ""))))
        if set(re.findall(r"\d+", text)) - allowed_digits:
            s -= 2.0  # numbers nobody checked
        if cand["source"] == "curated":
            s += 3.0  # written for this topic from the insights
        recent = [h.lower() for h in ctx.recent_hooks]
        first4 = " ".join(lw.split()[:4])
        if lw in recent or any(" ".join(r.split()[:4]) == first4 for r in recent):
            s -= 5.0  # the audience saw this opening recently
        return round(s, 2)

    def run(self, ctx: StudioContext) -> None:
        if not ctx.hook_candidates:
            return
        for c in ctx.hook_candidates:
            c["score"] = self.score(ctx, c)
        best = max(ctx.hook_candidates, key=lambda c: c["score"])
        ctx.spec["hook"] = best["text"]
        ctx.hook_pattern = best["pattern"]
        ctx.note(self.name, f"Picked a {best['pattern']} hook ({best['source']}, score {best['score']}).")


class RetentionEditor(Agent):
    name = "Retention Editor"
    role = "Puts the hook on screen in the first second and opens a loop the reel closes."

    OPEN_LOOPS = {
        "question": "Here's the answer.",
        "challenge": "Here's the answer.",
        "mistake": "Here's the fix.",
        "contrarian": "Here's how it really works.",
        "myth": "Here's what's actually true.",
        "stakes": "Here's how to avoid it.",
        "statement": "Here's what you need to know.",
    }

    def run(self, ctx: StudioContext) -> None:
        scenes = ctx.scenes()
        hook = str(ctx.spec.get("hook", "")).strip()
        if not scenes or not hook:
            return
        hook_scenes = [s for s in scenes if s.get("scene_type") == "hook"]
        others = [s for s in scenes if s.get("scene_type") not in ("hook", "cta")]
        ctas = [s for s in scenes if s.get("scene_type") == "cta"]
        first = hook_scenes[0] if hook_scenes else {"scene_type": "hook"}
        first["headline"] = hook
        first["body"] = short_topic(ctx.topic, 7)
        # The hook scene says only the hook, so it lasts about three seconds; the open loop
        # starts the next scene and pulls the viewer past the 3-second mark.
        first["narration"] = hook
        first.pop("pillars", None)
        first.pop("code", None)
        loop = self.OPEN_LOOPS.get(ctx.hook_pattern, self.OPEN_LOOPS["statement"])
        if others and not others[0].get("narration", "").startswith("Here's"):
            others[0]["narration"] = f"{loop} {others[0].get('narration', '')}".strip()
        ctx.spec["scenes"] = [first, *others, *ctas[-1:]]
        ctx.note(self.name, "Opened on the hook as the big on-screen line, with the topic under it.")


class CodeReviewer(Agent):
    name = "Code Reviewer"
    role = "Keeps only short, valid code that is about the topic."

    MAX_LINES = 12

    def run(self, ctx: StudioContext) -> None:
        kept = []
        for sc in ctx.scenes():
            code = sc.get("code")
            if sc.get("scene_type") != "code" and not code:
                kept.append(sc)
                continue
            if not code or code.strip() in ("", "# Example"):
                ctx.note(self.name, "Removed a code scene with no code.")
                continue
            lang = str(sc.get("language", "python")).lower()
            about_topic = not ctx.offline_brief or (
                bool(stems(code + " " + sc.get("body", "")) & ctx.topic_stems) and not is_placeholder(sc.get("body", ""))
            )
            if not about_topic:
                ctx.note(self.name, "Removed a code example that is not about this topic.")
                continue
            lines = code.rstrip().splitlines()
            if len(lines) > self.MAX_LINES:
                short = "\n".join(lines[: self.MAX_LINES])
                if lang == "python":
                    try:
                        ast.parse(short)
                    except SyntaxError:
                        ctx.note(self.name, "Removed a code example too long to read on a phone.")
                        continue
                sc["code"] = short
                ctx.note(self.name, f"Trimmed code to {self.MAX_LINES} lines.")
            if lang == "python":
                try:
                    ast.parse(sc["code"])
                except SyntaxError:
                    ctx.note(self.name, "Removed a code example that does not parse.")
                    continue
            kept.append(sc)
        if not [s for s in kept if s.get("scene_type") not in ("hook", "cta")]:
            ctx.note(self.name, "Kept the code scene because the reel has nothing else to teach.")
            return
        ctx.spec["scenes"] = kept


class OnScreenTextEditor(Agent):
    name = "On-screen Text Editor"
    role = "Keeps headlines and body text short enough to read while the reel plays."

    HEADLINE_WORDS = 7
    BODY_WORDS = 24
    PILLAR_WORDS = 9

    def run(self, ctx: StudioContext) -> None:
        for sc in ctx.scenes():
            st = sc.get("scene_type")
            if st != "hook" and len(words(sc.get("headline", ""))) > self.HEADLINE_WORDS:
                sc["headline"] = " ".join(sc["headline"].split()[: self.HEADLINE_WORDS])
            body = sc.get("body", "")
            # "Do X: a, b, c" reads better as bullet points.
            m = re.match(r"^(.{8,90}?):\s*(.+)$", body)
            if st in ("concept", "takeaway") and m and not sc.get("pillars"):
                items = [i.strip(" .") for i in re.split(r",\s*|\s+and\s+", m.group(2)) if i.strip(" .")]
                if 2 <= len(items) <= 6:
                    sc["body"] = m.group(1).strip() + ":"
                    sc["pillars"] = items[:3] if len(items) <= 3 else [", ".join(items[:3]), ", ".join(items[3:])]
                    ctx.note(self.name, f"Turned the {st} list into bullet points.")
            sc["body"] = trim_words(sc.get("body", ""), self.BODY_WORDS)
            if sc.get("pillars"):
                sc["pillars"] = [trim_words(p, self.PILLAR_WORDS) for p in sc["pillars"][:3]]


class LeadMagnetMatcher(Agent):
    name = "Lead Magnet Matcher"
    role = "CTA asks for this Reel's own per-Reel PDF keyword."

    def run(self, ctx: StudioContext) -> None:
        guide = ctx.guide
        if guide is None:
            return
        kw, title = guide.keyword, guide.title
        ctas = ctx.scenes("cta")
        if not ctas:
            ctx.spec["scenes"].append({"scene_type": "cta", "headline": "", "body": "", "narration": "", "duration_sec": 3.5})
            ctas = ctx.scenes("cta")
        cta = ctas[-1]
        cta["headline"] = f"Comment {kw} for the PDF"
        cta["body"] = f"Comment {kw} and get the free {title} PDF in your DMs."
        cta["narration"] = f"Comment {kw} and I'll DM you the free guide. Follow for more."
        ctx.spec["cta"] = f"Comment {kw} for the free {title} PDF."
        ctx.spec["lead_magnet"] = {"guide_id": guide.id, "keyword": kw, "title": title}
        ctx.note(self.name, f"CTA asks for {kw} ({title}).")


class BrandGuard(Agent):
    name = "Brand Guard"
    role = "Removes claims the QA rules forbid and keeps the brand name right."

    def run(self, ctx: StudioContext) -> None:
        fixes = 0
        for sc in ctx.scenes():
            for key in ("headline", "body", "narration"):
                text = sc.get(key, "")
                new = re.sub(r"@?dataainews|Data AI News", "Data AI Mentor", text, flags=re.IGNORECASE)
                for phrase in ctx.forbidden_phrases:
                    if phrase.lower() in new.lower():
                        new = " ".join(s for s in sentences(new) if phrase.lower() not in s.lower()) or ctx.topic
                if new != text:
                    sc[key] = new
                    fixes += 1
        if fixes:
            ctx.note(self.name, f"Fixed {fixes} lines for brand or claim rules.")


class VoiceoverEditor(Agent):
    name = "Voiceover Editor"
    role = "Makes the narration easy for the voice to read and rebuilds the script."

    REPLACEMENTS = [
        (r"@dataaimentor", "Data AI Mentor"),
        (r"\bvs\.?\b", "versus"),
        (r"\be\.g\.", "for example"),
        (r"\bi\.e\.", "that is"),
        (r"&", "and"),
        (r"https?://\S+", ""),
        (r"\bCOUNT\(\*\)", "COUNT star"),
        (r"\(\*\)", ""),
    ]

    def run(self, ctx: StudioContext) -> None:
        for sc in ctx.scenes():
            text = sc.get("narration", "") or sc.get("body", "") or sc.get("headline", "")
            for pat, rep in self.REPLACEMENTS:
                text = re.sub(pat, rep, text, flags=re.IGNORECASE)
            text = re.sub(r"\s+", " ", text).strip()
            if len(words(text)) < 2:
                text = f"{sc.get('headline', '')}. {text}".strip(". ") + "."
            sc["narration"] = text
        ctx.spec["voiceover_script"] = " ".join(s["narration"] for s in ctx.scenes())


class PacingEditor(Agent):
    name = "Pacing Editor"
    role = "Times every scene to its narration so the voice is never cut off."

    def run(self, ctx: StudioContext) -> None:
        changed = 0
        for sc in ctx.scenes():
            st = sc.get("scene_type", "")
            lo = MIN_SCENE_SEC.get(st, DEFAULT_MIN_SCENE_SEC)
            need = speak_seconds(sc.get("narration", ""))
            if need > MAX_SCENE_SEC:
                sc["narration"] = trim_words(sc["narration"], int((MAX_SCENE_SEC - 0.4) * WORDS_PER_SECOND))
                need = speak_seconds(sc["narration"])
            dur = round(min(MAX_SCENE_SEC, max(lo, need)), 1)
            if abs(dur - float(sc.get("duration_sec", 0))) >= 0.1:
                changed += 1
            sc["duration_sec"] = dur
        total = sum(s["duration_sec"] for s in ctx.scenes())
        if 0 < total < MIN_REEL_SEC:
            stretchable = [s for s in ctx.scenes() if s.get("scene_type") not in ("hook",)]
            extra = (MIN_REEL_SEC - total) / max(1, len(stretchable))
            for s in stretchable:
                s["duration_sec"] = round(min(MAX_SCENE_SEC, s["duration_sec"] + extra) + 0.05, 1)
            total = sum(s["duration_sec"] for s in ctx.scenes())
        ctx.spec["voiceover_script"] = " ".join(s["narration"] for s in ctx.scenes())
        ctx.note(self.name, f"Retimed {changed} scenes; reel runs {total:.1f} s.")


class ChiefEditor(Agent):
    name = "Chief Editor"
    role = "Checks the finished reel against the studio's checklist and sends it back if it falls short."

    def checklist(self, ctx: StudioContext) -> dict[str, bool]:
        scenes = ctx.scenes()
        hook = str(ctx.spec.get("hook", ""))
        total = sum(float(s.get("duration_sec", 0)) for s in scenes)
        text = " ".join(f"{s.get('headline', '')} {s.get('body', '')} {s.get('narration', '')}" for s in scenes)
        return {
            "opens_on_hook": bool(scenes) and scenes[0].get("scene_type") == "hook" and scenes[0].get("headline") == hook,
            "hook_is_short": 0 < len(words(hook)) <= 12,
            "no_placeholder_text": not any(
                is_placeholder(x) for s in scenes for x in (s.get("body", ""), s.get("narration", ""), *s.get("pillars", []))
            ),
            "voice_fits_scenes": all(float(s.get("duration_sec", 0)) + 0.05 >= min(MAX_SCENE_SEC, speak_seconds(s.get("narration", ""))) for s in scenes),
            "length_ok": MIN_REEL_SEC - 0.5 <= total <= 60.0,
            "ends_on_keyword_cta": bool(scenes) and scenes[-1].get("scene_type") == "cta" and (ctx.guide is None or ctx.guide.keyword in scenes[-1].get("headline", "")),
            "scene_count_ok": 3 <= len(scenes) <= 8,
            "no_forbidden_claims": not any(p.lower() in text.lower() for p in ctx.forbidden_phrases),
        }

    def run(self, ctx: StudioContext) -> None:
        checks = self.checklist(ctx)
        passed = sum(checks.values())
        failed = [k for k, ok in checks.items() if not ok]
        ctx.note(self.name, f"Checklist {passed}/{len(checks)}" + (f"; failing: {', '.join(failed)}" if failed else "."))


def load_json_list(path: Path, key: str) -> list[Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    items = data.get(key, []) if isinstance(data, dict) else data
    return items if isinstance(items, list) else []
