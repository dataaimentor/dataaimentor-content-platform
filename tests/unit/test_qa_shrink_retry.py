from content_platform.core.autonomous_loop import LoopPolicy, shrink_repair_spec, strict_visual_blockers

def test_shrink_dedupes_body_and_cards():
    spec={"keyword":"SQL","hook":"Stop doing this now","scenes":[{"scene_type":"hook","headline":"This very long headline will definitely overlap everything badly today","body":"This very long headline will definitely overlap. Real point here. Real point here.","checklist":["Card one is quite long text here exceeding limit yes indeed"]*2+["B","C","D"]}]}
    assert any("shrink" in b for b in strict_visual_blockers(spec))
    out=shrink_repair_spec(spec,2); scene=out["scenes"][0]
    assert len(scene["headline"].split())<=8 and len(scene["checklist"])<=3
    assert scene["body"]=="Real point here." and out["qa_repairs"]

def test_shorter_attempts():
    p=LoopPolicy.from_env(); assert p.max_attempts<=5 and p.deadline_seconds<=1200 and p.backoff_cap_seconds<=30
