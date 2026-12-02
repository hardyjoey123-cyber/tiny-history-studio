"""Checks for the Shorts Coach (toon/coach.py, 2026-12-01). No AI call is made and nothing real is touched
(TOON_ROOT is a temporary folder)."""
import datetime as dt
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent.parent
os.environ.setdefault("TOON_ROOT", tempfile.mkdtemp(prefix="toon-test-"))
sys.path.insert(0, str(HERE))

from toon import coach, paths, writer  # noqa: E402

if Path(paths.ROOT).resolve() == HERE:
    raise unittest.SkipTest("TOON_ROOT must point at a temporary folder")

TODAY = dt.date(2026, 12, 10)

SCRIPT = {"title": "Paid in Beer", "yt_title": "The Pyramid Builders Were Paid in Beer", "series": "lost-and-found", "era": "ancient",
          "length": "long", "hook": "PAID IN BEER", "guess": {"line": 2}, "shots": [
              {"scene": {"type": "atlas", "map": "egypt"}, "beats": [{"type": "line", "text": "They were paid in beer."}]},
              {"beats": [{"type": "line", "text": "Four litres a day."}, {"type": "act"}]}]}


def _files(rows, studio=()):
    paths.FEEDBACK.mkdir(parents=True, exist_ok=True)
    yt = ["episode,title,event,posted,youtube_views,likes,comments,checked"]
    yt += [f"{n},T{n} | Tiny History,e{n},{d},{v},1,0,x" for n, d, v in rows]
    (paths.FEEDBACK / "youtube.csv").write_text("\n".join(yt) + "\n", encoding="utf-8")
    st = ["episode,age_hours,stayed_to_watch_pct,avg_pct_viewed,subs_gained,avg_view_seconds,views,checked"]
    st += [f"{n},latest,,{p},0,{s},0,x" for n, p, s in studio]
    (paths.FEEDBACK / "youtube-studio.csv").write_text("\n".join(st) + "\n", encoding="utf-8")


class Coach(unittest.TestCase):
    def tearDown(self):
        for f in (coach.STATE, coach.REPORT, coach.TRAITS, paths.FEEDBACK / "youtube.csv", paths.FEEDBACK / "youtube-studio.csv"):
            if f.exists():
                f.unlink()

    def test_traits(self):
        t = coach.traits_of(SCRIPT)
        self.assertEqual(t["title"], "The Pyramid Builders Were Paid in Beer")
        self.assertEqual(t["first_line"], "They were paid in beer.")
        self.assertEqual(t["lines"], 2)
        self.assertIn("map", t["extras"])
        self.assertIn("guess", t["extras"])

    def test_gather_joins_numbers_and_traits(self):
        _files([(5, "2026-12-01", 210), (9, "2026-12-09", 1400)], [(5, 36.6, 17)])
        coach.record(5, SCRIPT)
        rows = coach.gather(TODAY)
        self.assertEqual([r["episode"] for r in rows], [5, 9])
        self.assertTrue(rows[0]["settled"])
        self.assertFalse(rows[1]["settled"])              # one day old: still growing
        self.assertEqual(rows[0]["avg_pct_viewed"], 36.6)
        self.assertEqual(rows[0]["first_line"], "They were paid in beer.")
        self.assertEqual(rows[0]["title"], "T5")

    def test_nothing_for_writer_until_coach_ran(self):
        self.assertEqual(coach.prompt_text(5), "")

    def test_accept_caps_and_starts_a_test(self):
        ans = {"lessons": [{"rule": f"rule {i} " + "x" * 400, "why": "w", "from": "numbers"} for i in range(9)],
               "test": {"change": "open on the object, not a person", "measure": "avg % viewed"},
               "online": [{"idea": "loops help", "url": "https://support.google.com/youtube"}], "report": "ok"}
        with mock.patch.object(coach, "next_episode_number", return_value=21):
            st = coach.accept(ans, {}, [], TODAY)
        self.assertEqual(len(st["lessons"]), coach.MAX_LESSONS)
        self.assertLessEqual(max(len(l["rule"]) for l in st["lessons"]), coach.MAX_CHARS)
        self.assertEqual(st["test"]["from_episode"], 21)
        coach.paths.write_json(coach.STATE, st)
        self.assertIn("THIS EPISODE IS PART OF A TEST", coach.prompt_text(22))
        self.assertNotIn("PART OF A TEST", coach.prompt_text(24))
        self.assertIn("rule 0", coach.prompt_text(30))
        self.assertTrue(coach.stamp(23)["test"])

    def test_running_test_is_not_replaced(self):
        old = {"lessons": [{"rule": "a"}], "test": {"change": "old", "from_episode": 20, "episodes": 3}}
        ans = {"lessons": [], "test": {"change": "new", "measure": "m"}, "online": [], "report": ""}
        with mock.patch.object(coach, "next_episode_number", return_value=21):
            st = coach.accept(ans, old, [], TODAY)
        self.assertEqual(st["test"]["change"], "old")
        self.assertEqual(st["history"][-1]["lessons"], [{"rule": "a"}])

    def test_run_uses_one_call_with_web_search_and_writes_report(self):
        _files([(5, "2026-12-01", 210)])
        seen = {}

        def fake_call(extra, system, prompt, cfg):
            seen["extra"], seen["prompt"] = extra, prompt
            return {"lessons": [{"rule": "Open on a surprising object", "why": "hits did", "from": "both"}],
                    "test": None, "online": [], "report": "Short report."}
        calls = []
        with mock.patch.object(writer, "_call", fake_call):
            note = coach.run(lambda: calls.append(1) or True, {"writer": {}}, today=TODAY)
            again = coach.run(lambda: calls.append(1) or True, {"writer": {}}, today=TODAY)
        self.assertIn("1 lessons", note)
        self.assertEqual(again, "already ran today")
        self.assertEqual(len(calls), 1)
        self.assertIn("WebSearch", seen["extra"])
        self.assertIn("ONLY 1 SETTLED", seen["prompt"])
        self.assertIn("Open on a surprising object", coach.REPORT.read_text(encoding="utf-8"))
        self.assertIn("Open on a surprising object", writer.coach_text(99))

    def test_run_respects_budget_and_off_switch(self):
        self.assertEqual(coach.run(lambda: False, {"writer": {}}, today=TODAY), "no AI calls left today")
        self.assertIn("off", coach.run(lambda: True, {"writer": {}, "coach": {"enabled": False}}, today=TODAY))


if __name__ == "__main__":
    unittest.main()
