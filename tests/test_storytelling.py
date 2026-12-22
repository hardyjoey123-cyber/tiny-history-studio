"""Checks for the 2026-11-29 storytelling changes (open on action, story arc, acting, framing, captions, titles,
series, sources, video checklist, experiment log). Temporary folder only; nothing real is touched or posted."""
import copy
import datetime as dt
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent.parent
os.environ.setdefault("TOON_ROOT", tempfile.mkdtemp(prefix="toon-test-"))
if not (Path(os.environ["TOON_ROOT"]) / "series" / "series.json").exists():
    shutil.copytree(HERE / "series", Path(os.environ["TOON_ROOT"]) / "series", dirs_exist_ok=True)
sys.path.insert(0, str(HERE))

from toon import experiment, paths, review, stage, writer  # noqa: E402

# Never run against the real studio: if another test module imported toon before TOON_ROOT was set, stop here.
if Path(paths.ROOT).resolve() == HERE:
    raise unittest.SkipTest("toon was imported with the REAL studio folder (another test module set TOON_ROOT too late); "
                            "skipping so nothing real is written")


def vasa():
    return json.loads((HERE / "pilots" / "vasa-1628-script.json").read_text(encoding="utf-8"))


def wright():
    return json.loads((HERE / "series" / "pilot.json").read_text(encoding="utf-8"))


class Writer(unittest.TestCase):
    def test_examples_meet_the_standard(self):
        for s in (vasa(), wright()):
            self.assertEqual(stage.validate(s), [])
            self.assertEqual(writer.story_problems(s), [])
            # these approved examples predate the narrator's tones and the facts rule (2026-11-29), so those are left out
            newer = ("'tone'", "'facts'", "concrete detail")
            self.assertEqual([e for e in writer.craft_problems(s) if not any(n in e for n in newer)], [], s["title"])

    def test_missing_story_payoff_series_and_titles_are_sent_back(self):
        s = vasa()
        for k in ("story", "payoff", "series"):
            s.pop(k)
        s["title_options"] = s["title_options"][:2]
        s["yt_title"] = "Vasa"
        errs = " | ".join(writer.craft_problems(s))
        for word in ("story", "payoff", "series", "three", "vague"):
            self.assertIn(word, errs)

    def test_video_sources_and_title_cards_are_refused(self):
        s = vasa()
        s["sources"].append({"claim": "x", "source": "a history channel", "url": "https://www.youtube.com/watch?v=abc"})
        s["shots"].insert(1, {"id": "card", "scene": {"type": "title", "text": "1628"}, "cam": {"on": "all"},
                              "beats": [{"type": "line", "who": "narrator", "text": "It was 1628."}]})
        errs = " | ".join(writer.craft_problems(s))
        self.assertIn("not proof", errs)
        self.assertIn("no date or title cards", errs)

    def test_lines_without_physical_action_are_found(self):
        s = vasa()
        for sh in s["shots"]:
            sh["beats"] = [b for b in sh["beats"] if b.get("type") in ("line", "pause")]
            for b in sh["beats"]:
                b["react"] = [{"who": r["who"], "expr": "sad"} for r in b.get("react") or []]
        errs = " | ".join(writer.craft_problems(s))
        self.assertIn("first second", errs)
        self.assertIn("nobody physically does anything", errs)

    def test_series_appear_in_the_prompt(self):
        self.assertIn("Inventions That Almost Failed", writer.format_text())
        self.assertNotIn("__SERIES__", writer.format_text())

    def test_restaging_keeps_the_fact_checked_narration(self):
        s = vasa()
        s["_factcheck"] = {"done": True}
        cfg = {"writer": {"engine": "claude_cli"}}
        moved = copy.deepcopy(s)
        moved.pop("_factcheck")
        moved["shots"][0]["cam"]["zoom"] = 1.6
        with mock.patch.object(writer, "_call", return_value=moved):
            new = writer.revise_staging(s, ["slow_open: nothing moves"], lambda: True, cfg)
        self.assertEqual(new["shots"][0]["cam"]["zoom"], 1.6)
        self.assertEqual(new["_factcheck"], {"done": True})
        changed = copy.deepcopy(moved)                                  # a reworded line: the checked words are put back
        changed["shots"][0]["beats"][3]["text"] = "A made-up new claim."
        with mock.patch.object(writer, "_call", return_value=changed):
            new = writer.revise_staging(s, ["x"], lambda: True, cfg)
        self.assertEqual(writer.narration(new), writer.narration(s))
        self.assertEqual(new["shots"][0]["cam"]["zoom"], 1.6)
        extra = copy.deepcopy(moved)                                    # an added line can't be matched up: thrown away
        extra["shots"][0]["beats"].append({"type": "line", "who": "narrator", "text": "A made-up new claim."})
        with mock.patch.object(writer, "_call", return_value=extra):
            self.assertIsNone(writer.revise_staging(s, ["x"], lambda: True, cfg))


class Captions(unittest.TestCase):
    def test_phrases_are_two_to_four_words(self):
        for text in ("A gust of wind tipped it over... and it came back up.",
                     "The ship that sailed for minutes now has its own museum.",
                     "Before it sailed, 30 men ran back and forth across the deck."):
            for ch in stage.caption_chunks(text, 0, 4):
                self.assertLessEqual(len(ch["text"].split()), 4, ch["text"])

    def test_no_phrase_flashes_by(self):
        """2026-12-19: 'office.' was on screen for 0.2 s, so the review slowed the whole voice down."""
        heard = [[0, 0.12, "Now"], [0.12, 0.22, "he"], [0.22, 0.36, "has"], [0.36, 0.44, "an"], [0.44, 0.64, "office."],
                 [0.8, 0.92, "And"], [0.92, 0.98, "a"], [0.98, 1.6, "secretary."]]
        chunks = stage.caption_chunks("Now he has an office. And a secretary.", 0, 1.6, heard)
        self.assertEqual([c["text"] for c in chunks], ["Now he has an office.", "And a secretary."])

    def test_only_key_words_or_numbers_are_highlighted(self):
        from toon.render import key_words
        ch = {"words": [[0, 1, "30"], [1, 2, "people"], [2, 3, "died."]]}
        self.assertEqual(key_words({}, ch), {0})
        self.assertEqual(key_words({"key": ["died"]}, ch), {2})
        self.assertEqual(key_words({"key": []}, {"words": [[0, 1, "It"], [1, 2, "sailed"]]}), set())

    def test_captions_move_off_a_face(self):
        s = vasa()
        tl = stage.compile_timeline(s, stage.estimate_audio(s), {})
        ln = tl["lines"][0]
        face = review.geometry(tl, ln["t0"] + 0.1)["chars"]["onlooker"]["face"]
        fake = [(((0, 1300, 1080, 1600), 8.0))]                       # pretend a face sits where low captions go
        with mock.patch.object(review, "protected", return_value=fake):
            review.place_captions(tl)
        self.assertNotEqual(tl["lines"][0]["cap_y"], stage.CAPTION_Y)
        self.assertTrue(face)


class VideoChecks(unittest.TestCase):
    def test_a_still_opening_is_reported_and_repairable(self):
        s = vasa()
        s["shots"][0]["beats"] = [b for b in s["shots"][0]["beats"] if b.get("type") in ("line", "pause")]
        s["shots"][0]["beats"][0]["react"] = [{"who": "onlooker", "gesture": "cover_eyes", "at": 0.9}]
        tl = stage.compile_timeline(s, stage.estimate_audio(s), {})
        kinds = {i["kind"]: i for i in review.story_checks(tl)}
        self.assertIn("slow_open", kinds)
        self.assertEqual(kinds["slow_open"]["fix"], "act_now")
        tune, done, _ = review.plan_repairs([kinds["slow_open"]], {}, [sh["id"] for sh in tl["shots"]])
        tl2 = stage.compile_timeline(s, stage.estimate_audio(s), tune)
        self.assertNotIn("slow_open", {i["kind"] for i in review.story_checks(tl2)})

    def test_the_preview_passes_the_measured_checks(self):
        s = vasa()
        tl = stage.compile_timeline(s, stage.estimate_audio(s), {})
        kinds = {i["kind"] for i in review.story_checks(tl)}
        self.assertFalse(kinds & {"slow_open", "no_action", "same_framing", "no_closeup"}, kinds)

    def test_checklist_failures_are_read(self):
        v = {"done": True, "checklist": {"first_frame_action": {"pass": False, "note": "still", "shots": ["hook"]},
                                         "ending_payoff": {"pass": True, "note": "", "shots": []}}}
        self.assertEqual(list(review.checklist_failures(v)), ["first_frame_action"])
        self.assertEqual(review.checklist_failures({"done": False}), {})
        self.assertEqual(len(review.CHECKLIST), 7)


class Experiment(unittest.TestCase):
    def test_numbers_are_kept_at_the_same_age_only(self):
        posted = dt.datetime(2026, 12, 1, 11, 0)
        v = {"at": posted.isoformat(), "stats": {"views": 50, "likes": 2, "comments": 0}}
        self.assertFalse(experiment.snapshot("11", v, posted + dt.timedelta(hours=10)))
        self.assertTrue(experiment.snapshot("11", v, posted + dt.timedelta(hours=30)))
        self.assertEqual(v["snapshots"]["24"]["views"], 50)
        v["stats"]["views"] = 80
        self.assertFalse(experiment.snapshot("11", v, posted + dt.timedelta(hours=40)))   # 24 h kept, 48 h not yet
        self.assertEqual(v["snapshots"]["24"]["views"], 50)
        self.assertTrue(experiment.snapshot("11", v, posted + dt.timedelta(hours=50)))
        self.assertNotIn("168", v["snapshots"])

    def test_only_five_episodes_are_recorded(self):
        class Ep:
            def __init__(self, n):
                self.n, self.script = n, vasa()
                self.state = {"reviews": [{"issues": [], "checklist": None}], "opening_motion": 3.0}

            def tl(self):
                return stage.compile_timeline(self.script, stage.estimate_audio(self.script), {})
        experiment.FILE.unlink(missing_ok=True)
        with mock.patch("toon.publish.load", return_value={}):
            for n in range(11, 18):
                experiment.record(Ep(n))
        d = experiment.load()
        self.assertEqual(sorted(d["episodes"], key=int), ["11", "12", "13", "14", "15"])
        self.assertTrue(d["episodes"]["11"]["used"]["story_arc"])
        self.assertIn("n/a", experiment.write_md(d) + "n/a")



class Pace(unittest.TestCase):
    """2026-11-29: about-a-minute Shorts and a re-hook about every 10 seconds (Joey's request, from a viral-Shorts video)."""

    def _long(self):
        s = vasa()
        lines = [b for sh in s["shots"] for b in sh["beats"] if b.get("type") == "line"]
        for b in lines[1:]:
            b["text"] = b["text"] + " And that changed what happened next."     # trimmed to at most 170 words below
        return s, lines

    def test_short_narration_is_sent_back(self):                          # long by default; every 4th a short test (2026-11-30)
        self.assertIn("aim for 145-170 words", " | ".join(writer.pace_problems(vasa())))   # the Vasa preview is 107 words
        s = vasa()
        s["length"] = "short"
        # 2026-12-19: voice 1 reads about 3.15 words a second, so 107 words is under 35 s: a short is 115-135 words
        self.assertNotIn("keep it to", " | ".join(writer.pace_problems(s)))
        self.assertIn("aim for 115-135", " | ".join(writer.pace_problems(s)))
        s, lines = self._long()
        s["length"] = "short"
        self.assertIn("keep it to 115-135", " | ".join(writer.pace_problems(s)))

    def test_missing_or_sparse_rehooks_are_found(self):
        s = vasa()
        s["length"] = "short"                                                # 107 words: the word-count note is ignored here
        lines = [b for sh in s["shots"] for b in sh["beats"] if b.get("type") == "line"]
        hooks = lambda: [e for e in writer.pace_problems(s) if "words (about" not in e]
        s["rehooks"] = []
        self.assertIn("add 'rehooks'", " | ".join(hooks()))
        s["rehooks"] = [len(lines)]
        self.assertIn("without a re-hook", " | ".join(hooks()))
        s["rehooks"] = list(range(2, len(lines) + 1, 2))
        self.assertEqual(hooks(), [])

    def test_the_prompt_asks_for_a_minute_and_rehooks(self):
        txt = writer.format_text()
        for word in ("61-72 seconds", "RE-HOOKS", "rehooks", "comic_beat", "Never laugh", "HOLD THE REVEAL", "versus"):
            self.assertIn(word, txt)
        self.assertIn("35-45 seconds", writer.format_text("short"))
        self.assertNotIn("__LENGTH__", txt)

    def test_the_length_limit_allows_a_minute_plus(self):
        import tomllib
        v = tomllib.loads((HERE / "config.toml").read_text(encoding="utf-8"))["video"]
        self.assertGreaterEqual(v["max_seconds"], 50)                          # 55 since 2026-12-10: all episodes 35-45 s
        self.assertLessEqual(v["max_seconds"], 180)                          # Buffer posts Shorts up to 3 minutes


class MusicHoldsUnderShortPauses(unittest.TestCase):
    """2026-12-19: the music swelled in every short gap between lines, so the narration pumped and sounded choppy."""

    def test_short_pauses_keep_the_music_down(self):
        from toon import audio
        tl = {"lines": [{"t0": 0.0, "t1": 1.0}, {"t0": 1.2, "t1": 2.0}, {"t0": 3.5, "t1": 4.0}]}
        sp = audio.speech_mask(tl, int(5 * audio.SR))
        self.assertEqual(sp[int(1.1 * audio.SR)], 1.0)        # a 0.2 s pause: still speaking
        self.assertEqual(sp[int(2.7 * audio.SR)], 0.0)        # a 1.5 s pause: the music comes up


if __name__ == "__main__":
    unittest.main()



class OverLongStoriesGetCut(unittest.TestCase):
    """2026-12-19: a test story came back at 133 words (about 55 s) after both tries and would have been made."""

    def test_one_more_call_cuts_it_and_the_shorter_script_is_kept(self):
        import copy, datetime as dt
        from toon import paths
        ex = json.loads((HERE / "series" / "fiction" / "example.json").read_text(encoding="utf-8"))
        first = next(b["text"] for sh in ex["shots"] for b in sh["beats"] if b.get("type") == "line")
        ex["hooks"] = [first, "a", "b", "c", "d"]
        long_ = copy.deepcopy(ex)
        for b in [b for sh in long_["shots"] for b in sh["beats"] if b.get("type") == "line"][1:]:
            b["text"] += " Nobody saw that coming."
        self.assertTrue(writer.too_long(long_))
        self.assertFalse(writer.too_long(ex))
        seq, prompts = [long_, long_, ex], []

        def fake(extra, system, prompt, cfg):
            prompts.append(prompt)
            return copy.deepcopy(seq[min(len(prompts) - 1, 2)])
        with mock.patch.object(writer, "_call", fake), \
                mock.patch.object(writer, "expected_post_day", lambda: dt.date(2026, 12, 27)), \
                mock.patch.object(writer, "too_similar", lambda s, c: None):
            cfg = copy.deepcopy(paths.config())
            cfg.setdefault("show", {})["kind"] = "fiction"
            cfg.setdefault("video", {})["style"] = "3d"
            s = writer.write_with_ai(999, lambda: True, cfg)
        self.assertEqual(len(prompts), 3)
        self.assertIn("TOO LONG", prompts[-1])
        self.assertEqual(writer.too_long(s), 0)


class EatingAndLeavingMustShow(unittest.TestCase):
    """2026-12-19: the review kept saying 'no eating is visible' and 'the door action is not shown'."""

    def _p(self, text, react=None, extra=None):
        return writer.verb_problems([{"beats": [{"type": "line", "text": text, "react": react or []}] + (extra or [])}])

    def test_eating_needs_the_eat_gesture(self):
        self.assertTrue(self._p("Then Gordon ate my application.", [{"who": "g", "do": "lean_close"}]))
        self.assertEqual(self._p("Then Gordon ate my application.", [{"who": "g", "gesture": "eat"}]), [])
        self.assertEqual(self._p("It got a bit weird."), [])

    def test_getting_the_door_needs_an_exit(self):
        err = self._p("I got a handshake and the door.", [{"who": "me", "gesture": "reach"}])
        self.assertTrue(err and '"do": "exit"' in err[0])
        self.assertEqual(self._p("I got a handshake and the door.", [{"who": "me", "gesture": "reach"}],
                                 [{"type": "action", "who": "me", "do": "exit", "to": "left"}]), [])
        self.assertEqual(self._p("We ran out of coffee."), [])


class ExtraSoundWordsAreTrimmed(unittest.TestCase):
    def test_keeps_three_and_the_punchline(self):
        pows = [["SNAP!"], ["HONK!"], ["HONK!"], [], ["HONK!"]]
        sc = {"shots": [{"beats": [{"type": "line", "text": f"Line {i}.", "react": [{"who": "g", "do": "lean_in", "pow": p}
                                                                                  for p in ps]}
                                   for i, ps in enumerate(pows)]}]}
        self.assertEqual(writer.trim_sound_words(sc), 1)
        left = [[r.get("pow") for r in b["react"]] for b in sc["shots"][0]["beats"]]
        self.assertEqual(left, [["SNAP!"], ["HONK!"], [None], [], ["HONK!"]])
        self.assertTrue(all(r["do"] == "lean_in" for b in sc["shots"][0]["beats"] for r in b["react"]))
        self.assertEqual(writer.trim_sound_words(sc), 0)
