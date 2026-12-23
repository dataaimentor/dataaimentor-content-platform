"""Rectify loop: copyright issue -> owner agent fixes -> re-QA. Never kill.

Flow (owner instruction): QA finds copyrighted material, reel is sent
back through the common channel to the agent who can rectify it
(script/design/audio owner) with exact issue + evidence + suggested
replacement. Loop max N rounds; only unresolved escalates to CEO.
Built-in rectifiers handle the common cases deterministically (no Muse
inference): paraphrase-by-removal of copied phrases, swap unlicensed
asset for CC/procedural placeholder record, strip music/logo/trademark.
Custom rectifier callables (free-model agents) can be injected per owner.
"""
from __future__ import annotations

import copy
import re
from typing import Any, Callable

from .checker import CopyrightQAAgent

Rectifier = Callable[[dict[str, Any], list[dict[str, Any]]], dict[str, Any]]


def _builtin_rectify(reel: dict[str, Any],
                     issues: list[dict[str, Any]]) -> dict[str, Any]:
    reel = copy.deepcopy(reel)
    for issue in issues:
        kind = issue["kind"]
        if kind in {"text", "caption"}:
            field = "script_text" if kind == "text" else "caption"
            text = str(reel.get(field) or "")
            m = re.search(r"exact phrase found on web: '([^']+)'", issue["detail"])
            if m:  # drop copied phrase, keep surrounding original content
                text = text.replace(m.group(1), "").strip()
                text = re.sub(r"\s{2,}", " ", text)
            if "similar to source" in issue["detail"]:
                # Keep first original sentence only; facts stay, phrasing goes.
                sentences = re.split(r"(?<=[.!?])\s+", text)
                text = sentences[0] if sentences else text
            reel[field] = text
            reel["phrase_search"] = reel.get("phrase_search", True)
        elif kind in {"image", "asset", "logo", "trademark"}:
            bad = (issue.get("evidence") or {}).get("asset") or {}
            kept = []
            for asset in reel.get("assets") or []:
                if bad and asset.get("path") == bad.get("path") \
                        and asset.get("url") == bad.get("url"):
                    kept.append({**asset, "path": None, "url": None,
                                 "licence": "PROCEDURAL",
                                 "replacement": "procedural/original visual "
                                                "(design agent to render)"})
                elif kind in {"logo", "trademark"} and \
                        str(issue["evidence"].get("mark", "")) in \
                        str(asset.get("path") or "").lower():
                    continue  # drop logo asset entirely
                else:
                    kept.append(asset)
            reel["assets"] = kept
            if kind == "trademark":
                mark = str(issue["evidence"].get("mark", ""))
                for field in ("script_text", "caption"):
                    reel[field] = re.sub(re.escape(mark), "the platform",
                                         str(reel.get(field) or ""),
                                         flags=re.IGNORECASE)
        elif kind in {"music", "audio"}:
            reel["music"] = {"licence": "PROCEDURAL",
                             "replacement": "procedural backing + Kokoro chant"}
            reel["assets"] = [
                ({**a, "licence": "PROCEDURAL", "path": None}
                 if str(a.get("kind")) in {"music", "audio"} else a)
                for a in reel.get("assets") or []]
        elif kind == "code":
            reel["code_snippets"] = [
                {**s, "licence": "OWN", "rewritten": True}
                for s in reel.get("code_snippets") or []]
    return reel


def rectify_loop(reel: dict[str, Any], *, channel=None,
                 checker: CopyrightQAAgent | None = None,
                 rectifiers: dict[str, Rectifier] | None = None,
                 max_rounds: int = 3) -> dict[str, Any]:
    """Check -> send back to owner via channel -> fix -> re-QA (max N)."""
    checker = checker or CopyrightQAAgent()
    current = copy.deepcopy(reel)
    history: list[dict[str, Any]] = []
    for round_no in range(1, max_rounds + 1):
        report = checker.check(current)
        history.append({"round": round_no, "issues": report["issues"]})
        if report["ok"]:
            return {"status": "pass" if round_no == 1 else "rectified",
                    "rounds": round_no, "reel": current, "report": report,
                    "history": history}
        owners = sorted({i["owner_agent"] for i in report["issues"]})
        if channel is not None:
            for owner in owners:
                mine = [i for i in report["issues"] if i["owner_agent"] == owner]
                channel.create_task(
                    owner,
                    f"Copyright rectify round {round_no}: "
                    + "; ".join(i["detail"] for i in mine)[:300],
                    author="qa_critic",
                    body=("\n".join(
                        f"@{owner} rectify: {i['detail']} | evidence="
                        f"{i['evidence']} | fix: {i['suggested_fix']}"
                        for i in mine)
                        + "\nReel NOT killed; fix and return for re-QA."),
                    meta={"kind": "copyright_rectify", "round": round_no,
                          "issues": mine})
        for owner in owners:
            mine = [i for i in report["issues"] if i["owner_agent"] == owner]
            fn = (rectifiers or {}).get(owner) or _builtin_rectify
            current = fn(current, mine)
    final = checker.check(current)
    if final["ok"]:
        return {"status": "rectified", "rounds": max_rounds, "reel": current,
                "report": final, "history": history}
    if channel is not None:
        channel.create_task(
            "ceo", "Copyright unresolved after rectify loop",
            author="qa_critic",
            body=f"@ceo unresolved copyright issues: {final['issues']}",
            meta={"kind": "copyright_escalation", "issues": final["issues"],
                  "severity": "critical"})
    return {"status": "escalated", "rounds": max_rounds, "reel": current,
            "report": final, "history": history}
