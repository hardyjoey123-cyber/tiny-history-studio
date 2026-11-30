"""Checks for Joey's "10 things to make the videos better" (2026-11-29): shorter titles, closest anniversary, History
Myths, guess moments, the owl, big faces, sequels to hits, YouTube watch-time numbers and Reels/TikTok copies.
Nothing real is touched (TOON_ROOT is a temporary folder; fake web services only)."""
import datetime as dt
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
os.environ.setdefault("TOON_ROOT", tempfile.mkdtemp(prefix="toon-test-"))
sys.path.insert(0, str(HERE))

from toon import analytics, audience, package, paths, publish, stage, writer  # noqa: E402

if Path(paths.ROOT).resolve() == HERE:
    raise unittest.SkipTest("TOON_ROOT must point at a temporary folder")


def pilot():
    return json.loads((HERE / "series" / "pilot.json").read_text(encoding="utf-8"))


class Titles(unittest.TestCase):
    def test_no_show_name_on_the_end(self):
        self.assertEqual(package.youtube_title({"yt_title": "Australia Lost a War to Emus"}), "Australia Lost a War to Emus")

    def test_queued_post_loses_old_suffix(self):
        d = paths.OUTPUT / "Ep 099 - X"
        d.mkdir(parents=True, exist_ok=True)
        (d / "post.txt").write_text("TITLE\nThe Emu War | Tiny History\n\nDESCRIPTION\nd\n\nHASHTAGS\n#history #historytok\n", encoding="utf-8")
        post = publish.read_post(d)
        self.assertEqual(post["title"], "The Emu War")
        self.assertIn("#historytok", post["other_text"])          # TikTok/Reels keep every tag
        self.assertNotIn("#shorts", post["other_text"])


class Topics(unittest.TestCase):
    def setUp(self):
        paths.SERIES.mkdir(parents=True, exist_ok=True)
        self.backlog = paths.SERIES / "backlog.json"

    def tearDown(self):
        for f in (self.backlog, paths.FEEDBACK / "youtube.csv"):
            f.unlink(missing_ok=True)

    def test_closest_anniversary_wins_and_a_day_after_counts(self):
        paths.write_json(self.backlog, [{"id": "plain"}, {"id": "far", "anniversary": "12-09"},
                                        {"id": "napoleon", "anniversary": "12-02"}])
        idea = writer.next_idea({"episodes": []}, dt.date(2026, 12, 3))
        self.assertEqual(idea["id"], "napoleon")                   # 1 day after beats 6 days before
        self.assertIn("after the anniversary", idea["angle"])
        idea = writer.next_idea({"episodes": []}, dt.date(2026, 12, 2))
        self.assertTrue(idea["on_this_day"])
        self.assertEqual(writer.next_idea({"episodes": []}, dt.date(2026, 6, 1))["id"], "plain")

    def test_anniversary_across_new_year(self):
        paths.write_json(self.backlog, [{"id": "plain"}, {"id": "ellis", "anniversary": "01-01"}])
        self.assertEqual(writer.next_idea({"episodes": []}, dt.date(2026, 12, 29))["id"], "ellis")

    def test_real_backlog_has_myths_and_valid_series(self):
        ids = {s["id"] for s in json.loads((HERE / "series" / "series.json").read_text(encoding="utf-8"))["series"]}
        self.assertIn("history-myths", ids)
        backlog = json.loads((HERE / "series" / "backlog.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(sum(1 for i in backlog if i.get("series") == "history-myths"), 5)
        self.assertEqual(len({i["id"] for i in backlog}), len(backlog))
        for i in backlog:
            self.assertIn(i.get("series"), ids, i["id"])


class Sequel(unittest.TestCase):
    def tearDown(self):
        for f in (paths.FEEDBACK / "youtube.csv", paths.SERIES / "backlog.json"):
            f.unlink(missing_ok=True)

    def _csv(self, rows):
        paths.FEEDBACK.mkdir(parents=True, exist_ok=True)
        old = (dt.date.today() - dt.timedelta(days=5)).isoformat()
        (paths.FEEDBACK / "youtube.csv").write_text("episode,title,event,posted,youtube_views,likes,comments,checked\n" +
                                                    "".join(f"{n},t,e,{old},{v},0,0,x\n" for n, v in rows), encoding="utf-8")

    def test_a_clear_hit_gets_one_sequel(self):
        self._csv([(1, 200), (2, 210), (3, 1500), (4, 190)])
        c = {"episodes": [{"number": n, "title": f"T{n}", "event": f"E{n}", "series": "plans-went-wrong"} for n in range(1, 5)]}
        paths.write_json(paths.SERIES / "backlog.json", [{"id": "next"}])
        idea = writer.next_idea(c)
        self.assertEqual(idea["id"], "sequel-ep3")
        self.assertEqual(idea["series"], "plans-went-wrong")
        c["episodes"].append({"number": 5, "idea": "sequel-ep3"})
        self.assertEqual(writer.next_idea(c)["id"], "next")        # only one sequel per hit

    def test_no_sequel_for_small_numbers(self):
        self._csv([(1, 20), (2, 21), (3, 150), (4, 19)])
        c = {"episodes": [{"number": n} for n in range(1, 5)]}
        self.assertIsNone(audience.winner(c))


class Moments(unittest.TestCase):
    def lines(self):
        return [{"who": "narrator", "t0": i * 4.0, "t1": i * 4.0 + 3.5} for i in range(10)]

    def test_guess_answer_and_owl_land_on_their_lines(self):
        out = stage.moments({"guess": {"line": 2, "answer_line": 8, "text": "Guess how long?"},
                             "mascot": {"line": 5, "mood": "laugh"}}, self.lines())
        self.assertEqual(out["guess"]["t"], 4.0)
        self.assertEqual(out["guess"]["text"], "GUESS HOW LONG?")
        self.assertEqual(out["answer"]["t"], 28.0)
        self.assertEqual(out["mascot"]["mood"], "laugh")

    def test_bad_values_are_left_out(self):
        out = stage.moments({"guess": {"line": 8, "answer_line": 2, "text": "x"}, "mascot": {"line": 1}}, self.lines())
        self.assertEqual(out, {})
        self.assertEqual(stage.moments({"mascot": {"line": 99}}, self.lines()), {})

    def test_writer_asks_for_them(self):
        s = pilot()
        s.pop("mascot", None)
        s.pop("guess", None)
        errs = " ".join(writer.craft_problems(s))
        self.assertIn("'guess'", errs)
        self.assertIn("'mascot'", errs)
        s = pilot()
        s["guess"] = {"line": 9, "answer_line": 3, "text": "GUESS?"}
        self.assertIn("must come before", " ".join(writer.craft_problems(s)))

    def test_new_faces_and_emotes_exist(self):
        from toon.rigs import EXPRESSIONS
        self.assertTrue({"shocked", "jaw_drop"} <= set(EXPRESSIONS))
        self.assertTrue({"sweat_burst", "steam", "dizzy", "idea"} <= stage.EMOTES)


class Analytics(unittest.TestCase):
    def test_video_ids(self):
        self.assertEqual(analytics.video_id("https://www.youtube.com/shorts/Z1I2rBv8RRA"), "Z1I2rBv8RRA")
        self.assertEqual(analytics.video_id("https://www.youtube.com/watch?v=U9A0GTIO-oA"), "U9A0GTIO-oA")
        self.assertIsNone(analytics.video_id(None))

    def test_merge_keeps_typed_rows_and_adds_marks_once(self):
        now = dt.datetime(2026, 12, 1, 12, 0)
        rows = [{"episode": "5", "age_hours": "24", "avg_pct_viewed": "61", "stayed_to_watch_pct": "70"}]
        nums = {"avg_pct_viewed": 55.2, "subs_gained": 1, "avg_view_seconds": 33, "views": 300}
        rows = analytics.merge(rows, "5", 50.0, nums, now)
        rows = analytics.merge(rows, "5", 52.0, nums, now)
        five = {r["age_hours"]: r for r in rows if r["episode"] == "5"}
        self.assertEqual(five["24"]["stayed_to_watch_pct"], "70")         # Joey's row stays
        self.assertEqual(five["48"]["avg_pct_viewed"], 55.2)
        self.assertEqual(sum(1 for r in rows if r["age_hours"] == "latest"), 1)

    def test_refresh_without_keys_says_so(self):
        old = {k: os.environ.pop(k, None) for k in analytics.KEYS}
        try:
            self.assertIn("not connected", analytics.refresh())
        finally:
            for k, v in old.items():
                if v is not None:
                    os.environ[k] = v


class Extras(unittest.TestCase):
    def test_only_known_networks_are_used(self):
        p = {"extra_channels": ["instagram:ig1", "tiktok:tt1", "pinterest:pin1", "facebook:", "nonsense"]}
        self.assertEqual(publish.extra_channels(p), [("instagram", "ig1"), ("tiktok", "tt1")])

    def test_booking_extras_and_holding_the_video(self):
        sent = []

        def fake_gql(k, query, variables):
            sent.append(variables["input"])
            return {"createPost": {"__typename": "PostActionSuccess", "post": {"id": f"x{len(sent)}"}}}
        real = publish.gql
        publish.gql = fake_gql
        try:
            v = {}
            post = {"title": "Emus Won", "text": "yt text", "other_text": "Emus Won\n\nd\n\n#history"}
            publish.book_extras({}, {"extra_channels": ["instagram:ig1", "tiktok:tt1"]}, v, "https://h/v.mp4", post,
                                dt.datetime(2026, 12, 1, 11, 0), False)
        finally:
            publish.gql = real
        self.assertEqual(sent[0]["metadata"], {"instagram": {"type": "reel", "shouldShareToFeed": True}})
        self.assertEqual(sent[1]["metadata"], {"tiktok": {"title": "Emus Won"}})
        self.assertEqual(sent[0]["mode"], "customScheduled")
        self.assertTrue(publish.extras_pending(v))


if __name__ == "__main__":
    unittest.main()
