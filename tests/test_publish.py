"""Checks for YouTube posting through Buffer (toon/publish.py). Fake web services only; nothing is posted.
Run from the cartoons folder:  .venv\\Scripts\\python.exe -m unittest discover -s tests"""
import datetime as dt
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
os.environ.setdefault("TOON_ROOT", tempfile.mkdtemp(prefix="toon-test-"))
sys.path.insert(0, str(HERE))

from toon import paths, publish  # noqa: E402

TMP = paths.ROOT
ENV = TMP / "keys.env"
CFG = {"publish": {"enabled": True, "youtube_channel_id": "yt1", "hour": 17, "first_episode": 2, "env_file": str(ENV), "days_ahead": 1}}
AT_6PM = dt.datetime(2026, 11, 28, 18, 0)


def make_episode(n: int, title: str) -> None:
    d = paths.OUTPUT / f"Ep {n:03d} - {title}"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"Tiny History Ep {n:03d} - {title}.mp4").write_bytes(b"fake video")
    (d / "post.txt").write_text(f"TITLE\n{title} | Tiny History\n\nDESCRIPTION\nA story. (1666, London)\n\n"
                                "HASHTAGS\n#history #historytok #animation #learnontiktok #tinyhistory #london\n", encoding="utf-8")


class Fake:
    """Stands in for Cloudinary and Buffer. Records every call."""
    def __init__(self, buffer_status="sent", create_fails=None):
        self.calls, self.buffer_status, self.create_fails = [], buffer_status, create_fails

    def __call__(self, url, body, headers, timeout):
        self.calls.append((url, body))
        if "cloudinary" in url:
            if url.endswith("/upload"):
                return 200, {"secure_url": "https://res.cloudinary.com/x/video/upload/ep.mp4"}
            return 200, {"result": "ok"}
        q = json.loads(body)
        if "createPost" in q["query"]:
            if self.create_fails:
                raise self.create_fails
            return 200, {"data": {"createPost": {"__typename": "PostActionSuccess", "post": {"id": "b1", "status": "sending"}}}}
        return 200, {"data": {"post": {"id": "b1", "status": self.buffer_status, "externalLink": "https://youtube.com/shorts/abc",
                                       "metrics": [{"name": "Video Views", "value": 204}, {"name": "Reactions", "value": 4},
                                                   {"name": "Comments", "value": 0}]}}}

    def creates(self):
        return [json.loads(b) for u, b in self.calls if "buffer" in u and b"createPost" in b]


class Base(unittest.TestCase):
    def setUp(self):
        for f in (paths.DATA / "posts.json", paths.DATA / "buffer-meter.json"):
            f.unlink(missing_ok=True)
        for d in paths.OUTPUT.glob("Ep *"):
            for f in d.iterdir():
                f.unlink()
            d.rmdir()
        paths.DATA.mkdir(parents=True, exist_ok=True)
        ENV.write_text("BUFFER_API_KEY=k\nCLOUDINARY_CLOUD_NAME=c\nCLOUDINARY_API_KEY=a\nCLOUDINARY_API_SECRET=s\n", encoding="utf-8")
        make_episode(1, "Old One")
        make_episode(2, "Pompeii")
        make_episode(3, "Tea Party")
        self.real = publish._post

    def tearDown(self):
        publish._post = self.real

    def run_ticks(self, fake, now=AT_6PM, times=3):
        publish._post = fake
        out = []
        for _ in range(times):
            out.append(publish.tick(CFG, now))
            s = publish.load()
            for v in s.values():
                v["next_check"] = 0          # skip the real waits between status checks
            publish.save(s)
        return out


class Publish(Base):
    def test_posts_oldest_due_episode_once_a_day(self):
        fake = Fake()
        notes = self.run_ticks(fake, times=4)
        self.assertEqual(notes[0], "sent")
        self.assertEqual(notes[1], "sent")          # Buffer says sent -> published
        self.assertEqual(notes[2:], ["stats", "nothing due"])   # then it reads the view count once
        creates = fake.creates()
        self.assertEqual(len(creates), 1)
        inp = creates[0]["variables"]["input"]
        self.assertEqual(inp["channelId"], "yt1")
        yt = inp["metadata"]["youtube"]
        self.assertEqual(yt["title"], "Pompeii")   # the show name is dropped (2026-11-29)   # ep 1 is before first_episode
        self.assertFalse(yt["madeForKids"])
        self.assertIn("#shorts", inp["text"])
        self.assertNotIn("#historytok", inp["text"])
        st = publish.load()["2"]
        self.assertEqual(st["status"], "published")
        self.assertEqual(st["link"], "https://youtube.com/shorts/abc")
        self.assertTrue(any("destroy" in u for u, _ in fake.calls))       # removed from Cloudinary after

    def test_next_day_posts_the_next_episode(self):
        self.run_ticks(Fake(), times=2)
        fake = Fake()
        self.run_ticks(fake, now=AT_6PM + dt.timedelta(days=1), times=1)
        self.assertEqual(fake.creates()[0]["variables"]["input"]["metadata"]["youtube"]["title"], "Tea Party")

    def test_waits_for_the_hour(self):
        fake = Fake()
        self.assertEqual(self.run_ticks(fake, now=AT_6PM.replace(hour=9), times=1), ["nothing due"])
        self.assertEqual(fake.calls, [])

    def test_unsure_create_is_never_resent(self):
        fake = Fake(create_fails=publish.Unsure("TimeoutError"))
        notes = self.run_ticks(fake, times=1)
        self.assertEqual(notes, ["check"])
        self.assertEqual(publish.load()["2"]["status"], "check")
        fake2 = Fake()
        self.run_ticks(fake2, times=2)
        self.assertEqual(fake2.creates(), [])                 # same day: nothing more is sent

    def test_off_or_missing_keys_does_nothing(self):
        fake = Fake()
        publish._post = fake
        self.assertEqual(publish.tick({"publish": {**CFG["publish"], "enabled": False}}, AT_6PM), "off")
        ENV.write_text("BUFFER_API_KEY=k\n", encoding="utf-8")
        self.assertTrue(publish.tick(CFG, AT_6PM).startswith("not set up"))
        self.assertEqual(fake.calls, [])

    def test_real_post_txt_reads_cleanly(self):
        for d in (HERE / "output").glob("Ep *"):
            if (d / "post.txt").exists():
                p = publish.read_post(d)
                self.assertTrue(p["title"].strip(), d.name)
                self.assertLessEqual(len(p["title"]), 100)
                self.assertIn("#shorts", p["text"])


class BookAhead(Base):
    """days_ahead = 3: today and the next two days are booked in Buffer, so posts go out with the PC off."""
    AHEAD = {"publish": {**CFG["publish"], "days_ahead": 3}}

    def tick(self, fake, now):
        publish._post = fake
        return publish.tick(self.AHEAD, now)

    def test_books_next_days_before_the_hour(self):
        make_episode(4, "Magellan")
        fake = Fake(buffer_status="scheduled")
        morning = AT_6PM.replace(hour=10)
        notes = [self.tick(fake, morning) for _ in range(4)]
        self.assertEqual(notes[:3], ["scheduled"] * 3)
        st = publish.load()
        self.assertEqual({k: v["day"] for k, v in st.items()}, {"2": "2026-11-28", "3": "2026-11-29", "4": "2026-11-30"})
        due = [c["variables"]["input"]["dueAt"] for c in fake.creates()]
        self.assertEqual(len(due), 3)
        self.assertTrue(all(d.endswith(".000Z") for d in due))
        self.assertTrue(all(c["variables"]["input"]["mode"] == "customScheduled" for c in fake.creates()))
        self.assertEqual(notes[3], "nothing due")      # no 4th day; checks wait until posting time

    def test_after_the_hour_posts_today_now_and_books_tomorrow(self):
        fake = Fake(buffer_status="sent")
        n1 = self.tick(fake, AT_6PM)
        self.assertEqual(n1, "sent")
        self.assertEqual(fake.creates()[0]["variables"]["input"]["mode"], "shareNow")
        s = publish.load(); s["2"]["next_check"] = 0; publish.save(s)
        self.assertEqual(self.tick(fake, AT_6PM), "sent")          # published
        self.assertEqual(self.tick(fake, AT_6PM), "scheduled")     # ep 3 booked for tomorrow
        self.assertEqual(publish.load()["3"]["day"], "2026-11-29")

    def test_scheduled_post_becomes_published_and_stats_are_saved(self):
        fake = Fake(buffer_status="scheduled")
        self.tick(fake, AT_6PM.replace(hour=10))
        s = publish.load(); s["2"]["next_check"] = 0; s["2"]["due_ts"] = 0; publish.save(s)
        fake.buffer_status = "sent"
        self.assertEqual(self.tick(fake, AT_6PM), "sent")
        self.assertEqual(publish.load()["2"]["status"], "published")
        self.assertEqual(self.tick(fake, AT_6PM), "scheduled")     # ep 3 booked for tomorrow
        for k, v in publish.load().items():
            if v["status"] == "scheduled":
                s = publish.load(); s[k]["next_check"] = 9e12; publish.save(s)
        self.assertEqual(self.tick(fake, AT_6PM), "stats")
        self.assertEqual(publish.load()["2"]["stats"]["views"], 204)
        self.assertIn("204", (paths.FEEDBACK / "youtube.csv").read_text(encoding="utf-8"))

    def test_waiting_count(self):
        self.assertEqual(publish.waiting_count(self.AHEAD), 2)         # eps 2 and 3 (1 is before first_episode)
        self.tick(Fake(buffer_status="scheduled"), AT_6PM.replace(hour=10))
        self.assertEqual(publish.waiting_count(self.AHEAD), 2)         # booked but not out yet still counts


class TwoADay(Base):
    """hours = [11, 17] (since 2026-11-28): two slots a day, booked ahead like before."""
    TWO = {"publish": {**CFG["publish"], "days_ahead": 2, "hours": [11, 17]}}
    DAY = dt.datetime(2030, 1, 10, 8, 0)      # a future date, so real-clock status checks are never due

    def setUp(self):
        super().setUp()
        for n, t in ((4, "Magellan"), (5, "Wright"), (6, "Wall")):
            make_episode(n, t)

    def tick(self, fake, now):
        publish._post = fake
        return publish.tick(self.TWO, now)

    def test_books_two_slots_a_day(self):
        fake = Fake(buffer_status="scheduled")
        notes = [self.tick(fake, self.DAY.replace(hour=8)) for _ in range(5)]
        self.assertEqual(notes[:4], ["scheduled"] * 4)
        self.assertEqual(notes[4], "nothing due")
        slots = {k: v["slot"] for k, v in publish.load().items()}
        self.assertEqual(slots, {"2": "2030-01-10T11:00", "3": "2030-01-10T17:00",
                                 "4": "2030-01-11T11:00", "5": "2030-01-11T17:00"})

    def test_old_entries_keep_the_evening_slot(self):
        publish.save({"2": {"status": "scheduled", "day": "2030-01-10", "title": "x", "next_check": 9e12}})
        fake = Fake(buffer_status="scheduled")
        self.tick(fake, self.DAY.replace(hour=8))
        self.assertEqual(publish.load()["3"]["slot"], "2030-01-10T11:00")
        self.tick(fake, self.DAY.replace(hour=8))
        self.assertEqual(publish.load()["4"]["slot"], "2030-01-11T11:00")   # 28th 17:00 was already ep 2's

    def test_long_missed_morning_slot_is_left_empty(self):
        fake = Fake(buffer_status="scheduled")
        self.assertEqual(self.tick(fake, self.DAY.replace(hour=14, minute=30)), "scheduled")
        self.assertEqual(publish.load()["2"]["slot"], "2030-01-10T17:00")   # not posted at 14:30 for 11:00

    def test_slightly_late_morning_slot_posts_now(self):
        fake = Fake(buffer_status="sent")
        self.assertEqual(self.tick(fake, self.DAY.replace(hour=11, minute=30)), "sent")
        self.assertEqual(publish.load()["2"]["slot"], "2030-01-10T11:00")
        self.assertEqual(fake.creates()[0]["variables"]["input"]["mode"], "shareNow")


class BuffersDailyLimit(TwoADay):
    """2026-11-29: Buffer refuses a 3rd YouTube post on one day ("the maximum number of posts YouTube allows in a day (2)")."""
    THREE = {"publish": {**CFG["publish"], "days_ahead": 2, "hours": [11, 14, 17], "max_per_day": 2}}

    def test_never_books_more_than_two_a_day(self):
        publish._post = Fake(buffer_status="scheduled")
        for _ in range(5):
            publish.tick(self.THREE, self.DAY.replace(hour=8))
        days = [v["day"] for v in publish.load().values()]
        self.assertEqual(days.count("2030-01-10"), 2)
        self.assertEqual(days.count("2030-01-11"), 2)

    def test_a_full_day_keeps_the_episode_waiting(self):
        class Full(Fake):
            def __call__(self, url, body, headers, timeout):
                if "buffer" in url and b"createPost" in body:
                    self.calls.append((url, body))
                    return 200, {"data": {"createPost": {"__typename": "LimitReachedError", "message": "maximum (2)"}}}
                return super().__call__(url, body, headers, timeout)
        fake = Full()
        publish._post = fake
        self.assertEqual(publish.tick(self.THREE, self.DAY.replace(hour=8)), "day full")
        self.assertNotIn("2", publish.load())                                  # not marked failed: still waiting
        self.assertTrue(any("destroy" in u for u, _ in fake.calls))            # the Cloudinary copy is removed


if __name__ == "__main__":
    unittest.main()


class DeadKey(Base):
    """2026-12-14: Buffer's key expired (made Nov 12, ran out Dec 12) and every new episode was marked failed for good."""

    @staticmethod
    def dead(url, body, headers, timeout):
        if "cloudinary" in url:
            return (200, {"secure_url": "https://res.cloudinary.com/x/video/upload/ep.mp4"}) if url.endswith("/upload") \
                else (200, {"result": "ok"})
        return 401, {"errors": [{"message": "Access token is not valid", "extensions": {"code": "UNAUTHENTICATED"}}]}

    def test_dead_key_keeps_the_episode_waiting(self):
        notes = self.run_ticks(self.dead, times=1)
        self.assertEqual(notes, ["key rejected"])
        self.assertNotIn("2", publish.load())                 # not "failed": it is booked once the key works again
        notes = self.run_ticks(Fake(), times=1)
        self.assertEqual(notes, ["sent"])
        self.assertEqual(publish.load()["2"]["status"], "sent_to_buffer")

    def test_key_problem(self):
        publish._post = self.dead
        msg = publish.key_problem(CFG)
        self.assertIn("Access token is not valid", msg)
        self.assertIn("Update Buffer key.bat", msg)
        publish._post = Fake()
        self.assertEqual(publish.key_problem(CFG), "")
        self.assertEqual(publish.key_problem({"publish": {**CFG["publish"], "enabled": False}}), "")
