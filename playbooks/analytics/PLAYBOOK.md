# Analytics playbook

## Sources
- Instagram Graph insights daily (analytics_ingest, 09:15 IST): views, reach, skip rate, average watch, comments, saves, shares.
- Account: followers, follows delta, profile views.
- Not available per reel from Graph: follows and profile visits.

## How numbers flow
ingest -> data/registry/analytics_history.json -> hook pattern weights (live_wiring) -> scripts/update_playbooks.py -> every PLAYBOOK.md "Latest numbers".

## What to measure (25 Dec 2026)

Source: the owner's analysis of a reference creator and his free-guide library (Claude Doc "Reference creator breakdown and dataaitelugu playbook", 25 Dec 2026), rewritten in English for @dataaimentor. Borrow structures, never words, visuals or notes; never name or tag the creator.

- **Comments as a share of plays:** the reference creator's breakouts ran at about 3 to 4.5%, his normal reels 2 to 3%. Track ours per reel next to skip rate and watch time.
- DMs sent, PDF downloads and Gumroad sales per keyword.
- Weekly audit input for research: last 30 posts by hook pattern and format against reach, saves, shares and new followers.

## Latest numbers (written by the workflow)

<!-- latest-numbers:start -->
Updated 2026-12-27 from 58 measured reels (medians over the last 14).
- Median views 111.5, skip rate 88.8%, average watch 2.5 s; 20 saves and 0 comments in total.
- Next hook pattern: result_no_extra (from viral formula exploration).
- Killed patterns (3 weak reels in a row): number, question.
- Longest-watched recent reels: statement 12.4 s (72.0 views) https://www.instagram.com/reel/DhSmOfHBxwa/; question 4.4 s (123.0 views) https://www.instagram.com/reel/DhXffTZSVf8/; statement 4.1 s (53.0 views) https://www.instagram.com/reel/DhS5MspB9nN/
<!-- latest-numbers:end -->
