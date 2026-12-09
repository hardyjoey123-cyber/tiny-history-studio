"""Checks for the 2026-11-29 growth changes: topics steered by views, part 1/part 2, the comment question at the end,
and the weekly long video. Nothing real is touched (TOON_ROOT is a temporary folder)."""
import datetime as dt
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
os.environ.setdefault("TOON_ROOT", tempfile.mkdtemp(prefix="toon-test-"))
sys.path.insert(0, str(HERE))

from toon import audience, paths, stage, weekly, writer  # noqa: E402

# these tests write and delete config.toml, backlog.json and youtube.csv: never in the real studio folder
if Path(paths.ROOT).resolve() == HERE:
    raise unittest.SkipTest("TOON_ROOT must point at a temporary folder")


def _csv(rows):
    paths.FEEDBACK.mkdir(parents=True, exist_ok=True)
    old = (dt.date.today() - dt.timedelta(days=5)).isoformat()
    lines = ["episode,title,event,posted,youtube_views,likes,comments,checked"]
    lines += [f"{n},t,e,{old},{v},0,0,x" for n, v in rows]
    (paths.FEEDBACK / "youtube.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")


class Audience(unittest.TestCase):
    def tearDown(self):
        for f in (paths.FEEDBACK / "youtube.csv", paths.SERIES / "backlog.json"):
            if f.exists():
                f.unlink()

    def test_era_from_date(self):
        self.assertEqual(audience.era_of({"date": "around 2560 BC"}), "ancient")
        self.assertEqual(audience.era_of({"date": "24 August 79"}), "ancient")
        self.assertEqual(audience.era_of({"date": "1450s"}), "medieval")
        self.assertEqual(audience.era_of({"date": "16 December 1773"}), "early-modern")
        self.assertEqual(audience.era_of({"date": "15 April 1912"}), "modern")
        self.assertIsNone(audience.era_of({}))

    def test_no_change_without_enough_data(self):
        _csv([(1, 500)])
        free = [{"id": "a", "series": "x"}, {"id": "b", "series": "y"}]
        self.assertEqual(audience.rank(free, {"episodes": [{"number": 1, "series": "y"}]}), free)

    def test_better_kind_moves_up(self):
        _csv([(1, 900), (2, 1000), (3, 100), (4, 120), (5, 80)])
        c = {"episodes": [{"number": 1, "series": "wrong"}, {"number": 2, "series": "wrong"}, {"number": 3, "series": "lost"},
                          {"number": 4, "series": "lost"}, {"number": 5, "series": "lost"}, {"number": 6}]}
        free = [{"id": "a", "series": "lost"}, {"id": "b", "series": "wrong"}]
        self.assertEqual([i["id"] for i in audience.rank(free, c)], ["b", "a"])
        c["episodes"].append({"number": 7})                       # 8th episode: an explore turn keeps the backlog order
        c["episodes"].append({"number": 8})
        self.assertEqual([i["id"] for i in audience.rank(free, {"episodes": c["episodes"][:8]})], ["a", "b"])

    def test_strange_stories_before_textbook_ones(self):
        _csv([(1, 500)])
        free = [{"id": "famous", "pull": "famous"}, {"id": "plain"}, {"id": "odd", "pull": "strange"}]
        self.assertEqual([i["id"] for i in audience.rank(free, {"episodes": [{"number": 1}]})], ["odd", "plain", "famous"])

    def test_young_episodes_do_not_count(self):
        paths.FEEDBACK.mkdir(parents=True, exist_ok=True)
        today = dt.date.today().isoformat()
        (paths.FEEDBACK / "youtube.csv").write_text("episode,title,event,posted,youtube_views\n" +
                                                    "".join(f"{n},t,e,{today},{n * 100}\n" for n in range(1, 7)), encoding="utf-8")
        self.assertEqual(audience.weights({"episodes": []}), {})


class Parts(unittest.TestCase):
    def setUp(self):
        paths.write_json(paths.SERIES / "backlog.json", [{"id": "titanic", "event": "Titanic"}, {"id": "pyramids", "event": "Pyramids"}])

    def tearDown(self):
        (paths.SERIES / "backlog.json").unlink()

    def test_part_two_comes_right_after_part_one(self):
        c = {"episodes": [{"number": 8, "idea": "titanic", "event": "Titanic", "title": "Lifeboats", "summary": "the sinking",
                           "part": 1, "next_part": "the rescue by the Carpathia", "series": "plans-went-wrong"}]}
        idea = writer.next_idea(c)
        self.assertEqual(idea["id"], "titanic-part2")
        self.assertEqual(idea["part"], 2)
        self.assertIn("Carpathia", idea["angle"])
        c["episodes"].append({"number": 9, "idea": "titanic-part2", "part": 2})
        self.assertEqual(writer.next_idea(c)["id"], "pyramids")

    def test_format_and_rules_mention_parts_loop_and_comments(self):
        t = writer.format_text()
        for word in ('"part"', '"next_part"', '"end_question"', '"comment_question"', "LOOP:", "PARTS:", "COMMENTS:"):
            self.assertIn(word, t)

    def test_long_end_question_is_refused(self):
        self.assertTrue(any("end_question" in e for e in writer.story_problems({"end_question": "X" * 29})))


class Ending(unittest.TestCase):
    def test_end_text_choice(self):
        src = (HERE / "toon" / "stage.py").read_text(encoding="utf-8")
        self.assertIn('"PART 2 NEXT - FOLLOW!" if script.get("part") == 1', src)
        self.assertIn('script.get("end_question")', src)


class CloudWriter(unittest.TestCase):
    def test_cloud_uses_claude_even_when_codex_is_on_here(self):
        (paths.ROOT / "config.toml").write_text('[codex]\nenabled = true\n', encoding="utf-8")
        try:
            self.assertEqual(paths.config()["writer"]["engine"], "codex_cli")
            os.environ["GITHUB_ACTIONS"] = "true"
            self.assertNotEqual(paths.config()["writer"]["engine"], "codex_cli")
            self.assertNotEqual(paths.config()["review"]["vision"], "codex_cli")
        finally:
            os.environ.pop("GITHUB_ACTIONS", None)
            (paths.ROOT / "config.toml").unlink()


class Weekly(unittest.TestCase):
    def test_candidates_skip_episodes_already_used(self):
        posts = {str(n): {"status": "published"} for n in range(5, 13)}
        posts["13"] = {"status": "scheduled"}
        self.assertEqual(weekly.candidates({"made": [{"episodes": [5, 6]}]}, posts), [7, 8, 9, 10, 11, 12])

    def test_upload_text_has_chapters_and_best_story_first(self):
        posts = {"7": {"stats": {"views": 10}}, "8": {"stats": {"views": 900}}}
        items = [{"n": 7, "title": "Gutenberg", "seconds": 50.4}, {"n": 8, "title": "Lifeboats for Half", "seconds": 61}]
        title, desc = weekly.upload_text(items, posts)
        self.assertTrue(title.startswith("Lifeboats for Half + 1 More"))
        self.assertIn("0:00 Gutenberg", desc)
        self.assertIn("0:50 Lifeboats for Half", desc)
        self.assertNotIn("#shorts", desc)

    def test_only_sundays_unless_forced(self):
        monday = dt.date(2026, 11, 30)
        self.assertIsNone(weekly.make(monday))
        self.assertTrue((paths.DATA / "weekly.json").exists())   # the workflow commits it, so it always exists

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
    def test_joins_videos_into_one(self):
        from toon import publish
        vids = []
        for n in range(1, 6):
            d = paths.OUTPUT / f"Ep {n:03d} - Story {n}"
            d.mkdir(parents=True, exist_ok=True)
            (d / "post.txt").write_text("TITLE\nx\n", encoding="utf-8")
            v = d / f"ep{n}.mp4"
            paths.run([paths.ffmpeg(), "-y", "-f", "lavfi", "-i", "color=c=blue:s=1080x1920:r=30:d=40", "-f", "lavfi", "-i",
                       "sine=f=440:d=40", "-shortest", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", v])
            vids.append(v)
        paths.write_json(paths.DATA / "posts.json", {str(n): {"status": "published", "title": f"Story {n} | Tiny History"} for n in range(1, 6)})
        paths.write_json(paths.DATA / "weekly.json", {"made": []})
        try:
            rec = weekly.make(dt.date(2026, 12, 6))
            self.assertIsNotNone(rec)
            self.assertEqual(rec["episodes"], [1, 2, 3, 4, 5])
            out = paths.ROOT / rec["folder"]
            self.assertGreater(weekly.seconds(next(out.glob("*.mp4"))), 195)
            self.assertIn("2:40 Story 5", (out / "upload.txt").read_text(encoding="utf-8"))
            self.assertIsNone(weekly.make(dt.date(2026, 12, 6)))            # once a day only
        finally:
            (paths.DATA / "posts.json").unlink()
            for n in range(1, 6):
                shutil.rmtree(paths.OUTPUT / f"Ep {n:03d} - Story {n}", ignore_errors=True)
            shutil.rmtree(paths.OUTPUT / "Weekly", ignore_errors=True)
            (paths.DATA / "weekly.json").unlink()


if __name__ == "__main__":
    unittest.main()
