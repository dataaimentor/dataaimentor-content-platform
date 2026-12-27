# Distribution playbook

## Channels
- Instagram @dataaimentor: main. Comment keyword -> private reply with the PDF.
- Facebook Page: reels cross-posted; comment poller replies by Messenger.
- Threads: cross-posted; no DM API, so the CTA points to Instagram.

## Known blockers (Dec 25)
- Facebook Page token has only pages_read_engagement; publishing, comment reading and private replies need pages_show_list, pages_manage_posts, pages_read_user_content, pages_messaging, pages_manage_metadata (owner adds in Meta Business settings).

## Keyword DM and PDF loop (25 Dec 2026)

Source: the owner's analysis of a reference creator and his free-guide library (Claude Doc "Reference creator breakdown and dataaitelugu playbook", 25 Dec 2026), rewritten in English for @dataaimentor. Borrow structures, never words, visuals or notes; never name or tag the creator.

- One keyword per reel, and the PDF carries the reel's number, so the DM always matches the reel.
- The DM PDF (3 to 8 pages is enough for a reel): opens with "you commented KEYWORD, here's everything", a contents list, numbered sections with copy-paste blocks, and a last page with the follow ask plus a question to reply to ("which topic should I cover next?"), which keeps the conversation going.
- Keep every past guide reachable (the Gumroad library and bio link), so the bio works as a growing free library after a reel stops getting views.
- Trust lines inside guides: figures say when they were checked; any money maths is labelled as an example, not a promise.
- Affiliate codes stay out unless the owner decides to add them, and then only for tools he uses, labelled as affiliate.
- Reply drafts: short and specific; complaints are flagged for the owner, not answered automatically.

## Latest numbers (written by the workflow)

<!-- latest-numbers:start -->
Updated 2026-12-27 from 58 measured reels (medians over the last 14).
- Median views 111.5, skip rate 88.8%, average watch 2.5 s; 20 saves and 0 comments in total.
- Next hook pattern: result_no_extra (from viral formula exploration).
- Killed patterns (3 weak reels in a row): number, question.
<!-- latest-numbers:end -->

## Free PDFs and the books behind them (owner, 25 Dec 2026)

- Each series has 3-4 big Gumroad books with their own titles, never "Vol." or numbers (`config/books.json`).
- Each reel's comment PDF is about 80% real content on that reel's topic and ends with one page for the one book that covers it. That page appears only once the book's `gumroad_url` is set, so there is never a dead link.
- Every PDF, small or big: our logo on the cover; our logo, clickable links to @dataaimentor and @dataainews and a follow line on the last page; a neat, consistent design. QA blocks any PDF that misses these.
