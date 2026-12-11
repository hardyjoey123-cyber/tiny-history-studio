"""Explainer upgrade (2026-11-30 brief, Timeless Momentz as the visual reference): working machines with hands on the
handle, side-by-side versus panels, white captions, 30-45 s target, voice takes checked before rendering."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from toon import machines, render, stage, voice, writer  # noqa: E402

PRESS_SHOT = {
    "id": "pull", "does": "Peter pulls the bar; the platen comes down.",
    "scene": {"type": "indoor", "style": "print_shop", "floor": "wood",
              "props": [{"kind": "printing_press", "id": "press", "x": 0.42, "depth": "near"}]},
    "place": [{"who": "peter", "x": 0.62, "facing": "left"}],
    "cam": {"on": ["peter", "@press"], "zoom": 1.4},
    "beats": [
        {"type": "prop", "id": "press", "to": {"pull": 1}, "dur": 1.2, "by": "peter", "sfx": "press", "wait": False},
        {"type": "line", "who": "narrator", "text": "He pulls the bar and the platen comes down.", "tone": "curious"},
        {"type": "prop", "id": "press", "to": {"pull": 0, "printed": 1}, "dur": 0.8, "by": "peter"},
        {"type": "versus", "a": {"label": "By hand", "count": 1, "icon": "quill"}, "b": {"label": "Press", "count": 180, "icon": "press"},
         "dur": 3, "wait": False},
        {"type": "line", "who": "narrator", "text": "One hundred eighty Bibles instead of one.", "tone": "reveal", "stress": ["eighty"]},
    ]}
CAST = {"peter": {"name": "a pressman", "skin": "fair", "hair": "short", "hair_color": "brown", "beard": "none", "hat": "cap",
                  "outfit": "coat", "color": "blue", "accent": "white", "prop": "none"}}


def tl_for(shot=PRESS_SHOT):
    s = {"number": 990, "title": "t", "cast": CAST, "shots": [json.loads(json.dumps(shot))]}
    return s, stage.compile_timeline(s, stage.estimate_audio(s))


class Machines(unittest.TestCase):
    def test_controls_tween_and_the_press_starts_closed(self):
        _, tl = tl_for()
        sh = tl["shots"][0]
        start = stage.prop_at(sh, "press", 0.0)["set"]
        self.assertEqual(start["bed"], 1.0)                      # carriage under the platen by default
        self.assertEqual(start["pull"], 0.0)
        op = sh["operate"][0]
        mid = stage.prop_at(sh, "press", (op["t0"] + op["t1"]) / 2)["set"]["pull"]
        self.assertTrue(0.2 < mid < 0.8)
        self.assertAlmostEqual(stage.prop_at(sh, "press", op["t1"] + 0.01)["set"]["pull"], 1.0, places=2)

    def test_hands_are_on_the_handle_while_pulling(self):
        _, tl = tl_for()
        sh = tl["shots"][0]
        op = sh["operate"][0]
        t = (op["t0"] + op["t1"]) / 2
        poses = stage.poses_at(tl, sh, t)
        ctx = {"props": {i: stage.prop_at(sh, i, t) for i in sh["props"]}}
        machines.operate(tl, sh, t, poses, ctx)
        p = poses["peter"]
        g = machines.world_handle(sh["scene"]["props"][0], ctx["props"]["press"], True)
        self.assertEqual(p.get("_operating"), "press")
        for gx, gy in p["_grip_world"]:
            self.assertLess(abs(gx - g[0]) + abs(gy - g[1]), 40)
        self.assertGreater((g[0] - p["x"]) * p["facing"], 60)    # the handle is in front of him, not inside his body
        self.assertGreater(p["bend"], 5)                         # leaning into the work

    def test_unknown_controls_and_people_are_refused(self):
        bad = json.loads(json.dumps(PRESS_SHOT))
        bad["beats"][0]["to"] = {"spin": 1}
        bad["beats"][2]["by"] = "nobody"
        s = {"number": 990, "title": "t", "cast": CAST, "shots": [bad]}
        errs = " | ".join(stage.validate(s))
        self.assertIn("for this machine", errs)
        self.assertIn("'by' must be a person on stage", errs)

    def test_press_sound_lands_when_the_pull_ends(self):
        _, tl = tl_for()
        op = tl["shots"][0]["operate"][0]
        hit = [x for x in tl["sfx"] if x[1] == "press"][0]
        self.assertAlmostEqual(hit[0] + hit[3], op["t1"], places=2)

    def test_frames_render(self):
        _, tl = tl_for()
        for t in (0.1, 0.8, 3.0, 5.0):
            a = render.render_frame(tl, t, scale=0.2)
            self.assertGreater(a[..., :3].std(), 10)


class Versus(unittest.TestCase):
    def test_versus_is_an_overlay_and_validated(self):
        _, tl = tl_for()
        self.assertTrue(any(o["kind"] == "versus" for o in tl["shots"][0]["overlays"]))
        bad = json.loads(json.dumps(PRESS_SHOT))
        bad["beats"][3]["b"] = {"label": "Press", "count": 3, "icon": "laser"}
        errs = " | ".join(stage.validate({"number": 990, "title": "t", "cast": CAST, "shots": [bad]}))
        self.assertIn("versus icon", errs)


class Captions(unittest.TestCase):
    def test_captions_are_white(self):
        self.assertFalse(render.CAPTION_KEY_COLOR)


class Writer(unittest.TestCase):
    def test_prompt_teaches_the_explainer_shape(self):
        self.assertIn("35-45 seconds", writer.format_text("short"))
        for w in ("STRANGEST THING", "ANIMATED DEMONSTRATION", "HOLD THE REVEAL", "REACTION", "CUTAWAY",
                  "MOST OF THE FRAME", "CUT ON ACTION", "printing_press", '"by"', "versus"):
            self.assertIn(w, writer.format_text())


class LengthTest(unittest.TestCase):
    """Joey 2026-11-30: long by default, every 4th episode short, compared in feedback/length-test.md."""

    def test_every_fourth_is_short(self):
        from toon import lengthtest
        cfg = {"writer": {"short_every": 4}}
        self.assertEqual([lengthtest.mode_for(n, cfg) for n in range(17, 25)],
                         ["long", "long", "long", "short", "long", "long", "long", "short"])
        self.assertEqual(lengthtest.mode_for(20, {"writer": {"short_every": 0}}), "long")

    def test_table_compares_only_old_enough_episodes(self):
        import datetime as dt
        from toon import lengthtest
        with tempfile.TemporaryDirectory() as d,                 mock.patch.object(lengthtest, "FILE", Path(d) / "lt.json"), mock.patch.object(lengthtest, "MD", Path(d) / "lt.md"),                 mock.patch.object(lengthtest.paths, "FEEDBACK", Path(d)):
            (Path(d) / "lt.json").write_text(json.dumps({"18": {"length": "long", "seconds": 66}, "20": {"length": "short", "seconds": 40},
                                                         "21": {"length": "long", "seconds": 64}}), encoding="utf-8")
            rows = ["episode,title,event,posted,youtube_views,likes,comments,checked", "18,a,a,2026-12-01,900,1,0,x",
                    "20,b,b,2026-12-02,500,1,0,x", "21,c,c,2026-12-05,50,0,0,x"]
            (Path(d) / "youtube.csv").write_text("\n".join(rows) + "\n",
                                                 encoding="utf-8")
            md = lengthtest.write_md(dt.date(2026, 12, 5))
            self.assertIn("| long (61-72 s) | 1 | 900 |", md)             # ep 21 is too new to count
            self.assertIn("| short (35-45 s) | 1 | 500 |", md)


class Takes(unittest.TestCase):
    def test_a_mumbled_take_scores_low_and_a_clean_one_high(self):
        good = {"text": "He pulls the bar.", "dur": 1.4, "words": [[0, .2, "He"], [.2, .5, "pulls"], [.5, .7, "the"], [.7, 1, "bar."]]}
        bad = dict(good, words=[[0, .3, "Eep"], [.3, .5, "bulls"]])
        self.assertGreaterEqual(voice.take_score(good), voice.TAKE_MATCH)
        self.assertLess(voice.take_score(bad), voice.TAKE_MATCH)

    def test_numbers_heard_as_digits_still_match(self):
        r = {"text": "By fifteen hundred, about a hundred and eighty Bibles, in the fourteen-fifties.", "dur": 4.0,
             "words": [[0, 0, w] for w in "By 1500, about 180 Bibles, in the 1450s.".split()]}
        self.assertEqual(voice.take_score(r), 1.0)
        slur = {"text": "and pull the bar.", "dur": 1.2, "words": [[0, 0, w] for w in "and pulled a bar.".split()]}
        self.assertLess(voice.take_score(slur), voice.TAKE_MATCH)

    def test_names_heard_differently_are_listed(self):
        words = [[0, .3, "Johannes"], [.3, .8, "Cotton-bear"], [.8, 1, "prints."]]
        self.assertTrue(voice.name_check("Johannes Gutenberg prints.", words, {}))
        self.assertEqual(voice.name_check("Johannes Gutenberg prints.", [[0, .3, "Johannes"], [.3, .8, "Gutenberg"], [.8, 1, "prints"]], {}), [])

    def test_a_bad_section_is_retaken_with_a_new_seed_and_the_best_kept(self):
        script = {"shots": [{"beats": [{"type": "line", "who": "narrator", "text": "He pulls the bar.", "tone": "warm"}]}]}
        seeds = []

        def fake_cb(items, lex, progress=None):
            seeds.append(items[0][2])
            return [np.zeros(12000, np.float32)]
        heard = iter([[[0, .3, "Eep"]], [[0, .2, "He"], [.2, .5, "pulls"], [.5, .7, "the"], [.7, 1, "bar"]]])
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(voice, "settings", return_value=dict(voice.NARRATOR, engine="chatterbox")), \
                mock.patch.object(voice, "cb_batch", side_effect=fake_cb), \
                mock.patch.object(voice, "_record_group_cb", side_effect=lambda texts, *a: [np.zeros(12000, np.float32)]), \
                mock.patch.object(voice.audio, "word_times", side_effect=lambda *_: next(heard)), \
                mock.patch.object(voice.audio, "analyse", return_value={"dur": 1.0}):
            res = voice.record(script, Path(d))
            self.assertEqual(len(set(seeds)), 2)                 # first take + one retake with a different seed
            self.assertEqual(res[0].get("take"), 1)
            rep = json.loads((Path(d) / "takes.json").read_text(encoding="utf-8"))
            self.assertGreaterEqual(rep[0]["match"], voice.TAKE_MATCH)

    def test_short_sections(self):
        self.assertLessEqual(voice.GROUP_MAX_LINES, 2)


if __name__ == "__main__":
    unittest.main()
