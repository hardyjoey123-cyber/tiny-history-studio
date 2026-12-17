"""Checks for the 3D look (2026-12-14, Joey: "Yes, switch to 3D", "the background needs to be better... smooth out the
characters"). Blender itself is not started here; these check the studio's side: how 2D poses, cameras, places and
people become a 3D plan, the render farm's split, and that the pipeline picks the 3D path. TOON_ROOT is a temporary
folder, nothing real is touched."""
import json
import os
import py_compile
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent.parent
os.environ.setdefault("TOON_ROOT", tempfile.mkdtemp(prefix="toon-test-"))
sys.path.insert(0, str(HERE))

from toon import farm, paths, people, rigs, scene3d, stage  # noqa: E402
from toon3d import faces  # noqa: E402

if Path(paths.ROOT).resolve() == HERE:
    raise unittest.SkipTest("TOON_ROOT must point at a temporary folder")

FIX = HERE / "tests" / "fixture-great-fire.json"


def _timeline():
    """A real compiled timeline when one is in the repo, else None (the fixture is a script, compiled here)."""
    for p in sorted((HERE / "episodes").glob("ep*/timeline.json")):
        return json.loads(p.read_text(encoding="utf-8"))
    return None


class Faces(unittest.TestCase):
    def test_every_expression_the_writer_uses_has_a_3d_face(self):
        for e in rigs.EXPRESSIONS:
            self.assertIn(faces.face_name(e), faces.FACES, e)

    def test_blender_builds_every_face(self):
        src = (HERE / "toon3d" / "blocky.py").read_text(encoding="utf-8")
        m = re.search(r"EXPRESSIONS = \(([^)]*)\)", src)
        names = set(re.findall(r'"(\w+)"', m.group(1)))
        self.assertEqual(names, set(faces.FACES))

    def test_faces_draw(self):
        img = faces.draw("shocked")
        self.assertEqual((img.width(), img.height()), (512, 512))

    def test_blender_script_compiles(self):
        for f in ("blocky.py", "faces.py", "bench/run.py"):
            py_compile.compile(str(HERE / "toon3d" / f), doraise=True)


class People(unittest.TestCase):
    def test_every_cast_option_gets_colours(self):
        hexc = re.compile(r"^#[0-9A-F]{6}$")
        for skin in people.SKINS:
            for outfit in people.OUTFITS:
                lk = scene3d.look3d("x", {"skin": skin, "outfit": outfit, "color": "red", "accent": "gold", "hair_color": "grey"},
                                    {"torch", "none"})
                for k in ("skin", "shirt", "pants", "accent", "hair_color", "shoes"):
                    self.assertRegex(lk[k], hexc, (skin, outfit, k))
                self.assertEqual(lk["items"], ["torch"])

    def _pose(self, **kw):
        p = {"x": 800.0, "y": 1800.0, "lift": 0.0, "facing": 1, "flip": 1, "turn": 0.3, "walk": 0.0, "walk_amt": 0.0,
             "bend": 0.0, "lean": 0.0, "crouch": 0.0, "scale": 1.0, "ga": "rest", "gb": "rest", "gmix": 1.0,
             "look": (0.0, 0.0), "blink": 0.0, "hold": None}
        p.update(kw)
        return p

    def test_facing_turns_the_body_and_the_near_arm_points(self):
        sh = {"chars": {"a": {"init": {"expr": "jaw_drop"}, "keys": []}}}
        r = scene3d.person_frame(self._pose(gb="point"), sh, "a", 0.0, 1.0)
        l = scene3d.person_frame(self._pose(facing=-1, flip=-1, gb="point"), sh, "a", 0.0, 1.0)
        self.assertGreater(r[3], 20)                      # turned toward screen right
        self.assertLess(l[3], -20)
        self.assertAlmostEqual(r[10], 88, delta=1)        # facing right: arm 0 (near the camera) points
        self.assertAlmostEqual(l[12], 88, delta=1)        # facing left: arm 1 is the near one
        self.assertEqual(r[16], "shocked")                # jaw_drop -> the shocked face
        self.assertEqual(r[0], 0.0)                       # x 800 is the middle of the stage

    def test_walking_swings_legs_and_holding_shows_the_thing(self):
        sh = {"chars": {"a": {"init": {"expr": "happy"}, "keys": [{"t": 0.5, "k": "expr", "v": "sad"}]}}}
        v = scene3d.person_frame(self._pose(walk=1.2, walk_amt=1.0, hold="torch"), sh, "a", 1.4, 1.0)
        self.assertGreater(abs(v[8]), 10)
        self.assertAlmostEqual(v[8], -v[9], delta=0.01)
        self.assertEqual(v[17], "torch")
        self.assertEqual(v[16], "sad")                    # the expression key at 0.5 s has taken over
        self.assertEqual(v[1], 1.4)                       # stands at its own depth


class Animals(unittest.TestCase):
    def test_the_writer_and_blender_know_the_same_animals(self):
        src = (HERE / "toon3d" / "blocky.py").read_text(encoding="utf-8")
        block = src[src.index("SPECIES = {"):src.index("ANIMALS = tuple(SPECIES)")]
        self.assertEqual(set(re.findall(r'^    "(\w+)": dict\(', block, re.M)), set(people.ANIMALS))

    def test_an_animal_is_checked_and_reaches_blender(self):
        self.assertEqual(people.validate_person("k", {"name": "Kevin", "animal": "shrimp", "hat": "crown", "outfit": "suit"}), [])
        self.assertTrue(people.validate_person("k", {"name": "Kevin", "animal": "dragon"}))
        self.assertEqual(scene3d.look3d("k", {"animal": "goose"}, set())["animal"], "goose")
        self.assertIsNone(scene3d.look3d("p", {"skin": "tan"}, set())["animal"])


class Voices(unittest.TestCase):
    def test_pants_do_not_cause_retakes(self):
        from toon import voice
        r = {"text": "So today, I ran. Huss. Huss. Huss.", "words": [(0, 1, w) for w in "so today i ran huss hus us".split()]}
        self.assertGreaterEqual(voice.take_score(r), voice.TAKE_MATCH)
        r["words"] = [(0, 1, w) for w in "so today i ran hush hush hush".split()]
        self.assertLess(voice.take_score(r), voice.TAKE_MATCH)

    def test_changing_the_voice_records_again(self):
        from toon import voice
        ids = set()
        for c in ({"model": "pocket", "pocket_voice": "a"}, {"model": "pocket", "pocket_voice": "b"},
                  {"model": "qwen", "qwen_speaker": "aiden"}, {"model": "qwen", "qwen_design": "a young man"}):
            with mock.patch.object(voice, "_voice_cfg", lambda c=c: c):
                ids.add(voice.cb_ref_id())
                self.assertTrue(voice.CB_MODELS[voice.cb_model()][1].endswith("_worker.py"))
        self.assertEqual(len(ids), 4)
        with mock.patch.object(voice, "_voice_cfg", lambda: {"model": "nonsense"}):
            self.assertEqual(voice.cb_model(), "chatterbox")

    def test_voice_1_copies_its_sample(self):
        from toon import voice
        c = {"model": "qwen", "qwen_clone": "series/voices/qwen-narrator.wav"}
        self.assertTrue((HERE / c["qwen_clone"]).is_file() and (HERE / "series/voices/qwen-narrator.txt").is_file())
        with mock.patch.object(voice, "_voice_cfg", lambda: c):
            a = voice.cb_ref_id()
        with mock.patch.object(voice, "_voice_cfg", lambda: dict(c, qwen_clone="series/narrator-voice.wav")):
            self.assertNotEqual(a, voice.cb_ref_id())
        with mock.patch.object(voice, "_voice_cfg", lambda: dict(c, qwen_clone="series/voices/missing.wav")), \
                mock.patch.object(voice, "cb_python", lambda: Path(sys.executable)):
            self.assertIsNone(voice.cb_batch([("Hi.", "quick")], {}))

    def test_workers_compile(self):
        for f in ("cb_worker.py", "pocket_worker.py", "qwen_worker.py"):
            py_compile.compile(str(HERE / "toon" / f), doraise=True)


class Camera(unittest.TestCase):
    def test_the_3d_camera_shows_what_the_2d_camera_showed(self):
        for z in (0.7, 1.2, 2.4):
            cx, cy = 820.0, 1500.0
            c3 = scene3d.cam3d((cx, cy, z), 2)            # shot 3: a small yaw
            mx, my, _ = scene3d.project(c3, ((cx - scene3d.X0) * scene3d.S, 0.0, (1800 - cy) * scene3d.S))
            self.assertAlmostEqual(mx, stage.W / 2, delta=2)
            self.assertAlmostEqual(my, stage.H / 2, delta=2)
            # a point on the stage line at the 2D picture's top edge lands near the 3D picture's top edge
            top = (1800 - (cy - stage.H / 2 / z)) * scene3d.S
            _, ty, _ = scene3d.project(c3, ((cx - scene3d.X0) * scene3d.S, 0.0, top))
            self.assertLess(abs(ty), stage.H * 0.08, z)


class Places(unittest.TestCase):
    def test_props_get_3d_positions(self):
        sh = {"scene": {"type": "outdoor", "far": "hills", "props": [{"kind": "tree", "x": 0.5, "depth": "far"},
                                                                    {"kind": "desk", "x": 0.0, "front": True, "color": "red"}]}}
        sp = scene3d.set_spec(sh)
        a, b = sp["props3d"]
        self.assertEqual(a["x3"], 0.0)
        self.assertGreater(a["y3"], b["y3"])             # far is behind, front is in front of the people
        self.assertLess(b["x3"], -8)
        self.assertEqual(b["color3"], "#CC3A34")

    def test_same_place_same_seed(self):
        a = {"location": "kitchen", "scene": {"type": "indoor"}}
        self.assertEqual(scene3d.seed_for(a), scene3d.seed_for(dict(a)))
        self.assertNotEqual(scene3d.seed_for(a), scene3d.seed_for({"location": "park", "scene": {}}))

    def test_maps_and_title_cards_stay_2d(self):
        self.assertFalse(scene3d.is_3d_shot({"screen": True, "scene": {"type": "map"}}))
        self.assertFalse(scene3d.is_3d_shot({"scene": {"type": "atlas"}}))
        self.assertTrue(scene3d.is_3d_shot({"scene": {"type": "indoor"}}))


class Farm(unittest.TestCase):
    def test_split_covers_every_frame_once_in_even_pieces(self):
        sizes = [(0, 60), (1, 111), (2, 3), (3, 400), (5, 99)]
        pieces = farm.split(sizes, 16)
        self.assertLessEqual(len(pieces), 18)
        seen = {}
        for p in pieces:
            for s in p:
                seen.setdefault(s["shot"], []).append((s["k0"], s["k1"]))
        for shot, n in sizes:
            runs = sorted(seen[shot])
            self.assertEqual(runs[0][0], 0)
            self.assertEqual(runs[-1][1], n)
            for (a0, a1), (b0, b1) in zip(runs, runs[1:]):
                self.assertEqual(a1, b0)
        lens = [sum(s["k1"] - s["k0"] for s in p) for p in pieces]
        self.assertLessEqual(max(lens), -(-sum(n for _, n in sizes) // 16))

    def test_farm_only_on_github(self):
        with mock.patch.dict(os.environ, {"TOON_FARM": "", "GITHUB_REPOSITORY": ""}):
            self.assertFalse(farm.enabled())

    def test_part_names_sort_in_order(self):
        names = [farm.part_name({"shot": 3, "k0": k}) for k in (0, 43, 126)]
        self.assertEqual(names, sorted(names))


class Pipeline(unittest.TestCase):
    def test_style_switch(self):
        self.assertTrue(scene3d.enabled({"video": {"style": "3d"}}))
        self.assertFalse(scene3d.enabled({"video": {"style": "2d"}}))
        self.assertFalse(scene3d.enabled({"video": {}}))

    def test_cloud_settings_override(self):
        cfg = {"video3d": {"samples": 16, "cloud": {"samples": 4}}}
        with mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "true"}):
            self.assertEqual(scene3d.settings(cfg)["samples"], 4)
        with mock.patch.dict(os.environ, {"GITHUB_ACTIONS": ""}):
            self.assertEqual(scene3d.settings(cfg)["samples"], 16)

    def test_3d_shots_are_drawn_by_blender_or_the_farm(self):
        tl = _timeline()
        if tl is None:
            self.skipTest("no compiled episode in the repository")
        from toon import pipeline
        ep = pipeline.Episode.__new__(pipeline.Episode)
        d = Path(tempfile.mkdtemp(prefix="toon-3d-"))
        (d / "timeline.json").write_text(json.dumps(tl), encoding="utf-8")
        ep.dir, ep.cfg, ep.n = d, {**paths.config(), "video": {**paths.config()["video"], "style": "3d"}}, 1
        ep.tl = lambda: tl
        ep.progress = lambda *a, **k: None
        ep.should_stop = lambda: False
        ep.log = paths.log("studio")
        drawn = []

        def fake(tl_path, i, out, scale, fps, step, preview=False):
            drawn.append(i)
            Path(out).write_bytes(b"x")
            return {"frames": 1}
        with mock.patch.object(scene3d, "render_shot", fake), mock.patch.object(farm, "enabled", lambda: False):
            files, _ = ep.render_shots("prev", 0.5, 2, "preview")
        self.assertEqual(sorted(drawn), list(range(len(tl["shots"]))))
        self.assertTrue(all("prev3d_" in f.name for f in files))

        for f in files:
            f.unlink()
        sent = []

        def fake_farm(tl_, jobs, kind, scale, fps, step, preview, progress=None, log=None):
            sent.extend(i for i, _ in jobs)
            for _, f in jobs:
                Path(f).write_bytes(b"x")
            return {}
        drawn.clear()
        with mock.patch.object(scene3d, "render_shot", fake), mock.patch.object(farm, "enabled", lambda: True), \
                mock.patch.object(farm, "render", fake_farm):
            ep.render_shots("full", 1.0, 1, "final")
        threed = [i for i, sh in enumerate(tl["shots"]) if scene3d.is_3d_shot(sh)]
        self.assertEqual(sorted(sent), threed)
        self.assertEqual(sorted(drawn), [i for i in range(len(tl["shots"])) if i not in threed])

    def test_review_takes_3d_frames_from_the_preview_video(self):
        tl = _timeline()
        if tl is None:
            self.skipTest("no compiled episode in the repository")
        import numpy as np
        from toon import package, review
        frame = np.zeros((960, 540, 3), np.uint8)
        frame[..., 0] = 200
        d = Path(tempfile.mkdtemp(prefix="toon-rev-"))
        with mock.patch.object(package, "video_frame", lambda *a, **k: frame), \
                mock.patch.object(review, "render_frame", side_effect=AssertionError("drew a 2D frame")):
            frames = review.review_frames(tl, d / "r", video=d / "preview.mp4")
        self.assertTrue(frames)
        self.assertTrue((d / "r" / frames[0]["file"]).exists())


if __name__ == "__main__":
    unittest.main()
