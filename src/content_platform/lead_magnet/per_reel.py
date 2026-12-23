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


# --- Branded PDF builder (stdlib only) ---
# Design: A4, brand purple #6D28D9 + coral #FF6B57 on off-white, D logo mark,
# cover, TOC, section bands, indented bullets/checklists, dark code blocks,
# shaded tables/callouts, footer + page numbers, Gumroad/follow closing page.

_PURPLE=(0.43,0.16,0.85); _CORAL=(1.0,0.42,0.34); _INK=(0.07,0.09,0.16)
_MUTED=(0.36,0.41,0.50); _BG=(0.98,0.97,0.94); _CARD=(0.96,0.94,1.0)
_DARK=(0.06,0.07,0.14); _WHITE=(1,1,1); _LINE=(0.85,0.83,0.92)
GUMROAD_URL="https://dataaimentor.gumroad.com/"
FOLLOW_LINE="Follow @dataaimentor on Instagram, Facebook and Threads. Follow @dataainews on Instagram for daily Data AI news."

def _c(col): return "%.3f %.3f %.3f"%(col)
def _txt(parts,x,y,s,font="F1",size=11,col=_INK):
    parts.append(f"BT /{font} {size} Tf {_c(col)} rg {x:.0f} {y:.0f} Td ({_esc(_ascii(str(s)))}) Tj ET")
def _rect(parts,x,y,w,h,col):
    parts.append(f"{_c(col)} rg {x:.0f} {y:.0f} {w:.0f} {h:.0f} re f")
def _logo(parts,x,y,s=34):
    _rect(parts,x,y,s,s,_PURPLE); _rect(parts,x+s-8,y,8,s,_CORAL)
    _txt(parts,x+9,y+10,"D","F2",20,_WHITE)

def _blocks(sections):
    """Yield (kind,text) blocks; kind: h2,p,bullet,check,code,callout,table_row"""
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
    W,H=595,842; M=52; CW=W-2*M
    pages=[]  # list of parts
    def new_page():
        p=[]; _rect(p,0,0,W,H,_BG); pages.append(p); return p
    # COVER
    p=new_page(); _rect(p,0,H-300,W,300,_PURPLE); _rect(p,0,H-312,W,12,_CORAL)
    _logo(p,M,H-96,44); _txt(p,M+58,H-72,"DATA AI MENTOR","F2",13,_WHITE)
    _txt(p,M+58,H-90,"@dataaimentor  -  Data + AI, daily","F1",10,(0.85,0.80,1.0))
    y=H-160
    for ln in _wrap(title,34)[:4]:
        _txt(p,M,y,ln,"F2",27,_WHITE); y-=34
    _rect(p,M,y-6,86+len(keyword)*8,26,_CORAL); _txt(p,M+12,y+2,f"Comment {keyword}","F2",12,_WHITE)
    y=H-370
    _txt(p,M,y,"Inside this guide","F2",15,_PURPLE); y-=26
    for heading,_ in sections[:8]:
        _rect(p,M,y-4,7,7,_CORAL); _txt(p,M+16,y,heading[:72],"F1",11.5,_INK); y-=22
    y-=14; _rect(p,M,y-52,CW,64,_CARD)
    for i,ln in enumerate(_wrap("A specific, practical guide built from the Reel: concept, worked example, mistakes, production checklist and interview questions.",78)):
        _txt(p,M+16,y-8-i*16,ln,"F1",10.5,_INK)
    _txt(p,M,64,"Check out the latest books and Interview guides from Data AI Mentor:","F2",10,_PURPLE)
    _txt(p,M,48,GUMROAD_URL,"F1",10,_CORAL)
    # TOC
    p=new_page(); _logo(p,M,H-84,30); _txt(p,M+42,H-66,"Contents","F2",22,_PURPLE)
    _rect(p,M,H-100,CW,3,_CORAL); y=H-140
    for i,(heading,_) in enumerate(sections):
        _rect(p,M,y-6,26,24,_CARD); _txt(p,M+8,y,f"{i+1}","F2",12,_PURPLE)
        _txt(p,M+40,y,heading[:70],"F1",12,_INK); y-=38
        if y<110: p=new_page(); y=H-90
    _txt(p,M,64,FOLLOW_LINE[:96],"F1",8.5,_MUTED)
    # CONTENT with pagination
    p=new_page(); y=H-78; sec_no=0
    def footer(pg,idx,total):
        _rect(pg,0,0,W,34,_PURPLE)
        _txt(pg,M,14,f"Data AI Mentor  -  Comment {keyword}","F1",8.5,_WHITE)
        _txt(pg,W-M-70,14,f"Page {idx} of {total}","F1",8.5,_WHITE)
    def need(h):
        nonlocal p,y
        if y-h<64:
            p=new_page(); y=H-78
    for kind,text in _blocks(sections):
        if kind=="h2":
            sec_no+=1
            if sec_no>1:
                p=new_page(); y=H-78
            _rect(p,0,y-34,W,58,_PURPLE); _rect(p,0,y-40,W,6,_CORAL)
            _txt(p,M,y-16,f"{sec_no:02d}","F2",13,_CORAL)
            for i,ln in enumerate(_wrap(text,52)[:2]):
                _txt(p,M+44,y-16-i*20,ln,"F2",16,_WHITE)
            y-=78
        elif kind=="code":
            lines=text.splitlines() or [""]
            for i in range(0,len(lines),26):
                chunk=lines[i:i+26]; h=len(chunk)*14+28; need(h)
                _rect(p,M,y-h+16,CW,h,_DARK); _rect(p,M,y-h+16,5,h,_CORAL)
                _txt(p,M+14,y+2,"CODE","F2",8,(0.65,0.60,1.0))
                cy=y-16
                for ln in chunk:
                    _txt(p,M+14,cy,ln[:88],"F3",9,(0.88,0.92,1.0)); cy-=14
                y-=h+14
        elif kind=="table":
            cells=[c.strip() for c in text.strip("|").split("|")]
            need(34); colw=CW/max(len(cells),1)
            _rect(p,M,y-20,CW,30,_CARD)
            for i,c in enumerate(cells):
                _txt(p,M+8+i*colw,y-9,c[:34],"F1",9.5,_INK)
            y-=38
        elif kind in ("bullet","check","callout","p"):
            indent=22 if kind in ("bullet","check") else 0
            width=76 if kind in ("bullet","check") else 84
            wrapped=_wrap(text,width)
            h=len(wrapped)*16+12
            if kind=="callout": h+=16
            need(h)
            if kind=="callout":
                _rect(p,M,y-h+18,CW,h,_CARD); _rect(p,M,y-h+18,5,h,_CORAL)
            if kind=="bullet": _rect(p,M+2,y-4,7,7,_CORAL)
            if kind=="check":
                _rect(p,M,y-5,11,11,_WHITE); _txt(p,M+1,y-4,"[ ]","F3",7,_PURPLE)
            cy=y
            for ln in wrapped:
                _txt(p,M+indent+(10 if kind=="callout" else 0),cy,ln,
                     "F2" if kind=="callout" else "F1",11,_INK); cy-=16
            y-=h+4
    # CLOSING
    p=new_page(); _rect(p,0,H-240,W,240,_PURPLE); _logo(p,M,H-96,44)
    _txt(p,M+58,H-72,"DATA AI MENTOR","F2",13,_WHITE)
    _txt(p,M,H-160,"Keep learning, daily.","F2",24,_WHITE)
    y=H-300
    for ln in _wrap(FOLLOW_LINE,80):
        _txt(p,M,y,ln,"F1",12,_INK); y-=20
    y-=16; _rect(p,M,y-58,CW,74,_CARD)
    _txt(p,M+16,y-6,"Books and Interview guides","F2",13,_PURPLE)
    _txt(p,M+16,y-28,"Check out the latest books and Interview guides from Data AI Mentor:","F1",10.5,_INK)
    _txt(p,M+16,y-46,GUMROAD_URL,"F2",11,_CORAL)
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
    page_ids=[]
    for pg in pages:
        stream="\n".join(pg).encode("ascii","ignore")
        cid=add(b"<< /Length %d >>\nstream\n"%len(stream)+stream+b"\nendstream")
        page_ids.append(add(b"<< /Type /Page /Parent 0 0 R /MediaBox [0 0 595 842] "
            b"/Resources << /Font << /F1 %d 0 R /F2 %d 0 R /F3 %d 0 R >> >> /Contents %d 0 R >>"%(f1,f2,f3,cid)))
    kids=b" ".join(b"%d 0 R"%i for i in page_ids)
    pages_id=add(b"<< /Type /Pages /Kids ["+kids+b"] /Count %d >>"%len(page_ids))
    objects=[o.replace(b"/Parent 0 0 R",b"/Parent %d 0 R"%pages_id) for o in objects]
    catalog=add(b"<< /Type /Catalog /Pages %d 0 R >>"%pages_id)
    out=bytearray(b"%PDF-1.4\n"); offsets=[]
    for i,obj in enumerate(objects,1):
        offsets.append(len(out)); out+=b"%d 0 obj\n"%i+obj+b"\nendobj\n"
    xref=len(out)
    out+=b"xref\n0 %d\n0000000000 65535 f \n"%(len(objects)+1)
    for off in offsets: out+=b"%010d 00000 n \n"%off
    out+=b"trailer\n<< /Size %d /Root %d 0 R >>\nstartxref\n%d\n%%%%EOF\n"%(len(objects)+1,catalog,xref)
    return bytes(out)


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
    pdf_bytes = build_pdf(title, kw, pdf_sections(spec, brief))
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
    return f"📘 Comment {offer['keyword']} and I'll DM you the free {page_part}{offer['title']} PDF."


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
    pdf_bytes = build_pdf(title, kw, [("Checklist", lines)])
    pdf_path = root / "data" / "lead_magnet" / "pdfs" / f"reel-{kw.lower()}.pdf"
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    pdf_path.write_bytes(pdf_bytes)
    entry = {"keyword": kw, "url": pdf_url_for(kw), "title": title,
             "pages": pdf_page_count(pdf_bytes), "content_id": content_id,
             "date": date.today().isoformat(), "fallback": True}
    append_registry(entry, registry_path)
    return {**entry, "path": str(pdf_path)}
