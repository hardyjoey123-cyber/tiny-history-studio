"""The background studio: a persistent queue, a daily schedule and the loop that makes episodes.

- Only one copy can run (a Windows named mutex).
- The queue lives in data/queue.json; each episode also keeps its own checkpoints, so a restart continues
  the episode from its last finished stage instead of starting over.
- At most `episodes_per_day` new episodes are scheduled per calendar day, or `max_per_day_when_low` while fewer
  than `stock_target` finished episodes are waiting to be posted (so missed days and failed days are made up
  slowly, and a small stock keeps YouTube posting going on bad days). Never a pile of renders.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import secrets
import shutil
import sys
import threading
import time
import traceback
import urllib.request

from . import budget, paths

MUTEX = "Local\\JoeyCartoonStudio"
_qlock = threading.RLock()
stop_event = threading.Event()
live = {"stage": "", "pct": 0.0, "msg": "", "number": None, "since": None}


# ================================================================ single instance
def single_instance(name: str = MUTEX):
    if sys.platform != "win32":
        return object()
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = wintypes.HANDLE
    k32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    h = k32.CreateMutexW(None, False, name)
    if not h or ctypes.get_last_error() == 183:
        return None
    return h


def pid_alive(pid: int) -> bool:
    if not pid:
        return False
    if sys.platform == "win32":
        import ctypes
        h = ctypes.windll.kernel32.OpenProcess(0x1000, False, int(pid))
        if not h:
            return False
        code = ctypes.c_ulong()
        ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
        ctypes.windll.kernel32.CloseHandle(h)
        return code.value == 259
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


# ================================================================ the queue
def load() -> dict:
    with _qlock:
        q = paths.read_json(paths.DATA / "queue.json", None) or {"jobs": [], "paused": False}
        q.setdefault("jobs", [])
        q.setdefault("paused", False)
        return q


def save(q: dict) -> None:
    with _qlock:
        paths.write_json(paths.DATA / "queue.json", q)


def now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def add_job(q: dict, number: int, day_key: str, why: str) -> dict | None:
    """Adds a job unless that episode number or that day already has one (no duplicates)."""
    if any(j["number"] == number for j in q["jobs"]) or any(j.get("day_key") == day_key for j in q["jobs"]):
        return None
    j = {"number": number, "day_key": day_key, "status": "queued", "created": now(), "attempts": 0, "write_attempts": 0,
         "not_before": None, "error": "", "why": why, "pid": None, "finished": None, "output": None}
    q["jobs"].append(j)
    return j


def next_number(q: dict) -> int:
    nums = [j["number"] for j in q["jobs"]] + [int(p.name[2:]) for p in paths.EPISODES.glob("ep[0-9][0-9][0-9]") if p.name[2:].isdigit()]
    return max(nums, default=0) + 1


def schedule(q: dict, cfg: dict, when: dt.datetime | None = None) -> dict | None:
    """Puts today's episode in the queue once the day's start hour has passed. Never more than the daily number,
    never catch-up for days the computer was off, and nothing new while another episode is unfinished."""
    when = when or dt.datetime.now()
    if when.hour < int(cfg["schedule"]["earliest_hour"]):
        return None
    if any(j["status"] in ("queued", "running") for j in q["jobs"]):
        return None
    today = when.date().isoformat()
    made_today = [j for j in q["jobs"] if (j.get("day_key") or "").startswith(today)]
    cap = int(cfg["schedule"]["episodes_per_day"])
    low = stock_low(cfg)
    if low:                                     # fewer finished episodes waiting than wanted: make an extra one
        cap = max(cap, int(cfg["schedule"].get("max_per_day_when_low", cap)))
    if len(made_today) >= cap:
        return None
    key = today if not made_today else f"{today}#{len(made_today) + 1}"
    return add_job(q, next_number(q), key, "daily schedule" if not made_today else "extra: building up a stock of episodes")


def follower(cfg: dict) -> bool:
    """True when GitHub makes and posts the episodes ([cloud] producer = "github") and this PC only follows."""
    return (cfg.get("cloud") or {}).get("producer", "pc") == "github"


def stock_low(cfg: dict) -> bool:
    """True when fewer finished-but-not-yet-posted episodes are waiting than [schedule] stock_target."""
    target = int(cfg["schedule"].get("stock_target", 0))
    if target <= 0:
        return False
    try:
        from . import publish
        return publish.waiting_count(cfg) < target
    except Exception:
        return False


def recover(q: dict) -> list[int]:
    """After a crash or restart: jobs marked running by a process that is gone go back in the queue."""
    back = []
    for j in q["jobs"]:
        if j["status"] == "running" and not (j.get("pid") and j["pid"] != os.getpid() and pid_alive(j["pid"])):
            j["status"] = "queued"
            j["pid"] = None
            j["error"] = (j.get("error") or "") + " (continued after a restart)" if j.get("error") else "continued after a restart"
            back.append(j["number"])
    return back


def ready(j: dict) -> bool:
    return j["status"] == "queued" and (not j.get("not_before") or j["not_before"] <= now())


# ================================================================ making one episode
def process(number: int, cfg: dict) -> None:
    from . import pipeline, writer
    log = paths.log("studio")
    q = load()
    j = next(x for x in q["jobs"] if x["number"] == number)
    j["status"], j["pid"] = "running", os.getpid()
    save(q)
    live.update(number=number, stage="starting", pct=0.0, msg="", since=now())

    def progress(stage_, pct, msg=""):
        live.update(stage=stage_, pct=round(float(pct), 1), msg=msg)

    def should_stop():
        return stop_event.is_set() or load().get("paused")

    def finish(**kw):
        q2 = load()
        j2 = next(x for x in q2["jobs"] if x["number"] == number)
        j2.update(kw)
        j2["pid"] = None
        save(q2)

    try:
        if not (paths.ep_dir(number) / "script.json").exists():
            progress("writing", 5, "writing the script")
            try:
                writer.write_episode(number, lambda: budget.take(cfg), allow_reserve=j.get("write_attempts", 0) >= 2)
            except writer.WriterUnavailable as e:
                wa = j.get("write_attempts", 0) + 1
                later = dt.datetime.now() + dt.timedelta(minutes=(10, 30, 60)[min(wa, 3) - 1])   # first retry soon (a blip in the internet)
                log.warning("ep%d: writer unavailable (%s); trying again at %s", number, e, later.strftime("%H:%M"))
                finish(status="queued", write_attempts=wa, not_before=later.isoformat(timespec="seconds"),
                       error=f"Writer not available ({e}). Trying again at {later:%H:%M}" + ("; a ready-made script will be used." if wa >= 2 else "."))
                return
        ep = pipeline.Episode(number, cfg, progress, should_stop, lambda: budget.take(cfg))
        out = ep.run()
        log.info("ep%d finished: %s", number, out)
        finish(status="done", finished=now(), output=str(out), error="")
    except pipeline.Stopped:
        log.info("ep%d paused at stage %s", number, live.get("stage"))
        finish(status="queued")
    except Exception as e:
        attempts = j.get("attempts", 0) + 1
        msg = str(e) or e.__class__.__name__
        log.error("ep%d failed (attempt %d): %s\n%s", number, attempts, msg, traceback.format_exc())
        if attempts >= int(cfg["limits"]["max_attempts"]):
            finish(status="failed", attempts=attempts, error=msg)
        else:
            later = dt.datetime.now() + dt.timedelta(minutes=10 * attempts)
            finish(status="queued", attempts=attempts, error=f"{msg} (try {attempts + 1} at {later:%H:%M})",
                   not_before=later.isoformat(timespec="seconds"))
    finally:
        live.update(number=None, stage="", pct=0.0, msg="")


def cleanup(cfg: dict) -> None:
    """Deletes old working drawings of finished episodes. Finished videos in output/ are never touched."""
    days = int(cfg["limits"].get("keep_work_days", 14))
    cut = time.time() - days * 86400
    for j in load()["jobs"]:
        if j["status"] == "done":
            d = paths.ep_dir(j["number"]) / "shots"
            if d.exists() and d.stat().st_mtime < cut:
                shutil.rmtree(d, ignore_errors=True)


def loop(cfg: dict) -> None:
    log = paths.log("studio")
    last_clean = 0.0
    last_sync = 0.0
    while not stop_event.is_set():
        try:
            cfg = paths.config()
            if follower(cfg):                                     # the cloud makes and posts; this PC only follows it
                if time.time() - last_sync > 3600:
                    from . import follow
                    log.info("follow the cloud: %s", follow.sync())
                    last_sync = time.time()
                stop_event.wait(60)
                continue
            q = load()
            if not q.get("paused"):
                if schedule(q, cfg):
                    save(q)
                    log.info("scheduled today's episode")
                job = next((j for j in sorted(q["jobs"], key=lambda x: x["number"]) if ready(j)), None)
                if job:
                    process(job["number"], cfg)
                    continue
            try:                                                  # Shorts Coach, once a day (toon/coach.py)
                from . import budget, coach
                if coach.due():
                    log.info("coach: %s", coach.run(lambda: budget.take(cfg), cfg))
            except Exception:
                log.error("coach: %s", traceback.format_exc())
            if time.time() - last_clean > 86400:
                cleanup(cfg)
                last_clean = time.time()
        except Exception:
            log.error("worker loop: %s", traceback.format_exc())
        stop_event.wait(20)


def publish_loop() -> None:
    """Posts finished episodes to YouTube through Buffer ([publish] in config.toml). Separate from rendering."""
    from . import publish
    log = paths.log("studio")
    while not stop_event.is_set():
        try:
            cfg = paths.config()
            if not follower(cfg):                                 # in follower mode the cloud posts, never this PC
                publish.tick(cfg)
        except Exception:
            log.error("publisher: %s", traceback.format_exc())
        stop_event.wait(20)


# ================================================================ start / stop / status
def run(boot: bool = False) -> int:
    from . import server
    cfg = paths.config()
    port = int(cfg["server"]["port"])
    url = f"http://127.0.0.1:{port}"
    if single_instance() is None:
        if not boot:
            import webbrowser
            webbrowser.open(url)
        return 0
    log = paths.log("studio")
    if cfg["limits"].get("low_priority", True):
        os.environ["TOON_LOW_PRIORITY"] = "1"
        try:
            import ctypes
            ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x00004000)
        except Exception:
            pass
    token = secrets.token_hex(16)
    try:
        httpd = server.start(port, token)
    except OSError as e:
        log.error("could not open the status page on port %d: %s", port, e)
        return 1
    paths.write_json(paths.DATA / "studio.json", {"pid": os.getpid(), "port": port, "token": token, "started": now(), "boot": boot})
    q = load()
    back = recover(q)
    save(q)
    log.info("studio started (%s); resumed jobs: %s", "Windows sign-in" if boot else "by hand", back or "none")
    if not boot:
        threading.Timer(1.5, lambda: __import__("webbrowser").open(url)).start()
    t = threading.Thread(target=loop, args=(cfg,), daemon=True, name="worker")
    t.start()
    threading.Thread(target=publish_loop, daemon=True, name="publisher").start()
    try:
        while not stop_event.wait(1):
            pass
    except KeyboardInterrupt:
        stop_event.set()
    log.info("studio stopping")
    t.join(timeout=120)
    httpd.shutdown()
    return 0


def remote(cmd: str) -> str:
    info = paths.read_json(paths.DATA / "studio.json", {}) or {}
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{info['port']}/api/act", data=json.dumps({"name": cmd}).encode(),
                                     headers={"Content-Type": "application/json", "X-Token": info["token"]})
        with urllib.request.urlopen(req, timeout=5) as r:
            return json.loads(r.read().decode()).get("message", "done")
    except (OSError, KeyError, ValueError):
        if cmd in ("pause", "resume"):
            q = load()
            q["paused"] = cmd == "pause"
            save(q)
            return f"The studio is not running; it will start {'paused' if q['paused'] else 'normally'} next time."
        return "The studio is not running."


def next_run(q: dict, cfg: dict) -> str:
    n = dt.datetime.now()
    h = int(cfg["schedule"]["earliest_hour"])
    today = n.date().isoformat()
    made = [j for j in q["jobs"] if (j.get("day_key") or "").startswith(today)]
    cap = int(cfg["schedule"]["episodes_per_day"])
    if stock_low(cfg):
        cap = max(cap, int(cfg["schedule"].get("max_per_day_when_low", cap)))
    if len(made) < cap:
        if n.hour >= h:
            return "now (as soon as nothing else is running)"
        return f"today at {h:02d}:00"
    return f"tomorrow at {h:02d}:00"


def outputs() -> list[dict]:
    out = []
    for d in sorted(paths.OUTPUT.glob("Ep *"), reverse=True):
        vids = sorted(d.glob("*.mp4"))
        if not vids:
            continue
        post = (d / "post.txt").read_text(encoding="utf-8") if (d / "post.txt").exists() else ""
        title = post.split("\n")[1] if post.startswith("TITLE") else d.name
        rel = lambda p: p.relative_to(paths.ROOT).as_posix()
        out.append({"folder": d.name, "title": title, "video": rel(vids[0]), "cover": rel(d / "cover.png") if (d / "cover.png").exists() else None,
                    "post": post, "files": [rel(p) for p in sorted(d.iterdir()) if p.is_file()], "made": dt.datetime.fromtimestamp(vids[0].stat().st_mtime).isoformat(timespec="minutes"),
                    "size_mb": round(vids[0].stat().st_size / 1e6, 1)})
    return out


def status() -> dict:
    cfg = paths.config()
    q = load()
    for j in q["jobs"]:
        p = paths.ep_dir(j["number"]) / "preview.mp4"
        j["preview"] = p.relative_to(paths.ROOT).as_posix() if p.exists() else None
        s = paths.read_json(paths.ep_dir(j["number"]) / "script.json", {}) or {}
        j["title"] = s.get("title", "")
    free = shutil.disk_usage(paths.ROOT).free / 1e9
    return {"paused": q["paused"], "jobs": sorted(q["jobs"], key=lambda j: -j["number"]), "live": dict(live), "outputs": outputs(),
            "next": next_run(q, cfg), "disk_free_gb": round(free, 1), "calls_today": budget.calls_today(),
            "calls_cap": cfg["writer"]["max_calls_per_day"], "writer": cfg["writer"]["engine"], "vision": cfg["review"]["vision"],
            "per_day": cfg["schedule"]["episodes_per_day"], "earliest_hour": cfg["schedule"]["earliest_hour"],
            "running": not stop_event.is_set()}
