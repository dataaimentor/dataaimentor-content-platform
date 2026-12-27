# AGENTS.md — Definitive Agent Guidance

This is the single source of truth for every agent (human, LLM, or pipeline
code) working in **dataaimentor-content-platform**. It encodes the owner's
direct instructions and every reference-reel learning through 18 Dec 2026.
Where older docs, skills, or code comments disagree with this file, this
file wins and the stale text must be fixed in the same change.

**Scope:** this repo only. The `guides` repo is never touched from here —
no edits, no triggers, no "helpful" fixes. Guides lesson reels are the
quality bar to learn from (series identity, contrast hook, real demo,
comparison frame), never a codebase to modify.

**Goal:** @dataaimentor 58 → 5,000 followers by 1 Jan 2027. Every reel is
a breakout attempt plus a conversion machine: hook in 2s, keyword + PDF
comment engine, save/share bait, follow ask. English voice and text,
always (references may be Hindi/Hinglish — we are not). Voice-only,
translation-safe audio (no music/SFX bed) — EXCEPT the owner-approved
17:00 IST Song Reel (2026-12-19): topic explained as a song, genre
rotates daily folk/DJ/energetic/hip-hop/rock/lo-fi/classical-fusion,
free/open-source music only (ACE-Step/MusicGen local, else procedural
backing + free TTS chant), never paid/prepaid music models so Instagram audio translation
can work when published in-app; there is no Graph API translation
parameter — never invent one.

---

## 1. Hard rules (non-negotiable, every reel)

### 1.1 Instagram safe zones — nothing important under IG UI
Canvas 1080×1920. Instagram overlays its own UI; content under it is
invisible (TIMEZONE/SCHEMA reels failed exactly here).

- **Top 12%** (y < 220): IG top bar. Nothing important.
- **Bottom 25%** (y > 1440): handle, caption, audio ticker. Nothing
  important — only full-bleed decorative background may bleed in.
- **Right rail** (icons x > ~950, lower two-thirds): like/comment/
  share/save. Glyphs and the caption pill never sit under rail icons;
  panel/background may extend beneath them.
- Header row (handle / mascot / pill badges) at y ≈ 248.
- Content band: x = 64–1016, y = 336–1152 — BALANCED 64px margins,
  column centre = frame centre 540, everything centred horizontally
  (owner rejection: x56–880 read left-shifted). `remotion/src/safe.ts`
  is the contract; every format, sticker, poster, and outro obeys it.
- **First scene = strong hook**: poster + hook headline is a big
  centred curiosity/contrarian/pain claim (≤8 words), never a generic
  topic/lesson title; keyword spoken AND on-screen within first 3s.
- **Captions at 62–72% of frame height** (lower edge ≈ y 1340), ≤5 words
  per window, pill/stroke backing, left of the rail. Captions at the
  bottom edge are a defect, not a style.

### 1.2 Huge animations, hero fills the frame
- **Hero object 70–90% of frame width**, centred in the safe band:
  presenter/mascot, table, terminal, book, card, diagram. No hero = the
  scene does not ship. No empty halves, no small text floating in void.
- Type is huge: stat numerals ≥180px, names/headlines ≥110px, auto-fit
  to safe width (longest-word fit). Ghost/background words fit or stack
  (TIMEZONE → TIME/ZONE) — **never clipped at the edge**.
- Zoom is purposeful and capped (crash-zoom ≤ ~1.32×); text never
  zooms off-screen. "Unnecessarily zooming in" is a named owner complaint.
- Motion every 0.4–0.8s; ≥3 simultaneous motions per scene; no static
  hold >6s; scene change every 2–5s. A slideshow with minimal animation
  is a rejection, however clean the frames.
- One focal object per scene, ≤12 on-screen words besides captions,
  negative space around the hero — minimalist, not cluttered, not empty.
- **No progress bar. No slide numbers. No checklist chrome** (owner
  instruction, regression-tested). Numbered content cards (01/02/03
  tools, fixes) are content, not chrome — allowed when they are the
  mechanism, never as decoration.
- Attractive palettes only; red = danger, green = success, nothing else
  semantic. Dark jewel and light-paper families both in rotation (§1.4).

### 1.3 Real visuals, receipts, no simulated panels
- Main visual is real: executed commands with real output/state
  (DuckDB/SQLite via `renderers/real_visuals.py`), real terminal, real
  table transforming, screen-recording of real open-source tools/sites,
  or a character/presenter hero. **Simulated/fake UI panels are banned
  as the main visual** (allowed only as minimal labels/CTA card).
- State changes sync to the spoken keyword (rows drop on "truncate").
- **Receipt cards:** nothing shown without proof — tool name + real
  domain + proof stat (stars, price ₹0 FREE, benchmark) + benefit.
  Stats come from the brief/verified sources only; invented numbers are
  a catastrophic false claim (§1.8).
- Dual text layers (balasagar pattern): spoken caption line + huge caps
  receipt callout every beat.

### 1.4 Every reel unique — full permutation space
Each reel is unique in **everything**: colour, theme (dark / light-paper
/ light-pastel), format, concept, font pairing, animation recipe
sequence, layout, mascot, sticker pack, CTA variant, voice pace.
`agents/uniqueness.py` walks the full combinatorial space
(palette × theme × format × font × layout × mascot × CTA × pace ×
animation seed × sticker pack — >1.39B combinations) in shuffled
permutation order: **no combination repeats until the space is
exhausted**, anti-repeat window + similarity critic (≤45% overlap vs
recent reels) re-rolls anything too similar, fingerprint history in
`data/uniqueness/history.json`, combo ID recorded in spec/props.
Use all permutations and combinations — never hand-pick "the usual" look.

- **Stickers:** max **2 per scene**, corners only, never over headline,
  captions, hero, or rail; CTA scene pill-only. Packs: none,
  ransom-tiles, torn-paper, emoji-pop, doodle-arrows, pill-badges,
  lottie-burst, die-cut-icons — procedural/open-asset only (no Apple
  emoji, no share-alike assets), spring pop 0.6→1.08→1, die-cut outline.
- **Fonts:** bundled/fetch-at-render OFL pairings only (incl. marker
  pairings Caveat/Patrick Hand for light-paper manual format), licences
  committed, fallback pair if fetch fails.
- **Formats rotate per archetype:** trap, list/unlock, split system-vs,
  kinetic, screen/checklist, cinematic, manual book-on-stage,
  handbook carousel. Same format twice in a row needs a reason.

### 1.5 Comment-to-DM + per-reel PDF, every reel, no exceptions
- **Caption first line, always:** `📘 Comment KEYWORD and I'll DM you
  the free N-page <Topic> PDF.` — visible without expanding. Then hook,
  body, save/share ask, follow ask, ≤5 hashtags last. One comment ask
  only; no reference URLs in captions.
- Keyword is **specific to this reel** (SCHEMA, TIMEZONE, TRUNCATE —
  never generic SQL/ROADMAP reuse), 3–12 chars uppercase alphanumeric,
  collision-checked vs catalog + registry. Same keyword in voice, on
  screen, in caption, in PDF — one keyword everywhere.
- Keyword + hook visible/spoken in the **first 3 seconds**; acted CTA
  near the end (comment box types the keyword, "Sent ✓", DM proof).
- **Respective PDF per reel:** topic-specific, generated post-QA,
  committed to `data/lead_magnet/pdfs/reel-<keyword>.pdf` +
  `data/lead_magnet/registry.json` before publish; poller runs the
  follow gate on keyword comment (~15 min cycle): private reply with
  "Send me the access" quick reply (no link) → tap opens 24h window +
  profile consent → `is_user_follow_business` check → follow-prompt loop
  until following → PDF URL delivered (`FOLLOW_GATE=false` = direct PDF).
  Never check follow status before the tap — Meta forbids it. PDF failure auto-generates a
  guaranteed topic-specific fallback PDF — never catalog-only, never
  blocks the slot.
- Poster/outro (§1.6) carry the keyword too; the funnel is the product.

### 1.6 Poster 1s + outro 2s with repo logo
- **First 1s: poster frame** — repo `assets/logo.png`, hook headline,
  keyword pill, @dataaimentor handle; doubles as cover. Inside safe
  zones, hero-scale type.
- **Last 2s: outro** — repo logo prominent, "Follow @dataaimentor
  for Data & AI learning", "Comment KEYWORD for the free PDF"
  (spoken in CTA narration + on-screen pill), Like / Comment / Share
  pop-ins. Clean centred lockup inside safe band, no overlap/
  clipping; overlays within existing duration, nothing on rail.

### 1.7 Real model, loud fallback, topic-specific content
- Live runs use the real model (`INSTAGRAM_CONTENT_MODEL`, currently
  `google/gemini-3.8-flash` via OpenRouter). Gateway retries with
  backoff, token escalation 8192→16384, retry without JSON mode,
  no auth retry, truncation detection.
- **Silent mock fallback is banned.** Any fallback to mock/deterministic
  is loud: `::warning::` in Actions, reason in result file/archive,
  actual provider/model in metadata (defaults `unknown`, never `mock`).
  A run that publishes template content without saying so is a defect.
- Script and PDF are **topic-specific**: no stock filler, no unrelated
  worked examples/glossaries, no fabricated references, no ellipsis
  truncations (sentence-boundary trimming only), promise = delivered
  (promised 3 fixes ⇒ 3 fixes on screen, unique numbering).
- Open-source first for tools/assets/fonts; known exceptions are
  documented, not hidden (Remotion source-available, free for small
  teams; Gemini/OpenRouter and edge-tts are existing paid/closed
  dependencies — prefer Piper/DuckDB/stdlib/CC0/OFL where feasible).

### 1.8 QA publish-by-default — block only the catastrophic
QA warns, auto-fixes, or regenerates; it does not empty slots. Owner
rule: **QA should not block unless it is very, very worst.**
- Warnings (ship anyway): QA score, promise/clutter/uniqueness issues,
  reject recommendations, missing references, similarity re-rolls.
- **Catastrophic only (block):** broken render, missing/silent audio,
  false or unverified claims (incl. invented receipts/opportunities),
  exact duplicate reel, unfixable keyword/PDF mismatch.
- No stale score gates anywhere in the publish path (the >7.5 gate that
  killed run #88 must never return — regression-tested).
- Frame QA auto-checks before render: caption band, hero width,
  bottom emptiness, rail overlap, clipping, sticker cap, hold length —
  and auto-fixes what it can. Layout zone contract (19 Dec, SAMPLING
  rejection): header strip y248–324 (ransom one row, kicker ≤12 chars,
  no duplicate eyebrow), content y336–1152, reserved caption band
  y1208–1372 outside all transforms, no colliding overlays; estimated
  overlaps are catastrophic and block in QualityGate.

### 1.9 Autonomous ops — monitor, fix, rerun, no waiting on humans
Ops agents watch GitHub Actions runs, classify failures (model_id,
font_fetch, render_timeout, qa_block, publish_meta, disk, tts, unknown),
apply playbooks (`config/ops_playbooks.json`), rerun failed jobs with
backoff/max attempts, log alerts to `data/ops/alerts.jsonl`, and open
deduped issues when self-heal is exhausted. The system is entirely
autonomous: a failed run is diagnosed, fixed, and rerun by agents;
humans are escalated to only for spending, account/security risk, or
irreversible damage. Known limit: Muse GitHub App lacks workflows
permission, so workflow-file changes are documented as patches for a
workflows-scoped credential — never silently dropped.

---

## 2. The 20 core agents — department groups, managers, scaling, MCP

**Exactly 20 named core agents** (owner scaling amendment, 19 Dec
2026 — this supersedes the earlier "max deployed, never more" cap
on *instances*, not the roster): 8 departments ×
(maker + critic/partner) + 4 monitors = 20 core seats. Under
overhead, department managers spawn ephemeral **worker replicas**
of core agents (`hook_agent#2` …) — instances of a seat with the
same skill/fallback/warn-not-block contract, never new named
agents. Hard caps: 4 replicas/agent, 10/department, 40 global
(env `AGENT_MAX_REPLICAS_*`); at cap tasks queue by priority,
never drop; idle replicas scale down to one warm per agent.
`agents/scaling.py` (`AgentFleet`, `DepartmentManager`,
`ScalingPolicy`) is the implementation; MotionStudio dispatches
every roster task through its manager and records `fleet` status.

**Managing team / groups:** each department is a group run by a
manager — the monitor holds the manager role: FactCheck manages
research+script, Palette design+editing, Community
voice+caption_pdf, AnalyticsFeedback qa+ops. Managers own
queueing, replica scaling, consensus arbitration, blackboard.

**Python MCP (agents + external connectors):**
`integrations/mcp_agent_server.py` (stdlib, MCP 2024-11-05,
registered `python-agent-mcp` in `config/mcp_servers.json`)
exposes tools/resources/prompts: `list_agents`,
`list_departments`, `fleet_status`, `dispatch_task/batch`,
`run_pending`, `task_status`, `scale_down_idle`,
`blackboard_post/read`, `department_status`, `list_skills`,
`list_connectors`, `connector_list_tools`, `connector_call`
(allowlisted external MCP proxy; disabled by default, env-only
credentials). Resources: `agents://registry|departments|fleet|
blackboard`, `connectors://external`, `skills://registry`.
(`src/content_platform/agents/registry.py` is the canonical roster;
`agents/departments.py` holds seats). Every agent runs on every reel via
`MotionStudio.run`, posts its report to the shared blackboard (the spec
is the shared document), and leaves an audit entry in
`spec["motion_studio"]["agent_audit"]` plus
`{departments, department_consensus, monitors, blackboard}`.

**Collaboration:** pairs collaborate via the blackboard; the identical
protocol is exposed over MCP (`integrations/mcp_skill_server.py`,
server `shotcraft-remotion` in `config/mcp_servers.json`): `list_shots`,
`get_recipe`, `storyboard`, `render_plan`, `list_departments`,
`list_skills`, `blackboard_post/read`, `department_status`,
`pair_consensus`. If a pair is confused or disagrees, the department
monitor arbitrates. Consensus: agreed / agreed_with_warnings ship;
critic blockers go to the monitor, who arbitrates warn-not-block;
only catastrophic classes block via QualityGate (§1.8).

**Every agent carries skills** (`skills/registry.json`): primary +
department + common (`department-collaboration`, `qa-critique`,
`sticker-packs`, `shotcraft` where relevant). Skills are versioned
instructions in `skills/*/SKILL.md` — update the skill when a rule
changes; do not let code and skill drift.

**Failure contract for all 20:** warn-not-block. A failing agent records
a warning in the audit trail, applies its fallback below, and the reel
still publishes. Silence is failure: every agent reports, even if the
report is "fell back, reason X".

### Department roster — inputs, outputs, quality bar, fallback

**Research** (monitor: FactCheckAgent)
1. **TopicScout** (maker, skill `topic-scout`)
   - In: topic, analytics archetype scores. Out: archetype, hook formulas.
   - Bar: archetype chosen from evidence (comments/1k, saves, follows),
     OSS/open topics only, concept not repeated inside anti-repeat window.
   - Fallback: warn; default motion_tutorial archetype.
2. **OpportunityScout** (critic, skill `opportunity-verification`)
   - In: opportunity candidates. Out: verified candidates only.
   - Bar: official source, real deadline/eligibility, verified before
     posting; never invent openings, stipends, or deadlines.
   - Fallback: warn; drop unverified, reel proceeds as tutorial.

**Script** (monitor: FactCheckAgent)
3. **HookAgent** (maker, skill `hook-writing`)
   - In: topic, brief, strategy hook. Out: chosen hook + candidates.
   - Bar: contrast/myth/pain or outcome+constraint in first 2s; keyword
     lands in first 3s; hook promises exactly what scenes deliver.
   - Fallback: warn; keep strategy hook.
4. **Scriptwriter** (critic, skill `script-structure`)
   - In: scenes, brief. Out: structure report, cards.
   - Bar: 28–45s, 10 micro-scenes or equivalent beat map, one sentence
     per scene, promise = delivered, unique numbering, no truncations,
     English, translation-safe phrasing.
   - Fallback: warn only; structure issues never empty a slot.

**Design** (monitor: PaletteAgent)
5. **VisualDirector** (maker, skill `visual-direction`)
   - In: scenes, archetype. Out: per-scene motion plan, format.
   - Bar: real visual per scene (§1.3), hero 70–90%, safe zones (§1.1),
     one focal object, receipt cards where claims are made.
   - Fallback: warn; default motion plan per scene type.
6. **UniquenessAgent** (critic, skill `uniqueness`)
   - In: topic, archetype, history. Out: uniqueness combo, format, pace.
   - Bar: full permutation walk (§1.4), similarity ≤45% vs recent,
     sticker pack + theme included in overlap check.
   - Fallback: warn; re-roll similarity, exact duplicate is catastrophic.

**Editing** (monitor: PaletteAgent)
7. **StoryboardAgent** (maker, skill `shotcraft`)
   - In: scenes, uniqueness animation seed. Out: `spec.storyboard`.
   - Bar: every beat mapped to a ShotCraft recipe before render, opening
     recipe first, outro last, recipe sequence unique per reel.
   - Fallback: warn; renderer uses scene-type defaults.
8. **MotionAgent** (critic, skill `motion-animation`)
   - In: motion plan, scene durations. Out: motion report.
   - Bar: huge animations (§1.2), ≥3 motions/scene, motion every
     0.4–0.8s, no hold >6s, zoom capped, nothing static, no empty halves.
   - Fallback: warn only; Remotion renderer animates regardless.

**Voice** (monitor: CommunityAgent)
9. **VoiceAgent** (maker, skill `script-structure`)
   - In: voiceover script, voice pace. Out: voice plan.
   - Bar: English, voice-only, translation-safe, Piper preferred,
     edge-tts fallback; narration matches on-screen text beats.
   - Fallback: warn; TTS retry ladder, then fallback WAV; silent audio
     is catastrophic and blocks.
10. **TypographyAgent** (critic, skill `typography`)
    - In: font pair, headlines. Out: typography report.
    - Bar: auto-fit safe width, headline word budget for muted reading,
      stat ≥180px / name ≥110px, ghost words fit or stack, never clipped.
    - Fallback: warn; fallback font pair at render (`ensure_fonts`).

**Caption & PDF** (monitor: CommunityAgent)
11. **CaptionCtaAgent** (maker, skill `caption-cta`)
    - In: caption, keyword. Out: caption report.
    - Bar: keyword CTA first line (§1.5), hook second, one comment ask,
      save/share + follow asks, ≤5 hashtags last, no reference URLs.
    - Fallback: warn; pipeline prepends keyword line if missing.
12. **PdfAgent** (critic, skill `pdf-generation`)
    - In: keyword, topic. Out: PDF plan (generation in lead_magnet).
    - Bar: respective topic-specific PDF, real page count in CTA,
      registry + file committed pre-publish, URL live.
    - Fallback: warn; guaranteed fallback PDF, then catalog guide.

**QA** (monitor: AnalyticsFeedbackAgent)
13. **QaCritic** (maker, skill `qa-critique`)
    - In: full spec. Out: QA warnings.
    - Bar: promise/clutter/muted-readability/claim checks; publish-by-
      default (§1.8); clutter >24 words or stacked panels flagged.
    - Fallback: warn-not-block by design; catastrophic via QualityGate.
14. **FrameQaCritic** (critic, skill `shotcraft`)
    - In: storyboard, scenes. Out: frame-QA warnings.
    - Bar: recipe per beat, caption band 62–72%, hero width, bottom
      emptiness, rail overlap, clipping, sticker cap ≤2, holds ≤6s;
      auto-fix before render where possible.
    - Fallback: warn only.

**Ops** (monitor: AnalyticsFeedbackAgent)
15. **PublisherAgent** (maker, skill `publishing`)
    - In: spec, keyword, caption. Out: publish readiness manifest.
    - Bar: keyword/caption/media/PDF all present and consistent before
      queueing; actual publish stays with the executor — never claim a
      publish that the executor did not confirm.
    - Fallback: warn; queue/executor authoritative, never blocks queueing
      except catastrophic classes.
16. **ArchivistAgent** (critic, skill `archiving`)
    - In: motion_studio audit, uniqueness combo. Out: archive manifest.
    - Bar: audit complete (20 entries), combo recorded in history,
      registry/PDF/metadata truthful (real provider/model, §1.7).
    - Fallback: warn; archive write attempted regardless.

**Monitors** (arbitrate pairs, own cross-department quality)
17. **FactCheckAgent** (research/script, skill `fact-check`)
    - In: spec, references. Out: factual warnings, catastrophic blockers.
    - Bar: no false/unverified claims, no invented receipts/stats/
      references; unsupported %/× claims flagged.
    - Fallback: warn; only false/unverified claims block (QualityGate).
18. **PaletteAgent** (design/editing, skill `palette`)
    - In: uniqueness palette/theme. Out: contrast ratios.
    - Bar: WCAG-readable ink/primary on base, attractive palette,
      light and dark families both first-class, semantic colours only
      red=danger/green=success.
    - Fallback: warn; palette ships (readable by construction).
19. **CommunityAgent** (voice/caption_pdf, skill `community`)
    - In: keyword, caption, topic. Out: community plan.
    - Bar: pinned-comment + keyword-reply plan, save/share/follow ask
      present, DM delivery verified via comment poller state.
    - Fallback: warn; poller still delivers PDF on keyword comment.
20. **AnalyticsFeedbackAgent** (qa/ops, skill `analytics-feedback`)
    - In: metric snapshots. Out: archetype scores.
    - Bar: comments/1k primary, saves/shares/follows secondary; double
      down on winners, kill weak formats; thrice-weekly review feeds
      TopicScout and this file.
    - Fallback: warn; empty scores = competitor-pattern ranking.

**LLM task layer:** `research_agent`, `content_strategy_agent`,
`technical_qa_agent`, `reliability_agent` (Orchestrator/TaskManager,
`schemas/agent_task.schema.json`) feed the 20; they obey the same hard
rules — real model or loud fallback, deterministic topic-specific brief
on failure, catastrophic-only blocking. They are infrastructure, not
extra roster seats: the reel roster stays exactly 20.

**Ops monitor agents** (§1.9) are part of the ops department's remit:
`scripts/workflow_monitor.py`, `src/content_platform/ops/monitor.py`,
`config/ops_playbooks.json`. Classify → playbook → rerun with backoff →
deduped issue if exhausted. Never raises, never silently drops a failure.

---

## 3. Reference learnings — what each reference taught us

Style/structure only; never copy content, scripts, or assets verbatim.
Metrics are as observed at analysis time (Dec 2026).

| Reference | Evidence | What we take (and where it lives) |
|---|---|---|
| **@ultra.skills** `DfII6u2Nl_p` | 443k plays, 20,763 comments | Kinetic type, before/after UI, locked 01/02/03 tools unlocking, terminal mosaic, mascot, counters, acted comment CTA; hero 60–90% width, motion every 0.4–0.8s, tiny word captions → list/unlock format, acted CTA (§1.2, §1.5) |
| **@techinseconds_daily** `DhDL26vTpUu` | TRUNCATE trap | Story hook → table setup → 2 conditions → common answer → twist → second trap → takeaway; persistent table rows drop/restore/dissolve, code typing, semantic colours → trap format + real-execution visuals (§1.3). English, not Hinglish |
| **@datawithkrishna** `DfMG2HBh-pb` | 194k plays, 7,434 comments | Negative hook, benefit stack, screen recordings with selection highlight, ghost kinetic type, Comment GOOGLE → opportunity-alert template, benefit-stack structure. Not landscape, not long captions |
| **@wdf_ai** `Dg42ycst4-a` | 161k plays, 4,932 comments | Skip-courses list: face + full-bleed screen recordings, checklist pill ticks, Comment VISUAL → screen format, checklist pill (content, not chrome) |
| **@reach.ai_** (account) | 111k followers, top reel 62.3M | AI cinematic video via proprietary generators — cannot replicate open-source on Actions. Take only: mascot identity, cinematic camera/parallax/scale, 5-beat story, hero tableau |
| **@getkeyframes** `Dgk_TxyuXDT` | 276k plays, 676 comments | Split-screen alone vs +system, same prompt; **extra skills in the right frame** (owner's focus) → skills layer (`skills/`), system-vs format, MCP skill server (§2). Paid proprietary tool itself: never a dependency |
| **Competitor set** @abhi_techhub, @githubprojects, @frontend_champs, @sanskarr.tiwari, @thepromptshub, @datawithkrishna | 4,469 posts analysed | Keyword gated asset = #1 comment driver (16×); handbook carousels = comments, reels = reach; short captions, ≤5 hashtags; opportunity/hiring posts explode; cadence without asset dilutes; show asset/result first → archetypes: handbook, free-list, curiosity, contrarian benchmark, community, opportunity, day-series |
| **Swiggy reel** `Dg7kL5toe5t` | 272k plays, 2,425 comments | Brand → money → eligibility → low barrier → deadline → proof → action → follow → opportunity-alert formula; one keyword everywhere (their voice/caption mismatch is the anti-pattern) |
| **ShotCraft + Remotion** (owner screenshots: Lemo style, ShotCraft, Manim, librosa, Remotion, Blender MCP, pixelfx) | video-shotcraft: 124 shot recipe cards / 150 shots, Apache-2.0 | Capture real pages → storyboard from shot recipes → animate in Remotion → beat sync → sound design → frame QA. Ours: 35 original recipe cards, StoryboardAgent + FrameQaCritic, per-recipe Remotion behaviours, skills exposed via MCP. Manim/librosa/Blender/pixelfx/Lemo = optional registered skills, heavy ones off daily Actions |
| **@elevatedecodes** `Dg-76c2yJMj` | 208k plays, 2,698 comments | Light paper theme `#F3F4EE`, 3D book on elliptical stage, pastel cubes, marker fonts, handle/category pill badges, highlight bar, calm object-led animation, numbered curriculum cards with mini-diagrams, DM-screenshot proof → light palettes, marker pairings, manual book-on-stage format, opportunity template (§1.4) |
| **@surya_kethepalli** `Dg-q7i6MbOy` (stickers) | Scrapbook vlog | Torn-paper deckle edges, ransom-note letter tiles, episode pill badges, emoji-suffixed overlays, sticker-card bookends → 8 sticker packs, cap 2/scene (§1.4). Procedural/open assets only |
| **@balasagar.webdesigner** `DgpdAh3Bc8F` | 618 comments, 28.4/1k | Animated presenter hero, dual text layers, huge caps receipt callouts, numbered tool cards (name + domain + proof stat + benefit), captions above IG UI, hero 70–90% → receipt cards, safe-zone rules, frame-QA checks (§1.1–1.3). Mine: palette/font-pair libraries expand uniqueness; layout-check = frame-QA pattern |
| **@therealbrianmark** `Dg7hU_WlROn` (carousel, img 3) | 7 hook types, 170 comments | Premise (1-3s decide) -> 7 named hook types each with fill-in template -> pick one, film variations, keep winner -> keyword swipe-file CTA. Adapted as original Data+AI templates (`HOOK_FORMULA_TYPES`, archetype `hook_formula_list`, keyword PDF); no wording/claims/view counts copied |
| **guides lesson reels** (own repo, read-only) | Best 701 plays; saves/follows win; zero comments pre-CTA | Series eyebrow, contrast hook + interview tag, diagram before detail, numbered contrast cards, comparison panel, real code demo, takeaways + next-episode hook, English sentence/scene → compressed 30–40s + keyword first line/PDF + save-bait frame. **Never modify guides** |

## 4. Working agreements for agents changing this repo

- **Batch writes:** fewer, larger PRs (GitHub writes need approval;
  there is no auto-allow for writes). Verify tests before requesting
  merge; report PR number + merge commit + test evidence.
- **No samples for the owner** unless asked: the platform creates reels;
  judge on live runs. Internal stills/frame QA are fine.
- **No trigger until proven:** if a change claims to fix rendering,
  model, or content quality, prove it in tests/stills first; a live run
  is the owner's call or an explicitly authorised trigger.
- **Honesty:** state what is scaffold vs real, what could not be pushed
  (workflow files), and what a run actually used (provider/model).
  Never claim a publish, DM, or metric that was not verified in state.
- **Update this file + skills together** when a rule changes. A rule
  that lives only in chat does not exist for the next agent.
- Escalate only when very critical: spending money, account/security
  risk, irreversible damage. Everything else: decide, do, report.

### Heavy animation amendment (19 Dec 2026)
Slideshow/minimal animation is a rejection. Every scene: continuous particle/grid/scan background, camera push/pan/roll, kinetic type, hero 3D float/morph, staggered animated cards/diagrams/code, whip/blur transitions, animated logo outro; no static >0.5s; >=6 simultaneous motions. Open-source patterns only (Remotion/GSAP/Motion/ShotCraft/Lottie/Manim); VidIQ proprietary = patterns only. Clean safe zones/no overlap unchanged.

### Guides structure/dimensions amendment (19 Dec 2026, CHECKS rejection)
Borrow guides STRUCTURE/DIMENSIONS only — never its exact styles/formats:
1080x1920, centred column x64-1016 (balanced 64px margins, centre 540; caption pill capped rail-clear), header row inside safe width (pills
auto-fit, never clipped/rail), ONE focal panel y336-1152, captions
reserved y1208-1372, 2-4 labelled elements introduced in narration
order, screen labels not transcript, contrast >=4.5, min readable type.
No fixed-height empty gradient hero/book: panel is content-sized and
FILLED (kicker/headline/rows-or-diagram/keyword); cards inside panel;
no duplicate headline/body/card text; bars/diagrams inside reserved
rows, never overlays over cards/captions. Cover poster (1s) and outro
(last 2s logo/follow/comment) follow same dimensions, unique
palette/format/font/animation per reel, heavy motion, no clipping/empty.

### Hugging Face open models amendment (19 Dec 2026)
Owner: integrate Hugging Face so we can use as many open-source models as
possible. `huggingface` provider (Inference Providers router, `HF_TOKEN`
secret name only) joins the per-agent rotated fallback pool:
hf-gpt-oss-120b + hf-deepseek-v3 (script/QA), hf-gpt-oss-20b in the legacy
chain; `HF_MODELS=org/model,...` adds more Hub open models with no code
change (cap 8), `CONTENT_MODEL=hf:org/model` runs one directly. HF billing
is credits (pay-as-you-go/included), not unlimited free: the HF_TOKEN secret
is the opt-in, fair per-candidate budget slice caps each call, missing keys
are loud `missing_api_key_skip` events (never silent chain collapse).
Voice: Kokoro-82M via HF when HF_TOKEN set (TTS_BACKEND=auto), edge-tts
fallback, translation-safe English unchanged. Image FLUX.1-schnell client is
opt-in only; heroes remain real visuals/receipts (1.3). Workflow env must
pass HF_TOKEN (App cannot edit workflows; snippet in HUGGINGFACE.md).

## Amendment 2026-12-19 — ENTIRELY FREE MODELS ONLY
Owner: "use only entirely free models. Why are u considering prepaid or paid tokens"
No prepaid/paid/credits model in any chain ever. Paid Gemini/raw paid
OpenRouter overrides demoted loudly to free pool; Hugging Face Inference
Providers disabled (credits-billed). Chain: OpenRouter :free variants +
Groq free + GitHub Models free, mock last loud, publish-by-default.

### Research/download + copyright QA amendment (23 Dec 2026)
Owner: give agents all powers; internet research/download agent shares
findings to other agents; QA verifies copyright with internet and sends
reel back to rectifying agent instead of failing. Implemented:
`research/` ResearchScout (topic_scout seat) MCP research_tool —
web_search/fetch_url/download_asset/extract/share_research, free
sources, SSRF/robots/rate-limit guards, licence+provenance+hash on
every download, briefs to common channel for script/hook/design.
`copyright_qa/` qa_critic MCP copyright_tool — licence allowlist,
exact-phrase web verify, similarity, trademark/music checks; issues
rectified by owner agent via channel, loop max 3, re-QA, CEO only if
unresolved; wired as guides_lesson qa.copyright_gate. Skills
research-scout + copyright-qa. Open-source/free only, guides untouched.

### Competitor intelligence amendment (24 Dec 2026)
Owner: agents read own + competitor Instagram content/analytics; some
rivals ~30 posts, 700+ followers. `competitor_intel/` MCP competitor_tool
(analytics_feedback/topic_scout): Meta Business Discovery public
professional accounts, followers/post + low-posts/high-followers flag,
cadence, keyword/hook/format teardown, outliers, channel brief to
hook/script/design/analytics. Own = Meta Graph insights primary (Windsor
rejected). Instaloader/gallery-dl/yt-dlp fallback OFF, no login scraping.
Docs: docs/COMPETITOR_INTEL.md. Guides untouched.

### Viral hook formulas amendment (27 Dec 2026)
Owner: adapt viral hook-list structure (e.g. @marketingharry 150 hooks),
never verbatim. Four families in `guides_lesson/hook_bank.py`:
start_over, stopped_habit (30 days), worst_advice, result_no_extra —
Data+AI trap wording, poster + spoken first 3s, `score_hook()` >= 70 or
bank template wins. Caption order locked: line 1 keyword PDF CTA, line 2
hook, line 3 save/follow, body, Gumroad, hashtags last. Patterns judged
on skip/comments/follows (`analytics.pattern_weights`), killed after 3
underperformers; untested viral patterns explore every third day until
2 measured reels. Brief: `prompts/hook_formulas.md`. Guides untouched.
