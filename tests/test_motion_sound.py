"""Checks for the 2026-11-29 motion + sound upgrade: weight per thing, follow-through, weight shifts, recorded sounds by
surface and object, and the writer's verb/delivery checks. Touches nothing real (TOON_ROOT is a temporary copy)."""
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
os.environ.setdefault("TOON_ROOT", tempfile.mkdtemp(prefix="toon-test-"))
_root = Path(os.environ["TOON_ROOT"])
if not (_root / "series" / "pronounce.json").exists():
    shutil.copytree(HERE / "series", _root / "series", dirs_exist_ok=True)

import numpy as np  # noqa: E402

from toon import audio, paths, stage, things, writer  # noqa: E402

if paths.ROOT.resolve() == HERE:
    raise unittest.SkipTest("toon was imported with the REAL studio folder; run this file with TOON_ROOT set")

PREVIEW = HERE / "pilots" / "stone-1950-script.json"


class Weight(unittest.TestCase):
    def test_light_things_get_a_shallow_quick_lift_without_strain(self):
        heavy = stage._perf("lift", 0.3, 2.6, 1.0, 1, 1.0)
        light = stage._perf("lift", 0.3, 2.6, 1.0, 1, things.weight("bucket"))
        self.assertLess(light["crouch"], heavy["crouch"])
        mid_h = stage._perf("lift", 0.6, 2.6, 1.0, 1, 1.0)
        mid_l = stage._perf("lift", 0.6, 2.6, 1.0, 1, things.weight("bucket"))
        self.assertEqual(mid_h.get("expr"), "strain")
        self.assertIsNone(mid_l.get("expr"))
        self.assertLess(mid_l.get("tremble", 0), 0.05)

    def test_heavier_things_are_heavier(self):
        self.assertGreater(things.weight("stone"), things.weight("crate"))
        self.assertGreater(things.weight("crate"), things.weight("bucket"))
        self.assertEqual(things.weight("unknown"), 0.6)


class FollowThrough(unittest.TestCase):
    def _tl(self):
        tl_path = HERE / "pilots" / "stone-1950" / "timeline.json"
        if not tl_path.exists():
            self.skipTest("the preview timeline has not been built on this computer")
        return json.loads(tl_path.read_text(encoding="utf-8"))

    def test_drag_is_bounded_settles_and_repeats(self):
        tl = self._tl()
        from toon import people
        people.set_cast(tl.get("cast") or {})
        sh = tl["shots"][0]
        who = next(iter(sh["chars"]))
        vals = [stage.pose_at(tl, sh, who, sh["t0"] + i / 30) for i in range(90)]
        angs = [abs(p["drag"][0]) for p in vals if p]
        self.assertTrue(angs)
        self.assertLessEqual(max(angs), stage.DRAG_MAX + 1e-6)
        stage._drag_cache.clear()                           # a fresh process (another render worker) gets the same answer
        again = stage.pose_at(tl, sh, who, sh["t0"] + 2.0)
        self.assertAlmostEqual(again["drag"][0], vals[60]["drag"][0], places=6)

    def test_weight_shift_keeps_feet_planted(self):
        for t in np.linspace(0, 20, 50):
            w = stage._weight_shift("ian", float(t))
            self.assertLessEqual(abs(w), 1.0)


class Sounds(unittest.TestCase):
    def test_surfaces(self):
        self.assertEqual(stage.surface({"type": "indoor", "floor": "stone"}), "concrete")
        self.assertEqual(stage.surface({"type": "indoor", "floor": "wood"}), "wood")
        self.assertEqual(stage.surface({"type": "outdoor", "ground": "snow"}), "snow")
        self.assertEqual(stage.surface({"type": "outdoor", "ground": "mud"}), "dirt")
        self.assertEqual(stage.surface({"type": "outdoor", "ground": "moon"}), "moon")

    def test_recorded_sounds_load_when_present_and_fall_back_when_not(self):
        real = HERE / "assets" / "sfx" / "kenney"
        old = audio.KENNEY
        try:
            audio.KENNEY = real
            audio._sample_cache.clear()
            for name in ("step:wood:0", "step:dirt:3", "hit:stone:0", "set:crate:1", "hit:bucket:2"):
                x = audio.sfx(name)
                self.assertGreater(len(x), 1000, name)
                self.assertTrue(np.isfinite(x).all())
                self.assertLess(float(np.abs(x).max()), 2.0, name)
            audio.KENNEY = Path(tempfile.mkdtemp())          # no files: the synthesized sounds are used instead
            audio._sample_cache.clear()
            self.assertGreater(len(audio.sfx("step:wood:0")), 100)
            self.assertGreater(len(audio.sfx("hit:stone:0")), 100)
        finally:
            audio.KENNEY = old
            audio._sample_cache.clear()

    def test_every_thing_kind_has_a_sound_and_a_weight(self):
        self.assertEqual(set(audio.THING_HIT), set(things.KINDS))
        self.assertEqual(set(things.WEIGHT), set(things.KINDS))

    def test_licence_is_kept_with_the_sounds(self):
        self.assertTrue((HERE / "assets" / "sfx" / "kenney" / "License.txt").exists())
        self.assertIn("CC0", (HERE / "assets" / "sfx" / "SOURCES.md").read_text(encoding="utf-8"))


class WriterChecks(unittest.TestCase):
    def test_a_narrated_verb_needs_its_action(self):
        shots = [{"beats": [{"type": "line", "text": "They heave the chest onto the cart.", "tone": "tense"}]}]
        self.assertTrue(writer.verb_problems(shots))
        shots[0]["beats"].insert(0, {"type": "action", "who": "a", "do": "lift", "thing": "chest", "wait": False})
        self.assertEqual(writer.verb_problems(shots), [])

    def test_flat_delivery_is_flagged(self):
        lines = [{"type": "line", "text": "x", "tone": "warm"} for _ in range(3)]
        self.assertTrue(writer.delivery_problems([{"beats": lines}]))
        lines[1]["tone"] = "reveal"
        self.assertEqual(writer.delivery_problems([{"beats": lines}]), [])

    def test_the_preview_meets_the_new_checks(self):
        s = json.loads(PREVIEW.read_text(encoding="utf-8"))
        self.assertEqual(writer.verb_problems(s["shots"]) + writer.delivery_problems(s["shots"]), [])

    def test_the_prompt_teaches_every_body_action(self):
        f = writer.format_text()
        for a in sorted(stage.PERFS) + ["sneak_to", "drag_to", "back_to", "tone", "stress", "flow", "things"]:
            self.assertIn(a, f)


if __name__ == "__main__":
    unittest.main()
