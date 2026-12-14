"""Checks for the made-up weird stories show (2026-12-14, Joey: "random weird stories", "they don't need to be true",
"nothing with history"). Nothing real is touched (TOON_ROOT is a temporary folder)."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent.parent
os.environ.setdefault("TOON_ROOT", tempfile.mkdtemp(prefix="toon-test-"))
sys.path.insert(0, str(HERE))

from toon import coach, package, paths, show, writer  # noqa: E402

if Path(paths.ROOT).resolve() == HERE:
    raise unittest.SkipTest("TOON_ROOT must point at a temporary folder")

REAL_FICTION = HERE / "series" / "fiction"


def _fiction_cfg():
    real = paths.config
    return mock.patch.object(paths, "config", lambda: {**real(), "show": {"kind": "fiction", "name": "Weird Little Stories"}})


class Swaps(unittest.TestCase):
    def test_every_swap_still_finds_its_text(self):
        for old, _ in writer.FICTION_SWAPS:
            self.assertEqual(writer.FORMAT.count(old), 1, old[:70])
        for start, end, _ in writer.FICTION_BLOCKS:
            i = writer.FORMAT.find(start)
            self.assertGreaterEqual(i, 0, start)
            self.assertGreater(writer.FORMAT.find(end, i), i, end)

    def test_fiction_rules_drop_the_history_rules(self):
        t = writer.fictionize(writer.FORMAT)
        for gone in ("ACCURACY:", "strongest TRUE one", "TELL THE PART NOBODY KNOWS", "every one checkable and sourced",
                     "close as the real period", "Pudding Lane", "national park service", "Magellan"):
            self.assertNotIn(gone, t)
        for there in ("MADE-UP, NOT HISTORY", "never a real person", "THE TWIST", "Never claim it is true", '"era": "modern"'):
            self.assertIn(there, t)

    def test_history_mode_is_unchanged(self):
        self.assertIn("ACCURACY:", writer.format_text("short", fiction=False))
        self.assertEqual(writer.system_prompt({"show": {"kind": "history"}}), writer.SYSTEM)

    def test_system_prompt_names_the_show(self):
        p = writer.system_prompt({"show": {"kind": "fiction", "name": "Weird Little Stories"}})
        self.assertIn("WEIRD LITTLE STORIES", p)
        self.assertIn("made-up weird story", p)


class Show(unittest.TestCase):
    def test_name_and_tag(self):
        cfg = {"show": {"kind": "fiction", "name": "Weird Little Stories"}}
        self.assertTrue(show.fiction(cfg))
        self.assertEqual(show.name(cfg), "WEIRD LITTLE STORIES")
        self.assertEqual(show.title_name(cfg), "Weird Little Stories")
        self.assertEqual(show.tag(cfg), "#weirdlittlestories")
        self.assertFalse(show.fiction({}))                       # no [show] = the old history show
        self.assertEqual(show.name({}), "TINY HISTORY")

    def test_old_episodes_are_history(self):
        self.assertEqual(show.episode_kind({"title": "Titanic"}), "history")
        self.assertEqual(show.episode_kind({"kind": "fiction"}), "fiction")

    def test_real_config_is_fiction(self):
        import tomllib
        cfg = tomllib.loads((HERE / "config.toml").read_text(encoding="utf-8"))
        self.assertEqual(cfg["show"]["kind"], "fiction")
        self.assertEqual(cfg["show"]["name"], "WEIRD LITTLE STORIES")


class Ideas(unittest.TestCase):
    def setUp(self):
        show.FICTION_DIR.mkdir(parents=True, exist_ok=True)
        for f in ("ideas.json", "series.json", "bible.md"):
            shutil.copy(REAL_FICTION / f, show.FICTION_DIR / f)

    def tearDown(self):
        shutil.rmtree(show.FICTION_DIR, ignore_errors=True)

    def test_real_ideas_are_well_formed(self):
        ideas = json.loads((REAL_FICTION / "ideas.json").read_text(encoding="utf-8"))
        series = {s["id"] for s in json.loads((REAL_FICTION / "series.json").read_text(encoding="utf-8"))["series"]}
        self.assertGreaterEqual(len(ideas), 30)
        self.assertEqual(len({i["id"] for i in ideas}), len(ideas))
        for i in ideas:
            self.assertIn(i["series"], series, i["id"])
            self.assertTrue(i["event"] and i["angle"], i["id"])

    def test_next_idea_is_a_made_up_story_not_a_history_part_two(self):
        c = {"episodes": [{"number": 60, "idea": "titanic", "event": "Titanic", "part": 1, "next_part": "the rescue"}]}
        with _fiction_cfg():
            idea = writer.next_idea(c)
        ids = [i["id"] for i in json.loads((REAL_FICTION / "ideas.json").read_text(encoding="utf-8"))]
        self.assertIn(idea["id"], ids)

    def test_invents_when_the_ideas_run_out(self):
        ids = [i["id"] for i in json.loads((REAL_FICTION / "ideas.json").read_text(encoding="utf-8"))]
        c = {"episodes": [{"number": n, "idea": i, "kind": "fiction"} for n, i in enumerate(ids, 70)]}
        with _fiction_cfg():
            idea = writer.next_idea(c)
        self.assertTrue(idea["id"].startswith("invented-"))
        self.assertIn("INVENT", idea["angle"])

    def test_covered_lists_only_made_up_stories(self):
        c = {"episodes": [{"number": 1, "title": "Titanic"}, {"number": 70, "kind": "fiction", "title": "The Line"}]}
        with _fiction_cfg():
            t = writer.covered_text(c)
        self.assertIn("The Line", t)
        self.assertNotIn("Titanic", t)

    def test_fiction_series_list(self):
        with _fiction_cfg():
            ids = {s["id"] for s in writer.series_list()}
            self.assertIn("things-alive", ids)
            self.assertIn("Things That Shouldn't Move", writer.format_text("short"))
            self.assertIn("WEIRD LITTLE STORIES", writer.bible_text())


class Checks(unittest.TestCase):
    def test_no_facts_or_sources_needed(self):
        s = {"kind": "fiction", "facts": ["a"], "shots": []}
        self.assertFalse(any("facts" in e for e in writer.fact_problems(s)))
        self.assertFalse(any("sources" in e for e in writer.story_problems(s)))
        h = {"facts": ["a"], "shots": []}
        self.assertTrue(any("facts" in e for e in writer.fact_problems(h)))
        self.assertTrue(any("sources" in e for e in writer.story_problems(h)))

    def test_reserve_history_script_is_not_used_for_fiction(self):
        d = paths.SERIES / "reserve"
        d.mkdir(parents=True, exist_ok=True)
        shutil.copy(HERE / "series" / "reserve" / "r01-wright-flight.json", d / "r01-wright-flight.json")
        try:
            with _fiction_cfg():
                self.assertIsNone(writer.reserve_script(80))
        finally:
            shutil.rmtree(d, ignore_errors=True)


class Packaging(unittest.TestCase):
    def test_fiction_hashtags(self):
        with _fiction_cfg():
            tags = package.hashtags({"kind": "fiction", "era": "modern", "hashtags": ["#history", "#bakery", "truestory"]})
        self.assertEqual(tags[0], "#weirdlittlestories")
        self.assertIn("#bakery", tags)
        for bad in ("#history", "#historytok", "#modernhistory", "#truestory", "#tinyhistory"):
            self.assertNotIn(bad, tags)

    def test_history_hashtags_unchanged(self):
        self.assertIn("#history", package.hashtags({"era": "modern"}))

    def test_fiction_sources_file_says_made_up(self):
        self.assertIn("made-up story", package.sources_md({"kind": "fiction", "title": "x", "facts": ["a"]}))


class Coach(unittest.TestCase):
    def test_history_lessons_are_not_given_to_the_fiction_writer(self):
        state = {"kind": "history", "lessons": [{"rule": "Name a famous person"}]}
        with _fiction_cfg(), mock.patch.object(coach, "load", lambda: state):
            self.assertEqual(coach.prompt_text(90), "")
        with mock.patch.object(coach, "load", lambda: state):
            self.assertIn("famous", coach.prompt_text(90))

    def test_fiction_coach_prompt(self):
        s = coach.SYSTEM_FICTION
        self.assertIn("made-up weird", s)
        self.assertNotIn("history cartoons", s)


if __name__ == "__main__":
    unittest.main()


class NoNameInVideos(unittest.TestCase):
    """Joey 2026-12-14: "Hide it in the videos" -> [show] logo = false, draw_logo draws nothing."""

    def test_setting(self):
        from toon import show
        self.assertTrue(show.logo({"show": {}}))
        self.assertFalse(show.logo({"show": {"logo": False}}))
        import tomllib
        from pathlib import Path
        real = tomllib.loads((Path(__file__).resolve().parent.parent / "config.toml").read_text(encoding="utf-8"))
        self.assertFalse(show.logo(real))

    def test_draw_logo_off(self):
        import skia
        from toon import render
        old = render.SHOW_LOGO
        try:
            for on, expect_ink in ((True, True), (False, False)):
                render.SHOW_LOGO = on
                surf = skia.Surface(1080, 600)
                c = surf.getCanvas()
                c.clear(skia.ColorTRANSPARENT)
                render.draw_logo(c, 540, 330, 0.9)
                px = surf.makeImageSnapshot().toarray()
                self.assertEqual(bool(px[..., 3].max() > 0), expect_ink)
        finally:
            render.SHOW_LOGO = old
