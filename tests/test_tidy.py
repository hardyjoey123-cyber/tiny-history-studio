import copy, json, unittest
from toon import paths, stage


class TidyTest(unittest.TestCase):
    def test_bad_look_is_dropped_not_fatal(self):
        script = json.loads((paths.SERIES / "pilot.json").read_text(encoding="utf-8"))
        self.assertEqual(stage.validate(script), [])
        bad = copy.deepcopy(script)
        target = next(b for sh in bad["shots"] for b in sh["beats"] if b.get("type") == "line" and b.get("react"))
        target["react"][0]["look"] = "@nothing_here"
        self.assertTrue(any("look must be" in e for e in stage.validate(bad)))
        self.assertEqual(stage.tidy(bad), 1)
        self.assertEqual(stage.validate(bad), [])

    def test_good_script_untouched(self):
        script = json.loads((paths.SERIES / "pilot.json").read_text(encoding="utf-8"))
        before = copy.deepcopy(script)
        self.assertEqual(stage.tidy(script), 0)
        self.assertEqual(script, before)


if __name__ == "__main__":
    unittest.main()
