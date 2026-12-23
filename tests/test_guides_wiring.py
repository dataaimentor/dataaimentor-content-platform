import json, os, sys
sys.path.insert(0, "src")
from content_platform.core.autonomous_loop import ensure_opening_cta, strict_visual_blockers
from content_platform.guides_lesson.adapter import build_lesson
from content_platform.publishing.meta_adapter import MetaPublishingAdapter
from content_platform.publishing.executor import record_publish_tags

BRIEF={"topic":"Spark partitioning","learning_objective":"Partition before the shuffle",
 "technical_explanation":"Small files explode shuffle cost. Partition by date first. Verify output counts after every run."}
SPEC={"topic":"Spark partitioning","hook":"Your Spark job is slow for 1 reason",
 "scenes":[{"scene_type":"concept","headline":"Small files, huge shuffle",
   "body":"Thousands of tiny files force thousands of tasks.",
   "narration":"Thousands of tiny files force thousands of tasks and the shuffle explodes in production.",
   "items":["Tiny files","Huge shuffle"]},
  {"scene_type":"code","headline":"Partition first","body":"Write partitioned output.",
   "narration":"Partition by date before writing, so readers skip whole folders instead of scanning everything.",
   "code":["df.write.partitionBy('dt')"]},
  {"scene_type":"compare","headline":"Before vs after","body":"Scan all vs scan one day.",
   "narration":"Before, every query scans everything. After, it reads one day and finishes fast.",
   "items":["Before: full scan","After: one day"]}]}

def test_lesson_no_keyword_opening_no_locked():
    lesson=build_lesson(SPEC,BRIEF,"PARTITION")
    assert "PARTITION" not in lesson.scenes[0].narration
    assert "PARTITION" in lesson.scenes[-1].narration
    assert lesson.scenes[-1].type=="recap" and 5<=len(lesson.scenes)<=9

def test_ensure_opening_guides():
    spec={"guides_lesson":{},"format":"guides_lesson","hook":"Stop breaking Spark",
     "scenes":[{"scene_type":"hook","headline":"Stop breaking Spark",
       "narration":"Stop breaking Spark. Comment PARTITION for the free PDF."}]}
    out=ensure_opening_cta(spec,"PARTITION")
    assert "PARTITION" not in out["scenes"][0]["narration"]
    assert out["poster"]["duration_sec"]==1.0

def test_strict_no_keyword_first3s_for_guides():
    lesson=build_lesson(SPEC,BRIEF,"PARTITION")
    spec={"guides_lesson":lesson.tags(),"format":"guides_lesson","keyword":"PARTITION",
     "hook":lesson.hook,"poster":{"headline":lesson.hook,"keyword":"PARTITION","duration_sec":1.0},
     "scenes":[{"scene_type":s.type,"headline":s.headline,"body":s.body,
       "narration":s.narration,"items":s.items} for s in lesson.scenes],
     "outro":{"headline":"Comment PARTITION","narration":"Comment PARTITION. Follow @dataaimentor.",
       "keyword":"PARTITION","follow":"Follow @dataaimentor","logo":True}}
    blockers=strict_visual_blockers(spec)
    assert not any("first 3s" in b or "spoken in" in b for b in blockers), blockers

def test_meta_cover_thumb_share():
    calls=[]
    def transport(method,url,headers,data,timeout):
        calls.append((url,data))
        if "media_publish" in url: return 200,{"id":"123"}
        if "status_code" in url: return 200,{"status_code":"FINISHED"}
        if "fields=" in url: return 200,{"permalink":"https://x","timestamp":"t"}
        if "/media" in url: return 200,{"id":"cont1"}
        return 200,{"status_code":"FINISHED"}
    a=MetaPublishingAdapter(ig_user_id="1",access_token="t",transport=transport,sleep_fn=lambda s:None)
    a.publish_reel("https://example.com/v.mp4","cap",cover_url="https://example.com/c.jpg")
    params=calls[0][1]
    assert params["cover_url"].endswith("c.jpg") and params["share_to_feed"]=="true"
    calls.clear()
    a.publish_reel("https://example.com/v.mp4","cap")
    assert calls[0][1]["thumb_offset"]=="250"

def test_record_publish_tags(tmp_path,monkeypatch):
    monkeypatch.setenv("ANALYTICS_REGISTRY_DIR",str(tmp_path))
    record_publish_tags({"content_id":"c1","format":"reel","keyword":"PARTITION",
      "publish_tags":{"hook_pattern":"mistake","archetype":"guides_lesson"}},"999","2026-12-24")
    tags=json.loads((tmp_path/"publish_tags.json").read_text())
    hist=json.loads((tmp_path/"analytics_history.json").read_text())
    assert tags["999"]["archetype"]=="guides_lesson"
    assert hist["records"][0]["media_id"]=="999"

def test_no_locked_scaffolding():
    src=open("src/content_platform/generators/reel_generator.py").read()
    assert "fixes. Locked" not in src and "All unlocked" not in src
    pipe=open("src/content_platform/core/pipeline.py").read()
    assert "apply_song_mode" not in pipe and "build_lesson" in pipe

def test_poster_outro_structure():
    from content_platform.guides_lesson.contract import POSTER_SECONDS, OUTRO_SECONDS, validate
    from content_platform.guides_lesson.renderer import draw_poster, draw_outro
    lesson=build_lesson(SPEC,BRIEF,"PARTITION")
    assert POSTER_SECONDS==1.0 and OUTRO_SECONDS==1.0
    assert lesson.poster_seconds==1.0 and lesson.outro_seconds==1.0
    assert validate(lesson)==[]
    assert draw_poster(lesson).size==(1080,1920)
    assert draw_outro(lesson).size==(1080,1920)
    pipe=open("src/content_platform/core/pipeline.py").read()
    assert '"duration_sec": 1.0' in pipe and "dur - 2.0" in pipe
