# Analytics playbook

## Sources
- Instagram Graph insights daily (analytics_ingest, 09:15 IST): views, reach, skip rate, average watch, comments, saves, shares.
- Account: followers, follows delta, profile views.
- Not available per reel from Graph: follows and profile visits.

## How numbers flow
ingest -> data/registry/analytics_history.json -> hook pattern weights (live_wiring) -> scripts/update_playbooks.py -> every PLAYBOOK.md "Latest numbers".

## Latest numbers (written by the workflow)

<!-- latest-numbers:start -->
Updated 2026-12-24 from 48 measured reels (medians over the last 14).
- Median views 112.0, skip rate 92.7%, average watch 2.1 s; 8 saves and 2 comments in total.
- Next hook pattern: number (from competitor outliers).
- Killed patterns (3 weak reels in a row): statement.
- Longest-watched recent reels: statement 24.9 s (35.0 views) https://www.instagram.com/reel/DhSmOfHBxwa/; statement 5.4 s (39.0 views) https://www.instagram.com/reel/DhS5MspB9nN/; statement 4.4 s (153.0 views) https://www.instagram.com/reel/DhA3ZErO3t7/
<!-- latest-numbers:end -->
