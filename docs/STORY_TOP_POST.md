# Top-post Stories — @dataaimentor

3 stories/day IST 13:00, 18:00, 21:00 (UTC 07:30/12:30/15:30), separate
workflow `story-top-post.yml`, existing pipelines untouched, guides untouched.

Each slot: fetch own media (7d) + insights (views/saved/shares/profile_visits,
fallback likes/comments), score, pick next top, no media repeat within 7 days
(so 3 different posts/day), render 1080x1920 JPEG (cover, hook, keyword CTA,
tap profile), publish `media_type=STORIES` via existing secrets
`META_IG_USER_ID` / `META_ACCESS_TOKEN`. Guard `<date>:story:<slot>` +
history in `data/story_state.json`.

Graph API has no native reshare/link sticker for Stories; CTA drives to profile.

At least 1/day, max 3: slot 13:00 widens window / repeats oldest-used if needed; 18:00/21:00 only distinct eligible posts, else skip.
