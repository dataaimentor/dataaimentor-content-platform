import sys; sys.path.insert(0, "src")
from content_platform.crosspost.guides_crosspost import adapt_caption, Registry

CAP = "📘 Comment PARQUET and I'll DM you the free 30-page Parquet PDF\n\nHook line\nBody #data"

def test_fb_cta_no_dm_promise_no_pdf_link():
    t = adapt_caption(CAP, "PARQUET", "facebook")
    assert t.startswith("📘 Comment PARQUET and I'll DM you the free PDF")
    assert ".pdf" not in t and "Hook line" in t

def test_threads_500_cap():
    assert len(adapt_caption(CAP + "x" * 900, "PARQUET", "threads")) <= 500

def test_registry_claim_once(tmp_path=None):
    import tempfile, pathlib
    p = pathlib.Path(tempfile.mkdtemp()) / "r.json"; r = Registry(p)
    assert r.claim("reel-x", "threads") and not r.claim("reel-x", "threads")
    assert r.claim("reel-x", "facebook")

if __name__ == "__main__":
    test_fb_cta_no_dm_promise_no_pdf_link(); test_threads_500_cap(); test_registry_claim_once()
    print("3 passed")

# --- Gumroad / follow-all-three / pinned comment / FB Messenger gate ---
from content_platform.promo import GUMROAD_LINE, PIN_COMMENT_API
from content_platform.crosspost import fb_comment_dm as dm

def test_fb_caption_gumroad_follow_footer_before_hashtags():
    t = adapt_caption(CAP + "\n\n#spark #data", "PARQUET", "facebook")
    assert GUMROAD_LINE in t
    assert "Instagram, Facebook and Threads" in t
    assert t.index(GUMROAD_LINE) < t.index("#spark")
    assert t.count("dataaimentor.gumroad.com") == 1

def test_threads_caption_keeps_gumroad_within_500():
    t = adapt_caption(CAP + "x" * 900, "PARQUET", "threads")
    assert len(t) <= 500 and GUMROAD_LINE in t
    assert "Instagram, Facebook and Threads" in t
    assert t.startswith("📘 Free PDF: comment PARQUET")

def test_pin_comment_api_honest_limits():
    for platform in ("instagram", "facebook", "threads"):
        assert PIN_COMMENT_API[platform]["can_post_comment"]
        assert not PIN_COMMENT_API[platform]["can_pin_via_api"]

def test_fb_gate_private_reply_no_pdf_follow_all_three():
    assert "reel-" not in dm.PRIVATE_REPLY_TEXT
    assert ".pdf" not in dm.PRIVATE_REPLY_TEXT
    for name in ("Instagram", "Facebook", "Threads"):
        assert name in dm.PRIVATE_REPLY_TEXT
    assert "I'm following" in dm.PRIVATE_REPLY_TEXT

def test_fb_gate_advance_tap_delivers_pdf_and_gumroad():
    e = {"status": "awaiting-follow-tap", "pdf_url": "https://x/reel-a.pdf"}
    status, reply = dm.advance(e, "I'm following ✅")
    assert status == "delivered" and "reel-a.pdf" in reply
    assert GUMROAD_LINE in reply and "Threads" in reply

def test_fb_gate_reask_once_then_deliver():
    e = {"status": "awaiting-follow-tap", "pdf_url": "https://x/reel-a.pdf"}
    status, reply = dm.advance(e, "hi")
    assert status == "awaiting-reask" and "reel-a.pdf" not in reply
    e["status"] = status
    status, reply = dm.advance(e, "ok")
    assert status == "delivered" and "reel-a.pdf" in reply
    assert dm.advance({"status": "delivered", "pdf_url": "u"}, "x") == ("delivered", None)

def test_seeded_optimizing_registry_blocks_duplicate():
    import json, pathlib
    reg = json.loads(pathlib.Path("data/crosspost/registry.json").read_text())
    tag = "reel-2026-12-23-optimizing-spark-job-with-parquet-partit"
    for platform in ("facebook", "threads"):
        rec = reg[f"{tag}:{platform}"]
        assert rec["status"] == "published" and rec["keyword"] == "OPTIMIZING"
        assert rec["pdf_url"].endswith("reel-optimizing.pdf")
    assert reg[f"{tag}:facebook"]["id"] == "1184682484270894"

def test_fb_poller_dry_run_idle_without_secrets():
    import os
    old = {k: os.environ.pop(k, None) for k in
           ("FB_PAGE_ID", "FB_PAGE_ACCESS_TOKEN")}
    try:
        assert "dry-run" in dm.run(dry_run=True)[0]
        assert "dry-run" in dm.run(dry_run=False)[0]  # no secrets = idle
    finally:
        for k, v in old.items():
            if v is not None: os.environ[k] = v
