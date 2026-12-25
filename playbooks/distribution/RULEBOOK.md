# Distribution rule book

- Caption line 1 is the hook; the keyword CTA ("Comment KEYWORD ...") is within the first 3 lines.
- Each reel has its own keyword (Data Traps: SQLTRAP1, PYTRAP1, MLTRAP1, ...; explainers: INDEXBOOKS, JUICEPIPE, ...); never reuse a live keyword.
- The PDF goes only by DM after a keyword comment; never link the PDF in public.
- PDFs carry our logo and a clickable "follow" link to instagram.com/dataaimentor on the cover and last page.
- Post only through the workflow; no manual posts (owner, Dec 25).
- Two reels a day: 08:00 IST Data Trap, 17:00 IST simple explainer.
- Never retry a failed post that may already have published; retry only safe upload failures, at most 3 times.

## Automatic PR work (added 25 Dec 2026; the owner wants no manual steps)

What runs by itself, and its limits. All of it stays inside Meta's and YouTube's official APIs.

- **Keyword PDFs by DM:** every 15 minutes, a comment with a reel's keyword gets the PDF as an Instagram private reply (once per comment, 7-day window, follow gate on). `COMMENT_DM_ENABLED=false` stops it.
- **Public replies on our own posts:** same workflow, comments from the last 72 hours on our own reels. Keyword comments get "check your DMs", questions get a pointer to the PDF, everyone else a short thanks or a prompt for the next trap, with no @names. Replies rotate so no post shows the same sentence twice. Spam, links, abuse and our own comments get nothing. At most 15 replies a run, 3 seconds apart. `COMMUNITY_REPLIES=false` stops it.
- **Cross-posting:** each Instagram reel goes to the Facebook Page and Threads with the platform's caption rules (registry keeps it to once per platform; permission errors are not retried). Needs `GUIDES_CROSSPOST_ENABLED=true` and the Facebook/Threads tokens. YouTube Shorts uses `youtube_publish.yml` once the YouTube secrets are set.

**Never automated, whoever asks:** comments or likes on other accounts' posts, cold DMs, follow/unfollow, engagement pods, bought followers. Instagram restricts accounts for these, and they are spam.

## No other accounts (owner rule, 25 Dec 2026)

Never tag, mention, @ or involve any other account in a post, caption, reply, comment, cross-post, PDF or reel, unless the owner names that account himself. Our own handles (@dataaimentor, @dataainews) are the only ones allowed. Replies carry no @names and no "tag a friend" prompts; `community/auto_reply.mention_free` strips any other handle before anything is sent or cross-posted. Collab ideas stay as private notes in `COLLABS.md`; nobody is contacted.
