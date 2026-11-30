"""Checks for the 2026-11-29 animation and narrator upgrade (touch nothing real, no voice model needed).
TOON_ROOT must point at a temporary copy BEFORE toon is imported: the first test module imported decides the studio
folder for the whole test run, and other tests delete and rewrite files under it."""
import json
import math
import os
import shutil
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
os.environ.setdefault("TOON_ROOT", tempfile.mkdtemp(prefix="toon-test-"))
if not (Path(os.environ["TOON_ROOT"]) / "series" / "pronounce.json").exists():
    shutil.copytree(HERE / "series", Path(os.environ["TOON_ROOT"]) / "series", dirs_exist_ok=True)

import numpy as np  # noqa: E402

from toon import paths, stage, things, voice  # noqa: E402

if paths.ROOT.resolve() == HERE:                                     # never against the real studio
    raise unittest.SkipTest("toon was imported with the REAL studio folder; run this file with TOON_ROOT set")
from toon.rigs import CAST

ROOT = Path(__file__).resolve().parents[1]
PREVIEW = ROOT / "pilots" / "stone-1950-script.json"


class SpokenText(unittest.TestCase):
    def test_years_read_like_people_say_them(self):
        self.assertIn("nineteen fifty", voice.spoken("Christmas morning, 1950."))
        self.assertIn("twelve ninety-six", voice.spoken("in 1296"))
        self.assertIn("morning, nineteen fifty, and", voice.spoken("Christmas morning, 1950, and"))   # a comma after a year
        self.assertIn("nineteen thirty-two, Australia", voice.spoken("In 1932, Australia"))
        self.assertIn("nineteen oh five", voice.spoken("in 1905"))
        self.assertIn("two thousand eight", voice.spoken("in 2008"))
        self.assertIn("four seventy-six A D", voice.spoken("in 476 AD"))

    def test_quantities_are_not_years(self):
        self.assertIn("1200 pounds", voice.spoken("It weighs 1200 pounds"))
        self.assertIn("1,000", voice.spoken("1,000 people"))

    def test_lexicon_file_is_valid(self):
        lex = voice.lexicon()
        self.assertEqual(lex.get("Scone"), "skˈuːn")
        self.assertNotIn("_how", lex)


class Delivery(unittest.TestCase):
    def script(self, beats_per_shot):
        return {"shots": [{"beats": [{"type": "line", "text": t, **kw} for t, kw in shot]} for shot in beats_per_shot]}

    def test_lines_of_one_thought_are_read_together(self):
        p = voice.plan(self.script([[("One.", {"tone": "quick"}), ("Two.", {"tone": "quick"})], [("Three.", {"tone": "quick"})]]))
        self.assertEqual(p[0]["group"], p[1]["group"])               # same shot, same pace
        self.assertNotEqual(p[1]["group"], p[2]["group"])            # a cut starts a new breath

    def test_a_reveal_gets_its_own_beat(self):
        p = voice.plan(self.script([[("Not just any rock.", {"tone": "wry"}), ("The Stone of Destiny.", {"tone": "reveal"})]]))
        self.assertNotEqual(p[0]["group"], p[1]["group"])
        self.assertGreater(p[1]["pause_before"], 0.2)
        self.assertLess(p[1]["speed"], 1.0)

    def test_split_points_cut_in_the_pause(self):
        sr = 48000
        x = np.concatenate([np.sin(np.arange(sr) / 7).astype(np.float32) * 0.3, np.zeros(sr // 2, np.float32),
                            np.sin(np.arange(sr) / 7).astype(np.float32) * 0.3])
        words = [[0.0, 0.4, "Hello"], [0.5, 0.95, "there."], [1.55, 2.0, "General"], [2.05, 2.45, "Kenobi."]]
        cuts = voice.split_points(x, sr, ["Hello there.", "General Kenobi."], words)
        self.assertIsNotNone(cuts)
        self.assertTrue(1.0 * sr < cuts[0] < 1.5 * sr)

    def test_accent_changes_only_the_word(self):
        sr = 48000
        t = np.arange(int(sr * 1.2)) / sr
        x = (0.3 * np.sin(2 * np.pi * 130 * t) * (1 + 0.3 * np.sin(2 * np.pi * 3 * t))).astype(np.float32)
        y = voice.accent(x, sr, 0.5, 0.8)
        self.assertTrue(np.allclose(x[: int(0.4 * sr)], y[: int(0.4 * sr)]))
        self.assertFalse(np.allclose(x[int(0.6 * sr): int(0.7 * sr)], y[int(0.6 * sr): int(0.7 * sr)]))
        self.assertLess(float(np.max(np.abs(np.diff(y)))), 0.1)      # no clicks

    def test_limiter_never_lets_a_peak_through(self):
        x = (np.random.default_rng(1).standard_normal(48000) * 0.5).astype(np.float32)
        self.assertLessEqual(float(np.max(np.abs(voice.limit(x, 48000, 0.7)))), 0.7001)


class Acting(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.script = json.loads(PREVIEW.read_text(encoding="utf-8"))

    def test_preview_script_is_valid(self):
        self.assertEqual(stage.validate(self.script), [])

    def tl(self):
        return stage.compile_timeline(self.script, stage.estimate_audio(self.script))

    def test_planted_foot_does_not_slide(self):
        tl = self.tl()
        sh = next(s for s in tl["shots"] if s["id"] == "breakin")
        mv = next(k for k in sh["chars"]["ian"]["keys"] if k.get("k") == "move")
        rig = CAST["ian"]
        prev = None
        slips = []
        for i in range(60):                                          # world x of each planted foot, frame to frame
            t = mv["t"] + mv["dur"] * (0.25 + 0.5 * i / 60)
            p = stage.pose_at(tl, sh, "ian", t)
            feet = [(p["x"] + f * p["scale"] * p["facing"], lift) for f, lift in [(fx, l) for fx, l in p["feet"]]]
            if prev:
                for (a, la), (b, lb) in zip(prev, feet):
                    if la == 0 and lb == 0:
                        slips.append(abs(a - b))
            prev = feet
        self.assertTrue(slips)
        self.assertLess(max(slips), 4.0)                             # a planted foot stays where it was put down

    def test_stone_falls_lands_and_breaks(self):
        tl = self.tl()
        sh = next(s for s in tl["shots"] if s["id"] == "pull")
        fall = next(k for k in sh["things"]["stone"]["keys"] if k["do"] == "fall")
        s0 = things.state(tl, sh, "stone", fall["t"] + 0.01)
        s1 = things.state(tl, sh, "stone", fall["t"] + 1.5)
        self.assertGreater(s0["air"], 50)
        self.assertEqual(s1["air"], 0.0)
        self.assertIsNotNone(s1.get("pieces"))

    def test_hands_reach_what_they_carry(self):
        tl = self.tl()
        sh = next(s for s in tl["shots"] if s["id"] == "drag")
        lift = next(k for k in sh["things"]["small"]["keys"] if k["do"] == "lift")
        t = lift["t"] + lift["dur"] * 0.95
        poses = stage.poses_at(tl, sh, t)
        now = things.finish(tl, sh, t, poses)
        p = poses["ian"]
        self.assertEqual(now["small"]["held_by"], "ian")
        rig = CAST["ian"]
        for (gx, gy), (lx, ly) in zip(p["_grip_world"], p["hands"]):
            wx, wy = rig.to_world(p, lx, ly)
            self.assertLess(math.hypot(wx - gx, wy - gy), 1.0)        # the hand target is on the handle
        sx, sy = rig.to_world(p, rig.shoulder[0], rig.shoulder[1])
        gx, gy = p["_grip_world"][1]
        self.assertLess(math.hypot(gx - sx, gy - sy), rig.arm_len * p["scale"] * 1.05)   # and within arm's reach

    def test_rig_space_round_trip(self):
        tl = self.tl()
        sh = next(s for s in tl["shots"] if s["id"] == "pull")
        p = stage.pose_at(tl, sh, "gavin", sh["t0"] + 3.0)
        rig = CAST["gavin"]
        for pt in ((10, -200), (-60, -100), (80, -300)):
            back = rig.to_local(p, *rig.to_world(p, *pt))
            self.assertAlmostEqual(back[0], pt[0], places=6)
            self.assertAlmostEqual(back[1], pt[1], places=6)

    def test_footsteps_land_on_footfalls(self):
        ts = stage.footfalls(0, 260, 1.0, 130)
        self.assertEqual(len(ts), 4)


if __name__ == "__main__":
    unittest.main()
