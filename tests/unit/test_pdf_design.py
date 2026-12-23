from content_platform.lead_magnet.per_reel import build_pdf, dm_text, pdf_page_count, pdf_sections

def test_branded_pdf_design_and_pages():
    spec={"topic":"SQL RANK","hook":"Top 3 may have 4 rows.","learning_objective":"Use RANK correctly.",
          "scenes":[{"headline":"Ties","body":"RANK skips after ties."}]}
    brief={"topic":"SQL RANK","technical_explanation":"Ranking with ties diverges.",
           "key_concepts":["RANK","DENSE_RANK","ROW_NUMBER","PARTITION BY","ORDER BY","QUALIFY"],
           "practical_example":{"language":"sql","explanation":"Example:","code":"SELECT RANK() OVER (ORDER BY score DESC) FROM t;","expected_output":"Ties share rank."},
           "common_mistakes":["Dropping ties"],"official_references":[]}
    pdf=build_pdf("SQL RANK Guide","RANK",pdf_sections(spec,brief))
    assert pdf.startswith(b"%PDF-1.4")
    assert pdf_page_count(pdf)>=20
    for needle in [b"DATA AI MENTOR",b"Contents",b"gumroad",b"Page 2 of",b"CODE"]:
        assert needle in pdf, needle

def test_dm_text_promo():
    t=dm_text({"keyword":"RANK","title":"SQL RANK Guide","pages":26,"url":"https://x/y.pdf"})
    assert "gumroad.com" in t and "@dataainews" in t
