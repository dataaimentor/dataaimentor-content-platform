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
