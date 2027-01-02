"""DATATRAP backfill: the Reel (26 Dec 2026, DhbJzWXMwzA) was published from
a local proof build, so its keyword PDF never landed in this repo and the
comment poller could not resolve DATATRAP. This module registers the exact
Safe Delete SQL checklist content from that proof build and, when run inside
GitHub Actions (contents: write), commits the generated PDF to main so the
registry's raw.githubusercontent URL goes live. The poller then delivers it
through the normal follow gate; nothing here publishes or sends DMs.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

from content_platform.lead_magnet.per_reel import (
    REPO_ROOT,
    append_registry,
    load_registry,
    pdf_page_count,
    pdf_url_for,
    registry_entry_for,
    render_guide_pdf,
)

KEYWORD = "DATATRAP"
TITLE = "Safe Delete SQL Checklist"
CONTENT_ID = "reel-DhbJzWXMwzA"
DATE = "2026-12-26"

# Same content as the published proof PDF (cover + trap/receipt/pattern/
# checklist/interview traps + closing), in the repo's designed PDF system.
SECTIONS: list[tuple[str, list[str]]] = [
    ("The trap", [
        "Worst advice in Data: 'just delete it and start over'. One DELETE with no WHERE can erase 1.2M rows in a second.",
        "- DELETE without WHERE matches every row.",
        "- TRUNCATE empties the table instantly.",
        "- DROP removes the rows and the table itself.",
        "Production has no undo button. The fix is a habit, not a tool.",
    ]),
    ("The receipt", [
        "    DELETE FROM orders;",
        "    -- 1,240,000 rows affected",
        "vs",
        "    DELETE FROM orders",
        "    WHERE is_test = true;",
        "    -- 37 rows affected",
        "Same verb. Opposite blast radius.",
    ]),
    ("Safe pattern", [
        "    BEGIN;",
        "    DELETE FROM orders",
        "    WHERE is_test = true;",
        "    SELECT count(*) FROM orders;",
        "    -- right?  COMMIT;",
        "    -- wrong?  ROLLBACK;",
        "Check the count before you commit. Rollback is your seatbelt.",
    ]),
    ("Production checklist", [
        "- [ ] SELECT the exact rows first",
        "- [ ] Wrap deletes in a transaction",
        "- [ ] Snapshot / backup production",
        "- [ ] Prefer soft-delete (deleted_at)",
        "- [ ] Limit + batch huge deletes",
        "- [ ] Never run prod SQL tired",
    ]),
    ("Interview traps", [
        "Q: DELETE vs TRUNCATE vs DROP?",
        "- DELETE: rows, WHERE, rollback-able.",
        "- TRUNCATE: all rows, fast, DDL-ish.",
        "- DROP: table gone entirely.",
        "Say the blast radius out loud - that is what interviewers test.",
    ]),
]


def ensure_datatrap(root: Path | None = None, push: bool = False) -> dict[str, Any]:
    """Register DATATRAP and make sure its PDF file exists under root.

    Idempotent. With push=True (GitHub Actions only) a newly generated PDF
    and any registry change are committed and pushed to main so the hosted
    raw URL resolves; push failure is reported, never raised, so polling
    and follow-gated delivery are never blocked by the backfill.
    """
    root = Path(root or REPO_ROOT)
    registry_path = root / "data" / "lead_magnet" / "registry.json"
    pdf_path = root / "data" / "lead_magnet" / "pdfs" / "reel-datatrap.pdf"
    entry = registry_entry_for(KEYWORD, registry_path)
    changed: list[str] = []

    if not pdf_path.exists() or pdf_path.stat().st_size == 0:
        pdf_bytes = render_guide_pdf(
            TITLE, KEYWORD, SECTIONS, category="SQL",
            chips=["DELETE", "WHERE", "Transactions", "Soft-delete"],
            promise="Never let 'start over' erase production again.",
        )
        pdf_path.parent.mkdir(parents=True, exist_ok=True)
        pdf_path.write_bytes(pdf_bytes)
        changed.append(str(pdf_path.relative_to(root)))
        pages = pdf_page_count(pdf_bytes)
    else:
        pages = pdf_page_count(pdf_path.read_bytes())

    desired = {
        "keyword": KEYWORD,
        "url": pdf_url_for(KEYWORD),
        "title": TITLE,
        "pages": pages or 7,
        "content_id": CONTENT_ID,
        "date": DATE,
    }
    if entry is None:
        append_registry(desired, registry_path)
        entry = desired
        changed.append(str(registry_path.relative_to(root)))
    elif any(entry.get(k) != v for k, v in desired.items()):
        entries = [desired if e.get("keyword") == KEYWORD else e
                   for e in load_registry(registry_path)]
        registry_path.write_text(
            json.dumps({"version": "1.0", "entries": entries}, indent=2) + "\n",
            encoding="utf-8")
        entry = desired
        changed.append(str(registry_path.relative_to(root)))

    pushed = False
    push_error = ""
    if push and changed:
        try:
            pushed = _commit_and_push(root, changed)
        except Exception as exc:  # noqa: BLE001 - backfill must not block polling
            push_error = str(exc)[:300]
    return {"entry": entry, "changed": changed, "pushed": pushed,
            "push_error": push_error, "pdf_path": str(pdf_path)}


def _commit_and_push(root: Path, paths: list[str]) -> bool:
    def run(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(args, cwd=root, capture_output=True, text=True,
                              timeout=120, check=False)

    run("git", "config", "user.name", "dataaimentor-bot")
    run("git", "config", "user.email",
        "dataaimentor-bot@users.noreply.github.com")
    if run("git", "add", "--", *paths).returncode != 0:
        return False
    if run("git", "diff", "--cached", "--quiet").returncode == 0:
        return False
    commit = run("git", "commit", "-m",
                 "chore: register DATATRAP keyword PDF for DM delivery [skip ci]")
    if commit.returncode != 0:
        raise RuntimeError(commit.stderr.strip() or "git commit failed")
    for _ in range(3):
        if run("git", "pull", "--rebase", "origin", "main").returncode == 0 \
                and run("git", "push", "origin", "HEAD:main").returncode == 0:
            return True
    raise RuntimeError("git push failed after retries")


def ensure_datatrap_from_env() -> dict[str, Any] | None:
    """Poller entry point: only self-host inside GitHub Actions."""
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return None
    try:
        return ensure_datatrap(push=True)
    except Exception as exc:  # noqa: BLE001 - never block keyword delivery
        print(f"DATATRAP backfill skipped: {exc}")
        return None
