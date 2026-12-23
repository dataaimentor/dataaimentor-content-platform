"""PDF logo/design: real logo embedded, themes rotate per keyword."""
from content_platform.lead_magnet.per_reel import build_pdf, pdf_theme, _PDF_THEMES

SECTIONS = [("Concept", ["- point", "Q: scenario", "    SELECT 1;"]),
            ("Checklist", ["- [ ] verify"])]

def test_logo_image_embedded():
    pdf = build_pdf("Test Guide", "DENSERANK", SECTIONS)
    assert b"/Subtype /Image" in pdf and b"/Im1" in pdf
    assert pdf.startswith(b"%PDF")

def test_themes_rotate():
    names = {pdf_theme(k, k)[0] for k in
             ["DENSERANK","RAGPIPE","SPARKJOIN","AIRFLOW","KAFKA","SQL","LLM","ETL","DBT","SNOWFLAKE","VECTOR","AGENT"]}
    assert len(names) >= 4
    assert len(_PDF_THEMES) == 6
