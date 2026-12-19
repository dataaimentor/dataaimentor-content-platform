import sys; sys.path.insert(0,'src')
from content_platform.core.autonomous_loop import shrink_repair_spec
def test_empty_body_never():
    spec={"topic":"Spark Skew","keyword":"SKEW","scenes":[{"scene_type":"hook","headline":"Spark skew kills jobs","body":"Spark skew kills jobs.","narration":"x","cards":[]},{"scene_type":"mechanism","headline":"Step","body":"","narration":"","cards":[]}]}
    shrink_repair_spec(spec,1)
    assert all(len(s["body"])>=5 for s in spec["scenes"])
