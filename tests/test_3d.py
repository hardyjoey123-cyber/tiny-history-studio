"""Checks for the 3D look (2026-12-14, Joey: "Yes, switch to 3D", "the background needs to be better... smooth out the
characters"). Blender itself is not started here; these check the studio's side: how 2D poses, cameras, places and
people become a 3D plan, the render farm's split, and that the pipeline picks the 3D path. TOON_ROOT is a temporary
folder, nothing real is touched."""
import json
import math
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
        m2 = re.search(r'EXPRESSIONS \+= tuple\("blink_" \+ n for n in \(([^)]*)\)\)', src)
        names |= {"blink_" + n for n in re.findall(r'"(\w+)"', m2.group(1))}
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
        self.assertAlmostEqual(r[10], 88, delta=3.5)      # facing right: arm 0 (near the camera) points (+ idle sway, 2026-12-17)
        self.assertAlmostEqual(l[12], 88, delta=3.5)      # facing left: arm 1 is the near one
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

    def test_speed_up_keeps_the_length_right(self):
        from toon import voice
        import numpy as np
        x = (0.1 * np.sin(np.arange(24000 * 2) / 24000 * 2 * np.pi * 220)).astype(np.float32)
        y = voice.tempo(x, 24000, 1.25)
        self.assertAlmostEqual(len(y) / 24000, 2 / 1.25 + 0.15, delta=0.06)     # sped up, plus 0.15 s of air

    def test_speed_up_keeps_the_last_word(self):
        """2026-12-19: the speed-up held back its last 0.1 s, so every line ended in a hard cut."""
        from toon import voice
        import numpy as np
        sr = 24000
        x = np.concatenate([0.2 * np.sin(np.arange(sr) / sr * 2 * np.pi * 220), np.zeros(int(sr * 0.03))]).astype(np.float32)
        y = voice.tempo(x, sr, 1.13)
        loud = np.where(np.abs(y) > 0.05)[0]
        self.assertGreater(loud[-1] / sr, 1.0 / 1.13 - 0.03)          # the sound runs to its real end
        fr = int(sr * 0.02)
        self.assertLess(float(np.sqrt(np.mean(y[-fr:] ** 2))), 0.01)  # and the line ends in quiet, not mid-sound

    def test_oclock_heard_split_is_not_retaken(self):
        """2026-12-19: '9 o 'clock' was heard for 'nine o'clock', so a right take was recorded 3 more times."""
        from toon import voice
        r = {"text": "Nobody could watch my goose, so he took my nine o'clock interview.", "dur": 2.5,
             "words": [[0, 1, w] for w in "Nobody could watch my goose, so he took my 9 o 'clock interview.".split()]}
        self.assertGreaterEqual(voice.take_score(r), voice.TAKE_MATCH)

    def test_numbers_heard_as_digits_are_not_retaken(self):
        """2026-12-19: 'four thousand votes' was heard as '4,000' and re-recorded again and again."""
        from toon import voice
        r = {"text": "Kevin won. By four thousand votes.", "words": [[0, 0.3, "Kevin"], [0.3, 0.5, "won"], [0.5, 0.6, "by"],
                                                                     [0.6, 1.0, "4,000"], [1.0, 1.4, "votes."]]}
        self.assertGreater(voice.take_score(r), 0.9)
        self.assertEqual(voice._comparable(voice._tokens("12,500 dollars")), ["twelve", "thousand", "five", "hundred", "dollars"])

    def test_a_panting_line_is_not_too_long(self):
        from toon import voice
        r = {"text": "So I ran. Huss. Huss. Huss. Huss.", "dur": 2.6,
             "words": [[0, 0.2, "So"], [0.2, 0.3, "I"], [0.3, 0.6, "ran"], [0.8, 1.2, "huss"], [1.3, 1.7, "huss"]]}
        self.assertGreater(voice.take_score(r), 0.9)

    def test_voice_1_reads_neighbouring_lines_together(self):
        """2026-12-19 (Joey: "talk smoother"): lines of one shot are read in one breath, whatever their tone."""
        from toon import voice
        ex = json.loads((HERE / "series" / "fiction" / "example.json").read_text(encoding="utf-8"))
        with mock.patch.object(voice, "settings", lambda: {"engine": "chatterbox"}):
            groups = [ln["group"] for ln in voice.plan(ex)]
        self.assertLess(len(set(groups)), len(groups) * 0.8)
        self.assertLessEqual(max(groups.count(g) for g in set(groups)), voice.GROUP_MAX_LINES)

    def test_workers_compile(self):
        for f in ("cb_worker.py", "pocket_worker.py", "qwen_worker.py"):
            py_compile.compile(str(HERE / "toon" / f), doraise=True)


class SmoothMotion(unittest.TestCase):
    """2026-12-17, Joey: "it looks like stop motion... it needs to be like a smooth animation"."""

    def _frame(self, arm):
        v = [0.0, 1.4, 0.0, 46.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, arm, 20.0, 0.0, 20.0, 0.0, 0.0, "smug", None, 0]
        return v

    def test_a_gesture_swings_in_instead_of_jumping(self):
        seq = [self._frame(-12.0)] * 10 + [self._frame(160.0)] * 40
        out = scene3d.follow(seq, 1 / 30)
        arm = [v[10] for v in out]
        steps = [abs(b - a) for a, b in zip(arm, arm[1:])]
        self.assertLess(max(steps), 60)                          # was one 172-degree jump
        self.assertGreater(sum(1 for d in steps if d > 1), 5)     # spread over many frames
        self.assertGreater(max(arm), 160)                         # a little overshoot (follow-through)
        self.assertAlmostEqual(arm[-1], 160, delta=2)             # and it settles in the pose
        self.assertEqual([v[0] for v in out], [v[0] for v in seq])   # positions are never delayed

    def test_off_stage_resets(self):
        out = scene3d.follow([self._frame(0.0), None, self._frame(90.0)], 1 / 30)
        self.assertIsNone(out[1])
        self.assertEqual(out[2][10], 90.0)                         # comes back on stage already in its pose

    def test_a_big_swing_winds_up_first(self):
        seq = [self._frame(-12.0)] * 20 + [self._frame(160.0)] * 30
        arm = [v[10] for v in scene3d.follow(scene3d.anticipate(seq, 1 / 30), 1 / 30)]
        self.assertLess(min(arm[:20]), -25)                        # dips back before it swings up
        self.assertAlmostEqual(arm[-1], 160, delta=2)
        small = [self._frame(0.0)] * 10 + [self._frame(20.0)] * 10   # small moves get no wind-up
        self.assertEqual([v[10] for v in scene3d.anticipate(small, 1 / 30)], [v[10] for v in small])

    def test_loose_parts_lag_and_settle(self):
        walk = [self._frame(0.0) for _ in range(30)]
        for i, v in enumerate(walk):
            v[0], v[3] = 0.1 * i, 80.0
        stop = [self._frame(0.0) for _ in range(60)]
        for v in stop:
            v[0], v[3] = 3.0, 80.0
        out = scene3d.wobble(walk + stop, 1 / 30)
        self.assertEqual(len(out[0]), 21)
        self.assertLess(out[25][19], -5)                           # leans back while walking
        self.assertGreater(max(v[19] for v in out[30:50]), 1)      # swings forward when it stops
        self.assertLess(abs(out[-1][19]), 0.5)                     # and settles
        self.assertIsNone(scene3d.wobble([None], 1 / 30)[0])

    def test_a_run_swings_harder_than_a_walk_and_stays_upright(self):
        """2026-12-19, the review: "no clear running movement is visible" (a run looked like a hunched walk)."""
        def pose(swing, crouch):
            return {"x": 800, "facing": 1, "walk": math.pi / 2, "walk_amt": 1.0, "swing": (math.pi / 2, swing),
                    "crouch": crouch, "bend": 8.0, "lean": 8.0, "turn": 0.3}
        sh = {"scene": {"type": "outdoor"}, "id": "x", "expr": {}}
        with mock.patch.object(scene3d, "_expr_name", lambda *a: "neutral"):
            walk = scene3d.person_frame(pose(0.8, 6.0), sh, "me", 0.0, 1.0)
            run = scene3d.person_frame(pose(1.5, 22.0), sh, "me", 0.0, 1.0)
        self.assertGreater(abs(run[8] - run[9]), abs(walk[8] - walk[9]) * 1.3)     # wider strides
        self.assertGreater(abs(run[10] - run[12]), abs(walk[10] - walk[12]) * 1.3) # arms pump
        self.assertLess(run[6], 26)                                                # leaning in, not folded over

    def test_nobody_stands_frozen_and_each_has_a_rhythm(self):
        a = [scene3d.life("kevin", t / 30) for t in range(90)]
        b = [scene3d.life("linda", t / 30) for t in range(90)]
        self.assertNotEqual(a, b)
        for ch in range(6):
            vals = [x[ch] for x in a]
            self.assertGreater(max(vals) - min(vals), 0.001)       # it moves
        self.assertLess(max(abs(x[3]) for x in a), 12)            # but only a little (head turn under 12 degrees)


class Framing3D(unittest.TestCase):
    """2026-12-17: the 2D framing measured the 2D drawings and pulled close-ups back to wide shots, so the 3D people
    were tiny on a phone. The 3D framing measures the real 3D bodies through the real 3D camera."""

    @classmethod
    def setUpClass(cls):
        ex = json.loads((HERE / "series" / "fiction" / "example.json").read_text(encoding="utf-8"))
        audio = []
        for sh in ex["shots"]:
            for b in sh["beats"]:
                if b.get("type") == "line":
                    ws = b["text"].split()
                    audio.append({"dur": 0.36 * len(ws), "wav": "", "env": [], "visemes": [],
                                  "words": [[i * 0.36, i * 0.36 + 0.3, w.strip(".,:?!")] for i, w in enumerate(ws)]})
        cls.patch = mock.patch.object(scene3d, "enabled", lambda cfg=None: True)
        cls.patch.start()
        stage._F3D = (0.0, None)
        cls.tl = stage.compile_timeline(ex, audio)

    @classmethod
    def tearDownClass(cls):
        cls.patch.stop()
        stage._F3D = (0.0, None)

    def _keys(self, want):
        for sh in self.tl["shots"]:
            for i, k in enumerate(sh["cam"]):
                if i + 1 < len(sh["cam"]) and sh["cam"][i + 1]["t"] <= sh["cam"][0]["t"] + 0.15:
                    continue                                   # replaced at the shot's start: never on screen
                if want(k):
                    nxt = sh["cam"][i + 1]["t"] if i + 1 < len(sh["cam"]) else sh["t1"]
                    t = (max(k["t"], sh["t0"]) + nxt) / 2 + k.get("ease", 0) / 2
                    yield sh, k, min(t, sh["t1"] - 0.05)

    def test_face_close_ups_stay_close(self):
        zs = [stage.camera_at(self.tl, sh, t, stage.poses_at(self.tl, sh, t))[2]
              for sh, k, t in self._keys(lambda k: k.get("frame") == "face" and k["on"] != "all")]
        self.assertTrue(zs)
        self.assertGreater(sorted(zs)[len(zs) // 2], 2.5)            # was pulled back to about 0.8

    def test_one_person_fills_the_picture(self):
        zs = [stage.camera_at(self.tl, sh, t, stage.poses_at(self.tl, sh, t))[2]
              for sh, k, t in self._keys(lambda k: k["on"] != "all" and len(k["on"]) == 1 and k.get("frame") != "face")]
        self.assertTrue(zs)
        self.assertGreater(sorted(zs)[len(zs) // 2], 1.3)

    def test_nobody_is_sliced_in_half(self):
        from toon import framecheck
        bad = 0
        for sh in self.tl["shots"]:
            if scene3d.is_3d_shot(sh):
                bad += len(framecheck.shot_cuts(self.tl, sh))
        self.assertLessEqual(bad, 2)

    def test_a_subject_is_whole_on_screen(self):
        for sh, k, t in self._keys(lambda k: k["on"] != "all" and k.get("frame") != "face"):
            poses = stage.poses_at(self.tl, sh, t)
            c3 = scene3d.cam3d(stage.camera_at(self.tl, sh, t, poses), sh["index"])
            for w in k["on"]:
                if w in poses:
                    x0, x1, y0, _, _ = scene3d._box(self.tl, sh, w, poses[w], t, c3)
                    self.assertGreater(x0, -30, (sh["id"], w, t))
                    self.assertLess(x1, stage.W + 30, (sh["id"], w, t))
                    self.assertGreater(y0, -10, (sh["id"], w, t))


class Example(unittest.TestCase):
    def test_the_writers_brain_rot_example_is_a_valid_short(self):
        from toon import writer
        ex = json.loads((HERE / "series" / "fiction" / "example.json").read_text(encoding="utf-8"))
        self.assertEqual(stage.validate(ex), [])
        self.assertEqual(writer.pace_problems(dict(ex, length="short")), [])
        lines = [b["text"] for sh in ex["shots"] for b in sh["beats"] if b.get("type") == "line"]
        self.assertTrue(any("?" in t for t in lines[-2:]))          # it ends on a question people answer in comments


class FictionChecks(unittest.TestCase):
    """2026-12-19: made-up stories ask the viewer something, end on a comment question and copy nothing from the example."""

    def setUp(self):
        from toon import writer
        self.w = writer
        self.ex = json.loads((HERE / "series" / "fiction" / "example.json").read_text(encoding="utf-8"))

    def _script(self, lines):
        return {"shots": [{"beats": [{"type": "line", "text": t} for t in lines]}]}

    def test_the_example_itself_passes(self):
        self.assertEqual(self.w.fiction_problems(self.ex, {}), [])

    def test_copied_lines_are_sent_back(self):
        s = self._script(["My cat opened a bank.", "Guess who robbed it? You?", "Team cat or team dog?",
                          "So I ran. Huss. Huss. Huss.", "Who wins?"])
        self.assertTrue(any("copies the example" in e for e in self.w.fiction_problems(s, self.ex)))

    def test_no_comment_question_is_sent_back(self):
        s = self._script(["My cat opened a bank.", "Guess who robbed it? You?", "It was the cat.", "The end."])
        errs = self.w.fiction_problems(s, self.ex)
        self.assertTrue(any("comments" in e for e in errs))
        self.assertFalse(any("middle" in e for e in errs))


class FirstFrame(unittest.TestCase):
    """2026-12-19, the review: 'the first frame is an idle wide shot'."""

    def test_keys_at_one_moment_count_as_one(self):
        from toon import stage
        sh = {"cam": [{"t": 0.12, "on": "all", "ease": 0.0}, {"t": 0.12, "on": ["gary"], "ease": 0.3},
                      {"t": 2.0, "on": ["me"], "ease": 0.9}]}
        for t in (0.0, 0.12, 0.2):
            prev, cur = stage.cam_keys_at(sh, t)
            self.assertIsNone(prev)
            self.assertEqual(cur["on"], ["gary"])                 # no glide in from the wide shot
        prev, cur = stage.cam_keys_at(sh, 2.1)
        self.assertEqual((prev["on"], cur["on"]), (["gary"], ["me"]))

    def test_the_first_moves_are_under_way_on_frame_0(self):
        from toon import stage
        sc = json.loads((HERE / "series" / "fiction" / "example.json").read_text(encoding="utf-8"))
        audio = [{"dur": 1.6, "wav": "", "env": [], "visemes": []} for sh in sc["shots"] for b in sh["beats"]
                 if b.get("type") == "line"]
        tl = stage.compile_timeline(sc, audio, {})
        ps = stage.poses_at(tl, tl["shots"][0], 0.0)
        moving = [w for w, p in ps.items() if p["gb"] != "rest" or abs(p["lift"]) > 5]
        self.assertTrue(moving, "nobody is acting on the first frame")


class SquashStretch(unittest.TestCase):
    """2026-12-19: 3D bodies only scaled evenly; now they squash on a landing and stretch on a jump, like the 2D ones."""

    def test_squash_is_kept_and_limited(self):
        self.assertAlmostEqual(scene3d.squash3d({"squash": 0.2}), 0.16, places=3)
        self.assertEqual(scene3d.squash3d({}), 0.0)
        self.assertLessEqual(scene3d.squash3d({"squash": 5}), 0.25)
        self.assertGreaterEqual(scene3d.squash3d({"squash": -5}), -0.2)

    def test_the_plan_carries_it_and_blender_reads_it(self):
        from toon import stage
        sc = json.loads((HERE / "series" / "fiction" / "example.json").read_text(encoding="utf-8"))
        audio = [{"dur": 1.6, "wav": "", "env": [], "visemes": []} for sh in sc["shots"] for b in sh["beats"]
                 if b.get("type") == "line"]
        tl = stage.compile_timeline(sc, audio, {})
        with tempfile.TemporaryDirectory() as d, mock.patch.object(scene3d, "faces_dir", lambda: Path(d)):
            plan = scene3d.build_plan(tl, 0, 30, 1, (270, 480), 4, Path(d), part=(0, 30))
        v = next(iter(plan["frames"]["1"]["p"].values()))
        self.assertEqual(len(v), 23)      # v[22]: eating (2026-12-19)
        src = (HERE / "toon3d" / "blocky.py").read_text(encoding="utf-8")
        self.assertIn("v[21] if len(v) > 21", src)


class NarratedActions(unittest.TestCase):
    """2026-12-19, the review: 'Gordon ate the application, but no eating is visible', 'no handshake is visible'."""

    def _shot(self, text, react):
        return [{"beats": [{"type": "line", "text": text, "react": react}]}]

    def test_an_unshown_action_is_sent_back(self):
        from toon import writer
        self.assertTrue(writer.verb_problems(self._shot("I got a handshake and the door.", [])))
        self.assertTrue(writer.verb_problems(self._shot("Then Gordon ate my application.", [{"who": "g", "gesture": "hips"}])))

    def test_a_shown_action_passes(self):
        from toon import writer
        self.assertEqual(writer.verb_problems(self._shot("Dennis wrote that down.", [{"who": "d", "gesture": "write"}])), [])
        self.assertEqual(writer.verb_problems(self._shot("Then Gordon ate my application.", [{"who": "g", "gesture": "eat"}])), [])
        self.assertEqual(writer.verb_problems(self._shot("Nobody else signed up.", [])), [])


class MotionBlur(unittest.TestCase):
    """2026-12-19 ('looks like stop motion'): Blender's motion blur asks our frame handler for in-between moments;
    the plan marks camera cuts so a cut is never smeared, and the camera tilt no longer jumps at zoom 1.6."""

    def _blocky(self):
        import importlib, sys as sys_
        from unittest import mock
        with mock.patch.dict(sys_.modules, {"bpy": mock.MagicMock(), "bmesh": mock.MagicMock()}):
            sys_.modules.pop("toon3d.blocky", None)
            return importlib.import_module("toon3d.blocky")

    def test_in_between_moments_blend_but_never_across_a_cut(self):
        b = self._blocky()
        v1 = [0.0, 0, 0, 170.0] + [0.0] * 12 + ["happy", None, False] + [0.0, 0.0, 0.0]
        v2 = [2.0, 0, 0, -170.0] + [0.0] * 12 + ["sad", "cup", True] + [1.0, 0.0, 0.2]
        d1 = {"cam": [0, -10, 5, 0, 0, 4, 40], "p": {"a": v1}, "m": {"box": [0, 0, 0]}}
        d2 = {"cam": [2, -10, 5, 2, 0, 4, 44], "p": {"a": v2}, "m": {"box": [4, 0, 10]}}
        mid = b.between(d1, d2, 0.25)
        self.assertAlmostEqual(mid["cam"][0], 0.5)
        self.assertAlmostEqual(mid["p"]["a"][0], 0.5)
        self.assertAlmostEqual(mid["p"]["a"][3], 175.0)          # the short way round, not through 0
        self.assertEqual(mid["p"]["a"][16:19], ["happy", None, False])
        self.assertAlmostEqual(mid["m"]["box"][0], 1.0)
        self.assertEqual(b.between(d1, dict(d2, cut=True), 0.25), d1)
        self.assertEqual(b.between(d1, dict(d2, cut=True), 0.75)["cam"], d2["cam"])
        self.assertEqual(b.between(d1, None, 0.75), d1)

    def test_plan_marks_cuts_and_stills_get_no_blur(self):
        sc = json.loads((HERE / "series" / "fiction" / "example.json").read_text(encoding="utf-8"))
        audio = [{"dur": 1.6, "wav": "", "env": [], "visemes": []} for sh in sc["shots"] for b in sh["beats"]
                 if b.get("type") == "line"]
        tl = stage.compile_timeline(sc, audio, {"shots": {sh["id"]: {"punch": True} for sh in sc["shots"]}})
        tl["fps"] = 30
        cuts = 0
        for i, sh in enumerate(tl["shots"]):
            plan = scene3d.build_plan(tl, i, 30, 1, (1080, 1920), 4, HERE / "unused")
            self.assertEqual(plan["motion_blur"], 0.5)
            cuts += sum(1 for d in plan["frames"].values() if d.get("cut"))
        self.assertGreater(cuts, 0)                               # the repair's snap cut-ins are cuts
        self.assertEqual(scene3d.motion_blur(2), 0.25)
        self.assertEqual(scene3d.motion_blur(10 ** 9), 0.0)

    def test_a_blink_keeps_the_mood(self):
        from toon3d import faces
        b = self._blocky()
        self.assertEqual(set(b.EXPRESSIONS), set(faces.FACES))     # Blender loads a picture for every face
        self.assertEqual(faces.FACES["blink_sad"]["mouth"], faces.FACES["sad"]["mouth"])
        self.assertEqual(faces.FACES["blink_sad"]["eyes"], "closed")
        sc = json.loads((HERE / "series" / "fiction" / "example.json").read_text(encoding="utf-8"))
        audio = [{"dur": 1.6, "wav": "", "env": [], "visemes": []} for sh in sc["shots"] for b_ in sh["beats"]
                 if b_.get("type") == "line"]
        tl = stage.compile_timeline(sc, audio, {})
        sh = tl["shots"][0]
        w = next(iter(sh["chars"]))
        p = dict(stage.poses_at(tl, sh, sh["t0"] + 0.5)[w], blink=1.0)
        face = scene3d.person_frame(p, sh, w, 0.0, sh["t0"] + 0.5)[16]
        self.assertTrue(face.startswith("blink"), face)

    def test_camera_tilt_changes_smoothly_with_zoom(self):
        zs = [1.0 + i * 0.01 for i in range(150)]
        cams = [scene3d.cam3d((540.0, 1200.0, z), 0) for z in zs]
        steps = [abs(b[2] - a[2]) for a, b in zip(cams, cams[1:])]
        self.assertLess(max(steps), 3 * sorted(steps)[len(steps) // 2] + 0.05)


class Chairs(unittest.TestCase):
    """2026-12-19: 'He got the good chair' showed a goose standing - now a chair prop and "ride" seat someone."""

    def test_someone_sits_on_a_chair(self):
        sc = json.loads((HERE / "series" / "fiction" / "example.json").read_text(encoding="utf-8"))
        sh0 = sc["shots"][0]
        who = sh0["place"][0]["who"]
        sh0["scene"].setdefault("props", []).append({"kind": "chair", "id": "seat1", "x": sh0["place"][0]["x"]})
        sh0["place"][0]["ride"] = "seat1"
        self.assertEqual(stage.validate(sc), [])
        audio = [{"dur": 1.6, "wav": "", "env": [], "visemes": []} for sh in sc["shots"] for b in sh["beats"]
                 if b.get("type") == "line"]
        tl = stage.compile_timeline(sc, audio, {})
        sh = tl["shots"][0]
        p = stage.poses_at(tl, sh, sh["t0"] + 0.5)[who]
        self.assertTrue(p["seated"])
        self.assertEqual(p["seat_kind"], "chair")
        v = scene3d.person_frame(p, sh, who, 1.4, sh["t0"] + 0.5)
        self.assertAlmostEqual(v[1], scene3d.SEAT_Y - 0.45)        # hips over the seat
        self.assertLess(abs(v[3]), 20)                              # facing the camera
        self.assertEqual(v[8], 86)                                  # legs forward
        spec = scene3d.set_spec(sh)
        self.assertEqual(next(q for q in spec["props3d"] if q.get("id") == "seat1")["y3"], scene3d.SEAT_Y)
        src = (HERE / "toon3d" / "blocky.py").read_text(encoding="utf-8")
        self.assertIn('"chair": lambda: chair3d(', src)
        self.assertIn('"throne": lambda: chair3d(', src)


class SeatWords(unittest.TestCase):
    def test_a_chair_in_the_words_needs_someone_sitting(self):
        from toon import writer
        sh = {"scene": {"props": []}, "place": [{"who": "a", "x": 0.4}],
              "beats": [{"type": "line", "text": "He took my chair."}]}
        self.assertTrue(any("nobody sits" in e for e in writer.framing3d_problems({"shots": [sh]})))
        sh["scene"]["props"].append({"kind": "chair", "id": "c1", "x": 0.4})
        sh["place"][0]["ride"] = "c1"
        self.assertFalse(any("nobody sits" in e for e in writer.framing3d_problems({"shots": [sh]})))
        sh["beats"][0]["text"] = "The boat sat in the harbour for years."
        self.assertEqual(writer.seat_problems([dict(sh, place=[{"who": "a", "x": 0.4}])]), [])


class HeldCards(unittest.TestCase):
    """2026-12-19: 'no visible badge', a white letter on a white goose: phones and badges, and cards face the camera."""

    def test_phone_and_badge_can_be_held_and_drawn(self):
        import skia
        from toon import people
        for item in ("phone", "badge"):
            self.assertIn(item, people.PROPS)
        src = (HERE / "toon3d" / "blocky.py").read_text(encoding="utf-8")
        self.assertIn('elif kind == "phone":', src)
        self.assertIn('elif kind == "badge":', src)
        self.assertIn('UPRIGHT = {"badge", "phone", "letter"', src)
        sc = json.loads((HERE / "series" / "fiction" / "example.json").read_text(encoding="utf-8"))
        b = next(b for sh in sc["shots"] for b in sh["beats"] if b.get("type") == "line")
        b["react"].append({"who": sc["shots"][0]["place"][0]["who"], "at": 0.5, "hold": "phone"})
        self.assertEqual(stage.validate(sc), [])


class FaceCloseUps(unittest.TestCase):
    def test_a_face_close_up_of_two_people_becomes_a_two_shot(self):
        sc = json.loads((HERE / "series" / "fiction" / "example.json").read_text(encoding="utf-8"))
        sh0 = sc["shots"][0]
        two = [p["who"] for p in sh0["place"][:2]]
        b = next(b for b in sh0["beats"] if b.get("type") == "line")
        b["cam"] = {"on": two, "zoom": 2.0, "frame": "face"}
        audio = [{"dur": 1.6, "wav": "", "env": [], "visemes": []} for sh in sc["shots"] for b_ in sh["beats"]
                 if b_.get("type") == "line"]
        tl = stage.compile_timeline(sc, audio, {})
        k = next(k for k in tl["shots"][0]["cam"] if k["on"] == two)
        self.assertEqual(k["frame"], "body")
        self.assertLessEqual(k["zoom"], 1.6)


class Eating(unittest.TestCase):
    """2026-12-19: 'no clear eating action'. While someone eats, the held thing sits at the mouth and shrinks."""

    def test_eat_moves_the_thing_to_the_mouth(self):
        sh = {"chars": {"g": {"init": {"gesture": "rest"}, "keys": [
            {"t": 1.0, "k": "gesture", "v": "eat"}, {"t": 2.5, "k": "gesture", "v": "hips"}]}}}
        self.assertEqual(scene3d.eat_amount(sh, "g", 0.5), -1.0)
        self.assertAlmostEqual(scene3d.eat_amount(sh, "g", 1.5), 0.5)
        self.assertEqual(scene3d.eat_amount(sh, "g", 2.2), 1.0)
        self.assertEqual(scene3d.eat_amount(sh, "g", 2.6), -1.0)
        p = {"x": 540, "y": 1500, "facing": 1, "hold": "letter", "ga": "eat", "gb": "eat", "gmix": 1.0}
        self.assertEqual(scene3d.person_frame(p, sh, "g", 0.0, 1.5)[18], 2)
        self.assertEqual(scene3d.person_frame(p, sh, "g", 0.0, 0.5)[18], 0)
        self.assertIn("eat", scene3d.ARMS)
        src = (HERE / "toon3d" / "blocky.py").read_text(encoding="utf-8")
        self.assertIn("def mouth_item(", src)
        self.assertIn("v[22] if len(v) > 22", src)

    def test_a_sound_word_is_drawn_on_top_of_emotes(self):
        src = (HERE / "toon" / "scene3d.py").read_text(encoding="utf-8")
        self.assertIn('key=lambda m: str(m[0]).startswith("pow:")', src)


class LeaversWalkOut(unittest.TestCase):
    """2026-12-19: someone walking out made the camera zoom out to 0.72 and follow them, so the handshake before it was
    too small to see and the people left behind got sliced. Now the camera holds and lets the leaver walk out."""

    def test_coming_or_going(self):
        sh = {"chars": {"me": {"keys": [{"t": 2.0, "k": "move", "mode": "walk", "x0": 520.0, "x1": -280.0, "dur": 1.0}]},
                        "you": {"keys": [{"t": 2.0, "k": "move", "mode": "walk", "x0": 300.0, "x1": 700.0, "dur": 1.0}]}}}
        self.assertFalse(scene3d.coming_or_going(sh, "me", 1.5))
        self.assertTrue(scene3d.coming_or_going(sh, "me", 2.5))
        self.assertTrue(scene3d.coming_or_going(sh, "me", 4.0))
        self.assertFalse(scene3d.coming_or_going(sh, "you", 2.5))

    def test_an_exit_keeps_the_close_framing_and_slices_nobody(self):
        from toon import framecheck
        sc = json.loads((HERE / "series" / "fiction" / "example.json").read_text(encoding="utf-8"))
        sh0 = sc["shots"][0]
        a, b = sh0["place"][0]["who"], sh0["place"][1]["who"]
        line = next(i for i, x in enumerate(sh0["beats"]) if x.get("type") == "line")
        sh0["beats"][line]["cam"] = {"on": [a, b], "zoom": 1.45}
        sh0["beats"].insert(line + 1, {"type": "action", "who": a, "do": "exit", "to": "left"})
        audio = [{"dur": 1.6, "wav": "", "env": [], "visemes": []} for sh in sc["shots"] for b_ in sh["beats"]
                 if b_.get("type") == "line"]
        with mock.patch.object(scene3d, "enabled", lambda cfg=None: True):
            stage._F3D = (0.0, None)
            try:
                tl = stage.compile_timeline(sc, audio, {})
                tl["fps"] = 30
                sh = tl["shots"][0]
                k = next(k for k in sh["cam"] if k["on"] == [a, b])
                z = stage.camera_at(tl, sh, k["t"] + 1.0, stage.poses_at(tl, sh, k["t"] + 1.0))[2]
                cuts = framecheck.shot_cuts(tl, sh)
            finally:
                stage._F3D = (0.0, None)
        self.assertGreater(z, 1.0)
        self.assertEqual(cuts, [])


class SleepDuringARender(unittest.TestCase):
    """2026-12-21: the PC slept mid-shot and Blender 'timed out after -136840 seconds': that shot is drawn again."""

    def test_a_sleep_is_told_from_a_hang(self):
        self.assertTrue(scene3d.slept_through(150000, 1500))
        self.assertFalse(scene3d.slept_through(1503, 1500))

    def test_the_shot_is_tried_again_after_a_sleep(self):
        import subprocess
        calls = []
        clock = iter([0.0, 999999.0, 1000000.0, 1000010.0])

        def fake_run(cmd, **kw):
            calls.append(1)
            if len(calls) == 1:
                raise subprocess.TimeoutExpired(cmd, kw.get("timeout"))
            return subprocess.CompletedProcess(cmd, 0, "ok", "")
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(scene3d, "blender_exe", lambda: "blender"), \
                mock.patch.object(scene3d.subprocess, "run", fake_run), \
                mock.patch.object(scene3d.time, "monotonic", lambda: next(clock)):
            scene3d.run_blender({"out": str(Path(d) / "out")}, Path(d) / "w", timeout=100)
        self.assertEqual(len(calls), 2)


class CutInRepair(unittest.TestCase):
    """2026-12-19: the 'static shot' repair cut the goose opening to the boss behind a desk; it now leaves the first line
    alone, cuts to whoever acts and comes back to the shot's own framing."""

    def test_cut_ins_follow_the_action_and_keep_the_opening(self):
        from toon import stage
        sc = json.loads((HERE / "series" / "fiction" / "example.json").read_text(encoding="utf-8"))
        audio = [{"dur": 1.6, "wav": "", "env": [], "visemes": []} for sh in sc["shots"] for b in sh["beats"]
                 if b.get("type") == "line"]
        plain = stage.compile_timeline(sc, audio, {})
        tune = {"shots": {sh["id"]: {"punch": True} for sh in sc["shots"]}}
        fixed = stage.compile_timeline(sc, audio, tune)
        a, b = plain["shots"][0], fixed["shots"][0]
        t0 = b["t0"] + 0.3
        self.assertEqual(stage.cam_keys_at(a, t0)[1]["on"], stage.cam_keys_at(b, t0)[1]["on"])
        for sa, sh in zip(plain["shots"], fixed["shots"]):           # the repair adds no wide shots of its own
            wide = lambda s_: sum(1 for k in s_["cam"][1:] if k["on"] == "all")
            self.assertLessEqual(wide(sh), wide(sa), sh["id"])


class SoundWords(unittest.TestCase):
    """2026-12-19: 'no honk is visible' - a comic sound word bursts out of whoever makes the sound."""

    def test_sound_words_are_short_capitals(self):
        from toon import stage
        self.assertEqual(stage.pow_word("honk"), "HONK!")
        self.assertEqual(stage.pow_word("Chomp!"), "CHOMP!")
        self.assertTrue(stage._check_acting({"who": "a", "pow": "a very long sound"}, "x", {"a"}))
        self.assertEqual(stage._check_acting({"who": "a", "pow": "HONK!"}, "x", {"a"}), [])

    def test_a_sound_word_at_the_edge_stays_whole(self):
        import skia
        from toon import render, stage
        surf = skia.Surface(stage.W, stage.H)
        render.draw_emote(surf.getCanvas(), "pow:CHOMP!", stage.W - 10, 40, 0.4, 1.3)
        a = surf.makeImageSnapshot().toarray()[:, :, 3]
        cols, rows = a.any(axis=0).nonzero()[0], a.any(axis=1).nonzero()[0]
        self.assertLess(cols.max(), stage.W - 4)
        self.assertGreater(rows.min(), 4)

    def test_a_still_last_line_is_sent_back(self):
        from toon import writer
        first = {"type": "line", "text": "Hi.", "react": [{"who": "a", "at": 0.0, "do": "hop"}]}
        last = {"type": "line", "text": "Would you?", "react": [{"who": "a", "at": 0.1, "gesture": "plead"}]}
        sc = {"shots": [{"beats": [first, {"type": "line", "text": "Guess what?"}, last]}]}
        self.assertTrue(any("last line must keep moving" in e for e in writer.fiction_problems(sc)))
        last["react"].append({"who": "a", "at": 0.6, "do": "nod"})
        self.assertFalse(any("last line must keep moving" in e for e in writer.fiction_problems(sc)))

    def test_too_many_sound_words_are_sent_back(self):
        from toon import writer
        beat = lambda w: {"type": "line", "text": "Hi.", "react": [{"who": "a", "do": "hop", "pow": w}]}
        sc = {"shots": [{"beats": [beat("HONK!"), beat("honk"), beat("HONK"), {"type": "line", "text": "Would you?"}]}]}
        self.assertTrue(any("sound words" in e for e in writer.fiction_problems(sc)))
        sc["shots"][0]["beats"][2] = beat("SLAM!")
        self.assertFalse(any("sound words" in e for e in writer.fiction_problems(sc)))

    def test_a_sound_word_pops_and_draws(self):
        import skia
        from toon import render, stage
        sc = json.loads((HERE / "series" / "fiction" / "example.json").read_text(encoding="utf-8"))
        audio = [{"dur": 1.6, "wav": "", "env": [], "visemes": []} for sh in sc["shots"] for b in sh["beats"]
                 if b.get("type") == "line"]
        tl = stage.compile_timeline(sc, audio, {})
        found = [(sh, k) for sh in tl["shots"] for w, ch in sh["chars"].items() for k in ch["keys"]
                 if k.get("k") == "emote" and str(k.get("v")).startswith("pow:")]
        self.assertTrue(found)
        surf = skia.Surface(400, 300)
        render.draw_emote(surf.getCanvas(), found[0][1]["v"], 200, 200, 0.4, 1.0)
        self.assertTrue(surf.makeImageSnapshot().toarray()[:, :, 3].any())


class Review3D(unittest.TestCase):
    def test_the_review_measures_3d_bodies_for_cut_offs(self):
        """2026-12-19: the review's edge check used the 2D drawings and 'fixed' slices that were not there in 3D."""
        src = (HERE / "toon" / "review.py").read_text(encoding="utf-8")
        self.assertIn("cuts_at(tl, sh, t)", src)
        self.assertIn("_is_3d(sh)", src)


class Confetti(unittest.TestCase):
    def test_confetti_covers_the_picture_and_is_gone_after(self):
        """2026-12-19: a win showed only small sparkles up in the sky, out of the close-up."""
        import skia
        from toon import hscenes
        W, H = 270, 480

        def drawn(u):
            surf = skia.Surface(W, H)
            c = surf.getCanvas()
            c.clear(skia.Color(0, 0, 0))
            hscenes.screen_effect(c, u, [[0.0, "confetti", 500]], W, H)
            a = surf.makeImageSnapshot().toarray()[:, :, :3].max(axis=2) > 0
            return a
        a = drawn(0.8)
        self.assertTrue(a[: H // 2].any() and a[H // 2:].any())      # top and bottom half
        self.assertTrue(a[:, : W // 2].any() and a[:, W // 2:].any())
        self.assertFalse(drawn(3.0).any())
        self.assertIn("confetti", hscenes.EFFECTS)


class Signs(unittest.TestCase):
    def test_sign_words_fit_two_short_lines(self):
        self.assertEqual(scene3d.sign_words("Vote Kevin!"), "VOTE\nKEVIN!")
        self.assertEqual(scene3d.sign_words("hired"), "HIRED")
        self.assertTrue(all(len(x) <= 12 for x in scene3d.sign_words("Employee of the Month forever").split("\n")))

    def test_a_sign_carries_its_words_into_the_3d_set(self):
        sh = {"scene": {"type": "outdoor", "props": [{"kind": "sign", "x": 0.4, "text": "Vote Kevin!"}]}}
        self.assertEqual(scene3d.set_spec(sh)["props3d"][0]["text"], "VOTE\nKEVIN!")


class GuessCounts(unittest.TestCase):
    def test_guess_what_with_a_full_stop_asks_the_viewer(self):
        from toon import writer
        s = {"shots": [{"beats": [{"type": "line", "text": t} for t in
                                  ("One.", "Then she turned to me. Guess what I got.", "Three.", "Four.", "Me or him?")]}]}
        s["shots"][0]["beats"][0]["react"] = [{"who": "a", "at": 0.0, "do": "hop"}]
        s["shots"][0]["beats"][-1]["react"] = [{"who": "a", "at": 0.1, "gesture": "plead"}, {"who": "a", "at": 0.6, "do": "nod"}]
        self.assertEqual(writer.fiction_problems(s, {}), [])

    def test_the_first_line_needs_a_move(self):
        from toon import writer
        s = {"shots": [{"beats": [{"type": "line", "text": t, "react": [{"who": "a", "at": 0.1, "gesture": "hips"}]}
                                  for t in ("One.", "Guess what I got.", "Three.", "Four.", "Me or him?")]}]}
        self.assertTrue(any("first frame" in e for e in writer.fiction_problems(s, {})))


class Framing3DWriter(unittest.TestCase):
    """2026-12-19: wide 'all' shots made everyone tiny in 3D; the writer opens close and keeps wide shots rare."""

    def _shot(self, cam, xs, lines):
        return {"cam": cam, "place": [{"who": f"p{i}", "x": x} for i, x in enumerate(xs)],
                "beats": [{"type": "line", "text": t} for t in lines]}

    def test_the_example_passes(self):
        from toon import writer
        ex = json.loads((HERE / "series" / "fiction" / "example.json").read_text(encoding="utf-8"))
        self.assertEqual(writer.framing3d_problems(ex), [])

    def test_two_people_with_someone_between_are_sent_back(self):
        from toon import writer
        sh = {"cam": {"on": ["p0"]}, "place": [{"who": "p0", "x": 0.2}, {"who": "p1", "x": 0.5}, {"who": "p2", "x": 0.8}],
              "beats": [{"type": "line", "text": "One."}, {"type": "line", "text": "Two.", "cam": {"on": ["p0", "p2"]}}]}
        self.assertTrue(any("stands between" in e for e in writer.framing3d_problems({"shots": [sh]})))
        sh["beats"][1]["cam"] = {"on": ["p0", "p1"]}
        self.assertEqual(writer.framing3d_problems({"shots": [sh]}), [])

    def test_a_wide_opening_and_many_wide_lines_are_sent_back(self):
        from toon import writer
        s = {"shots": [self._shot({"on": "all"}, [0.15, 0.5, 0.85], ["One.", "Two.", "Three."])]}
        errs = writer.framing3d_problems(s)
        self.assertTrue(any("open close" in e for e in errs))
        self.assertTrue(any("at most two" in e for e in errs))
        self.assertTrue(any("too far apart" in e for e in errs))
        ok = {"shots": [self._shot({"on": ["p0"]}, [0.4, 0.6], ["One.", "Two."])]}
        self.assertEqual(writer.framing3d_problems(ok), [])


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

    def test_the_reviewer_judges_3d_as_3d(self):
        """2026-12-19: the AI review compared 3D frames with the old 2D style sheet and called them off-style."""
        from toon import review
        p3, ref3 = review.vision_prompt(["a"], {"video": {"style": "3d"}})
        p2, ref2 = review.vision_prompt(["a"], {"video": {"style": "2d"}})
        self.assertFalse(ref3)
        self.assertTrue(ref2)
        self.assertNotIn("reference.png", p3)
        self.assertNotIn("2D", p3)
        self.assertIn("3D", p3)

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
