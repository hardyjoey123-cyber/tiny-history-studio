"""Animated-map format (toon/atlas.py, 2026-11-30): geography, timing to spoken words, overlays, safe labels."""
import json
import unittest
from pathlib import Path

from toon import atlas, render, stage

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "pilots" / "louisiana-1803-script.json"


def fake_audio(script):
    """Measured-looking audio: every word 0.3 s, so word timings are known."""
    out = []
    for sh in script["shots"]:
        for b in sh["beats"]:
            if b.get("type") == "line":
                ws = b["text"].split()
                out.append({"dur": 0.3 * len(ws), "wav": "", "env": [], "visemes": [],
                            "words": [[i * 0.3, i * 0.3 + 0.28, w.strip(".,:?!")] for i, w in enumerate(ws)]})
    return out


class Geography(unittest.TestCase):
    def test_mississippi_runs_source_to_mouth(self):
        r = atlas.river("Mississippi")
        self.assertGreater(len(r), 300)
        self.assertGreater(r[0][1], 46.5)          # source in Minnesota
        self.assertLess(r[-1][1], 29.5)            # mouth in the Gulf

    def test_regions_are_where_they_should_be(self):
        for rid, (w, e) in {"purchase": (-115, -88.5), "us1803": (-96, -66), "la_state": (-94.2, -88.7), "france": (-5, 10)}.items():
            b = atlas.region("louisiana-1803", rid).computeTightBounds()
            self.assertGreater(b.width(), 0.5, rid)
            self.assertGreaterEqual(b.left(), w - 0.2, rid)
            self.assertLessEqual(b.right(), e + 0.2, rid)

    def test_purchase_holds_new_orleans_but_not_washington(self):
        p = atlas.region("louisiana-1803", "purchase")
        self.assertTrue(p.contains(*atlas.proj(-90.3, 29.95)))   # beside New Orleans
        self.assertTrue(p.contains(*atlas.proj(-98.0, 41.0)))    # Nebraska
        self.assertFalse(p.contains(*atlas.proj(-77.0, 38.9)))   # Washington
        self.assertTrue(p.contains(*atlas.proj(-89.95, 30.0)))   # the city itself, east of the river (Isle of Orleans)


class Script(unittest.TestCase):
    def setUp(self):
        self.s = json.loads(SCRIPT.read_text(encoding="utf-8"))

    def test_valid(self):
        self.assertEqual(stage.validate(self.s), [])

    def test_bad_place_is_refused(self):
        self.s["shots"][0]["beats"][0]["place"] = "Atlantis"
        self.assertTrue(any("pin place" in e for e in stage.validate(self.s)))

    def test_map_event_lands_on_the_spoken_word(self):
        tl = stage.compile_timeline(self.s, fake_audio(self.s))
        hook = tl["shots"][0]
        line2 = tl["lines"][1]                                    # "France offered a whole territory instead."
        ev = next(e for e in hook["atlas"] if e.get("id") == "purchase")
        self.assertAlmostEqual(ev["t"], line2["t0"] + 3 * 0.3, places=2)

    def test_price_shows_on_the_amount_and_holds_to_the_end(self):
        tl = stage.compile_timeline(self.s, fake_audio(self.s))
        deal = next(sh for sh in tl["shots"] if sh["id"] == "deal")
        co = next(o for o in deal["overlays"] if o["kind"] == "callout")
        price = next(ln for ln in tl["lines"] if ln["text"].startswith("The price"))
        acre = next(ln for ln in tl["lines"] if ln["text"].startswith("About four"))
        self.assertAlmostEqual(co["t"], price["t0"] + 2 * 0.3, places=2)
        self.assertGreaterEqual(co["until"], acre["t1"])
        self.assertAlmostEqual(co["sub_t"], acre["t0"] + 0.3, places=2)

    def test_reaction_on_a_word(self):
        tl = stage.compile_timeline(self.s, fake_audio(self.s))
        why = next(sh for sh in tl["shots"] if sh["id"] == "why")
        ln = next(ln for ln in tl["lines"] if ln["text"].startswith("Napoleon"))
        keys = why["chars"]["talleyrand"]["keys"]
        shrug = next(k for k in keys if k.get("v") == "shrug")
        self.assertAlmostEqual(shrug["t"], ln["t0"] + 13 * 0.3, places=2)   # 'Britain' is word 14

    def test_labels_stay_clear_of_buttons_and_captions(self):
        tl = stage.compile_timeline(self.s, fake_audio(self.s))
        self.assertEqual(atlas.label_problems(tl), [])

    def test_map_frame_draws(self):
        tl = stage.compile_timeline(self.s, fake_audio(self.s))
        tl["fps"] = 30
        sh = tl["shots"][-1]
        a = render.render_frame(tl, sh["t1"] - 0.2, scale=0.25)
        self.assertGreater(float(a[..., :3].std()), 10.0)         # a real picture, not a blank screen


if __name__ == "__main__":
    unittest.main()
