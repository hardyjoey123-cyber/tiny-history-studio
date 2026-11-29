"""Checks for the Cartoon Studio. Run from the cartoons folder:  .venv\\Scripts\\python.exe -m unittest discover -s tests
They use a temporary folder and never touch real episodes, the real queue or the startup task."""
import datetime as dt
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp(prefix="toon-test-"))
os.environ["TOON_ROOT"] = str(TMP)
shutil.copytree(HERE / "series", TMP / "series")
sys.path.insert(0, str(HERE))

from toon import budget, paths, review, stage, worker  # noqa: E402

CFG = paths.config()


def pilot():
    """Episode 1 (old style, opens on a date card): kept as a fixture because these checks are about the engine."""
    return json.loads((HERE / "tests" / "fixture-great-fire.json").read_text(encoding="utf-8"))


def new_pilot():
    """The approved new-style pilot (also the writer's example in series/pilot.json)."""
    return json.loads((HERE / "series" / "pilot.json").read_text(encoding="utf-8"))


class Scripts(unittest.TestCase):
    def test_pilot_and_reserves_are_valid(self):
        self.assertEqual(stage.validate(pilot()), [])
        self.assertEqual(stage.validate(new_pilot()), [])
        from toon import writer
        self.assertEqual(writer.story_problems(new_pilot()), [])
        for f in (HERE / "series" / "reserve").glob("*.json"):
            self.assertEqual(stage.validate(json.loads(f.read_text(encoding="utf-8"))), [], f.name)

    def test_bad_scripts_are_refused(self):
        s = pilot()
        s["shots"][0]["beats"][1]["who"] = "nobody"
        self.assertTrue(stage.validate(s))
        s = pilot()
        s["shots"][1]["beats"][0]["react"][0]["expr"] = "furious-ish"
        self.assertTrue(any("expr" in e for e in stage.validate(s)))
        self.assertTrue(stage.validate({"title": "x"}))

    def test_timeline_follows_measured_audio(self):
        s = pilot()
        a = stage.estimate_audio(s)
        tl = stage.compile_timeline(s, a)
        for ln, au in zip(tl["lines"], a):
            self.assertAlmostEqual(ln["t1"] - ln["t0"], au["dur"], places=2)
        a2 = [dict(x) for x in a]
        a2[0]["dur"] += 1.0
        tl2 = stage.compile_timeline(s, a2)
        self.assertAlmostEqual(tl2["duration"] - tl["duration"], 1.0, places=2)

    def test_only_changed_shots_are_redrawn(self):
        s = pilot()
        tl = stage.compile_timeline(s, stage.estimate_audio(s))
        tl2 = stage.compile_timeline(s, stage.estimate_audio(s), {"shots": {"monument": {"zoom_k": 0.9}}})
        changed = [a["id"] for a, b in zip(tl["shots"], tl2["shots"]) if a["hash"] != b["hash"]]
        self.assertEqual(changed, ["monument"])

    def test_only_the_narrator_speaks(self):
        s = pilot()
        s["shots"][1]["beats"][0]["who"] = "farriner"
        self.assertTrue(any("only the narrator" in e for e in stage.validate(s)))
        tl = stage.compile_timeline(pilot(), stage.estimate_audio(pilot()))
        self.assertTrue(all(ln["who"] == "narrator" for ln in tl["lines"]))
        sh = tl["shots"][1]
        p = stage.pose_at(tl, sh, "farriner", tl["lines"][1]["t0"] + 0.5)
        self.assertIsNone(p["talk"])                                          # characters never lip-sync

    def test_crowded_placement_never_stacks_characters(self):
        s = pilot()
        s["shots"][2]["place"] = [{"who": "mayor", "x": 0.02}, {"who": "pepys", "x": 0.33}, {"who": "citizen", "x": 0.65}, {"who": "soldier", "x": 0.97}]
        tl = stage.compile_timeline(s, stage.estimate_audio(s))
        xs = {w: c["init"]["x"] for w, c in tl["shots"][2]["chars"].items() if c["init"]["visible"]}
        order = sorted(xs, key=xs.get)
        self.assertEqual(order, ["mayor", "pepys", "citizen", "soldier"])
        for a, b in zip(order, order[1:]):
            self.assertGreaterEqual(xs[b] - xs[a], stage.min_gap(a, b) - 1, (a, b, xs))

    def test_scene_and_cast_checks(self):
        s = pilot()
        s["shots"][2]["scene"]["sky"] = "purple"
        s["cast"]["mayor"]["hat"] = "baseball"
        errs = stage.validate(s)
        self.assertTrue(any("sky" in e for e in errs) and any("hat" in e for e in errs))
        s = pilot()
        s["shots"][0]["place"] = [{"who": "mayor", "x": 0.5}]
        self.assertTrue(any("map and title" in e for e in stage.validate(s)))

    def test_captions_stay_in_safe_area_and_pilot_passes_checks(self):
        s = pilot()
        tl = stage.compile_timeline(s, stage.estimate_audio(s))
        kinds = {i["kind"] for i in review.tech_checks(tl, CFG)}
        self.assertFalse(kinds & {"caption_bounds", "caption_small", "timing", "out_of_frame", "speaker_hidden"}, kinds)


class NewTools(unittest.TestCase):
    """The storytelling tools added on 2026-11-28 (moving props, coin toss, photo freeze, comparison bars, short ending)."""
    def tl(self):
        s = new_pilot()
        return s, stage.compile_timeline(s, stage.estimate_audio(s))

    def test_opening_on_a_date_card_is_refused(self):
        s = pilot()
        s.pop("allow_title_open")
        self.assertTrue(any("date card" in e for e in stage.validate(s)))

    def test_props_move_and_queue_up(self):
        s, tl = self.tl()
        sh = next(x for x in tl["shots"] if x["id"] == "stall")
        a = stage.prop_at(sh, "flyer", sh["t0"])
        b = stage.prop_at(sh, "flyer", sh["t1"] - 0.01)
        self.assertGreater(b["x"], a["x"] + 200)                   # it rolled along the rail
        self.assertGreater(b["rot"], 10)                           # and ended nose down in the sand
        self.assertFalse(b["set"].get("lit"))
        keys = sh["props"]["flyer"]["keys"]
        moves = [k for k in keys if "x1" in k]
        for k1, k2 in zip(moves, moves[1:]):
            self.assertGreaterEqual(k2["t"] + 1e-6, k1["t"] + k1["dur"] - 1e-3)   # moves never overlap

    def test_camera_follows_a_moving_prop(self):
        s, tl = self.tl()
        sh = next(x for x in tl["shots"] if x["id"] == "flight")
        p0, p1 = stage.poses_at(tl, sh, sh["t0"] + 0.1), stage.poses_at(tl, sh, sh["t0"] + 2.5)
        c0 = stage.camera_at(tl, sh, sh["t0"] + 0.1, p0)
        c1 = stage.camera_at(tl, sh, sh["t0"] + 2.5, p1)
        self.assertGreater(c1[0], c0[0] + 150)

    def test_coin_toss_goes_up_and_comes_back(self):
        s, tl = self.tl()
        sh = tl["shots"][0]
        mid = [i for i in stage.items_at(sh, sh["t0"] + 0.8) if i["id"] == "coin"][0]
        end = [i for i in stage.items_at(sh, sh["t0"] + 2.0) if i["id"] == "coin"][0]
        self.assertTrue(0 < mid["toss"] < 1)
        self.assertIsNone(end["toss"])

    def test_photo_compare_and_short_ending(self):
        s, tl = self.tl()
        self.assertTrue(any(x.get("photo") for x in tl["shots"]))
        self.assertTrue(any(o["kind"] == "compare" for x in tl["shots"] for o in x["overlays"]))
        self.assertLessEqual(tl["duration"] - tl["end"]["t0"], 1.6)  # no long closing card

    def test_captions_follow_the_heard_words(self):
        heard = [[0.0, 0.3, "Twelve"], [0.35, 0.9, "seconds."], [1.6, 1.8, "A"], [1.85, 2.2, "hundred"], [2.25, 2.4, "and"],
                 [2.45, 2.8, "twenty"], [2.85, 3.2, "feet."]]
        ch = stage.caption_chunks("12 seconds. 120 feet.", 10.0, 13.3, heard)
        self.assertEqual([c["text"] for c in ch], ["12 seconds.", "120 feet."])
        self.assertAlmostEqual(ch[0]["words"][0][0], 10.0, places=2)
        self.assertGreater(ch[1]["t0"], 11.0)                       # waits for the pause after 'seconds'
        one = stage.caption_chunks("He climbed too steeply and dove into the sand", 0, 3)
        self.assertGreater(len(one[-1]["text"].split()), 1)          # never a lonely last word


class Repairs(unittest.TestCase):
    def test_one_zoom_change_per_shot_and_out_beats_in(self):
        issues = [{"shot": "other-half dex", "fix": "zoom_out", "kind": "out_of_frame"},
                  {"shot": "other-half", "fix": "zoom_out", "kind": "out_of_frame"},
                  {"shot": "other-half", "fix": "zoom_in", "kind": "composition"}]
        tune, done, revoice = review.plan_repairs(issues, {}, ["other-half", "the-tag"])
        self.assertEqual(tune["shots"]["other-half"]["zoom_k"], 0.88)
        self.assertEqual(len(done), 1)
        self.assertFalse(revoice)

    def test_repairs_have_limits(self):
        tune = {}
        for _ in range(10):
            tune, _, _ = review.plan_repairs([{"shot": "a", "fix": "zoom_out", "kind": "x"}], tune, ["a"])
        self.assertGreaterEqual(tune["shots"]["a"]["zoom_k"], 0.68)


class Queue(unittest.TestCase):
    def setUp(self):
        (paths.DATA / "queue.json").unlink(missing_ok=True)

    def test_one_episode_per_day_and_no_catch_up(self):
        q = {"jobs": [], "paused": False}
        day1 = dt.datetime(2026, 11, 18, 10, 0)
        self.assertIsNone(worker.schedule(q, CFG, day1.replace(hour=7)))          # too early
        j = worker.schedule(q, CFG, day1)
        self.assertIsNotNone(j)
        self.assertIsNone(worker.schedule(q, CFG, day1))                           # one is already waiting
        j["status"] = "done"
        self.assertIsNone(worker.schedule(q, CFG, day1.replace(hour=20)))          # today's is made
        later = dt.datetime(2026, 11, 25, 10, 0)                                    # a week off: still only one
        self.assertIsNotNone(worker.schedule(q, CFG, later))
        self.assertIsNone(worker.schedule(q, CFG, later))
        self.assertEqual(len(q["jobs"]), 2)

    def test_no_duplicate_jobs(self):
        q = {"jobs": [], "paused": False}
        self.assertIsNotNone(worker.add_job(q, 5, "2026-11-18", "t"))
        self.assertIsNone(worker.add_job(q, 5, "2026-11-19", "t"))                 # same episode number
        self.assertIsNone(worker.add_job(q, 6, "2026-11-18", "t"))                 # same day
        self.assertEqual(len(q["jobs"]), 1)

    def test_restart_recovery(self):
        q = {"jobs": [{"number": 3, "status": "running", "pid": 999999, "day_key": "d", "error": ""},
                      {"number": 4, "status": "running", "pid": os.getpid(), "day_key": "e", "error": ""}], "paused": False}
        back = worker.recover(q)
        self.assertEqual(back, [3, 4])                                               # dead process, or this new process after restart
        self.assertTrue(all(j["status"] == "queued" for j in q["jobs"]))

    def test_single_instance(self):
        name = f"Local\\ToonTest{os.getpid()}"
        first = worker.single_instance(name)
        self.assertIsNotNone(first)
        self.assertIsNone(worker.single_instance(name))

    def test_pause_survives_restart(self):
        worker.save({"jobs": [], "paused": False})
        msg = worker.remote("pause")                     # studio not running in the test folder: written to the queue file
        self.assertIn("not running", msg)
        self.assertTrue(worker.load()["paused"])


class Checkpoints(unittest.TestCase):
    def test_episode_resumes_after_finished_stages(self):
        from toon import pipeline
        d = paths.ep_dir(77)
        d.mkdir(parents=True, exist_ok=True)
        paths.write_json(d / "script.json", pilot())
        paths.write_json(d / "state.json", {"done": ["voices", "timeline"], "tune": {}, "rounds": 0, "repairs": [], "history": []})
        calls = []
        ep = pipeline.Episode(77, CFG)
        for name in ("voices", "timeline", "preview", "final", "verify"):
            setattr(ep, name, (lambda n: lambda: (calls.append(n), ep.mark(n)))(name))
        ep.review = lambda: (calls.append("review"), ep.mark("review"), False)[2]
        ep.package = lambda: (calls.append("package"), Path("x"))[1]
        ep.run()
        self.assertEqual(calls, ["preview", "review", "final", "verify", "package"])

    def test_stop_request_is_honoured(self):
        from toon import pipeline
        ep = pipeline.Episode(78, CFG, should_stop=lambda: True)
        with self.assertRaises(pipeline.Stopped):
            ep.check()


class Budget(unittest.TestCase):
    def test_daily_call_cap(self):
        (paths.DATA / "budget.json").unlink(missing_ok=True)
        cfg = json.loads(json.dumps(CFG))
        cfg["writer"]["max_calls_per_day"] = 2
        self.assertTrue(budget.take(cfg))
        self.assertTrue(budget.take(cfg))
        self.assertFalse(budget.take(cfg))
        self.assertFalse(budget.paid_allowed(cfg, 0.01))


if __name__ == "__main__":
    unittest.main()
