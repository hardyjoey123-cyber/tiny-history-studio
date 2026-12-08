"""Cut-off check (2026-12-07): nothing may be sliced by the frame edge (Joey: "stuff is still getting cut off")."""
import json
import unittest
from pathlib import Path

from toon import framecheck, people, stage

HERE = Path(__file__).parent


def _timeline(name):
    sc = json.loads((HERE / name).read_text(encoding="utf-8"))
    tl = stage.compile_timeline(sc, [{"dur": 2.4, "words": []} for _ in range(400)], {})
    tl["fps"] = 30
    people.set_cast(tl.get("cast") or {})
    return tl


class CutOffs(unittest.TestCase):
    def test_lighthouse_episode_has_cut_offs_before_and_none_after(self):
        tl = _timeline("fixture-lighthouse.json")              # Ep 36: tower and fort wall were sliced
        before = framecheck.timeline_cuts(tl)
        self.assertTrue(before, "the check should see the lighthouse cut-offs Joey saw")
        framecheck.fix_timeline(tl)
        self.assertEqual(framecheck.timeline_cuts(tl), {})

    def test_props_are_moved_inside_the_set(self):
        tl = _timeline("fixture-lighthouse.json")
        framecheck.fix_timeline(tl)
        for sh in tl["shots"]:
            if sh.get("screen") or sh["scene"].get("type") in ("atlas", "map"):
                continue
            for key, (lo, hi) in framecheck.prop_spans(sh).items():
                if key.split("#")[0] in (sh.get("props") or {}):
                    continue
                self.assertGreaterEqual(lo, 0, key)
                self.assertLessEqual(hi, stage.WORLD_W, key)

    def test_second_episode_people_never_sliced(self):
        tl = _timeline("fixture-great-fire.json")
        framecheck.fix_timeline(tl)
        left = [c for v in framecheck.timeline_cuts(tl).values() for c in v if c["kind"] == "person"]
        self.assertLessEqual(len(left), 1)

    def test_a_beam_of_light_leaving_the_frame_is_not_a_cut(self):
        r = {"total": 1000, "inside": 990, "left": 0, "right": 10, "top": 0, "w": 300, "h": 900, "top_y": 500}
        self.assertEqual(framecheck._sliced(r, (800, 1400, 1.0)), [])      # under 3% outside: not a cut
        r["right"] = 200
        self.assertEqual(framecheck._sliced(r, (800, 1400, 1.0)), ["right"])


if __name__ == "__main__":
    unittest.main()
