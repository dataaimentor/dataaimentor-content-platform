# Content playbook

## Formats that work
- SQL Trap #N: pause-and-spot hook, the buggy query, why it is wrong, the two real numbers side by side, the fix, recap with keyword.
- Hook patterns ranked by our numbers once 2+ reels exist per pattern; until then by competitor outliers (`hook_bank.py`).

## Retention lessons
- Facebook reel of Dec 23 (64 s): hook rate 5.3%, average watch 2 s, about half gone by 4 s and nearly all by 14 s. Long reels lose everyone; keep them short and front-load the payoff.
- Instagram skip rate sat near 90% in the first 3 seconds through December.
- PDF-first captions (Dec 18) cut saves from 35 to 6; the hook goes on caption line 1.

## Lessons from the reference creator (25 Dec 2026)

Source: the owner's analysis of a reference creator and his free-guide library (Claude Doc "Reference creator breakdown and dataaitelugu playbook", 25 Dec 2026), rewritten in English for @dataaimentor. Borrow structures, never words, visuals or notes; never name or tag the creator.

- **Why his two breakouts won (171K and 87K plays):** a big, specific result in the first 2 seconds, a method that was free and needed no skill, a tangible PDF scrolling on screen, a one-word keyword, and under a minute. **Why the next ones faded:** the method started costing money, the same script ran three times, length rose to 74-78 s, and one reel dropped the caption keyword (7 comments).
- **Series rules:** never the same script twice in a row; reuse a winning reel's structure (not its words) with a fresh example a few days later; keep the method free to try; keep reels under a minute.
- **Hooks:** 21 patterns with our own examples in `HOOKS.md`.
- **Script shape:** 0-3 s hook, 3-10 s setup, 10-20 s example or proof, last 5 s keyword CTA. One idea per line, written the way it is spoken. The reel must teach something even if nobody comments; the DM PDF is a bonus.
- **Captions:** keyword on line 1 (after the hook line), line 2 gives a number or the payoff, line 3 says "here are N", items numbered 1/ 2/, every number shows the date it was checked, one question at the end, then a humanizer pass so it doesn't read as AI (no "not X but Y", no dramatic one-line closers, no stock AI words).
- **Formats worth trying:** explain one idea at 4 levels (a 10-year-old, a student, an engineer, an expert); a career roadmap set out as game levels with a task to clear each level; cost-saving maths with the sum on screen ("these free tools replace about X a year of paid apps"); "reply with which topic you want first" at the end of the caption and the PDF; on carousels the keyword small on every slide, not only the last; our own one-page notes per topic as a free resource.
- **Do not copy or use:** film or superhero clips, face-swaps of real people, people-search, temporary-number or pirate-book sites, anyone's handwritten notes or scans, recruiter contact lists, and job links (they go stale in days; check the official careers page first if jobs are ever shared).
- **Weekly rhythm:** Monday trend scout and plan; every post hook, then remix, then build; every evening replies to comments (automatic, see distribution).

## Latest numbers (written by the workflow)

<!-- latest-numbers:start -->
Updated 2026-12-27 from 58 measured reels (medians over the last 14).
- Median views 111.5, skip rate 88.8%, average watch 2.5 s; 20 saves and 0 comments in total.
- Next hook pattern: result_no_extra (from viral formula exploration).
- Killed patterns (3 weak reels in a row): number, question.
- Longest-watched recent reels: statement 12.4 s (72.0 views) https://www.instagram.com/reel/DhSmOfHBxwa/; question 4.4 s (123.0 views) https://www.instagram.com/reel/DhXffTZSVf8/; statement 4.1 s (53.0 views) https://www.instagram.com/reel/DhS5MspB9nN/
<!-- latest-numbers:end -->

## Simple explainers (17:00 IST, added 25 Dec 2026)

The owner asked for one plain-language explainer a day across all of Data & AI, in English on @dataaimentor (Telugu and Hindi later, maybe on a separate account).

- Library: `config/explainers.json`, in order of `n`. Each explainer is one idea and one everyday picture (box of books = index, juice shop = pipeline, waiter = API, open-book exam = RAG, coin pile = Spark).
- Shape: question hook, the messy everyday picture, the fix, the picture mapped to the real terms, one-line rule. 5-7 scenes, 65-125 spoken words (about 25-45 s).
- Scene kinds the renderer animates: question, mess, sort, flow, versus, map, stat, recap. Something moves every frame; the hero object fills most of the width.
- What we learned from competitor explainers: one object on stage, calm motion, pill labels (@elevatedecodes "TCP vs UDP: Explained"); curiosity question openers (@ultra.skills); one picture per idea (@makstudiohq). Our own drawings and words only.
- Adding one: write it in the JSON, run `pytest tests/unit/test_review_dec25_explainers.py`, keep claims true (illustrative numbers say so).
- Off switch: repo variable `EXPLAINERS=off` (the slot then falls back to the paused song slot and posts nothing).
## Data Trap series (08:00 IST, widened 25 Dec 2026)

Owner: "we explain all things related to Data AI, not only SQL". The numbered series is now **Data Trap #N** and alternates SQL with Python, machine learning and data cleaning (`config/trap_series.json`). Every number on screen is computed by running the bug and the fix: SQL in DuckDB, Python in a fresh namespace. Add new traps in other areas (Spark, pipelines, GenAI) only when the proof can run in CI.

## News-style reels (owner, 25 Dec 2026)

- A funny hook about the news, our own stickers and animations (emoji, pop-in labels we draw), and a take that starts a debate.
- The take is framed as an opinion or a question ("Hot take: ...?", "Would you trust this?"), never stated as fact.
- Facts stay exact: name the source and the date on screen, and never exaggerate a number for the joke.
- Never tag, mention or show another account's content unless the owner names it; never mock a real person.
- @dataaimentor has no news slot today (08:00 Data Trap, 17:00 explainer). Use this style inside those reels when the topic is news, and ask the owner before adding a third daily slot.

## Build and earn with Data & AI (owner, 25 Dec 2026)

- A pillar inside the two daily slots, about 1 reel in 3 (`config/build_earn.json`, `src/content_platform/build_earn`): building agentic workflows and pipelines, which tools and how, finding and scoping client projects, a portfolio people trust, reels that spread.
- 08:00 builds use the Data Trap format: a tiny runnable example, and the numbers on screen come from running it.
- 17:00 explainers use an everyday picture (a head chef for an agent, a tea stall for a first client).
- Practical steps and process only. No income figures, no "get rich", no earnings screenshots, no "quit your job", nothing that reads as a scheme.
- Free PDF: checklist on page 1, then a short what-to-do and how. Its last page links the full book on Gumroad once `full_book.gumroad_url` is set; until then there's no link.
- Analytics moves the share between 0.2 and 0.6 by comparing reach; `BUILD_EARN_SHARE` overrides, `BUILD_EARN=off` stops the pillar.
