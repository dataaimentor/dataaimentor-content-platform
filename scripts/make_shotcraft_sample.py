"""Platform sample v7: ShotCraft storyboard + real-execution visuals.
Usage: PYTHONPATH=src python scripts/make_shotcraft_sample.py [output_dir]
"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from content_platform.agents.motion_studio import MotionStudio
from content_platform.renderers.real_visuals import render_real_reel

TYPES = ["hook","promise","unlock","mechanism","unlock","mechanism","unlock","mechanism","payoff","cta"]
HEAD = ["TRUNCATE TRAP","3 conditions","Keep the table","Rollback must work","Rows restored","DROP deletes structure","Structure gone","Understand","All unlocked","Comment TRUNCATE"]
if __name__ == "__main__":
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "output" / "shotcraft-sample"
    spec = {"archetype":"motion_tutorial","topic":"SQL TRUNCATE rollback trap","scenes":[
        {"scene_type":t,"headline":h,"body":"real execution proof","narration":h,
         "duration_sec":3.4, **({"keyword":"TRUNCATE"} if t=="cta" else {})}
        for t,h in zip(TYPES,HEAD)]}
    n=0
    for sc in spec["scenes"]:
        if sc["scene_type"]=="mechanism":
            n+=1; sc["card_index"]=n; sc["terminal_lines"]=["BEGIN; TRUNCATE TABLE employees;"]
    spec = MotionStudio().run(spec)
    assert not spec["motion_studio"]["blockers"], spec["motion_studio"]["blockers"]
    out.mkdir(parents=True, exist_ok=True)
    (out/"storyboard.json").write_text(json.dumps(
        {"storyboard":spec["storyboard"],"skills":spec["motion_studio"]["skills_applied"]},indent=2))
    print(render_real_reel(ROOT, out))
    print("storyboard:", " -> ".join(b["recipe"] for b in spec["storyboard"]))
