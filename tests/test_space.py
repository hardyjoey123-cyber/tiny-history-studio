"""Space scenes (2026-11-29, after the Apollo 11 test put astronauts in a wooden ship's cabin): the spacecraft interior,
the control panel with its master alarm, craters, boulders and the alarm effect. Draws in memory only; nothing is saved."""
import copy
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
os.environ.setdefault("TOON_ROOT", tempfile.mkdtemp(prefix="toon-test-"))
sys.path.insert(0, str(HERE))

import skia  # noqa: E402

from toon import audio, hscenes, stage, writer  # noqa: E402
from toon.scenes import WORLD_H, WORLD_W  # noqa: E402

CABIN = {"type": "indoor", "style": "spacecraft", "props": [{"kind": "control_panel", "x": 0.5, "depth": "near", "alarm": True}]}
MOON = {"type": "outdoor", "sky": "space", "far": "earth", "ground": "moon",
        "props": [{"kind": "crater", "x": 0.5}, {"kind": "boulder", "x": 0.3}, {"kind": "boulder", "x": 0.7, "scale": 1.4}]}


def picture(spec, t=0.1, effects=()):
    surf = skia.Surface(WORLD_W, WORLD_H)
    c = surf.getCanvas()
    hscenes.back(c, spec)
    hscenes.live(c, t, spec, {"effects": list(effects)})
    hscenes.screen_effect(c, t, list(effects), WORLD_W, WORLD_H)
    return surf.makeImageSnapshot().toarray()


class Space(unittest.TestCase):
    def test_new_options_are_valid(self):
        for spec in (CABIN, MOON, {"type": "indoor", "style": "office", "props": [{"kind": "control_panel", "x": 0.5, "screen": True}]}):
            self.assertEqual(hscenes.validate_scene(spec, "t"), [])
        self.assertIn("alarm", hscenes.EFFECTS)
        self.assertIn("alarm", stage.SFX)
        self.assertEqual(hscenes.FLOORS["metal"], (104, 108, 118))

    def test_the_cabin_is_metal_not_wood(self):
        px = picture({**CABIN, "props": []})
        wall = px[200:900, :, :3].reshape(-1, 3).mean(axis=0)               # skia arrays are BGRA or RGBA: grey either way
        self.assertLess(abs(float(wall[0]) - float(wall[2])), 25, "the walls should be grey metal, not brown wood")

    def test_the_alarm_turns_the_picture_red(self):
        quiet = picture(CABIN, effects=[])[:, :, :3].astype(float)
        loud = picture(CABIN, effects=[[0.0, "alarm", 800]])[:, :, :3].astype(float)
        red_gain = [(loud[:, :, ch] - quiet[:, :, ch]).mean() for ch in range(3)]
        self.assertGreater(max(red_gain), 5)                                   # one channel (red) clearly up
        self.assertGreater(max(red_gain) - min(red_gain), 5)

    def test_moon_props_draw(self):
        px = picture(MOON)
        self.assertGreater(px[:, :, :3].std(), 10)

    def test_alarm_sound(self):
        y = audio.sfx("alarm")
        self.assertGreater(len(y), audio.SR)
        self.assertLess(float(abs(y).max()), 1.0)

    def test_the_writer_is_told_about_space(self):
        for word in ('"spacecraft"', "control_panel", '"alarm": true', "crater", "boulder", "Never put astronauts"):
            self.assertIn(word, writer.FORMAT)


class LongerEpisodes(unittest.TestCase):
    """Found by the same test: the animator refused anything over 165 words, and re-staging was thrown away whenever the
    writer reworded one line."""

    def _script(self, words_per_line=12, n=14):
        line = " ".join(["word"] * (words_per_line - 1)) + "."
        return {"shots": [{"id": f"s{i}", "beats": [{"type": "line", "who": "narrator", "text": f"{i} {line}"}]} for i in range(n)]}

    def test_a_170_word_script_is_not_refused(self):
        s = self._script(12, 14)                                               # 168 words
        self.assertFalse([e for e in stage.validate(s) if "narration is" in e])
        s = self._script(14, 14)                                               # 196 words
        self.assertTrue([e for e in stage.validate(s) if "narration is" in e])

    def test_sixteen_lines_are_not_refused(self):                            # the cloud's Ep 14 failed on 15 lines
        self.assertFalse([e for e in stage.validate(self._script(10, 16)) if "too many narration lines" in e])
        self.assertTrue([e for e in stage.validate(self._script(8, 19)) if "too many narration lines" in e])

    def test_reworded_lines_are_put_back(self):
        old = self._script()
        old["shots"][2]["beats"][0].update(caption="2 words here", key=["2"])
        new = copy.deepcopy(old)
        new["shots"][2]["beats"][0].update(text="Something the writer invented.", caption="invented", key=["invented"])
        new["shots"][5]["beats"][0]["text"] = "Another change."
        self.assertEqual(writer.lock_narration(new, old), 2)
        self.assertEqual(writer.narration(new), writer.narration(old))
        self.assertEqual(new["shots"][2]["beats"][0]["key"], ["2"])

    def test_a_different_number_of_lines_is_left_for_refusal(self):
        old, new = self._script(n=14), self._script(n=13)
        self.assertEqual(writer.lock_narration(new, old), 0)


if __name__ == "__main__":
    unittest.main()
