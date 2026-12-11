"""2026-12-10, Joey: "we need to fix the hands getting cut off". Each person is painted into a layer
(render.layer_box). The old layer (render.person_box) was narrower than a stretched arm, so every pointing or
reaching hand was cut off at the wrist. This draws every gesture with and without the layer: no paint may be lost."""
import unittest

import skia

from toon import people, render, stage
from toon.rigs import CAST, GESTURES

CASTS = {"monk": {"name": "a monk", "outfit": "robe", "color": "maroon"},
         "farmer": {"name": "a farmer", "outfit": "tunic", "size": "big"},
         "boy": {"name": "a boy", "outfit": "coat", "size": "child"}}


def _script():
    shots = []
    for g in GESTURES:
        shots.append({"id": "monk", "scene": {"type": "indoor", "style": "church"},
                      "place": [{"who": w, "x": x, "facing": "right", "gesture": g}
                                for w, x in (("monk", 0.2), ("farmer", 0.5), ("boy", 0.8))],
                      "cam": {"frame": "wide"},
                      "beats": [{"type": "line", "who": "narrator", "text": "One line here."}]})
    return {"title": "t", "cast": CASTS, "shots": shots}


def _ink(draw, box=None):
    s = skia.Surface(3000, 2600)
    c = s.getCanvas()
    c.translate(500, 300)
    if box is not None:
        c.saveLayer(box, None)
    draw(c)
    if box is not None:
        c.restore()
    return int((s.makeImageSnapshot().toarray()[..., 3] > 0).sum())


def _outside(draw, box) -> int:
    """Painted pixels of the drawing (no layer) that fall outside the layer box."""
    s = skia.Surface(3000, 2600)
    c = s.getCanvas()
    c.translate(500, 300)
    draw(c)
    m = s.makeImageSnapshot().toarray()[..., 3] > 0
    l, t, r, b = int(box.left()) + 500, int(box.top()) + 300, int(box.right()) + 500, int(box.bottom()) + 300
    return int(m.sum() - m[max(0, t):b, max(0, l):r].sum())


class HandsInLayer(unittest.TestCase):
    def test_no_gesture_loses_its_hand_to_the_layer(self):
        sc = _script()
        tl = stage.compile_timeline(sc, [{"dur": 2.4, "words": []} for _ in range(len(sc["shots"]))], {})
        people.set_cast(tl.get("cast") or CASTS)
        for sh in tl["shots"]:
            for t in (sh["t0"] + 0.3, sh["t0"] + 1.2, sh["t0"] + 2.0):
                for who, p in stage.poses_at(tl, sh, t).items():
                    def draw(c, p=p):
                        c.save()
                        c.translate(p["x"], p["y"] - p["lift"])
                        fl = p["flip"]
                        c.scale(p["scale"] * (1 if fl >= 0 else -1) * max(abs(fl), 0.4), p["scale"])
                        CAST[p["who"]].draw(c, p)
                        c.restore()
                    self.assertGreater(_ink(draw), 0)
                    self.assertEqual(_outside(draw, render.layer_box(p)), 0,
                                     f"{who}: part of the drawing (a hand) is cut off by the paint layer at t={t:.1f}")

    def test_the_old_box_really_cut_a_pointing_hand(self):
        """Proves the test can see the bug: the old person_box loses paint on a point."""
        sc = _script()
        tl = stage.compile_timeline(sc, [{"dur": 2.4, "words": []} for _ in range(len(sc["shots"]))], {})
        people.set_cast(tl.get("cast") or CASTS)
        sh = tl["shots"][list(GESTURES).index("point")]
        p = stage.poses_at(tl, sh, sh["t0"] + 1.2)["monk"]
        def draw(c):
            c.save()
            c.translate(p["x"], p["y"] - p["lift"])
            c.scale(p["scale"] * (1 if p["flip"] >= 0 else -1) * max(abs(p["flip"]), 0.4), p["scale"])
            CAST[p["who"]].draw(c, p)
            c.restore()
        self.assertGreater(_outside(draw, render.person_box(p)), 100)


if __name__ == "__main__":
    unittest.main()
