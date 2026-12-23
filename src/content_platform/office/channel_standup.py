"""Daily standup -> common channel seed. Every agent + manager posts a named
turn (target/done/blocker/need); managers route/escalate/decide. Idempotent
per date: re-running never duplicates. Facts only from channel/board state
and merged-work notes below; no invented metrics. Open-source/free only."""
from __future__ import annotations
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from .org import AGENTS, DEPARTMENTS, MANAGERS
from .office_os import task_board

# done/blocker/need per seat, from merged PRs #82-#93 + CEO directive answers.
SEAT_NOTES = {
 "topic_scout": ("Research brief shared (Spark partitioning, 8 citations)",
   "Openverse anonymous 429 in proof; DDG can rate-limit",
   "CEO topic priority for next research brief"),
 "opportunity_scout": ("Opportunity patterns logged: keyword-gated asset, handbook, hiring alerts",
   "No live trend feed wired into topic choice yet",
   "Research briefs with freshness dates from @topic_scout"),
 "hook_agent": ("Concrete mistake/number/receipt hook rule merged; generic titles banned",
   "Median skip still 92-94% on pre-fix reels; proof pending next slots",
   "Skip/watch data from next guides-lesson reels"),
 "scriptwriter": ("85-140 word scene-contract scripts, recap last, keyword outro only",
   "Free-model script quality varies; critic loop must catch filler",
   "Hook + research brief before drafting, not after"),
 "visual_director": ("Guides framework 1s poster->content->1s logo outro; poster MCP maker/critic",
   "Old cartoon template reels still in feed; new design unproven live",
   "Thumbnail score + contrast QA on every poster"),
 "uniqueness_agent": ("5 poster styles, palette/font/layout no-repeat fingerprint",
   "Uniqueness engine was dead code before PR85; verify variety live",
   "Last-3-reel fingerprints from @archivist_agent"),
 "storyboard_agent": ("Typed scenes code/flow/compare/scenario/stat/terminal, hard char limits",
   "Payoff must land scene 1; scaffolding removed, verify pacing",
   "Script beats with visual per beat from @scriptwriter"),
 "motion_agent": ("Native visuals, staggered entrances, safe zones top210/bottom360",
   "Animation quality judged weak by CEO; guides-lesson proof pending",
   "Frame QA verdicts per scene from @frame_qa_critic"),
 "voice_agent": ("Kokoro am_michael guides-style voice, spoken keyword outro",
   "Meet voice needs host machine + virtual mic; cloud mic blocked",
   "Host run at 16:00 standup, CEO admits bot"),
 "typography_agent": ("Caption band safe zone, font floor, contrast >=4.5 checks",
   "Captions previously in bottom UI; verify on live reel frames",
   "Cover/hook/mid/outro frames from @frame_qa_critic"),
 "caption_cta": ("Keyword first line + Gumroad/follow promo lines, no duplicates",
   "Guides captions locked; promo appended post-publish only",
   "Keyword + PDF link per reel before publish"),
 "pdf_agent": ("Per-reel keyword PDF + follow-gate DM delivery wired",
   "Facebook Messenger gate not yet activated live",
   "Meta permissions/app review for Messenger poller"),
 "qa_critic": ("Frame QA + copyright rectify loop; blockers now block",
   "Exact-phrase search is evidence, not legal proof",
   "Provenance/licence record for every asset"),
 "frame_qa_critic": ("Cover/hook/mid/recap frame extraction, overflow/safe-zone checks",
   "Vision/OCR checks optional deps; DOM probe not on Pillow path",
   "Rendered frames before any publish claim"),
 "publisher_agent": ("Guides-lesson primary renderer; song slot no singing; cover_url sent",
   "Analytics ingest + standup workflow YAML need GitHub UI add",
   "Workflow files added via Actions UI by CEO/admin"),
 "archivist_agent": ("Publish tags + analytics_history recording on publish",
   "analytics_history was empty; ingestion scope may be missing",
   "instagram_manage_insights token scope verified"),
 "fact_check": ("MANAGEMENT research+script: routing briefs/hooks, verifying claims",
   "Invented stats must be rejected pre-render",
   "Citations on every receipt hook"),
 "palette_agent": ("MANAGEMENT design+editing: palette contrast gate, poster merge gate",
   "CEO: colour palette/design not good enough yet",
   "Poster proof frames scored before publish"),
 "community_agent": ("MANAGEMENT voice+caption/PDF: comment-to-DM + follow-gate monitoring",
   "Duplicate-DM risk from unknown automation unconfirmed",
   "Real keyword comment test on Facebook/Instagram"),
 "analytics_feedback": ("MANAGEMENT qa+ops: analytics loop, auto-kill, standup chair support",
   "Followers flat 62, skip 92-94%, 0 follows recent reels",
   "Daily skip/watch/comments/follows report, proof not volume"),
}
MANAGER_ACTIONS = [
 ("fact_check", "decision", "DECISION: no receipt hook ships without citation; @hook_agent + @scriptwriter route claims through @fact_check."),
 ("palette_agent", "task", "@visual_director @motion_agent Poster+palette proof for next reel: contrast>=4.5, thumbnail readable, one focal object. Report frames in channel before publish."),
 ("community_agent", "task", "@caption_cta @pdf_agent Verify keyword first line, Gumroad/follow promo, follow-gate DM on next guides + content-platform reels; report any duplicate DM."),
 ("analytics_feedback", "strategy", "STRATEGY (top management): guides-lesson only, concrete hooks, palette/design QA, analytics ingestion daily, auto-kill 3 straight skip>90. Proof = skip/watch/comments/follows at standup, not post volume. Escalate to CEO only critical/>24h."),
]

def seed_standup(channel_path, date: str = "2026-12-24",
                 base_ts: str = "2026-12-23T18:50:00Z") -> dict:
    p = Path(channel_path)
    existing = []
    if p.exists():
        existing = [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
    ids = {m["id"] for m in existing}
    board = task_board(channel_path)
    base = datetime.fromisoformat(base_ts.replace("Z", "+00:00"))
    thread = f"standup-{date}-board"
    msgs, minute = [], 0
    def add(author, typ, body, mentions=None, owner=None, due=None, status="posted"):
        nonlocal minute
        mid = f"{thread}-{len(msgs)}"
        if mid in ids:
            minute += 1; return
        ts = (base + timedelta(minutes=minute)).astimezone(timezone.utc)
        msgs.append({"id": mid, "ts": ts.isoformat().replace("+00:00", "Z"),
            "author": author, "type": typ, "thread_id": thread,
            "mentions": mentions or [], "body": body, "status": status,
            "owner": owner, "due": due,
            "meta": {"source": "standup_seed", "date": date,
                     "department": AGENTS[author]["department"],
                     "role": AGENTS[author]["role"]}})
        minute += 1
    add("analytics_feedback", "standup",
        f"STANDUP BOARD {date} 16:00 IST prep (CEO chairs, Meet hsx-pwio-jyo). "
        f"Target: 5000 followers by Jan 1; now 62 flat. Open tasks "
        f"{board['counts']['open']}, blockers {board['counts']['blockers']}, "
        f"overdue {board['counts']['overdue']}. Every agent: target/done/blocker/need. "
        f"Top management routes + escalates; CEO directives override plans.",
        mentions=["ceo", *MANAGERS])
    for dept, seats in DEPARTMENTS.items():
        for seat in (seats["maker"], seats["critic"]):
            done, blocker, need = SEAT_NOTES[seat]
            add(seat, "standup",
                f"[{dept}/{AGENTS[seat]['role']}] Target: {seats['mission']}. "
                f"Done: {done}. Blocker: {blocker}. Need: {need}. "
                f"Manager @{seats['manager']}.",
                mentions=[seats["manager"]])
    for mgr in MANAGERS:
        done, blocker, need = SEAT_NOTES[mgr]
        add(mgr, "standup",
            f"[management] Target: monitor/route/verify my departments, escalate "
            f"only critical to CEO. Done: {done}. Blocker: {blocker}. Need: {need}.",
            mentions=["ceo"])
    for mgr, typ, body in MANAGER_ACTIONS:
        add(mgr, typ, body, mentions=["ceo"],
            owner=None, status="open" if typ == "task" else "posted",
            due="2026-12-24T10:30:00Z" if typ == "task" else None)
    if msgs:
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a", encoding="utf-8") as fh:
            for m in msgs:
                fh.write(json.dumps(m, sort_keys=True) + "\n")
    authors = sorted({m["author"] for m in existing + msgs})
    return {"added": len(msgs), "authors": authors, "author_count": len(authors),
            "agents": len(AGENTS) - 1, "managers": list(MANAGERS)}
