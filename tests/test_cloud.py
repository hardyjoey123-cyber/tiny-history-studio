"""Checks for the GitHub (cloud) studio: what counts as booked ahead, episode numbers, follower mode, keys from secrets.
Nothing real is touched. Run from the cartoons folder:  .venv\\Scripts\\python.exe -m unittest discover -s tests"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
os.environ.setdefault("TOON_ROOT", tempfile.mkdtemp(prefix="toon-test-"))
sys.path.insert(0, str(HERE))

from toon import cloud, paths, publish, worker  # noqa: E402


class Cloud(unittest.TestCase):
    def test_booked_counts_only_episodes_still_to_go_out(self):
        st = {"5": {"status": "published", "day": "2026-11-26"}, "6": {"status": "scheduled", "day": "2026-11-28"},
              "7": {"status": "scheduled", "day": "2026-11-29"}, "8": {"status": "failed", "day": "2026-11-30"},
              "9": {"status": "scheduled", "day": "2026-11-27"}}
        self.assertEqual(cloud.booked(st, "2026-11-28"), 2)

    def test_next_number_never_reuses_one(self):
        paths.write_json(paths.DATA / "posts.json", {"5": {}, "11": {}})
        cont = paths.SERIES / "continuity.json"                    # the copied series may already list newer episodes
        before = cont.read_text(encoding="utf-8") if cont.exists() else None
        paths.write_json(cont, {"episodes": [{"number": 9}]})
        self.addCleanup(lambda: cont.write_text(before, encoding="utf-8") if before is not None else cont.unlink(missing_ok=True))
        q = {"jobs": [{"number": 8}], "paused": False}
        self.assertEqual(cloud.next_number(q), 12)
        (paths.DATA / "posts.json").unlink()

    def test_secret_with_a_line_break_is_trimmed(self):
        os.environ["BUFFER_API_KEY"] = "abc123\n"
        try:
            self.assertEqual(publish.keys({"env_file": str(paths.ROOT / "missing.env")})["BUFFER_API_KEY"], "abc123")
        finally:
            del os.environ["BUFFER_API_KEY"]

    def test_follower_mode(self):
        self.assertFalse(worker.follower({}))
        self.assertFalse(worker.follower({"cloud": {"producer": "pc"}}))
        self.assertTrue(worker.follower({"cloud": {"producer": "github"}}))

    def test_keys_come_from_secrets_on_github(self):
        os.environ["BUFFER_API_KEY"] = "from-secret"
        try:
            self.assertEqual(publish.keys({"env_file": str(paths.ROOT / "missing.env")})["BUFFER_API_KEY"], "from-secret")
        finally:
            del os.environ["BUFFER_API_KEY"]

    def test_workflow_and_setup_files_exist(self):
        wf = (HERE / ".github" / "workflows" / "studio.yml").read_text(encoding="utf-8")
        self.assertIn("python -m toon cloud", wf)
        self.assertIn("TZ: America/Chicago", wf)
        self.assertTrue((HERE / "cloud-setup.ps1").exists())
        ign = (HERE / ".gitignore").read_text(encoding="utf-8")
        for big in ("output/", "episodes/", ".venv/"):
            self.assertIn(big, ign)


if __name__ == "__main__":
    unittest.main()


class DeadBufferKey(unittest.TestCase):
    """2026-12-14: with a dead Buffer key the shift makes nothing (videos would be lost) and the run goes red."""

    def test_dead_key_stops_the_shift(self):
        from unittest import mock
        from toon import analytics, cloud, coach, publish, weekly
        with mock.patch.object(publish, "key_problem", return_value="Buffer rejected the API key (BUFFER_API_KEY): x"), \
                mock.patch.object(cloud, "settle", return_value=[]), \
                mock.patch.object(cloud, "make_one", side_effect=AssertionError("must not make episodes")), \
                mock.patch.object(analytics, "refresh", return_value="skipped"), \
                mock.patch.object(coach, "run", return_value="skipped"), \
                mock.patch.object(weekly, "make", return_value=None):
            self.assertEqual(cloud.run(), 1)
