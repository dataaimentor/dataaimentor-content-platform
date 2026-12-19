from content_platform.core.autonomous_loop import LoopPolicy, shrink_repair_spec, strict_visual_blockers

def test_shrink_dedupes_body_and_cards():
    spec={"keyword":"SQL","hook":"Stop doing this now","scenes":[{"scene_type":"hook","headline":"This very long headline will definitely overlap everything badly today","body":"This very long headline will definitely overlap. Real point here. Real point here.","checklist":["Card one is quite long text here exceeding limit yes indeed"]*2+["B","C","D"]}]}
    assert any("shrink" in b for b in strict_visual_blockers(spec))
    out=shrink_repair_spec(spec,2); scene=out["scenes"][0]
    assert len(scene["headline"].split())<=8 and len(scene["checklist"])<=3
    assert scene["body"]=="Real point here." and out["qa_repairs"]

def test_shorter_attempts():
    p=LoopPolicy.from_env(); assert p.max_attempts<=5 and p.deadline_seconds<=1200 and p.backoff_cap_seconds<=30

def test_initial_generation_fits_816_band():
    from content_platform.core.autonomous_loop import layout_est_px
    spec={"keyword":"CHECKS","hook":"Stop getting data quality wrong","scenes":[{"scene_type":"hook","headline":"Your pipeline passed but data failed badly","body":"Real point.","checklist":["Alpha","Beta","Gamma"]}]}
    assert layout_est_px(spec["scenes"][0]["headline"],3)==833
    out=shrink_repair_spec(spec,1); sc=out["scenes"][0]
    assert layout_est_px(sc["headline"],len(sc["checklist"]))<=816
    assert not [b for b in strict_visual_blockers(out) if "exceeds" in b]

def test_outro_spoken_keyword_follow_guaranteed():
    from content_platform.core.autonomous_loop import ensure_outro_cta
    spec={"keyword":"SQL","scenes":[{"scene_type":"hook","headline":"Stop this","body":"Point.","narration":"Stop this."}]}
    out=ensure_outro_cta(spec,"SQL"); narr=out["scenes"][-1]["narration"]
    assert "Comment SQL" in narr and "Follow @dataaimentor" in narr
    spec2={"keyword":"SQL","scenes":[{"scene_type":"cta","headline":"Comment SQL","body":"Free PDF.","narration":"Thanks for watching."}]}
    narr2=ensure_outro_cta(spec2,"SQL")["scenes"][0]["narration"]
    assert "Comment SQL" in narr2 and "Follow" in narr2
