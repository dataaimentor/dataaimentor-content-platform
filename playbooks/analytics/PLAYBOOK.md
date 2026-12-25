# Analytics playbook

## Sources
- Instagram Graph insights daily (analytics_ingest, 09:15 IST): views, reach, skip rate, average watch, comments, saves, shares.
- Account: followers, follows delta, profile views.
- Not available per reel from Graph: follows and profile visits.

## How numbers flow
ingest -> data/registry/analytics_history.json -> hook pattern weights (live_wiring) -> scripts/update_playbooks.py -> every PLAYBOOK.md "Latest numbers".

## Latest numbers (written by the workflow)

<!-- latest-numbers:start -->
Updated 2026-12-25 from 51 measured reels (medians over the last 14).
- Median views 74.0, skip rate 91.1%, average watch 2.4 s; 6 saves and 0 comments in total.
- Next hook pattern: versus (from own analytics).
- Killed patterns (3 weak reels in a row): number, question.
- Longest-watched recent reels: statement 12.3 s (70.0 views) https://www.instagram.com/reel/DhSmOfHBxwa/; negative 5.8 s (22.0 views) https://www.instagram.com/reel/DhW0R79u9iO/; number 4.2 s (223.0 views) https://www.instagram.com/reel/DhDbK-4B5nv/
<!-- latest-numbers:end -->
