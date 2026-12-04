"""The Chatterbox narrator (2026-11-29): text it reads, and the Kokoro fallback. Never starts Chatterbox itself."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

HERE = Path(__file__).resolve().parents[1]
os.environ.setdefault("TOON_ROOT", tempfile.mkdtemp(prefix="toon-test-"))     # never the real studio folder
if not (Path(os.environ["TOON_ROOT"]) / "series" / "say.json").exists():
    import shutil
    shutil.copytree(HERE / "series", Path(os.environ["TOON_ROOT"]) / "series", dirs_exist_ok=True)
sys.path.insert(0, str(HERE))
from toon import paths, voice  # noqa: E402

if paths.ROOT.resolve() == HERE:
    raise unittest.SkipTest("toon was imported with the REAL studio folder; run this file with TOON_ROOT set")


class Chatterbox(unittest.TestCase):
    def test_text_has_spoken_years_and_respelled_names(self):
        t = voice.cb_text("In 1950, they reached Arbroath Abbey.", {})
        self.assertIn("nineteen fifty,", t)
        self.assertIn("Ar-brohth", t)
        self.assertNotIn("Arbroath", t)

    def test_ipa_entries_are_not_read_aloud(self):
        say = voice.cb_say({"Pompeii": "pɑːmpˈeɪ", "Kay": "Kai"})
        self.assertNotIn("Pompeii", say)       # IPA is for Kokoro only
        self.assertEqual(say["Kay"], "Kai")    # a plain respelling from a script's "pronounce" is used

    def test_every_tone_has_a_delivery(self):
        self.assertEqual(set(voice.CB_TONES), set(voice.TONES))

    def test_falls_back_to_kokoro_when_chatterbox_is_missing(self):
        script = {"shots": [{"beats": [{"type": "line", "who": "narrator", "text": "They've come for a rock.", "tone": "wry"}]}]}
        fake = np.zeros(24000, np.float32)
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(voice, "settings", return_value=dict(voice.NARRATOR, engine="chatterbox")), \
                mock.patch.object(voice, "cb_python", return_value=None), \
                mock.patch.object(voice, "_record_group", return_value=[fake]) as kokoro, \
                mock.patch.object(voice.audio, "word_times", return_value=[]), \
                mock.patch.object(voice.audio, "analyse", return_value={}):
            voice.record(script, Path(d))
            kokoro.assert_called_once()

    def test_tempo_leaves_normal_speed_alone(self):
        x = np.random.default_rng(1).standard_normal(1000).astype(np.float32)
        self.assertIs(voice.tempo(x, 24000, 1.0), x)


    def test_respellings_are_not_read_as_letters(self):
        # 2026-12-03: "PEE-zuh" was read "P, E, E, S, A"; "legion" -> "lee-jun" came out "lead June"
        from toon import voice
        say = voice.cb_say({"Pisa": "PEE-zuh", "Texcoco": "tess-KOH-koh", "legion": "lee-jun"})
        self.assertEqual(say["Pisa"], "pee-zuh")
        self.assertEqual(say["Texcoco"], "tess-koh-koh")
        self.assertNotIn("legion", say)

    def test_wrong_names_are_caught(self):
        # 2026-12-03 (Joey: "I want it to pronounce all the words right"): spelled-out or mangled names get retakes
        from toon import voice
        w = lambda s: [[0, 0, x] for x in s.split()]
        lex = {"Pisa": "PEE-zuh", "Mexica": "meh-SHEE-kah"}
        self.assertTrue(voice.name_check("Then Pisa goes to war", w("Then P. E. E. S. A goes to war"), lex))
        self.assertTrue(voice.name_check("Caesar crossed the Rubicon", w("Caesar crossed the Ruby Khan"), lex))
        self.assertEqual(voice.name_check("a god told the Mexica", w("a god told the meshika"), lex), [])
        self.assertEqual(voice.name_check("Then Pisa goes to war", w("Then Pisa goes to war"), lex), [])

if __name__ == "__main__":
    unittest.main()
