import sys, unittest
from datetime import date, datetime, timezone, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from story_top_post import score, pick, hook_keyword, slot_for, IST

def m(id, likes=0, ins=None, days=1):
    ts = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    return {"id": id, "like_count": likes, "comments_count": 0, "timestamp": ts, "_insights": ins or {}}

class T(unittest.TestCase):
    def test_score_insights_beat_likes(self):
        self.assertGreater(score(m("a", ins={"views": 500, "saved": 5})), score(m("b", likes=50)))
    def test_pick_no_repeat_7d_and_next_top(self):
        today = date.today()
        state = {"history": [{"date": str(today), "media_id": "a"}]}
        got = pick([m("a", ins={"views": 999}), m("b", ins={"views": 10}), m("c", ins={"views": 50})], state, today)
        self.assertEqual(got["id"], "c")
    def test_pick_old_excluded(self):
        # slot2 distinct-eligible only; slot1 widens to guarantee >=1/day
        self.assertIsNone(pick([m("a", days=9)], {"history": []}, date.today(), "18"))
        self.assertEqual(pick([m("a", days=9)], {"history": []}, date.today(), "13")["id"], "a")
    def test_hook_keyword(self):
        h, k = hook_keyword("📘 Comment SQLJOIN and I'll DM you\nHook line")
        self.assertEqual(k, "SQLJOIN")
    def test_slots(self):
        self.assertEqual(slot_for(datetime(2026, 12, 26, 13, tzinfo=IST)), "13")
        self.assertEqual(slot_for(datetime(2026, 12, 26, 18, tzinfo=IST)), "18")
        self.assertEqual(slot_for(datetime(2026, 12, 26, 21, tzinfo=IST)), "21")
if __name__ == "__main__":
    unittest.main()
