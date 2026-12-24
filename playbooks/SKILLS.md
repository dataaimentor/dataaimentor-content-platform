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
