"""DATATRAP keyword DM mapping: registry entry + generated PDF + follow gate."""
from content_platform.lead_magnet.datatrap import KEYWORD, TITLE, ensure_datatrap
from content_platform.lead_magnet.per_reel import registry_entry_for


def test_datatrap_registered_and_pdf_generated(tmp_path):
    result = ensure_datatrap(root=tmp_path)
    entry = registry_entry_for(KEYWORD, tmp_path / "data/lead_magnet/registry.json")
    assert entry == result["entry"]
    assert entry["title"] == TITLE
    assert entry["url"].endswith("/data/lead_magnet/pdfs/reel-datatrap.pdf")
    pdf = tmp_path / "data/lead_magnet/pdfs/reel-datatrap.pdf"
    assert pdf.read_bytes().startswith(b"%PDF")
    # Idempotent: second run changes nothing.
    assert ensure_datatrap(root=tmp_path)["changed"] == []
