"""Posts finished episodes to the Tiny History YouTube channel through Buffer (added 2026-11-24, Joey asked).

One episode per posting slot ([publish] hours, 2 a day since 2026-11-28), oldest unposted first. Buffer's API cannot take a file, so the
MP4 is put on Cloudinary first (same free account the clipper uses), handed to Buffer with shareNow, checked
until Buffer says it was sent, then removed from Cloudinary.

State: data/posts.json  {"<ep number>": {"status": ..., "buffer_id": ..., "link": ..., "error": ..., "at": ...}}
Statuses: hosting -> sent_to_buffer -> published | failed | check (we cannot tell if Buffer got it: never resend blindly)
Keys come from [publish] env_file (default ../clipper/.env): BUFFER_API_KEY, CLOUDINARY_CLOUD_NAME/_API_KEY/_API_SECRET.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from . import buffer_meter, paths

BUFFER_API = "https://api.buffer.com"
CLOUDINARY_API = "https://api.cloudinary.com/v1_1"
CHECK_FIRST = "Could not tell if Buffer got this episode. Look at Buffer's Sent tab before trying again."

CREATE = """mutation($input: CreatePostInput!) { createPost(input: $input) {
  __typename
  ... on PostActionSuccess { post { id status } }
  ... on MutationError { message } } }"""
STATUS = """query($input: PostInput!) { post(input: $input) { id status sentAt externalLink error { message } } }"""
METRICS = """query($input: PostInput!) { post(input: $input) { id status externalLink metrics { name value } } }"""
STATS_EVERY = 24 * 3600         # refresh view counts of posted episodes this often (was 6 h: that ate Buffer's
STATS_DAYS = 21                 # ... monthly allowance, 2026-12-03) for episodes posted in the last 21 days (was 60)
BUFFER_CAP = 24                 # Buffer calls a day for the studio ([publish] buffer_calls_per_day); see buffer_meter.py


class PublishError(Exception):
    pass


class Unsure(Exception):
    """The request may or may not have reached the other side."""


class KeyRejected(PublishError):
    """Buffer says the key itself is bad (HTTP 401/403), e.g. "Access token is not valid". Buffer keys expire (the first one,
    made Nov 12, ran out Dec 12, 2026 and 8 finished episodes were marked failed). Never the episode's fault: keep it
    waiting and tell Joey to make a new key and run "Update Buffer key.bat"."""


KEY_HELP = "make a new key in Buffer (Settings > API) and double-click \"Update Buffer key.bat\" in the New Project folder"
ACCOUNT = "query { account { id } }"


class BufferRefused(PublishError):
    """Not sent at all: Buffer blocked us or today's allowance is used. `until` = when to try again."""

    def __init__(self, message: str, until: float):
        super().__init__(message)
        self.until = until


def meter() -> buffer_meter.Meter:
    """The studio's share of the Buffer allowance. data/buffer-meter.json travels with the cloud's memory files."""
    try:
        cap = int((paths.config().get("publish") or {}).get("buffer_calls_per_day", BUFFER_CAP))
    except Exception:
        cap = BUFFER_CAP
    shared = paths.ROOT.parent / "stats"                      # on Joey's PC: the Pin Agent's and clipper's meters
    return buffer_meter.Meter("studio", paths.DATA / "buffer-meter.json", cap,
                              sorted(shared.glob("buffer-*.json")) if shared.is_dir() else [])


# ------------------------------------------------------------------ settings and state
def settings(cfg: dict) -> dict:
    p = {"enabled": False, "youtube_channel_id": "", "hour": 17, "first_episode": 1, "env_file": "../clipper/.env",
         "privacy": "public", "category_id": "27", "days_ahead": 3}
    p.update(cfg.get("publish") or {})
    return p


def keys(p: dict) -> dict:
    f = Path(p["env_file"])
    f = f if f.is_absolute() else (paths.ROOT / f).resolve()
    out = {}
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"')
    import os
    for k in ("BUFFER_API_KEY", "CLOUDINARY_CLOUD_NAME", "CLOUDINARY_API_KEY", "CLOUDINARY_API_SECRET"):
        if os.environ.get(k, "").strip():                      # GitHub Actions: keys come from the repository's secrets
            out[k] = os.environ[k].strip()                     # a pasted secret can end in a line break (2026-11-29 run #7)
    return out


def load() -> dict:
    return paths.read_json(paths.DATA / "posts.json", {}) or {}


def save(state: dict) -> None:
    paths.write_json(paths.DATA / "posts.json", state)


def episodes() -> list[tuple[int, Path]]:
    """(number, folder) of finished episodes that have a video and post.txt, oldest first."""
    out = []
    for d in paths.OUTPUT.glob("Ep *"):
        m = re.match(r"Ep (\d+) - ", d.name)
        if m and (d / "post.txt").exists() and list(d.glob("*.mp4")):
            out.append((int(m.group(1)), d))
    return sorted(out)


def waiting_count(cfg: dict) -> int:
    """Finished episodes that have not gone out on YouTube yet (including ones already scheduled in Buffer)."""
    p = settings(cfg)
    state = load()
    done = {k for k, v in state.items() if v.get("status") in ("published", "failed", "check")}
    return sum(1 for n, _ in episodes() if n >= int(p["first_episode"]) and str(n) not in done)


def read_post(folder: Path) -> dict:
    """TITLE / DESCRIPTION / HASHTAGS from post.txt -> YouTube title and description."""
    parts, key = {}, None
    for line in (folder / "post.txt").read_text(encoding="utf-8").splitlines():
        if line.strip() in ("TITLE", "DESCRIPTION", "HASHTAGS"):
            key = line.strip()
            parts[key] = []
        elif key and line.strip():
            parts[key].append(line.strip())
    tags = " ".join(parts.get("HASHTAGS", [])).split()
    # TikTok-only tags mean nothing on YouTube; #shorts helps it land in the Shorts feed.
    tags = [t for t in tags if t.lower() not in ("#historytok", "#learnontiktok")]
    if "#shorts" not in [t.lower() for t in tags]:
        tags.insert(1, "#shorts")
    all_tags = " ".join(parts.get("HASHTAGS", [])).split()
    title = " ".join(parts.get("TITLE", [])) or folder.name
    title = re.sub(r"\s*\|\s*Tiny History\s*$", "", title, flags=re.I) or title   # episodes made before 2026-11-29 too
    desc = " ".join(parts.get("DESCRIPTION", []))
    other = [t for t in all_tags if t.lower() != "#shorts"]
    return {"title": title[:100], "text": f"{desc}\n\n{' '.join(dict.fromkeys(tags))}".strip(),
            "other_text": f"{title}\n\n{desc}\n\n{' '.join(dict.fromkeys(other))}".strip()}


# ------------------------------------------------------------------ the two web services
def _post(url: str, body: bytes, headers: dict, timeout: float) -> tuple[int, dict, dict]:
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode() or "{}"), dict(r.headers)
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode() or "{}"), dict(e.headers)
        except ValueError:
            return e.code, {}, dict(e.headers)
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
        raise Unsure(type(e).__name__)


def gql(k: dict, query: str, variables: dict, extra: bool = False) -> dict:
    """One Buffer call, counted by the meter. extra=True for view counts (they may use only half the allowance)."""
    m = meter()
    try:
        m.check(extra)
    except buffer_meter.Refused as e:
        raise BufferRefused(str(e), e.until)
    try:
        r = _post(BUFFER_API, json.dumps({"query": query, "variables": variables}).encode(),
                  {"Authorization": f"Bearer {k.get('BUFFER_API_KEY', '')}", "Content-Type": "application/json"}, 40)
        code, j, h = r[0], r[1], (r[2] if len(r) > 2 else {})
    except Unsure:
        m.record(0)
        raise
    m.record(code, h)
    if code == 429:
        raise BufferRefused(str((j.get("errors") or [{}])[0].get("message", "Too many requests"))[:300], m.blocked_until())
    if code >= 500:
        raise Unsure(f"HTTP {code}")
    if code in (401, 403):
        why = str((j.get("errors") or [{}])[0].get("message", f"HTTP {code}"))[:160]
        raise KeyRejected(f"Buffer rejected the API key (BUFFER_API_KEY): {why}; {KEY_HELP}")
    if code != 200 or j.get("errors"):
        raise PublishError(str((j.get("errors") or [{}])[0].get("message", f"HTTP {code}"))[:300])
    return j.get("data") or {}


def _signed(params: dict, k: dict) -> dict:
    params = {**params, "timestamp": str(int(time.time()))}
    raw = "&".join(f"{x}={params[x]}" for x in sorted(params)) + k["CLOUDINARY_API_SECRET"]
    return {**params, "api_key": k["CLOUDINARY_API_KEY"], "signature": hashlib.sha1(raw.encode()).hexdigest()}


def host(video: Path, public_id: str, k: dict) -> str:
    """Put the video on Cloudinary so Buffer can fetch it; returns the https link."""
    boundary = uuid.uuid4().hex
    body = b""
    for name, value in _signed({"public_id": public_id, "overwrite": "true"}, k).items():
        body += f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
    body += (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{video.name}"\r\n'
             f"Content-Type: video/mp4\r\n\r\n").encode() + video.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    code, j = _post(f"{CLOUDINARY_API}/{k['CLOUDINARY_CLOUD_NAME']}/video/upload", body,
                    {"Content-Type": f"multipart/form-data; boundary={boundary}"}, 600)[:2]
    url = j.get("secure_url", "")
    if code != 200 or not url.startswith("https://"):
        raise PublishError(f"Cloudinary refused the video (HTTP {code}: {str((j.get('error') or {}).get('message', ''))[:120]})")
    return url


def unhost(public_id: str, k: dict) -> None:
    body = "&".join(f"{a}={urllib.request.quote(str(b))}" for a, b in _signed({"public_id": public_id}, k).items()).encode()
    try:
        _post(f"{CLOUDINARY_API}/{k['CLOUDINARY_CLOUD_NAME']}/video/destroy", body,
              {"Content-Type": "application/x-www-form-urlencoded"}, 30)
    except Unsure:
        pass


# ------------------------------------------------------------------ the same video on other networks (2026-11-29)
# [publish] extra_channels = ["instagram:<buffer channel id>", "facebook:<id>", "tiktok:<id>"]. Each episode booked for
# YouTube is booked at the same time on these too, as a Reel / TikTok. Empty = YouTube only. Only list channels that
# belong to Tiny History: the TikTok channel already in Buffer is the clips account and must NOT be listed.
EXTRA_META = {"instagram": lambda post: {"instagram": {"type": "reel", "shouldShareToFeed": True}},
              "facebook": lambda post: {"facebook": {"type": "reel"}},
              "tiktok": lambda post: {"tiktok": {"title": post["title"][:90]}}}


def extra_channels(p: dict) -> list[tuple[str, str]]:
    out = []
    for x in p.get("extra_channels") or []:
        service, _, cid = str(x).partition(":")
        if service.strip().lower() in EXTRA_META and cid.strip():
            out.append((service.strip().lower(), cid.strip()))
    return out


def book_extras(k: dict, p: dict, v: dict, url: str, post: dict, at: dt.datetime, now_post: bool) -> None:
    """Hand the same hosted video to every extra channel. A refusal there never touches the YouTube post."""
    for service, cid in extra_channels(p):
        inp = {"channelId": cid, "text": post.get("other_text") or post["text"], "schedulingType": "automatic",
               "mode": "shareNow", "needsApproval": False, "source": "tinyhistory", "assets": [{"video": {"url": url}}],
               "metadata": EXTRA_META[service](post)}
        if not now_post:
            inp.update(mode="customScheduled",
                       dueAt=dt.datetime.fromtimestamp(at.timestamp(), dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"))
        e = {"service": service, "status": "failed"}
        try:
            res = gql(k, CREATE, {"input": inp}).get("createPost") or {}
            bp = res.get("post") or {}
            if bp.get("id"):
                e.update(status="scheduled", buffer_id=str(bp["id"]), next_check=at.timestamp() + 120)
            else:
                e["error"] = str(res.get("message") or res.get("__typename") or "no post id")[:200]
        except Unsure as ex:
            e.update(status="check", error=f"could not tell if Buffer got it ({ex}); look at Buffer before retrying")
        except PublishError as ex:
            e["error"] = str(ex)[:200]
        v.setdefault("extras", {})[cid] = e
        paths.log("studio").info("extra %s (%s): %s %s", service, cid, e["status"], e.get("error", ""))


def extras_pending(v: dict) -> bool:
    return any(e.get("status") == "scheduled" for e in (v.get("extras") or {}).values())


def check_extras(k: dict, state: dict, now: dt.datetime) -> bool:
    """Ask Buffer about extra-network posts whose time has come; free the hosted video once nothing needs it."""
    for n, v in state.items():
        if not extras_pending(v):
            continue
        for cid, e in v["extras"].items():
            if e.get("status") != "scheduled" or now.timestamp() < e.get("next_check", 0):
                continue
            try:
                bp = gql(k, STATUS, {"input": {"id": e["buffer_id"]}}).get("post") or {}
            except BufferRefused as ex:
                e.update(next_check=max(ex.until, now.timestamp() + 900))
                return True
            except (Unsure, PublishError) as ex:
                e.update(next_check=now.timestamp() + 900, error=str(ex)[:200])
                return True
            st = str(bp.get("status") or "").lower()
            if st == "sent":
                e.update(status="published", link=bp.get("externalLink") or "", error="")
            elif st in ("error", "failed"):
                e.update(status="failed", error=((bp.get("error") or {}).get("message") or "Buffer could not publish it")[:300])
            else:
                e["next_check"] = now.timestamp() + 600
            if not extras_pending(v) and v.get("status") in ("published", "failed"):
                unhost(f"tinyhistory/ep{int(n):03d}", k)
            return True
    return False


# ------------------------------------------------------------------ one step at a time
LATE_OK = dt.timedelta(hours=2)   # a missed slot that is not the day's last still posts if at most this late


def hours(p: dict) -> list[int]:
    """Posting hours of a day. [publish] hours = [11, 17] (2 a day since 2026-11-28); the old single 'hour' still works."""
    h = p.get("hours") or [p.get("hour", 17)]
    return sorted({int(x) for x in h})


def slot_key(at: dt.datetime) -> str:
    return at.isoformat(timespec="minutes")


def taken_slots(p: dict, state: dict) -> set[str]:
    """Slots already used. Entries from before 2-a-day have only a day: they had the evening slot."""
    last = max(hours(p))
    out = set()
    for v in state.values():
        if v.get("slot"):
            out.add(v["slot"])
        elif v.get("day"):
            out.add(slot_key(dt.datetime.combine(dt.date.fromisoformat(v["day"]), dt.time(last, 0))))
    return out


def full_days(p: dict, state: dict) -> set[str]:
    """Days that already have [publish] max_per_day posts (Buffer refuses a 3rd YouTube post on one day, 2026-11-29)."""
    cap = int(p.get("max_per_day", 2))
    count: dict[str, int] = {}
    for v in state.values():
        if isinstance(v, dict) and v.get("day") and v.get("status") != "failed":
            count[v["day"]] = count.get(v["day"], 0) + 1
    return {d for d, c in count.items() if c >= cap}


def due(p: dict, state: dict, now: dt.datetime) -> tuple[int, dt.datetime] | None:
    """(episode, posting time) to hand to Buffer now, or None. One episode per slot (each of [publish] hours),
    oldest episode first. Slots from today up to days_ahead are booked in advance (Buffer posts them even when this
    computer is off). A slot whose time has passed is posted at once only while it is the current slot and, unless
    it is the day's last slot, at most LATE_OK late (so two posts don't land on top of each other)."""
    if any(v.get("status") == "hosting" for v in state.values()):
        return None
    taken = taken_slots(p, state)
    full = full_days(p, state)
    hrs = hours(p)
    ahead = max(1, int(p.get("days_ahead", 1)))
    for i in range(ahead):
        day = now.date() + dt.timedelta(days=i)
        if day.isoformat() in full:
            continue                          # Buffer takes at most [publish] max_per_day YouTube posts a day
        for j, h in enumerate(hrs):
            at = dt.datetime.combine(day, dt.time(h, 0))
            if slot_key(at) in taken:
                continue
            if at <= now:
                nxt = dt.datetime.combine(day, dt.time(hrs[j + 1], 0)) if j + 1 < len(hrs) else None
                if nxt is not None and (now >= nxt or now - at > LATE_OK):
                    continue                  # missed and no longer the current slot: leave it empty
            elif ahead == 1:
                return None                   # nothing booked ahead: post when the hour comes
            for n, _ in episodes():
                if n >= int(p["first_episode"]) and str(n) not in state:
                    return n, at
            return None
    return None


def post_time(p: dict, day: dt.date) -> dt.datetime:
    """The day's last posting time (kept for older callers)."""
    return dt.datetime.combine(day, dt.time(max(hours(p)), 0))


def check_one(k: dict, n: str, v: dict, now: dt.datetime) -> str:
    """Ask Buffer how one handed-over episode is doing."""
    log = paths.log("studio")
    try:
        bp = gql(k, STATUS, {"input": {"id": v["buffer_id"]}}).get("post") or {}
    except BufferRefused as e:
        v["next_check"] = max(e.until, time.time() + 900)
        return "buffer allowance"
    except (Unsure, PublishError) as e:
        v["next_check"] = time.time() + 900                 # was 2 min: a stuck check burned Buffer's allowance
        v["error"] = str(e)[:200]
        return "status check failed"
    st = str(bp.get("status") or "").lower()
    if st == "sent":
        v.update(status="published", link=bp.get("externalLink") or "", error="", at=now.isoformat(timespec="seconds"))
        if not extras_pending(v):                      # Reels / TikTok of the same video still need it otherwise
            unhost(f"tinyhistory/ep{int(n):03d}", k)
        log.info("ep%s published on YouTube through Buffer: %s", n, v["link"])
    elif st in ("error", "failed"):
        v.update(status="failed", error=((bp.get("error") or {}).get("message") or "Buffer could not publish it")[:300])
        log.error("ep%s: Buffer could not publish: %s", n, v["error"])
    elif v.get("status") == "scheduled" and v.get("due_ts") and time.time() < v["due_ts"]:
        v["next_check"] = v["due_ts"] + 120            # nothing to see until Buffer's posting time
    else:
        v["next_check"] = time.time() + (30 if v.get("status") == "sent_to_buffer" else 600)
    return st or "waiting"


def refresh_stats(k: dict, state: dict, now: dt.datetime) -> bool:
    """Views, likes and comments of posted episodes (Buffer reads them from YouTube). One episode per call."""
    cut = (now - dt.timedelta(days=STATS_DAYS)).isoformat()
    for n, v in sorted(state.items(), key=lambda x: x[1].get("stats_at", 0)):
        if v.get("status") != "published" or not v.get("buffer_id") or (v.get("at") or "") < cut:
            continue
        if time.time() - v.get("stats_at", 0) < STATS_EVERY:
            return False
        before = v.get("stats_at", 0)
        v["stats_at"] = time.time()
        try:
            bp = gql(k, METRICS, {"input": {"id": v["buffer_id"]}}, extra=True).get("post") or {}
        except BufferRefused:
            v["stats_at"] = before                              # not asked at all: nothing to save, posting goes first
            return False
        except (Unsure, PublishError):
            return True
        m = {str(x.get("name", "")).lower(): x.get("value") for x in bp.get("metrics") or []}
        v["stats"] = {"views": m.get("video views"), "likes": m.get("reactions"), "comments": m.get("comments"),
                      "engagement_rate": m.get("eng. rate"), "checked": now.isoformat(timespec="minutes")}
        try:
            from . import experiment                                     # numbers at the same age (24 h / 48 h / 7 days)
            if experiment.snapshot(n, v, now):
                save(state)
                experiment.write_md()
        except Exception as e:
            paths.log("studio").warning("experiment snapshot: %s", e)
        write_feedback(state)
        try:
            from . import lengthtest                                     # long vs short (2026-11-30)
            lengthtest.write_md()
        except Exception as e:
            paths.log("studio").warning("length test table: %s", e)
        return True
    return False


def write_feedback(state: dict) -> None:
    """feedback/youtube.csv: the real numbers the writer reads before each new script (see writer.feedback_summary)."""
    import csv
    eps = paths.read_json(paths.SERIES / "continuity.json", {}) or {}
    info = {str(e.get("number")): e for e in eps.get("episodes", [])}
    paths.FEEDBACK.mkdir(parents=True, exist_ok=True)
    with (paths.FEEDBACK / "youtube.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["episode", "title", "event", "posted", "youtube_views", "likes", "comments", "checked"])
        for n, v in sorted(state.items(), key=lambda x: int(x[0])):
            s = v.get("stats") or {}
            if s:
                w.writerow([n, v.get("title", ""), (info.get(n) or {}).get("event", ""), (v.get("at") or "")[:10],
                            s.get("views"), s.get("likes"), s.get("comments"), s.get("checked")])


def key_problem(cfg: dict) -> str:
    """'' when Buffer accepts the key (one counted call), else what is wrong. Used before the cloud makes episodes, so a
    dead key stops the shift (and turns the GitHub run red) instead of making videos that cannot be booked."""
    p = settings(cfg)
    if not p["enabled"]:
        return ""
    k = keys(p)
    if not k.get("BUFFER_API_KEY"):
        return "BUFFER_API_KEY is not set"
    try:
        gql(k, ACCOUNT, {})
    except KeyRejected as e:
        return str(e)
    except (BufferRefused, Unsure, PublishError):               # busy / allowance / network: not a key problem
        return ""
    return ""


def tick(cfg: dict, now: dt.datetime | None = None) -> str:
    """Called from the publisher loop every 20 s. Returns a short note of what happened (for logs and tests)."""
    p = settings(cfg)
    if not p["enabled"]:
        return "off"
    log = paths.log("studio")
    now = now or dt.datetime.now()
    state = load()
    k = keys(p)
    missing = [x for x in ("BUFFER_API_KEY", "CLOUDINARY_CLOUD_NAME", "CLOUDINARY_API_KEY", "CLOUDINARY_API_SECRET") if not k.get(x)]
    if missing or not p["youtube_channel_id"]:
        return "not set up: " + ", ".join(missing or ["youtube_channel_id"])

    # 1) episodes already handed to Buffer: ask how they went (only when a check is due)
    for n, v in state.items():
        if v.get("status") == "hosting":         # stopped mid-way last time: never send twice blindly
            v.update(status="check", error=CHECK_FIRST)
            save(state)
            return "check"
    for n, v in state.items():
        if v.get("status") in ("sent_to_buffer", "scheduled") and now.timestamp() >= v.get("next_check", 0):
            note = check_one(k, n, v, now)
            save(state)
            return note
    if any(v.get("status") == "sent_to_buffer" for v in state.values()):
        return "waiting"
    if check_extras(k, state, now):
        save(state)
        return "extras"

    # 2) a day still free (today or the next few)? hand the oldest waiting episode to Buffer for it
    pick = due(p, state, now)
    if pick is None:
        if refresh_stats(k, state, now):
            save(state)
            return "stats"
        return "nothing due"
    n, at = pick
    try:
        meter().check()                                         # no Buffer allowance: do not even upload the video
    except buffer_meter.Refused as e:
        return "buffer allowance"
    now_post = at <= now + dt.timedelta(minutes=5)
    folder = dict(episodes())[n]
    video = sorted(folder.glob("*.mp4"))[0]
    post = read_post(folder)
    v = state[str(n)] = {"status": "hosting", "day": at.date().isoformat(), "slot": slot_key(at), "title": post["title"]}
    save(state)
    try:
        url = host(video, f"tinyhistory/ep{n:03d}", k)
    except (Unsure, PublishError) as e:
        del state[str(n)]                         # nothing reached Buffer: try again later
        save(state)
        log.warning("ep%d: could not put the video on Cloudinary: %s", n, e)
        return "host failed"
    inp = {"channelId": p["youtube_channel_id"], "text": post["text"], "schedulingType": "automatic",
           "mode": "shareNow", "needsApproval": False, "source": "tinyhistory",
           "assets": [{"video": {"url": url}}],
           "metadata": {"youtube": {"title": post["title"], "privacy": p["privacy"], "madeForKids": False,
                                    "categoryId": str(p["category_id"]), "notifySubscribers": True,
                                    "embeddable": True, "license": "youtube"}}}
    if not now_post:
        inp.update(mode="customScheduled",
                   dueAt=dt.datetime.fromtimestamp(at.timestamp(), dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"))
    try:
        res = gql(k, CREATE, {"input": inp}).get("createPost") or {}
    except Unsure as e:
        v.update(status="check", error=f"{CHECK_FIRST} ({e})")
        save(state)
        log.warning("ep%d: Buffer did not answer; stopped so it cannot post twice", n)
        return "check"
    except KeyRejected as e:                                    # a dead key is not the episode's fault: keep it waiting
        del state[str(n)]                                        # (Ep 57-64 were lost as "failed" this way, 2026-12-13/14)
        save(state)
        unhost(f"tinyhistory/ep{n:03d}", k)
        log.error("ep%d: %s; kept waiting", n, e)
        return "key rejected"
    except BufferRefused as e:                                  # not the episode's fault: keep it waiting (Ep 21/22 were lost
        del state[str(n)]                                        # as "failed" this way on 2026-12-02)
        save(state)
        unhost(f"tinyhistory/ep{n:03d}", k)
        log.warning("ep%d: Buffer allowance: %s; kept waiting", n, e)
        return "buffer allowance"
    except PublishError as e:
        v.update(status="failed", error=str(e)[:300])
        save(state)
        unhost(f"tinyhistory/ep{n:03d}", k)
        log.error("ep%d: Buffer refused the post: %s", n, e)
        return "failed"
    bp = res.get("post") or {}
    if res.get("__typename") == "LimitReachedError":  # the day is full in Buffer: not this episode's fault, keep it waiting
        del state[str(n)]
        save(state)
        unhost(f"tinyhistory/ep{n:03d}", k)
        log.warning("ep%d: Buffer says %s is full (%s); kept waiting for another day", n, at.date(), res.get("message", ""))
        return "day full"
    if not bp.get("id"):
        v.update(status="failed", error=f"Buffer: {res.get('message') or res.get('__typename') or 'no post id'}")
        save(state)
        unhost(f"tinyhistory/ep{n:03d}", k)
        log.error("ep%d: %s", n, v["error"])
        return "failed"
    if extra_channels(p):
        book_extras(k, p, v, url, post, at, now_post)
    if now_post:
        v.update(status="sent_to_buffer", buffer_id=str(bp["id"]), next_check=time.time() + 20, error="")
        log.info("ep%d handed to Buffer for YouTube (post %s)", n, bp["id"])
    else:
        v.update(status="scheduled", buffer_id=str(bp["id"]), due_ts=at.timestamp(), next_check=at.timestamp() + 120, error="")
        log.info("ep%d booked in Buffer for YouTube at %s (post %s)", n, at.strftime("%a %d %b %H:%M"), bp["id"])
    save(state)
    return "sent" if now_post else "scheduled"
