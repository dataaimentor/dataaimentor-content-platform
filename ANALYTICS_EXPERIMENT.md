# Analytics Experiment: Conversion First

Baseline read from Instagram Insights for **@dataaimentor**, 17 Nov-16 Dec 2026:

| Metric | Baseline |
| --- | ---: |
| Aggregated views (IG + FB) | 8,717 |
| Viewers | 5,572 |
| Followers | 58 |
| Content interactions | 283 |
| Saves / Shares / Likes / Comments | 125 / 47 / 75 / 18 |
| Profile visits / Bio link taps | 132 / 3 |
| Reels published | 59 |
| Non-follower share of views | 92% |
| Reel share of views | 96.8% |

Discovery is working; conversion is not. Saves and shares already beat likes, while
profile visits were only about 15 per 1,000 views. The top Reel in the window,
"Batch is cheaper? Think again." (700 views), led with a contrast, not a lesson title.

## 14-day test

Configured in `config/content_strategy.json` (`analytics_experiment`):

- One Reel per day from this repo (08:00 IST). Do not stack a second slot against
  guide lessons published from other repos.
- Lead with a contrast, mistake, myth or production pain point.
- One comment ask per caption: the PDF keyword. No second generic comment question.
- Every Reel ends on a saveable checklist/decision frame and a specific follow reason.
- Reference URLs stay in the spec/PDF and are quality-gated for topic relevance;
  they are not printed in captions.

## How to judge it

Record each post with `AnalyticsAnalyzer.record_metrics`, including `views`, `saves`,
`shares`, `comments`, `profile_visits`, `bio_link_taps`, `hook` and `archetype`.
Judge the test on saves, shares, comments and profile visits **per 1,000 views**
(targets: profile visits >= 25, saves + shares >= 25), not raw views alone.
Review after 14 days and keep, change or revert the rules based on those rates.
