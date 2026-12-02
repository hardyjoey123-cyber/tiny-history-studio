"""2026-12-01 second look upgrade: rooms, faces, background life, camera, paper, time of day, reactions."""
import unittest

import numpy as np
import skia

from toon import ambient, hscenes, people, render, stage


def _snap(draw, w=400, h=400, k=0.25):
    surf = skia.Surface(w, h)
    c = surf.getCanvas()
    c.clear(skia.Color(128, 128, 128))
    c.scale(k, k)
    draw(c)
    return np.asarray(surf.makeImageSnapshot())[..., :3].astype(float)


class Rooms(unittest.TestCase):
    def test_rooms_have_detail(self):
        for style in ("hall", "palace", "church", "cabin", "workshop", "bakery", "office", "room", "lab"):
            spec = {"type": "indoor", "style": style}
            self.assertEqual(hscenes.validate_scene(spec, "t"), [])
            a = np.asarray(hscenes.back_image(spec))[: int(1500 * hscenes.BACK_SCALE), :, :3].astype(float)
            self.assertGreater(a.std(), 18, style)                        # not a flat wall any more

    def test_room_light_is_checked(self):
        self.assertEqual(hscenes.validate_scene({"type": "indoor", "style": "hall", "light": "candle"}, "t"), [])
        self.assertTrue(hscenes.validate_scene({"type": "indoor", "style": "hall", "light": "disco"}, "t"))


class Faces(unittest.TestCase):
    def test_people_differ_and_stay_the_same(self):
        a = people.Person("mayor", {"name": "the mayor"})
        a2 = people.Person("mayor", {"name": "the mayor"})
        self.assertEqual((a.nose, a.face_shape, a.brow_w), (a2.nose, a2.face_shape, a2.brow_w))
        looks = {(people.Person(f"p{i}", {"name": "x"}).nose, people.Person(f"p{i}", {"name": "x"}).face_shape) for i in range(12)}
        self.assertGreater(len(looks), 4)

    def test_grey_hair_is_old_and_options_validate(self):
        self.assertEqual(people.Person("g", {"name": "x", "hair_color": "grey"}).age, "old")
        self.assertEqual(people.validate_person("g", {"name": "x", "age": "old", "nose": "long", "face": "square"}), [])
        self.assertTrue(people.validate_person("g", {"name": "x", "nose": "huge"}))


class Life(unittest.TestCase):
    def test_town_moves(self):
        spec = {"type": "outdoor", "sky": "day", "far": "city_timber", "ground": "cobbles"}
        a = _snap(lambda c: ambient.draw(c, 1.0, spec))
        b = _snap(lambda c: ambient.draw(c, 3.0, spec))
        self.assertGreater(np.abs(a - b).sum(), 0)

    def test_room_dust_and_candles(self):
        spec = {"type": "indoor", "style": "hall"}
        a = _snap(lambda c: ambient.draw(c, 1.0, spec))
        b = _snap(lambda c: ambient.draw(c, 1.3, spec))
        self.assertGreater(np.abs(a - b).sum(), 0)

    def test_still_background_has_no_life(self):
        a = _snap(lambda c: ambient.draw(c, None, {"type": "outdoor", "far": "city_old"}))
        self.assertEqual(a.std(), 0)


class Camera(unittest.TestCase):
    def test_smoother(self):
        self.assertEqual(stage.smoother(0.0), 0.0)
        self.assertEqual(stage.smoother(1.0), 1.0)
        self.assertLess(stage.smoother(0.1), 0.1)                          # softer start than linear

    def test_reveal_push(self):
        tl = {"lines": [{"t0": 10.0, "t1": 12.0, "tone": "reveal"}, {"t0": 20.0, "t1": 22.0, "tone": "calm"}]}
        self.assertEqual(stage.reveal_push(tl, 5.0), 0.0)
        self.assertAlmostEqual(stage.reveal_push(tl, 11.5), 1.0, places=3)
        self.assertEqual(stage.reveal_push(tl, 21.0), 0.0)
        self.assertEqual(stage.reveal_push(tl, 15.0), 0.0)


class LightAndPaper(unittest.TestCase):
    def test_dusk_and_candle_change_the_picture(self):
        base = _snap(lambda c: None, 108, 192, 0.1)
        for spec in ({"type": "outdoor", "sky": "dusk"}, {"type": "outdoor", "sky": "night"}, {"type": "indoor", "light": "candle"}):
            g = _snap(lambda c: render.time_grade(c, spec), 108, 192, 0.1)
            self.assertGreater(np.abs(g - base).mean(), 2, spec)
        day = _snap(lambda c: render.time_grade(c, {"type": "outdoor", "sky": "day"}), 108, 192, 0.1)
        self.assertEqual(np.abs(day - base).sum(), 0)

    def test_paper_is_faint(self):
        img = np.asarray(hscenes._paper(216, 384))[..., :3].astype(float)
        self.assertGreater(img.std(), 0.5)
        self.assertGreater(img.min(), 255 - hscenes.PAPER - 8)


class Reactions(unittest.TestCase):
    def _shot(self):
        return {"effects": [[5.0, "explosion", 1200]],
                "chars": {"a": {"init": {"x": 600.0}, "keys": []},
                          "b": {"init": {"x": 900.0}, "keys": [{"t": 8.0, "k": "do", "v": "faint"}]}}}

    def test_people_react_to_bangs_and_faints(self):
        sh = self._shot()
        self.assertIsNone(stage.react_event(sh, "a", 4.0, -9))
        self.assertEqual(stage.react_event(sh, "a", 5.3, -9)[1], 1200)
        self.assertEqual(stage.react_event(sh, "a", 8.2, -9)[1], 900)

    def test_own_move_and_later_look_do_not_count(self):
        sh = self._shot()
        self.assertIsNone(stage.react_event({"effects": [], "chars": sh["chars"]}, "b", 8.2, -9))   # not your own faint
        self.assertIsNone(stage.react_event(sh, "a", 5.3, 5.2))           # the writer gave a look after the bang
        self.assertIsNone(stage.react_event(sh, "a", 7.5, -9))            # over after the hold


if __name__ == "__main__":
    unittest.main()
