"""The studio's daily shift on GitHub Actions, so nothing needs Joey's computer (added 2026-11-28, Joey: "Free cloud (GitHub)").

One call = one shift:
  1. Ask Buffer how the episodes already handed over are doing (published / failed) and refresh view numbers.
  2. While fewer than [cloud] booked_ahead episodes are booked in Buffer (today and later) and the shift still has room,
     write, make and check one more episode, and book it for the next free day at [publish] hour.
  3. List what was made in data/cloud-made.json; the workflow attaches those files to a GitHub release
     (the permanent copy) and commits the memory files back to the repository.

State lives in the repository: data/queue.json, data/posts.json, data/budget.json, series/continuity.json,
series/backlog.json and feedback/youtube.csv. Working files (episodes/, output/) are thrown away after the shift.
"""
from __future__ import annotations

import datetime as dt
import traceback

from . import budget, paths, publish, worker


def booked(state: dict, today: str) -> int:
    """Episodes handed to Buffer that have not gone out yet (today or later)."""
    return sum(1 for v in state.values() if v.get("status") in ("scheduled", "sent_to_buffer", "hosting") and (v.get("day") or "") >= today)


def settle(cfg: dict, rounds: int = 40) -> list[str]:
    """Let the publisher catch up: status checks, then stats. Stops when it has nothing more to do right now."""
    notes = []
    for _ in range(rounds):
        n = publish.tick(cfg)
        notes.append(n)
        if n in ("off", "nothing due", "waiting", "day full", "buffer allowance", "key rejected") or n.startswith("not set up"):
            break
    return notes


def next_number(q: dict) -> int:
    nums = [j["number"] for j in q["jobs"]] + [int(k) for k in publish.load() if str(k).isdigit()]
    c = paths.read_json(paths.SERIES / "continuity.json", {}) or {}
    nums += [int(e.get("number", 0)) for e in c.get("episodes", [])]
    return max(nums, default=0) + 1


def make_one(cfg: dict, q: dict, log) -> dict | None:
    from . import pipeline, writer
    today = dt.date.today().isoformat()
    made_today = [j for j in q["jobs"] if (j.get("day_key") or "").startswith(today)]
    n = next_number(q)
    job = worker.add_job(q, n, today if not made_today else f"{today}#{len(made_today) + 1}", "cloud shift")
    if job is None:
        return None
    job["status"] = "running"
    worker.save(q)
    try:
        writer.write_episode(n, lambda: budget.take(cfg), allow_reserve=True)
        out = pipeline.Episode(n, cfg, budget=lambda: budget.take(cfg)).run()
        job.update(status="done", finished=worker.now(), output=out.parent.name, error="")
        log.info("cloud: ep%d finished: %s", n, out.name)
        return {"number": n, "folder": str(out.parent.relative_to(paths.ROOT)).replace("\\", "/"), "title": out.parent.name}
    except Exception as e:
        job.update(status="failed", error=(str(e) or e.__class__.__name__)[:300])
        log.error("cloud: ep%d failed: %s\n%s", n, e, traceback.format_exc())
        return None
    finally:
        worker.save(q)


def run() -> int:
    cfg = paths.config()
    log = paths.log("studio")
    c = cfg.get("cloud") or {}
    target = int(c.get("booked_ahead", 3))
    per_shift = int(c.get("max_new_per_shift", 2))
    log.info("cloud shift started (%s)", dt.datetime.now().isoformat(timespec="minutes"))
    notes = settle(cfg)
    made = []
    q = worker.load()
    key_bad = publish.key_problem(cfg)               # 2026-12-14: a dead Buffer key made and lost 8 episodes in 2 days
    if key_bad:
        log.error("cloud: no new episodes this shift: %s", key_bad)
        print(f"::error title=Buffer key::{key_bad}")
        per_shift = 0
    for _ in range(per_shift):
        today = dt.date.today().isoformat()
        if booked(publish.load(), today) >= target:
            break
        if budget.calls_today() >= int(cfg["writer"].get("max_calls_per_day", 8)) - 2:
            log.info("cloud: not enough AI calls left today for another episode")
            break
        r = make_one(cfg, q, log)
        if r is None:
            break
        made.append(r)
        notes += settle(cfg)                         # books the new episode for the next free day
    paths.write_json(paths.DATA / "cloud-made.json", made)
    try:                                             # watch-time numbers from YouTube Analytics (toon/analytics.py)
        from . import analytics
        log.info("analytics: %s", analytics.refresh())
    except Exception as e:
        log.warning("analytics failed: %s", e)
    try:                                             # once a day: the Shorts Coach turns numbers + online advice into writer lessons
        from . import coach
        log.info("coach: %s", coach.run(lambda: budget.take(cfg), cfg))
    except Exception as e:
        log.error("coach failed: %s\n%s", e, traceback.format_exc())
    try:                                             # Sundays: the week's Shorts joined into one long video (toon/weekly.py)
        from . import weekly
        weekly.make()
    except Exception as e:
        log.error("weekly video failed: %s\n%s", e, traceback.format_exc())
    st = publish.load()
    log.info("cloud shift done: made %s; booked ahead %d; publisher said %s", [m["number"] for m in made],
             booked(st, dt.date.today().isoformat()), sorted(set(notes)))
    print(f"made {len(made)} episode(s); booked ahead: {booked(st, dt.date.today().isoformat())}")
    return 1 if key_bad else 0                       # a red run: GitHub emails Joey
