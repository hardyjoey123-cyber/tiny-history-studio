import copy, json, unittest
from pathlib import Path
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

    def _lighthouse(self):
        return json.loads((Path(__file__).parent / "fixture-lighthouse.json").read_text(encoding="utf-8"))

    def test_cam_on_unnamed_prop_gets_its_name(self):          # Ep 37 '@chest', Ep 41 '@tent'
        s = self._lighthouse()
        self.assertEqual(stage.validate(s), [])
        sh = s["shots"][3]                                      # its fire prop has no id
        sh["cam"]["on"] = ["@fire", "sailor"]
        self.assertTrue(any("cam on unknown" in e for e in stage.validate(s)))
        self.assertGreaterEqual(stage.tidy(s), 1)
        self.assertEqual(stage.validate(s), [])
        self.assertEqual(next(p for p in sh["scene"]["props"] if p["kind"] == "fire")["id"], "fire")

    def test_cam_on_missing_prop_is_dropped(self):              # Ep 35 '@ruins' (no ruins at all)
        s = self._lighthouse()
        s["shots"][1]["cam"]["on"] = ["@ruins"]
        s["shots"][2]["cam"]["on"] = ["@ruins", "ptolemy"]
        self.assertEqual(stage.tidy(s), 2)
        self.assertEqual(stage.validate(s), [])
        self.assertEqual(s["shots"][1]["cam"]["on"], "all")
        self.assertEqual(s["shots"][2]["cam"]["on"], ["ptolemy"])

    def test_good_script_untouched(self):
        script = json.loads((paths.SERIES / "pilot.json").read_text(encoding="utf-8"))
        before = copy.deepcopy(script)
        self.assertEqual(stage.tidy(script), 0)
        self.assertEqual(script, before)


if __name__ == "__main__":
    unittest.main()
