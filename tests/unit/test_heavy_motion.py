from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def test_heavy_motion_layers():
    reel=(ROOT/"remotion/src/Reel.tsx").read_text()
    for token in ["particle field","moving grid","scan sweep","Continuous camera","whip","kinetic","spring({frame, fps: FPS, config: {damping: 10"]:
        assert token.lower() in reel.lower(), token
def test_motion_density_six():
    from content_platform.agents.motion_studio import CONTINUOUS_MOTION, MotionDensityCritic
    assert len(CONTINUOUS_MOTION)>=6
    r=MotionDensityCritic().review({"scenes":[{"scene_type":"hook","duration_sec":3}]})
    assert not r.blockers
