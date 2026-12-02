"""2026-12-01 look upgrade: towns, parallax, shading, mood colour, reveal glow, crowds, new moves, whip cuts."""
import json
import math
import unittest
from pathlib import Path

import numpy as np
import skia

from toon import hscenes, render, stage

ROOT = Path(__file__).resolve().parents[1]


def _img(spec, layer="all"):
    return np.asarray(hscenes.back_image(spec, layer))


class Towns(unittest.TestCase):
    def test_every_town_draws_and_differs(self):
        imgs = {}
        for far in ("city_old", "city_timber", "city_italian"):
            spec = {"type": "outdoor", "sky": "day", "far": far, "ground": "cobbles"}
            self.assertEqual(hscenes.validate_scene(spec, "t"), [])
            imgs[far] = _img(spec).astype(float)
        self.assertGreater(np.abs(imgs["city_old"] - imgs["city_timber"]).mean(), 1)
        self.assertGreater(np.abs(imgs["city_old"] - imgs["city_italian"]).mean(), 1)

    def test_town_is_colourful(self):
        a = _img({"type": "outdoor", "sky": "day", "far": "city_italian", "ground": "grass"})[..., :3].astype(float)
        y0, y1 = int((hscenes.HORIZON - 300) * hscenes.BACK_SCALE), int(hscenes.HORIZON * hscenes.BACK_SCALE)
        band = a[y0:y1]
        sat = band.max(axis=2) - band.min(axis=2)
        self.assertGreater(sat.mean(), 40)                                   # not the old grey blocks

    def test_layers_split(self):
        spec = {"type": "outdoor", "sky": "day", "far": "city_timber", "ground": "cobbles"}
        near = _img(spec, "near")
        s = hscenes.BACK_SCALE
        self.assertEqual(near[int(300 * s), 200, 3], 0)                     # the sky is not on the near layer
        self.assertEqual(near[int((hscenes.HORIZON + 200) * s), 200, 3], 255)

    def test_parallax_never_shows_an_edge(self):
        spec = {"type": "outdoor", "sky": "day", "far": "city_old", "ground": "cobbles"}
        for cx, z in ((270, 2.0), (1330, 2.0), (800, 0.68), (1214, 1.4)):
            surf = skia.Surface(540, 960)
            c = surf.getCanvas()
            c.clear(skia.Color(255, 0, 255))
            c.scale(0.5, 0.5)
            c.translate(540, 960)
            c.scale(z, z)
            c.translate(-cx, -1425)
            hscenes.draw_back(c, spec, (cx, 1425, z))
            a = np.asarray(surf.makeImageSnapshot())
            magenta = (a[..., 0] > 250) & (a[..., 1] < 5) & (a[..., 2] > 250)
            self.assertFalse(magenta.any(), (cx, z))


class Light(unittest.TestCase):
    def test_mood_crossfade(self):
        tl = {"music": [[0.0, "mystery"], [10.0, "tense"]]}
        self.assertEqual(render.mood_at(tl, 5.0), [("mystery", 1.0)])
        m = dict(render.mood_at(tl, 10.4))
        self.assertAlmostEqual(m["tense"] + m["mystery"], 1.0)
        self.assertEqual(render.mood_at(tl, 20.0), [("tense", 1.0)])

    def test_reveal_glow_only_on_reveal_lines(self):
        def bright(tl, t):
            surf = skia.Surface(108, 192)
            c = surf.getCanvas()
            c.clear(skia.Color(80, 80, 80))
            c.scale(0.1, 0.1)
            render.reveal_glow(c, tl, t)
            return np.asarray(surf.makeImageSnapshot())[..., :3].mean()
        tl = {"lines": [{"t0": 5.0, "tone": "reveal"}, {"t0": 20.0, "tone": "calm"}]}
        self.assertGreater(bright(tl, 5.6), bright(tl, 2.0) + 5)
        self.assertAlmostEqual(bright(tl, 20.5), bright(tl, 2.0), delta=0.5)

    def test_light_side(self):
        self.assertEqual(render.light_side({"sky": "day"}), 1)
        self.assertEqual(render.light_side({"sky": "dusk"}), -1)


class Moves(unittest.TestCase):
    def test_new_moves_are_allowed_and_last(self):
        for m in ("dance", "collapse", "cheer_jump"):
            self.assertIn(m, stage.ONESHOTS)
            self.assertIn(m, stage.ACTIONS)

    def test_whip_strength(self):
        tl = {"shots": [{"index": 0, "t0": 0.0, "t1": 5.0, "transition": "cut"}, {"index": 1, "t0": 5.0, "t1": 9.0, "transition": "whip"}]}
        a, b = tl["shots"]
        self.assertEqual(render.whip_at(tl, a, 2.0), (0.0, 0))
        self.assertGreater(render.whip_at(tl, a, 4.97)[0], 0.5)            # smearing out of the old shot
        self.assertGreater(render.whip_at(tl, b, 5.02)[0], 0.5)            # and settling into the new one
        self.assertEqual(render.whip_at(tl, b, 5.5)[0], 0.0)


class CalmHands(unittest.TestCase):
    """2026-12-01: Joey said the hands moved too much."""

    def _travel(self, gesture, age):
        from toon.rigs import CAST
        rig = next(iter(CAST.values()))
        pts = []
        for i in range(60):                                               # one second at 60 fps
            pose = {"t": i / 60, "ga": gesture, "gb": gesture, "gmix": 1.0, "g_age": age + i / 60}
            pts.append(rig.hand_targets(pose)[1][1:])
        return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))

    def test_no_gesture_thrashes(self):
        from toon.rigs import GESTURES
        for g, sides in GESTURES.items():
            for spec in sides:
                if spec[0] == "p":
                    self.assertLessEqual(spec[4], 3.0, g)                  # at most 3 swings a second
                    self.assertLessEqual(spec[3] * spec[4], 40, g)         # big swings must be slow

    def test_held_gesture_settles(self):
        self.assertLess(self._travel("flail", 5.0), self._travel("flail", 0.0) * 0.7)


class Remake(unittest.TestCase):
    def test_ep20_look_script_validates(self):
        s = json.loads((ROOT / "pilots" / "look-ep020-script.json").read_text(encoding="utf-8"))
        self.assertEqual(stage.validate(s), [])

    def test_crowd_draws(self):
        surf = skia.Surface(800, 400)
        c = surf.getCanvas()
        c.translate(400, 380)
        hscenes._crowd(c, {"kind": "crowd", "x": 0.5, "cheer": True}, 1.0)
        self.assertGreater(np.asarray(surf.makeImageSnapshot())[..., 3].mean(), 10)


if __name__ == "__main__":
    unittest.main()
