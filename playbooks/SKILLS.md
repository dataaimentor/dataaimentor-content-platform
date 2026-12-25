# Outside skills each department uses

Free, maintained agent skill collections checked on 25 Dec 2026. We don't copy their text into prompts; each department book holds the rules we took, in our own words. Install any of them for local agent work with `npx skills add <repo> --skill <name>`.

| Department | Skill (repo) | Licence | What we took |
|---|---|---|---|
| Research | `audience-research`, `competitor-analysis`, `trend-jacking` (social-media-skills/skills) | MIT | Study competitor outliers for patterns, never copy their posts; trends only when they fit data/AI. |
| Content | `hook-writer`, `reels-script`, `educational-content-and-how-to` (social-media-skills/skills) | MIT | Hook in the first 1.5 s with a concrete claim; one idea per reel; payoff before the CTA. Already in `hook_bank.py`. |
| Content | `copywriting`, `social` (coreyhaines31/marketingskills) | see repo | Plain words, one call to action per post. |
| Production | `remotion-best-practices` (remotion-dev/skills) | see repo | Kept as the reference if reels move to Remotion; current renderer stays Pillow + ffmpeg. |
| Production | `frontend-design`, `canvas-design`, `theme-factory`, `pdf` (anthropics/skills) | Apache-2.0 (pdf skill is source-available) | Distinct palette per PDF, strong cover, readable type. Already in `premium_pdf.py`. |
| QA | `platform-specs-and-validation` (social-media-skills/skills) | MIT | 9:16, 1080x1920, safe zones, caption length, before any publish. |
| Distribution | `community-management`, `reply-and-comment-writer`, `engagement-routine` (social-media-skills/skills) | MIT | Reply fast in the first hours, personal and varied, never canned; build member-to-member talk; no pods or fake activity. Now `community/auto_reply.py`. |
| Distribution | `collabs-and-cross-promotion`, `cross-platform-repurposing`, `youtube-shorts`, `threads-post` (social-media-skills/skills) | MIT | Each platform gets its own caption. Collab notes stay private (owner rule: no other account tagged or contacted unless he names it). |
| Analytics | `analytics-and-reporting`, `experimentation-and-ab-testing` (social-media-skills/skills) | MIT | Judge by watch time, saves and follows per reel, change one thing at a time, never invent a number. |

Not used: NVIDIA skills (CUDA, robotics, speech for coding agents; nothing for content), NemoClaw (needs an always-on RTX/DGX machine, not GitHub Actions).

## Skill repos named in the reference creator's guides (checked 25 Dec 2026)

Named in the owner's analysis doc. Checked from each repo's page (licence, files, whether it needs an account, a key or payment, and whether it acts on Instagram). Nothing from them is installed or copied into this repo; the rules we took are in the department books, in our own words.

| Repo | Licence | What it is | Verdict |
|---|---|---|---|
| heygen-com/hyperframes | Apache-2.0 | HTML/CSS/JS to MP4 renderer; local CLI, Node 22 + ffmpeg + headless Chrome; HeyGen account only for its hosted studio | Free locally; a possible future renderer, not adopted (Pillow + ffmpeg stays) |
| lottiefiles/motion-design-skill | MIT | Markdown-only motion principles (timing, easing, choreography) | Rules folded into `production/PLAYBOOK.md` (under-1 s ease-out entrances) |
| blader/humanizer | MIT | Skill that rewrites AI-sounding text; also ships scripts | Rules folded into the caption rules in `content/PLAYBOOK.md`; scripts not used |
| Jakeschincariol/instagram-agent-skill | MIT | Instagram writing skills plus small local Python tools (hook scorer, caption lint); says it never posts or logs in | Patterns noted; its hook scorer is weak at picking winners by its own README, so not used |
| coreyhaines31/marketingskills | see repo | Copywriting, social, content-strategy skills | Already listed above |
| anthropics/skills | Apache-2.0 for most | canvas-design, theme-factory, skill-creator | Already listed above |
| remotion-dev/skills | see repo | Remotion video skills | Already listed above |

Before anyone installs one of these for local agent work, read its scripts first; none may post, like, follow or DM from our account.
