"""Pilot kit and the Leaning Tower prop (2026-11-30 pilot brief). Touches nothing real."""
import json
import unittest
from pathlib import Path

import numpy as np
import skia

from toon import hscenes, machines, pilotkit, stage, writer

ROOT = Path(__file__).resolve().parents[1]
PISA = ROOT / "pilots" / "pisa-tower-script.json"


class AudioCheck(unittest.TestCase):
    def test_pause_inside_a_line(self):
        words = [[0.0, 0.3, "The"], [0.35, 0.7, "tower"], [1.5, 1.9, "fell."]]
        self.assertEqual(len(pilotkit.pause_problems("The tower fell.", words)), 1)
        words = [[0.0, 0.3, "Pisa,"], [1.0, 1.4, "then"]]                 # a pause after a comma is fine
        self.assertEqual(pilotkit.pause_problems("Pisa, then", words), [])
        words = [[0.0, 0.3, "Pisa,"], [1.6, 1.9, "then"]]                 # but not a very long one
        self.assertEqual(len(pilotkit.pause_problems("Pisa, then", words)), 1)

    def test_repeated_word(self):
        words = [[0, 1, "Did America want the whole of Louisiana? Louisiana?"]]
        self.assertIn("'louisiana' said twice", pilotkit.repeat_problems("Did America want the whole of Louisiana?", words))
        self.assertEqual(pilotkit.repeat_problems("very very old", [[0, 1, "very very old"]]), [])

    def test_unclear_numbers_and_names(self):
        p = pilotkit.missing_problems("It moved forty-five centimetres in 1838.", [[0, 1, "It moved forty five centimetres in eighteen"]])
        self.assertTrue(any("number" in x for x in p), p)
        self.assertEqual(pilotkit.missing_problems("In 1173, Pisa began.", [[0, 1, "In eleven seventy-three, Pisa began."]]), [])
        p = pilotkit.missing_problems("They fought Genoa and Lucca.", [[0, 1, "They fought Genoa and Luke"]])
        self.assertTrue(any("name 'lucca'" in x for x in p), p)

    def test_recogniser_spellings_are_not_problems(self):
        w = [[0, 1, "By"], [0, 1, "1990"], [0, 1, "it"], [0, 1, "leaned"], [0, 1, "5"], [0, 1, ".5"], [0, 1, "degrees."]]
        t = "By 1990 it leaned five and a half degrees."
        self.assertEqual(pilotkit.missing_problems(t, w) + pilotkit.repeat_problems(t, w), [])
        self.assertEqual(pilotkit.missing_problems("forty-five centimetres, three metres", [[0, 1, "45 cm, 3 meters"]]), [])

    def test_clipped_edges(self):
        sr = 24000
        t = np.arange(sr) / sr
        tone = (0.5 * np.sin(2 * np.pi * 200 * t)).astype(np.float32)
        self.assertEqual(len(pilotkit.clip_problems(tone, sr)), 2)        # loud from the first to the last sample
        env = np.minimum(1, np.minimum(t, 1 - t) / 0.1).astype(np.float32)
        self.assertEqual(pilotkit.clip_problems(tone * env, sr), [])


class Takes(unittest.TestCase):
    def setUp(self):
        self.s = json.loads(PISA.read_text(encoding="utf-8"))

    def test_parts_and_variants(self):
        parts = pilotkit.take_lines(self.s)
        self.assertEqual(parts, {"opening": [1, 2], "reveal": [8]})
        v = pilotkit.variant_script(self.s, "opening", [1, 2], "surprised")
        beats = v["shots"][0]["beats"]
        self.assertEqual([b["tone"] for b in beats], ["hook", "hook"])
        self.assertTrue(beats[0]["flow"])                               # one thought, one breath
        self.assertEqual(beats[0]["stress"], ["before"])
        r = pilotkit.variant_script(self.s, "reveal", [8], "conversational")["shots"][0]["beats"][0]
        self.assertEqual((r["tone"], r["pause_before"], r["stress"]), ("warm", 0.4, ["saved"]))

    def test_pick_and_apply(self):
        sc = {"conversational": {"match": 0.95, "problems": 0, "pitch_range": 6.0},
              "surprised": {"match": 0.95, "problems": 0, "pitch_range": 9.0}}
        self.assertEqual(pilotkit.pick(sc), "surprised")
        sc["surprised"]["problems"] = 2
        self.assertEqual(pilotkit.pick(sc), "conversational")
        s2 = pilotkit.apply_takes(self.s, {"opening": {"lines": [1, 2], "chosen": "conversational"},
                                           "reveal": {"lines": [8], "chosen": "surprised"}})
        lines = [b for sh in s2["shots"] for b in sh["beats"] if b.get("type") == "line"]
        self.assertEqual([lines[0]["tone"], lines[1]["tone"], lines[7]["tone"]], ["warm", "warm", "reveal"])
        self.assertEqual(writer.delivery_problems(s2["shots"]), [])

    def test_reveal_timestamps(self):
        tl = {"duration": 70.0, "lines": [{"t0": i * 4.0, "text": f"line {i + 1}"} for i in range(17)]}
        md = pilotkit.reveals_md(self.s, tl)
        self.assertIn("| 0:28.00 | 8 | REVEAL, re-hook |", md)
        self.assertIn("Longest stretch between re-hooks", md)

    def test_same_age(self):
        studio = {"20": {"48": {"stayed_to_watch_pct": "70", "avg_pct_viewed": "80"}, "24": {"stayed_to_watch_pct": "99"}},
                  "21": {"60": {"stayed_to_watch_pct": "60", "avg_pct_viewed": "70"}},
                  "30": {"200": {"stayed_to_watch_pct": "10"}}}
        r = pilotkit.same_age(["20", "21"], ["30"], 48, studio)
        self.assertEqual(r["a"], {"episodes": 2, "with_numbers": 2, "stayed_to_watch_pct": 65.0, "avg_pct_viewed": 75.0})
        self.assertEqual(r["b"]["with_numbers"], 0)                     # 200 h is not the same age


class PisaTower(unittest.TestCase):
    def test_script_passes_every_check(self):
        s = json.loads(PISA.read_text(encoding="utf-8"))
        self.assertEqual(stage.validate(s), [])
        self.assertEqual(writer.story_problems(s), [])
        self.assertEqual(writer.verb_problems(s["shots"]), [])
        self.assertEqual(writer.delivery_problems(s["shots"]), [])
        self.assertEqual(writer.pace_problems(s), [])
        self.assertIn(s["yt_title"], s["title_options"])

    def test_controls_and_curve(self):
        self.assertEqual(machines.CONTROLS["pisa_tower"], {"floors", "lean", "bend", "weights", "dug"})
        straight = hscenes.pisa_storey_angles({"lean": 0.55})
        bent = hscenes.pisa_storey_angles({"lean": 0.55, "bend": 1})
        self.assertAlmostEqual(straight[0], 5.5 * hscenes.PISA_DRAW_K)
        self.assertEqual(straight[0], straight[-1])                    # no bend: one straight line
        self.assertLess(bent[-1], bent[3])                             # upper floors set back towards upright
        self.assertEqual(bent[:3], straight[:3])
        self.assertEqual(hscenes.pisa_storey_angles({}), [0.0] * 8)

    def test_draws_every_state(self):
        surf = skia.Surface(600, 900)
        c = surf.getCanvas()
        for p in ({"floors": 0.0}, {"floors": 0.33, "scaffold": True}, {"floors": 1, "lean": 0.55, "bend": 1, "soil": True,
                  "dug": 1, "weights": 1, "cables": True}, {"floors": 0.9, "lean": 1.5}):
            c.save()
            c.translate(300, 600)
            hscenes._pisa_tower(c, {"kind": "pisa_tower", **p}, 0.0)
            c.restore()
        self.assertGreater(np.asarray(surf.makeImageSnapshot()).std(), 1)


if __name__ == "__main__":
    unittest.main()
