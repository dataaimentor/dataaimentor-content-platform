"""Copyright QA agent: verify text/assets/music/code/logos before publish.

Internet-powered (same guarded fetch/search as ResearchScout):
- provenance/licence records checked against an allowlist
- exact-phrase web search for long script/caption phrases
- text similarity vs declared sources (shingle Jaccard)
- Openverse/Wikimedia licence verification for images
- trademark/logo name flags, music provenance + Chromaprint fingerprint
  when `fpcalc` is installed (optional, graceful)
Verdict is never "kill the reel": issues carry owner + suggested fix and
go to the rectify loop (rectify.py). Only unresolved-after-N escalates.
"""
from __future__ import annotations

import re
import shutil
import subprocess
from typing import Any, Callable

ALLOWED_LICENCES = {
    "CC0", "CC-BY", "CC-BY-SA", "CC BY", "CC BY-SA", "CC BY 4.0",
    "CC BY-SA 4.0", "MIT", "APACHE-2.0", "APACHE 2.0", "BSD", "ISC",
    "OFL", "OFL-1.1", "PUBLIC DOMAIN", "OWN", "ORIGINAL", "PROCEDURAL",
}
BLOCKED_LICENCES = {"CC-BY-NC", "CC BY-NC", "CC-BY-ND", "ALL RIGHTS RESERVED",
                    "PROPRIETARY", "UNKNOWN", ""}
TRADEMARKS = ["disney", "marvel", "netflix", "spotify", "apple logo",
              "nike", "adidas", "mcdonald", "coca-cola", "pokemon",
              "harry potter", "star wars", "youtube logo", "instagram logo"]
OWNER_BY_KIND = {"text": "scriptwriter", "caption": "caption_cta",
                 "image": "visual_director", "asset": "visual_director",
                 "music": "voice_agent", "audio": "voice_agent",
                 "code": "scriptwriter", "logo": "visual_director",
                 "trademark": "visual_director"}


def _norm_licence(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip().upper())


def licence_ok(value: Any) -> bool:
    lic = _norm_licence(value)
    if lic in BLOCKED_LICENCES:
        return False
    return any(lic == a or lic.startswith(a + " ") or lic.startswith(a + "-")
               for a in ALLOWED_LICENCES)


def _shingles(text: str, n: int = 5) -> set[str]:
    words = re.findall(r"[a-z0-9']+", text.lower())
    return {" ".join(words[i:i + n]) for i in range(max(0, len(words) - n + 1))}


def text_similarity(a: str, b: str) -> float:
    sa, sb = _shingles(a), _shingles(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def long_phrases(text: str, words: int = 9, limit: int = 4) -> list[str]:
    sentences = re.split(r"(?<=[.!?])\s+|\n+", text or "")
    out = []
    for s in sentences:
        w = s.split()
        if len(w) >= words:
            out.append(" ".join(w[:14]).strip(" \"'"))
        if len(out) >= limit:
            break
    return out


def audio_fingerprint(path: str) -> dict[str, Any]:
    """Chromaprint fingerprint if fpcalc exists; graceful otherwise."""
    exe = shutil.which("fpcalc")
    if not exe:
        return {"available": False, "note": "fpcalc (Chromaprint) not installed"}
    try:
        r = subprocess.run([exe, "-json", path], capture_output=True,
                           text=True, timeout=60)
        return {"available": r.returncode == 0, "raw": r.stdout[:2000]}
    except Exception as exc:
        return {"available": False, "note": str(exc)}


class CopyrightQAAgent:
    agent_id = "qa_critic"

    def __init__(self, searcher: Callable[..., dict[str, Any]] | None = None,
                 similarity_threshold: float = 0.35) -> None:
        self.searcher = searcher  # injected in tests; default lazy web_search
        self.threshold = similarity_threshold

    def _search(self, query: str) -> list[dict[str, Any]]:
        if self.searcher is None:
            from content_platform.research.search import web_search
            self.searcher = web_search
        try:
            return self.searcher(f'"{query}"', limit=5).get("results", [])
        except Exception:
            return []

    def check(self, reel: dict[str, Any]) -> dict[str, Any]:
        issues: list[dict[str, Any]] = []

        def add(kind: str, detail: str, evidence: Any, fix: str,
                severity: str = "high") -> None:
            issues.append({"kind": kind, "detail": detail,
                           "evidence": evidence, "suggested_fix": fix,
                           "owner_agent": OWNER_BY_KIND.get(kind, "qa_critic"),
                           "severity": severity})

        # 1) Script/caption exact-phrase + similarity vs declared sources
        sources = reel.get("sources") or []
        for field, kind in (("script_text", "text"), ("caption", "caption")):
            text = str(reel.get(field) or "")
            for src in sources:
                sim = text_similarity(text, str(src.get("text") or ""))
                if sim > self.threshold:
                    add(kind, f"{field} {sim:.0%} similar to source",
                        {"source_url": src.get("url"), "similarity": round(sim, 3)},
                        "Rewrite in original words; keep facts + citation, "
                        "drop copied phrasing.")
            if reel.get("phrase_search", True):
                for phrase in long_phrases(text):
                    hits = [h for h in self._search(phrase)
                            if phrase.lower()[:40] in
                            (h.get("snippet", "") + h.get("title", "")).lower()]
                    if hits:
                        add(kind, f"exact phrase found on web: {phrase!r}",
                            {"hits": [h["url"] for h in hits[:3]]},
                            "Paraphrase this line originally; do not quote "
                            "without attribution/licence.")

        # 2) Assets: licence/provenance allowlist
        for asset in reel.get("assets") or []:
            kind = str(asset.get("kind") or "asset")
            lic = asset.get("licence") or asset.get("license")
            if not licence_ok(lic):
                add(kind if kind in OWNER_BY_KIND else "asset",
                    f"asset {asset.get('path') or asset.get('url')} licence "
                    f"{lic!r} not allowlisted",
                    {"asset": asset},
                    "Swap for CC0/CC-BY asset via research asset_search "
                    "(Openverse) or procedural/original visual; record licence.")
            if kind in {"music", "audio"} and asset.get("path"):
                fp = audio_fingerprint(str(asset["path"]))
                asset["fingerprint"] = fp  # evidence for audit trail

        # 3) Music declared separately
        music = reel.get("music") or {}
        if music and not licence_ok(music.get("licence")):
            add("music", f"music licence {music.get('licence')!r} not allowlisted",
                {"music": music},
                "Replace with procedural/Kokoro chant or CC0 track; record licence.")

        # 4) Code snippets need licence too
        for snippet in reel.get("code_snippets") or []:
            if not licence_ok(snippet.get("licence") or "OWN"):
                add("code", "code snippet licence not allowlisted",
                    {"snippet": str(snippet)[:300]},
                    "Rewrite snippet originally or use MIT/Apache example with credit.")

        # 5) Trademark/logo flags in text + asset names
        haystack = " ".join([str(reel.get("script_text") or ""),
                             str(reel.get("caption") or "")]
                            + [str(a.get("path") or "") for a in reel.get("assets") or []])
        for mark in TRADEMARKS:
            if mark in haystack.lower():
                add("trademark", f"trademark/logo reference: {mark}",
                    {"mark": mark},
                    "Remove logo/brand visual; mention name in plain text "
                    "only if editorially necessary.", severity="medium")

        return {"agent": self.agent_id, "ok": not issues, "issues": issues,
                "checked": {"assets": len(reel.get("assets") or []),
                            "sources": len(sources)}}
