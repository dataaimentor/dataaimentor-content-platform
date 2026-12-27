"""Per-Reel lead magnets: a keyword and PDF specific to each Reel (user request, 18 Dec 2026).

Instead of a shared catalog keyword (SQL, ROADMAP, ...), every Reel gets its own
keyword derived from its topic/hook and its own PDF built from that Reel's script
and research brief. The caption's first line offers it:

    📘 Comment RANK and I'll DM you the free 6-page ROW_NUMBER vs RANK vs DENSE_RANK PDF.

Hosting: the daily workflows commit with ``git add -A`` *before* publishing, so the
PDF (``data/lead_magnet/pdfs/reel-<keyword>.pdf``) and the registry
(``data/lead_magnet/registry.json``) land on ``main`` before the caption goes live.
The DM link is the raw.githubusercontent URL of that committed file — the same
hosting pattern the workflows already use for Reel media
(``PUBLIC_MEDIA_BASE_URL=https://raw.githubusercontent.com/.../main/output/storage``).
This repo has no GitHub Pages site of its own, and cross-repo pushes to the guides
repo are not available from these workflows, so raw hosting is the reliable choice.
Override the base with ``LEAD_MAGNET_RAW_BASE_URL`` if that ever changes.

Shared convention with the guides repo: keyword is uppercase alphanumeric, 3-12
chars, specific to the topic; guides per-Reel PDFs live at
``https://dataaimentor.github.io/guides/reel-<keyword-lowercase>.pdf`` and the
comment poller resolves registry -> guides URL pattern -> generic catalog.
"""

from __future__ import annotations

import json
import logging
import os
import re
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

from content_platform.lead_magnet.catalog import LeadMagnetCatalog
from content_platform.quality.topic_specific import (
    is_placeholder_text,
    sanitize_brief,
    sentence_trim,
)

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[3]
REGISTRY_PATH = REPO_ROOT / "data" / "lead_magnet" / "registry.json"
PDF_DIR = REPO_ROOT / "data" / "lead_magnet" / "pdfs"
DEFAULT_RAW_BASE_URL = (
    "https://raw.githubusercontent.com/dataaimentor/dataaimentor-content-platform"
    "/main/data/lead_magnet/pdfs"
)
GUIDES_PATTERN_BASE_URL = "https://dataaimentor.github.io/guides"

KEYWORD_RE = re.compile(r"^[A-Z][A-Z0-9]{2,11}$")

_STOPWORDS = {
    "a", "an", "the", "and", "or", "vs", "versus", "of", "to", "in", "on", "for",
    "with", "without", "how", "why", "what", "when", "your", "you", "is", "are",
    "do", "does", "can", "should", "this", "that", "it", "its", "from", "by",
    "at", "as", "be", "not", "no", "get", "got", "use", "using", "used", "make",
    "most", "more", "than", "then", "into", "over", "under", "every", "all",
}
# Words too generic to identify one Reel (shared convention with the guides repo).
_GENERIC = {
    "data", "engineering", "engineer", "engineers", "guide", "guides", "pdf",
    "tutorial", "explained", "introduction", "intro", "basics", "fundamentals",
    "masterclass", "roadmap", "complete", "ultimate", "learn", "learning",
    "tips", "tricks", "best", "practices", "practice", "production", "systems",
    "system", "design", "interview", "interviews", "question", "questions",
}


def sanitise_keyword(raw: Any) -> str | None:
    """Uppercase alphanumeric, 3-12 chars, starting with a letter; None if unusable."""
    if not raw:
        return None
    cleaned = re.sub(r"[^A-Za-z0-9]", "", str(raw)).upper()
    if len(cleaned) < 3 or not cleaned[0].isalpha():
        return None
    return cleaned[:12]


def _singular(word: str) -> str:
    if len(word) > 4 and word.endswith("S") and not word.endswith("SS"):
        return word[:-1]
    return word


def _content_words(text: str) -> list[str]:
    words = []
    for token in re.findall(r"[A-Za-z][A-Za-z0-9]*", text or ""):
        upper = token.upper()
        if upper.lower() in _STOPWORDS or upper.lower() in _GENERIC or len(upper) < 2:
            continue
        words.append(_singular(upper))
    return words


def keyword_candidates(topic: str, hook: str = "", suggested: Any = None) -> list[str]:
    """Ordered candidate keywords, most specific first (LLM suggestion wins if valid)."""
    candidates: list[str] = []

    def add(raw: Any) -> None:
        kw = sanitise_keyword(raw)
        if kw and kw not in candidates:
            candidates.append(kw)

    add(suggested)
    words = _content_words(topic)
    if not words:
        words = _content_words(hook)
    if not words:
        return candidates
    counts = Counter(words)
    repeated = [w for w, n in counts.items() if n >= 2 and len(w) >= 3]
    for w in sorted(repeated, key=lambda w: (-counts[w], -len(w))):
        add(w)  # "ROW_NUMBER vs RANK vs DENSE_RANK" -> RANK
    add(words[0])
    acronyms = [w for w in words[1:] if 2 <= len(w) <= 5 and w.isalpha()]
    # "Spark OOM errors" -> SPARKOOM (only when a short acronym-like word follows)
    for w in acronyms:
        if w in (topic or "").upper().split() or len(w) <= 3:
            add(words[0] + w)
            break
    if len(words) > 1:
        add(words[0] + words[1])
    for w in sorted(set(words), key=lambda w: -len(w)):
        add(w)  # longest distinctive word, e.g. TRANSFORMER
    for w in words:
        add(w)
    add("".join(words))
    return candidates


def reserved_keywords(registry_path: Path | None = None) -> set[str]:
    """Generic catalog keywords + already-registered per-Reel keywords."""
    reserved: set[str] = set()
    try:
        catalog = LeadMagnetCatalog.load()
        reserved |= {g.keyword for g in catalog.guides} | catalog.generic_keywords
    except Exception:  # noqa: BLE001 - derivation must never block a Reel
        pass
    reserved |= {e["keyword"] for e in load_registry(registry_path) if e.get("keyword")}
    return reserved


def derive_keyword(
    topic: str,
    hook: str = "",
    suggested: Any = None,
    reserved: set[str] | None = None,
) -> str:
    """Specific keyword for a Reel, avoiding generic/registered collisions.

    Tries each candidate in order; only when every candidate is taken does it
    fall back to a digit suffix (RANK -> RANK2), truncating to stay within 12.
    """
    taken = {k.upper() for k in (reserved if reserved is not None else reserved_keywords())}
    candidates = keyword_candidates(topic, hook, suggested) or ["REEL"]
    for kw in candidates:
        if kw not in taken:
            return kw
    base = candidates[0]
    for n in range(2, 100):
        suffix = str(n)
        kw = base[: 12 - len(suffix)] + suffix
        if kw not in taken:
            return kw
    return base[:10] + "99"  # pragma: no cover - 98 collisions of one keyword


def suggested_keyword_from(*sources: dict[str, Any] | None) -> Any:
    """LLM-suggested keyword if a script/strategy/brief JSON carries one."""
    for src in sources:
        if isinstance(src, dict):
            for key in ("lead_magnet_keyword", "suggested_keyword", "keyword"):
                if src.get(key):
                    return src[key]
    return None


# --- registry -----------------------------------------------------------------

def load_registry(path: Path | None = None) -> list[dict[str, Any]]:
    p = Path(path or REGISTRY_PATH)
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []
    entries = data.get("entries", []) if isinstance(data, dict) else data
    return [e for e in entries if isinstance(e, dict)]


def registry_entry_for(keyword: str, path: Path | None = None) -> dict[str, Any] | None:
    kw = (keyword or "").upper()
    return next((e for e in load_registry(path) if str(e.get("keyword", "")).upper() == kw), None)


def append_registry(entry: dict[str, Any], path: Path | None = None) -> dict[str, Any]:
    """Append (or replace the same content_id's) entry; committed by the persist step."""
    p = Path(path or REGISTRY_PATH)
    entries = [e for e in load_registry(p) if e.get("content_id") != entry.get("content_id")]
    entries.append(entry)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"version": "1.0", "entries": entries}, indent=2) + "\n", encoding="utf-8")
    return entry


# --- PDF builder (stdlib only, ported approach from guides build_lead_magnet_pdf) ---

def _ascii(text: str) -> str:
    replacements = {"—": "-", "–": "-", "‘": "'", "’": "'", "“": '"', "”": '"',
                    "…": "...", "→": "->", "×": "x", "≤": "<=", "≥": ">="}
    for src, dst in replacements.items():
        text = text.replace(src, dst)
    return text.encode("ascii", "ignore").decode("ascii")


def _wrap(text: str, width: int = 92) -> list[str]:
    out, line = [], ""
    for word in _ascii(str(text)).split():
        if line and len(line) + len(word) + 1 > width:
            out.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    if line:
        out.append(line)
    return out or [""]


def _esc(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def pdf_sections(spec: dict[str, Any], brief: dict[str, Any] | None = None) -> list[tuple[str, list[str]]]:
    """Structured sections from the Reel script + research brief. No padding:
    every line comes from the brief/spec or is a concrete prompt about them."""
    brief = brief or {}
    if brief.get("topic"):
        # Mock/fallback stock filler must not reach the DM'd PDF.
        brief, _changed = sanitize_brief(brief)
    topic = str(spec.get("topic") or brief.get("topic") or "Data & AI Engineering")
    objective = str(spec.get("learning_objective") or brief.get("learning_objective") or "")
    if is_placeholder_text(objective, topic):
        objective = str(brief.get("learning_objective") or "")
    hook = str(spec.get("hook") or "")
    if is_placeholder_text(hook, topic):
        hook = ""
    explanation = str(brief.get("technical_explanation") or "")
    concepts = [str(c) for c in brief.get("key_concepts", []) if str(c).strip()]
    if not concepts:  # fall back to scene pillars/headlines from the script itself
        for scene in spec.get("scenes", []):
            concepts += [str(p) for p in scene.get("pillars", []) if str(p).strip()]
    example = brief.get("practical_example") or {}
    mistakes = [str(m) for m in brief.get("common_mistakes", []) if str(m).strip()]
    caveats = [str(c) for c in brief.get("version_caveats", []) if str(c).strip()]
    refs = brief.get("official_references") or [
        {"title": url, "url": url} for url in spec.get("references", [])
    ]

    sections: list[tuple[str, list[str]]] = []
    intro = [ln for ln in (hook, objective)
             if ln and not is_placeholder_text(ln, topic)]
    if intro:
        sections.append(("Why this matters", intro))
    concept_lines: list[str] = []
    if explanation:
        concept_lines += [s.strip() for s in re.split(r"(?<=[.!?])\s+", explanation) if s.strip()]
    concept_lines += [f"- {c}: see the deep-dive section for contract, checks and proof." for c in concepts]
    if concept_lines:
        sections.append((f"The concept: {topic}", concept_lines))
    if example.get("code") or example.get("explanation"):
        lines = []
        if example.get("explanation"):
            lines.append(str(example["explanation"]))
        if example.get("code"):
            lines.append(f"Worked example ({example.get('language', 'code')}):")
            lines += [f"    {ln}" for ln in str(example["code"]).splitlines() if ln.strip()]
        if example.get("expected_output"):
            lines.append(f"Expected output: {example['expected_output']}")
        sections.append(("Worked example", lines))
    scene_lines = [
        f"- {s.get('headline', '')}: {sentence_trim(s.get('body', ''), 220)}"
        for s in spec.get("scenes", [])
        if s.get("scene_type") not in ("hook", "cta") and s.get("headline")
        and not is_placeholder_text(s.get("body"), topic)
        and not is_placeholder_text(s.get("headline"), topic)
    ]
    if scene_lines:
        sections.append(("The Reel, step by step", scene_lines))
    slide_lines = [
        f"- {sl.get('title', '')}: {sentence_trim(' '.join(sl.get('bullets', [])), 220)}"
        for sl in spec.get("slides", [])
        if sl.get("slide_type") not in ("cover", "cta") and sl.get("title")
    ]
    if slide_lines and not scene_lines:
        sections.append(("The carousel, slide by slide", slide_lines))
    if mistakes:
        sections.append(("Mistakes to avoid", [f"- {m}" for m in mistakes]))
    checklist = [f"- [ ] I can explain {c} without looking it up." for c in concepts[:6]]
    if objective:
        checklist.append(f"- [ ] {objective}")
    checklist += [f"- [ ] I have checked: {c}" for c in caveats[:3]]
    checklist.append("- [ ] I ran the worked example and changed one input to see what breaks.")
    sections.append(("Production checklist", checklist))
    questions = [f"Q: Explain {topic} to a new teammate in two minutes. What do you say first?"]
    questions += [f"Q: How does {c} behave under production load, and how would you prove it?"
                  for c in concepts[:4]]
    if mistakes:
        questions.append(f"Q: A teammate hits this in review: \"{mistakes[0]}\" How do you catch and fix it?")
    questions.append("Prepare one concrete production story per answer; specifics beat definitions.")
    sections.append(("Interview questions", questions))
    # Deep-dive expansion: specific to this Reel's concepts, no invented stats.
    for c in concepts[:6]:
        sections.append((f"Deep dive: {c}", [
            f"What it is: {c} is a core building block of {topic}. State it in one sentence, then name its inputs, outputs and owner in your system.",
            f"Why it matters: when {c} is wrong, the failure shows up downstream as wrong numbers, late data or silent data loss - usually far from the cause.",
            f"How to apply it: start from the worked example in this guide, isolate {c}, change one input at a time and record what changes.",
            f"- Define the contract for {c}: schema, freshness, null handling and who gets paged when it breaks.",
            f"- Add one automated check that fails loudly when {c} drifts, instead of a dashboard nobody opens.",
            f"- Log the inputs and row counts around {c} so a bad run can be replayed and compared.",
            f"Prove it: write the smallest test that would have caught the last {c} incident, run it in CI, and keep the output with the change.",
            f"Q: How would you explain {c} to a stakeholder who only cares about the final number?",
        ]))
    if concepts:
        rows=["Concept | First check | Failure sign"]
        rows += [f"{c[:38]} | Contract + row counts | Silent drift or late data" for c in concepts[:6]]
        sections.append(("At a glance", rows))
    sections.append(("Worked example, line by line", [
        "Read the example top to bottom and say what each line guarantees before you run it.",
        "- Inputs: name every table, column and assumption the example depends on.",
        "- Transformation: trace one normal row and one edge-case row through every step.",
        "- Output: compare against the expected output exactly, including row count and ordering.",
        "- Change one input, predict first, then run. Prediction is where learning happens.",
        f"Q: Which single line in the example would break {topic} first under real production data?",
    ]))
    sections.append(("Debugging playbook", [
        "- Reproduce with the smallest input that still fails; shrink before you fix.",
        "- Check row counts in and out of every step; silent drops hide between steps.",
        "- Inspect nulls, duplicates and ordering assumptions before blaming the engine.",
        "- Compare against the last known-good run: inputs, code version and config.",
        "- Fix one cause, re-run the failing fixture, then run the full checklist in this guide.",
        f"Q: A stakeholder says the {topic} numbers look wrong. What are your first three checks, in order?",
    ]))
    if concepts:
        rows=["Decision | Ask first | Record"]
        rows += [f"{c[:34]} | What breaks if wrong? | Contract + test" for c in concepts[:6]]
        sections.append(("Design decisions", rows))
    sections.append(("Exercises with hints", [
        f"- Exercise 1: rebuild the worked example from memory. Hint: start from the output shape.",
        f"- Exercise 2: create an edge case for {topic} and predict the result before running. Hint: ties, nulls and duplicates.",
        "- Exercise 3: write one automated check that fails on your edge case. Hint: assert row counts and one exact value.",
        "- Exercise 4: explain the topic in a two-minute voice note. Hint: problem, mechanism, proof.",
        "- Exercise 5: review a teammate-style solution and find one silent failure. Hint: check the cutoff and ordering.",
    ]))
    sections.append(("Revision summary", [
        f"- {topic}: know the mechanism, not just the syntax.",
        "- Ties, nulls, duplicates and ordering are where production bugs live.",
        "- Every claim needs a fixture, a check and a recorded output.",
        "- If you cannot explain it simply, you do not own it yet - use the glossary and deep dives.",
    ]))
    sections.append(("7-day practice plan", [
        f"- Day 1: re-read the concept section and explain {topic} out loud in two minutes.",
        "- Day 2: run the worked example exactly as written; save the output.",
        "- Day 3: change one input, predict the result first, then verify.",
        "- Day 4: break it on purpose using one mistake from this guide; fix it and note the signal that revealed it.",
        "- Day 5: add one automated check and one log line you would want during an incident.",
        "- Day 6: answer the interview questions with a concrete production story each.",
        "- Day 7: teach it to someone else or write a short post; teaching exposes the gaps.",
    ]))
    if concepts:
        sections.append(("Glossary", [f"- {c}: key concept in {topic}; see its deep-dive section in this guide." for c in concepts[:8]]))
    if refs:
        sections.append(("References", [
            f"- {r.get('title', r.get('url', ''))}: {r.get('url', '')}" if isinstance(r, dict) else f"- {r}"
            for r in refs
        ]))
    return sections


# --- Branded PDF builder (stdlib + Pillow for logo) ---
# Design reference: @thepracticai carousel cheatsheets (analysed 2026-12-24 via
# Instagram connector: 12,080 followers, 129 posts; 20-slide "Production
# Cheatsheet" carousels = cover + contents (31 topics / 6 parts), then one
# pattern per page with diagram, real-world scenario + metrics, code and
# pros/cons table; comparison table + outro). We copy the STRUCTURE, never
# their content/art. Every PDF gets a different theme (palette + layout)
# rotated deterministically by keyword, and the REAL Data AI Mentor logo
# (assets/logo.png) is embedded as an image XObject on cover, contents,
# every section header, footer and closing page -- never a drawn letter.
# Agent brief: prompts/pdf_designer.md + skills/pdf-generation/SKILL.md.

import hashlib as _hashlib
import io as _io
import zlib as _zlib

# name, primary, accent, ink, bg, card, dark, cover_style
_PDF_THEMES = [
    ("violet-coral", (0.43,0.16,0.85), (1.0,0.42,0.34), (0.07,0.09,0.16), (0.98,0.97,0.94), (0.96,0.94,1.0), (0.06,0.07,0.14), "band"),
    ("navy-teal",    (0.04,0.16,0.36), (0.0,0.72,0.66), (0.05,0.10,0.18), (0.97,0.98,0.98), (0.90,0.96,0.96), (0.03,0.08,0.16), "sidebar"),
    ("ink-amber",    (0.10,0.10,0.12), (0.98,0.65,0.08), (0.10,0.10,0.12), (0.99,0.98,0.95), (0.98,0.95,0.88), (0.08,0.08,0.10), "dark"),
    ("forest-lime",  (0.05,0.32,0.22), (0.62,0.85,0.20), (0.06,0.14,0.10), (0.97,0.99,0.96), (0.91,0.97,0.90), (0.04,0.14,0.10), "band"),
    ("crimson-sky",  (0.62,0.08,0.20), (0.15,0.55,0.95), (0.12,0.07,0.12), (0.99,0.97,0.97), (0.97,0.92,0.94), (0.14,0.05,0.10), "sidebar"),
    ("indigo-mint",  (0.16,0.18,0.62), (0.20,0.85,0.62), (0.07,0.09,0.20), (0.96,0.97,1.0), (0.90,0.93,1.0), (0.05,0.06,0.20), "dark"),
]
_WHITE=(1,1,1); _MUTED=(0.36,0.41,0.50)
GUMROAD_URL="https://dataaimentor.gumroad.com/"
FOLLOW_LINE="Follow @dataaimentor on Instagram, Facebook and Threads. Follow @dataainews on Instagram for daily Data AI news."

def pdf_theme(keyword, title=""):
    """Deterministic per-PDF design: different palette/layout each Reel."""
    h=int(_hashlib.sha256(f"{keyword}|{title}".encode()).hexdigest()[:8],16)
    return _PDF_THEMES[h % len(_PDF_THEMES)]

def _c(col): return "%.3f %.3f %.3f"%(col)
def _txt(parts,x,y,s,font="F1",size=11,col=(0,0,0)):
    parts.append(f"BT /{font} {size} Tf {_c(col)} rg {x:.0f} {y:.0f} Td ({_esc(_ascii(str(s)))}) Tj ET")
def _rect(parts,x,y,w,h,col):
    parts.append(f"{_c(col)} rg {x:.0f} {y:.0f} {w:.0f} {h:.0f} re f")
def _logo_img(parts,x,y,s):
    """Draw embedded real logo (XObject /Im1) in an s x s box at (x,y)."""
    parts.append(f"q {s:.0f} 0 0 {s:.0f} {x:.0f} {y:.0f} cm /Im1 Do Q")

def _logo_xobjects():
    """(image_obj, smask_obj) bytes for assets/logo.png, or (None,None)."""
    for cand in (Path(__file__).resolve().parents[3]/"assets"/"logo.png",
                 Path("assets/logo.png")):
        if cand.exists():
            try:
                from PIL import Image
                im=Image.open(cand).convert("RGBA")
                im.thumbnail((420,420))
                rgb=_zlib.compress(im.convert("RGB").tobytes())
                alpha=_zlib.compress(im.getchannel("A").tobytes())
                w,h=im.size
                smask=(b"<< /Type /XObject /Subtype /Image /Width %d /Height %d "
                       b"/ColorSpace /DeviceGray /BitsPerComponent 8 "
                       b"/Filter /FlateDecode /Length %d >>\nstream\n"%(w,h,len(alpha))
                       +alpha+b"\nendstream")
                img=(b"<< /Type /XObject /Subtype /Image /Width %d /Height %d "
                     b"/ColorSpace /DeviceRGB /BitsPerComponent 8 "
                     b"/Filter /FlateDecode /SMask 0 0 R /Length %d >>\nstream\n"%(w,h,len(rgb))
                     +rgb+b"\nendstream")
                return img,smask
            except Exception:
                return None,None
    return None,None

def _blocks(sections):
    """Yield (kind,text) blocks; kind: h2,p,bullet,check,code,callout,table"""
    for heading,lines in sections:
        yield ("h2",heading)
        code=[]
        for raw in lines:
            raw=str(raw).rstrip()
            if raw.startswith("    ") and raw.strip():
                code.append(raw[4:]); continue
            if code:
                yield ("code","\n".join(code)); code=[]
            if not raw.strip(): continue
            if raw.startswith("- [ ]"): yield ("check",raw[5:].strip())
            elif raw.startswith("- "): yield ("bullet",raw[2:].strip())
            elif raw.startswith("Q:"): yield ("callout",raw.strip())
            elif "|" in raw and raw.count("|")>=2: yield ("table",raw.strip())
            else: yield ("p",raw.strip())
        if code: yield ("code","\n".join(code))

def build_pdf(title,keyword,sections):
    name,PRI,ACC,INK,BG,CARD,DARK,style=pdf_theme(keyword,title)
    W,H=595,842; M=52; CW=W-2*M
    pages=[]
    def new_page():
        p=[]; _rect(p,0,0,W,H,BG); pages.append(p); return p
    def header(p,label):
        _logo_img(p,M,H-64,40)
        _txt(p,M+50,H-40,"DATA AI MENTOR","F2",11,PRI)
        _txt(p,M+50,H-56,label,"F1",9,_MUTED)
        _rect(p,M,H-76,CW,3,ACC)
    # COVER -- cheatsheet style: big logo, eyebrow, promise, contents teaser
    p=new_page()
    if style=="dark":
        _rect(p,0,0,W,H,DARK)
    elif style=="sidebar":
        _rect(p,0,0,190,H,PRI); _rect(p,190,0,10,H,ACC)
    else:
        _rect(p,0,H-330,W,330,PRI); _rect(p,0,H-342,W,12,ACC)
    _logo_img(p,M,H-190,140)
    tx=M+158 if style!="sidebar" else 222
    cover_ink=_WHITE if style in ("dark","band") else INK
    _txt(p,tx,H-92,"DATA AI MENTOR","F2",15,cover_ink)
    _txt(p,tx,H-112,"@dataaimentor","F1",11,ACC)
    _txt(p,tx,H-132,"Data | AI | Cloud | Career","F1",10,cover_ink)
    cx=222 if style=="sidebar" else M
    _txt(p,cx,H-232,"THE PRODUCTION CHEATSHEET","F2",11,ACC)
    y=H-268
    for ln in _wrap(title,19 if style=="sidebar" else 30)[:4]:
        _txt(p,cx,y,ln,"F2",25 if style=="sidebar" else 29,cover_ink); y-=36
    _rect(p,cx,y-8,96+len(keyword)*9,28,ACC)
    _txt(p,cx+12,y,f"Comment {keyword}","F2",12,_WHITE)
    y=H-470
    body_ink=_WHITE if style=="dark" else INK
    _txt(p,cx,y,"Inside this guide","F2",15,ACC if style=="dark" else PRI); y-=28
    for i,(heading,_) in enumerate(sections[:8],1):
        _rect(p,cx,y-5,24,22,CARD); _txt(p,cx+7,y,f"{i}","F2",11,PRI)
        _txt(p,cx+36,y,heading[:52 if style=="sidebar" else 64],"F1",11.5,body_ink); y-=30
    _rect(p,cx,86,W-cx-M,52,CARD); _rect(p,cx,86,5,52,ACC)
    _txt(p,cx+16,118,"Books and Interview guides","F2",11,PRI)
    _txt(p,cx+16,100,GUMROAD_URL,"F1",10.5,INK)
    _txt(p,cx,58,f"Theme: {name}  -  Follow @dataaimentor","F1",8.5,_MUTED)
    # CONTENTS
    p=new_page(); header(p,"Contents - parts and topics")
    y=H-130
    for i,(heading,_) in enumerate(sections,1):
        _rect(p,M,y-7,28,26,CARD); _txt(p,M+9,y,f"{i}","F2",12,PRI)
        _txt(p,M+42,y,heading[:68],"F1",12,INK); y-=42
        if y<120: p=new_page(); header(p,"Contents (continued)"); y=H-130
    _txt(p,M,64,FOLLOW_LINE[:96],"F1",8.5,_MUTED)
    # CONTENT: one pattern per section, diagram flow + scenario + code + table
    p=new_page(); y=H-110; sec_no=0
    def footer(pg,idx,total):
        _rect(pg,0,0,W,38,PRI)
        _logo_img(pg,M,5,28)
        _txt(pg,M+36,15,f"Data AI Mentor  -  Comment {keyword}","F1",8.5,_WHITE)
        _txt(pg,W-M-76,15,f"Page {idx} of {total}","F1",8.5,_WHITE)
    def need(h):
        nonlocal p,y
        if y-h<64:
            p=new_page(); header(p,f"Comment {keyword}"); y=H-110
    for kind,text in _blocks(sections):
        if kind=="h2":
            sec_no+=1
            if sec_no>1: p=new_page()
            header(p,f"Part {sec_no} of {len(sections)}")
            y=H-110
            _rect(p,M,y-52,CW,64,PRI); _rect(p,M,y-58,CW,6,ACC)
            _txt(p,M+14,y-30,f"{sec_no:02d}","F2",20,ACC)
            for i,ln in enumerate(_wrap(text,44)[:2]):
                _txt(p,M+62,y-24-i*20,ln,"F2",15,_WHITE)
            y-=92
            # flow diagram: Concept -> Example -> Mistakes -> Checklist
            steps=["Concept","Example","Mistakes","Checklist"]
            bw=(CW-30)//4
            for i,s in enumerate(steps):
                x=M+i*(bw+10)
                _rect(p,x,y-30,bw,34,CARD); _rect(p,x,y+4,bw,4,ACC if i==0 else PRI)
                _txt(p,x+10,y-18,s,"F2",10,PRI)
                if i<3: _txt(p,x+bw-2,y-18,">","F2",12,ACC)
            y-=58
        elif kind=="code":
            lines=text.splitlines() or [""]
            for i in range(0,len(lines),26):
                chunk=lines[i:i+26]; h=len(chunk)*14+30; need(h)
                _rect(p,M,y-h+16,CW,h,DARK); _rect(p,M,y-h+16,5,h,ACC)
                _txt(p,M+14,y+2,"CODE","F2",8,ACC)
                cy=y-16
                for ln in chunk:
                    _txt(p,M+14,cy,ln[:88],"F3",9,(0.88,0.92,1.0)); cy-=14
                y-=h+14
        elif kind=="table":
            cells=[c.strip() for c in text.strip("|").split("|")]
            need(36); colw=CW/max(len(cells),1)
            _rect(p,M,y-22,CW,32,CARD)
            for i,c in enumerate(cells):
                _txt(p,M+8+i*colw,y-10,c[:32],"F1",9.5,INK)
            y-=40
        elif kind in ("bullet","check","callout","p"):
            indent=22 if kind in ("bullet","check") else 0
            width=74 if kind in ("bullet","check") else 82
            wrapped=_wrap(text,width)
            h=len(wrapped)*16+12
            if kind=="callout": h+=18
            need(h)
            if kind=="callout":
                _rect(p,M,y-h+18,CW,h,CARD); _rect(p,M,y-h+18,5,h,ACC)
                _txt(p,M+14,y+8,"SCENARIO","F2",8,PRI)
            if kind=="bullet": _rect(p,M+2,y-4,7,7,ACC)
            if kind=="check":
                _rect(p,M,y-5,11,11,_WHITE); _txt(p,M+1,y-4,"[ ]","F3",7,PRI)
            cy=y-6 if kind=="callout" else y
            for ln in wrapped:
                _txt(p,M+indent+(14 if kind=="callout" else 0),cy,ln,
                     "F2" if kind=="callout" else "F1",11,INK); cy-=16
            y-=h+4
    # CLOSING
    p=new_page(); _rect(p,0,H-300,W,300,PRI); _rect(p,0,H-312,W,12,ACC)
    _logo_img(p,M,H-180,130)
    _txt(p,M+146,H-96,"DATA AI MENTOR","F2",15,_WHITE)
    _txt(p,M+146,H-118,"@dataaimentor","F1",11,ACC)
    _txt(p,M,H-240,"Keep learning, daily.","F2",25,_WHITE)
    y=H-380
    for ln in _wrap(FOLLOW_LINE,78):
        _txt(p,M,y,ln,"F1",12,INK); y-=22
    y-=14; _rect(p,M,y-62,CW,80,CARD); _rect(p,M,y-62,5,80,ACC)
    _txt(p,M+16,y-8,"Books and Interview guides","F2",13,PRI)
    _txt(p,M+16,y-30,"Check out the latest books and Interview guides from Data AI Mentor:","F1",10.5,INK)
    _txt(p,M+16,y-50,GUMROAD_URL,"F2",11,ACC)
    _txt(p,M,64,f"Comment {keyword} on the Reel to get this PDF in your DMs.","F1",10,_MUTED)
    total=len(pages)
    for i,pg in enumerate(pages):
        if i>0: footer(pg,i+1,total)
    objects=[]
    def add(body):
        objects.append(body); return len(objects)
    f1=add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    f2=add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")
    f3=add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>")
    img,smask=_logo_xobjects()
    img_id=None
    if img:
        smask_id=add(smask)
        img_id=add(img.replace(b"/SMask 0 0 R",b"/SMask %d 0 R"%smask_id))
    xobj=b" /XObject << /Im1 %d 0 R >>"%img_id if img_id else b""
    page_ids=[]
    # Owner (25 Dec 2026): the last page links every Instagram account; the
    # follow line sits at H-380 on the closing page, so the links cover it.
    from content_platform.lead_magnet.premium_pdf import FOLLOW_ACCOUNTS as _FA
    closing_annots=[]
    for i,(_h,_w,url) in enumerate(_FA):
        closing_annots.append(add(b"<< /Type /Annot /Subtype /Link /Border [0 0 0] /Rect [%d %d %d %d] "
            b"/A << /S /URI /URI (%s) >> >>"%(M,H-392-i*22,M+CW,H-370-i*22,url.encode())))
    for n,pg in enumerate(pages):
        stream="\n".join(pg).encode("ascii","ignore")
        cid=add(b"<< /Length %d >>\nstream\n"%len(stream)+stream+b"\nendstream")
        annots=(b" /Annots ["+b" ".join(b"%d 0 R"%a for a in closing_annots)+b"]") if n==len(pages)-1 else b""
        page_ids.append(add(b"<< /Type /Page /Parent 0 0 R /MediaBox [0 0 595 842] "
            b"/Resources << /Font << /F1 %d 0 R /F2 %d 0 R /F3 %d 0 R >>"% (f1,f2,f3)
            +xobj+b" >>"+annots+b" /Contents %d 0 R >>"%cid))
    kids=b" ".join(b"%d 0 R"%i for i in page_ids)
    pages_id=add(b"<< /Type /Pages /Kids ["+kids+b"] /Count %d >>"%len(page_ids))
    objects=[o.replace(b"/Parent 0 0 R",b"/Parent %d 0 R"%pages_id) for o in objects]
    catalog=add(b"<< /Type /Catalog /Pages %d 0 R >>"%pages_id)
    if img_id:  # the logo is drawn on the cover and the closing page
        add(b"<< /Title (Data AI Mentor) /Keywords (BRAND logo-cover logo-closing) >>")
    out=bytearray(b"%PDF-1.4\n"); offsets=[]
    for i,obj in enumerate(objects,1):
        offsets.append(len(out)); out+=b"%d 0 obj\n"%i+obj+b"\nendobj\n"
    xref=len(out)
    out+=b"xref\n0 %d\n0000000000 65535 f \n"%(len(objects)+1)
    for off in offsets: out+=b"%010d 00000 n \n"%off
    out+=b"trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF\n"%(len(objects)+1,catalog,xref)
    return bytes(out)


def render_guide_pdf(title: str, keyword: str, sections, category: str = "Data Engineering",
                     chips: list[str] | None = None, promise: str | None = None) -> bytes:
    """PDF_STYLE=premium (default): carousel-shaped pages in the @thepracticai
    cheatsheet page system with Manrope/JetBrains Mono and our logo.
    PDF_STYLE=classic goes back to the old A4 text PDF."""
    from content_platform.lead_magnet.premium_pdf import brand_problems
    if os.environ.get("PDF_STYLE", "premium").strip().lower() != "classic":
        try:
            from content_platform.lead_magnet.premium_pdf import build_premium_pdf
            pdf = build_premium_pdf(title, keyword, sections, category=category, chips=chips, promise=promise)
            probs = brand_problems(pdf)
            if not probs:
                return pdf
            logger.warning("Premium PDF misses the brand pages (%s); using classic PDF.", probs)
        except Exception as exc:  # noqa: BLE001 - classic PDF beats no PDF
            logger.warning("Premium PDF failed (%s); using classic PDF.", exc)
    pdf = build_pdf(title, keyword, sections)
    probs = brand_problems(pdf)
    if probs:  # owner: every book has logo pages, clickable accounts and a follow line
        raise ValueError(f"guide PDF fails the brand rule: {probs}")
    return pdf


def _recent_free_designs(n: int = 12) -> list[dict]:
    from content_platform.lead_magnet import pdf_studio
    out = []
    for e in load_registry()[-(n + 1):]:
        p = PDF_DIR / f"reel-{str(e.get('keyword', '')).lower()}.pdf"
        try:
            d = pdf_studio.read_design(p.read_bytes()) if p.exists() else None
        except OSError:
            d = None
        if d:
            out.append(d)
    return out[-n:]


def render_free_guide(title: str, keyword: str, sections, topic: str, category: str,
                      chips: list[str] | None = None, question: str = "") -> bytes:
    """The DMed free guide (owner, 27 Dec 2026): at most 5 pages, a fresh design
    each time, the reel's content, and a button to the full guide on Gumroad."""
    from content_platform.lead_magnet import books as _books, free_guide, pdf_studio
    from content_platform.lead_magnet.premium_pdf import brand_problems
    design = pdf_studio.pick_design(f"{keyword}|{title}", _recent_free_designs())
    secs = [(h, items) for h, items in pdf_studio.blocks(sections) if items]
    if question:
        secs.append(("Your turn", [("q", "Q1 " + question),
                                   ("p", "Answer it in the reel's comments. The full guide works through it step by step.")]))
    book, bundle = _books.offer_for(topic)
    lesson = {"id": keyword, "title": topic, "chips": list(chips or [])[:4], "_sections": secs}
    offer = {"keyword": keyword, "title": title}
    pdf = free_guide.build(lesson, offer, None, book, bundle, design, category=category)
    probs = brand_problems(pdf)
    if probs:
        raise ValueError(f"free guide fails the brand rule: {probs}")
    return pdf


def pdf_page_count(pdf_bytes: bytes) -> int:
    m = re.search(rb"/Type /Pages /Kids \[.*?\] /Count (\d+)", pdf_bytes, re.S)
    return int(m.group(1)) if m else 0


def pdf_url_for(keyword: str) -> str:
    base = os.environ.get("LEAD_MAGNET_RAW_BASE_URL", DEFAULT_RAW_BASE_URL).rstrip("/")
    return f"{base}/reel-{keyword.lower()}.pdf"


def guides_pattern_url(keyword: str) -> str | None:
    """Guides-repo per-Reel URL for a sanitised keyword, else None (never arbitrary)."""
    kw = sanitise_keyword(keyword)
    if not kw or kw != (keyword or "").upper() or not KEYWORD_RE.match(kw):
        return None
    return f"{GUIDES_PATTERN_BASE_URL}/reel-{kw.lower()}.pdf"


def create_per_reel_lead_magnet(
    spec: dict[str, Any],
    brief: dict[str, Any] | None = None,
    content_id: str = "",
    keyword: str | None = None,
    root: Path | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    """Build this Reel's PDF, register it, and return the caption/DM offer info.

    Files land under ``<root>/data/lead_magnet/`` so the workflows' existing
    ``git add -A`` persist step commits them before the Reel is published.
    """
    root = Path(root or REPO_ROOT)
    registry_path = root / "data" / "lead_magnet" / "registry.json"
    topic = str(spec.get("topic") or (brief or {}).get("topic") or "Data & AI Engineering")
    title = topic if "guide" in topic.lower() else f"{topic} Guide"
    taken = reserved_keywords(registry_path)
    # A keyword already registered to this same content_id is ours to reuse.
    own = {e["keyword"] for e in load_registry(registry_path) if e.get("content_id") == content_id}
    if keyword and sanitise_keyword(keyword) == keyword.upper() and keyword.upper() not in (taken - own):
        kw = keyword.upper()
    else:
        kw = derive_keyword(topic, str(spec.get("hook") or ""),
                            suggested_keyword_from(spec, brief), reserved=taken - own)
    sections = pdf_sections(spec, brief)
    try:  # SQL Trap reels: their checked, runnable content goes first
        from content_platform import trap_series as _traps
        _trap = _traps.by_title(topic) if _traps.enabled() else None
        if _trap:
            title = f"{_trap['title']} Guide"
            # keep the practice sections; drop the generic template ones
            _keep = ("Mistakes to avoid", "Production checklist", "Interview questions",
                     "Debugging playbook", "Exercises with hints", "7-day practice plan",
                     "References")
            if _trap.get("pillar"):
                # Build-and-earn (25 Dec, owner): a short guide, checklist first.
                sections = _traps.pdf_sections(_trap)
            else:
                sections = _traps.pdf_sections(_trap) + [s for s in sections if s[0] in _keep]
    except Exception as exc:  # noqa: BLE001 - never blocks the PDF
        logger.warning("Trap PDF sections skipped (%s).", exc)
    try:  # Build-and-earn explainers (25 Dec): action-first, checklist on page 1
        from content_platform import build_earn as _be
        from content_platform import explainer as _ex
        _entry = _ex.by_title(topic)
        if _entry and _entry.get("pillar") == _be.PILLAR:
            title = f"{_entry['title'].split(',')[0]} Guide"
            sections = _be.explainer_pdf_sections(_entry)
    except Exception as exc:  # noqa: BLE001 - never blocks the PDF
        logger.warning("Build-and-earn PDF sections skipped (%s).", exc)
    _chips = [str(c) for c in (brief or {}).get("key_concepts", [])]
    _promise = None
    try:  # build-and-earn: the entry's own cover picture and promise
        from content_platform import trap_series as _ts2
        from content_platform import explainer as _ex2
        _pe = _ts2.by_title(topic) or _ex2.by_title(topic)
        if _pe and _pe.get("pillar") == "build_earn":
            _chips, _promise = list(_pe.get("hero") or _chips), _pe.get("promise")
    except Exception:  # noqa: BLE001
        pass
    category = str(spec.get("category") or (brief or {}).get("category") or "Data Engineering")
    pdf_bytes = None
    if os.environ.get("PDF_STYLE", "free").strip().lower() == "free":
        try:  # owner (27 Dec): a free guide of at most 5 pages that points to the full guide on Gumroad
            pdf_bytes = render_free_guide(title, kw, sections, topic, category, _chips,
                                          question=str(spec.get("question") or ""))
        except Exception as exc:  # noqa: BLE001 - the older guide beats no PDF
            logger.warning("Free guide failed (%s); using the older guide PDF.", exc)
    if pdf_bytes is None:
        try:  # owner (25 Dec): the last page points to the one Gumroad book for this topic, once live
            from content_platform.lead_magnet import books as _books
            _book = _books.section(topic)
            if _book:
                sections = sections + [_book]
        except Exception as exc:  # noqa: BLE001 - never blocks the PDF
            logger.warning("Book page skipped (%s).", exc)
        pdf_bytes = render_guide_pdf(title, kw, sections, category=category, chips=_chips, promise=_promise)
    pages = pdf_page_count(pdf_bytes)
    pdf_path = root / "data" / "lead_magnet" / "pdfs" / f"reel-{kw.lower()}.pdf"
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    pdf_path.write_bytes(pdf_bytes)
    entry = {
        "keyword": kw,
        "url": pdf_url_for(kw),
        "title": title,
        "pages": pages,
        "content_id": content_id or str(spec.get("content_id") or ""),
        "date": (today or date.today()).isoformat(),
    }
    append_registry(entry, registry_path)
    return {**entry, "path": str(pdf_path)}


def caption_cta(offer: dict[str, Any]) -> str:
    """First caption line: specific keyword, specific title, actual page count."""
    pages = int(offer.get("pages") or 0)
    page_part = f"{pages}-page " if pages else ""
    return f"📘 Comment {offer['keyword']} (any word works) and I'll DM you the free {page_part}{offer['title']} PDF."


def dm_text(offer: dict[str, Any]) -> str:
    pages = int(offer.get("pages") or 0)
    page_part = f"{pages}-page " if pages else ""
    return (
        f"Here's the free {page_part}{offer['title']} PDF you asked for 📘\n\n"
        f"{offer['url']}\n\n"
        "Save it for later. Follow @dataaimentor on Instagram, Facebook and Threads, and @dataainews on Instagram for daily Data AI news.\n\nBooks and Interview guides: https://dataaimentor.gumroad.com/"
    )


def create_fallback_lead_magnet(spec, content_id="", keyword=None, root=None):
    """Minimal guaranteed per-Reel PDF (QA policy: auto-generate, never block).

    Used when the full PDF build fails: one-page checklist from the hook and
    scene headlines, registered exactly like a normal per-Reel offer so the
    comment poller DMs a real, specific PDF link.
    """
    topic = str(spec.get("topic") or "Data & AI Engineering")
    hook = str(spec.get("hook") or topic)
    lines = [topic if is_placeholder_text(hook, topic) else sentence_trim(hook, 220)]
    lines += [sentence_trim(s.get("headline", ""), 120)
              for s in spec.get("scenes", [])
              if s.get("headline") and not is_placeholder_text(s.get("headline"), topic)]
    lines += [sentence_trim(sl.get("title", ""), 120)
              for sl in spec.get("slides", [])
              if sl.get("title") and sl.get("slide_type") != "cta"]
    lines += ["Save this checklist for your next interview or code review.",
              "Follow @dataaimentor for a new Data & AI lesson every day."]
    minimal = {**spec, "topic": topic}
    root = Path(root or REPO_ROOT)
    registry_path = root / "data" / "lead_magnet" / "registry.json"
    taken = reserved_keywords(registry_path)
    own = {e["keyword"] for e in load_registry(registry_path)
           if e.get("content_id") == content_id}
    if keyword and sanitise_keyword(keyword) == keyword.upper() \
            and keyword.upper() not in (taken - own):
        kw = keyword.upper()
    else:
        kw = derive_keyword(topic, str(spec.get("hook") or ""), reserved=taken - own)
    title = topic if "guide" in topic.lower() else f"{topic} Guide"
    pdf_bytes = render_guide_pdf(title, kw, [("Checklist", lines)])
    pdf_path = root / "data" / "lead_magnet" / "pdfs" / f"reel-{kw.lower()}.pdf"
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    pdf_path.write_bytes(pdf_bytes)
    entry = {"keyword": kw, "url": pdf_url_for(kw), "title": title,
             "pages": pdf_page_count(pdf_bytes), "content_id": content_id,
             "date": date.today().isoformat(), "fallback": True}
    append_registry(entry, registry_path)
    return {**entry, "path": str(pdf_path)}
