"""2026-12-03 Buffer allowance meter: daily cap, half for view counts, Buffer's 429 blocks every agent."""
import json
import tempfile
import time
import unittest
from pathlib import Path

from toon import buffer_meter as bm


class Meter(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.m = bm.Meter("studio", self.dir / "a.json", cap=4, siblings=[self.dir / "b.json"])

    def test_daily_cap_and_extra_half(self):
        self.m.check()
        self.m.record(200, {})
        self.m.record(200, {})
        with self.assertRaises(bm.Refused):
            self.m.check(extra=True)                    # 2 of 4 used: view counts must stop at half
        self.m.check()                                  # posting still has room
        self.m.record(200, {})
        self.m.record(200, {})
        with self.assertRaises(bm.Refused) as e:
            self.m.check()
        self.assertGreater(e.exception.until, time.time())

    def test_buffer_429_blocks_until_retry_after(self):
        self.m.record(429, {"Retry-After": "3600", "x-ratelimit-remaining": "0", "x-ratelimit-limit": "3000",
                            "x-ratelimit-reset": "1797133848", "ratelimit-policy": '"30d"; q=3000; w=2592000'})
        d = json.loads((self.dir / "a.json").read_text())
        self.assertEqual((d["remaining"], d["limit"], d["window"]), (0, 3000, "30d"))
        with self.assertRaises(bm.Refused) as e:
            self.m.check()
        self.assertAlmostEqual(e.exception.until, time.time() + 3600, delta=5)

    def test_a_sibling_block_counts(self):
        (self.dir / "b.json").write_text(json.dumps({"blocked_until": time.time() + 600}))
        with self.assertRaises(bm.Refused):
            self.m.check()

    def test_remaining_is_kept_from_headers(self):
        self.m.record(200, {"X-RateLimit-Remaining": "2900", "X-RateLimit-Limit": "3000", "X-RateLimit-Reset": "1797133848"})
        self.assertEqual(self.m.load()["remaining"], 2900)
        self.assertEqual(self.m.used_today(), 1)


class StudioUsesTheMeter(unittest.TestCase):
    def test_refused_call_sends_nothing(self):
        from toon import paths, publish
        if paths.ROOT == Path(__file__).resolve().parents[1]:
            self.skipTest("toon uses the REAL studio folder; run the whole suite (it sets TOON_ROOT)")
        f = paths.DATA / "buffer-meter.json"
        paths.DATA.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"blocked_until": time.time() + 600}))
        sent = []
        real = publish._post
        publish._post = lambda *a, **k: sent.append(a) or (200, {}, {})
        try:
            with self.assertRaises(publish.BufferRefused):
                publish.gql({"BUFFER_API_KEY": "k"}, "query { x }", {})
        finally:
            publish._post = real
            f.unlink()
        self.assertEqual(sent, [])


if __name__ == "__main__":
    unittest.main()
