"""Shared promo lines for every @dataaimentor platform post (user, 23 Dec 2026).

Guides repo is untouched: its Instagram captions come from guides itself;
these lines apply to cross-post captions (Facebook/Threads) and to
content-platform Instagram captions.
"""
GUMROAD_URL = "https://dataaimentor.gumroad.com/"
GUMROAD_LINE = ("📚 Check out the latest books and Interview guides from "
                f"Data AI Mentor: {GUMROAD_URL}")
FOLLOW_ALL_THREE = ("➕ Follow @dataaimentor on Instagram, Facebook and "
                    "Threads for regular Data + AI updates. Follow @dataainews on Instagram for daily Data AI news.")
PINNED_COMMENT_TEXT = GUMROAD_LINE

# Honest pin-comment API limits (checked 23 Dec 2026): no official Meta API
# pins a comment on Instagram, Facebook Pages, or Threads. IG comment update
# only hides; FB Graph comment node has no pin field (is_pinned exists for
# Page *posts*, not comments); Threads API can reply but not pin. So the
# automation posts the Gumroad comment/reply first, records
# pin_status="manual_required", and pinning is a one-tap app action.
PIN_COMMENT_API = {
    "instagram": {"can_post_comment": True, "can_pin_via_api": False,
                  "note": "POST /{media-id}/comments; pin manually in app (up to 3)."},
    "facebook": {"can_post_comment": True, "can_pin_via_api": False,
                 "note": "POST /{video-id}/comments as Page; pin manually (1 per post)."},
    "threads": {"can_post_comment": True, "can_pin_via_api": False,
                "note": "Reply via threads container reply_to_id "
                        "(threads_manage_replies); no pin endpoint."},
}
