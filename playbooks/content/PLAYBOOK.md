# Content playbook

## Formats that work
- SQL Trap #N: pause-and-spot hook, the buggy query, why it is wrong, the two real numbers side by side, the fix, recap with keyword.
- Hook patterns ranked by our numbers once 2+ reels exist per pattern; until then by competitor outliers (`hook_bank.py`).

## Retention lessons
- Facebook reel of Dec 23 (64 s): hook rate 5.3%, average watch 2 s, about half gone by 4 s and nearly all by 14 s. Long reels lose everyone; keep them short and front-load the payoff.
- Instagram skip rate sat near 90% in the first 3 seconds through December.
- PDF-first captions (Dec 18) cut saves from 35 to 6; the hook goes on caption line 1.

## Latest numbers (written by the workflow)

<!-- latest-numbers:start -->
Updated 2026-12-25 from 51 measured reels (medians over the last 14).
- Median views 74.0, skip rate 91.1%, average watch 2.4 s; 6 saves and 0 comments in total.
- Next hook pattern: versus (from own analytics).
- Killed patterns (3 weak reels in a row): number, question.
- Longest-watched recent reels: statement 12.3 s (70.0 views) https://www.instagram.com/reel/DhSmOfHBxwa/; negative 5.8 s (22.0 views) https://www.instagram.com/reel/DhW0R79u9iO/; number 4.2 s (223.0 views) https://www.instagram.com/reel/DhDbK-4B5nv/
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
