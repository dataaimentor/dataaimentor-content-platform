import json
from content_platform.agents.shotcraft import frame_qa, get_recipe, list_shots, storyboard
from content_platform.agents.motion_studio import MotionStudio
from content_platform.integrations.mcp_skill_server import call_tool, handle

def spec():
    types=["hook","promise","unlock","mechanism","unlock","mechanism","unlock","mechanism","payoff","cta"]
    return {"archetype":"motion_tutorial","topic":"SQL traps","scenes":[
        {"scene_type":t,"headline":"Claim here","body":"proof","narration":("Comment TRUNCATE for the free PDF. Follow @dataaimentor." if t=="cta" else "words here"),"duration_sec":3.5,
         **({"keyword":"TRUNCATE"} if t=="cta" else {})} for t in types]}

def test_recipes_cover_categories():
    cats={r["category"] for r in list_shots()}
    assert cats=={"opening","typography","ui-entrance","transition","camera","data","effects","interaction","rhythm","outro"}
    assert len(list_shots())>=30
    assert get_recipe("deck-deal-flyin")["category"]=="ui-entrance"

def test_storyboard_maps_every_beat():
    s=spec(); board=storyboard(s); s["storyboard"]=board
    assert len(board)==10 and board[0]["category"] in ("opening","typography")
    assert board[-1]["category"]=="outro"
    assert all(sc["shot_recipe"] for sc in s["scenes"])
    assert frame_qa(s)==[]

def test_motion_studio_attaches_storyboard():
    out=MotionStudio().run(spec())
    assert out["storyboard"] and "shotcraft" in out["motion_studio"]["skills_applied"]
    assert "storyboard_agent" in out["motion_studio"]["agents"]

def test_mcp_tools():
    assert call_tool("list_shots",{"category":"data"})
    assert call_tool("get_recipe",{"id":"beat-cut"})["category"]=="rhythm"
    r=call_tool("storyboard",{"spec":spec()}); assert len(r["storyboard"])==10
    resp=handle({"jsonrpc":"2.0","id":1,"method":"tools/list"})
    assert {t["name"] for t in resp["result"]["tools"]}>={"list_shots","get_recipe","storyboard","render_plan"}
