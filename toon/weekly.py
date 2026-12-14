"""The weekly long video (added 2026-11-29, Joey: "get enough views to make money").

Every Sunday the Shorts that went out since the last weekly video are joined into one video of several minutes, with
YouTube chapters. Long videos earn far more per view than Shorts and count towards the 4,000 watch hours of the YouTube
Partner Program; Shorts views do not.

Buffer can only post Shorts (support.buffer.com: "We do not support long-form YouTube videos"), and YouTube's upload API
keeps videos from unverified apps private, so Joey uploads this one himself (once a week, about a minute):
output/Weekly/<date>/ has the video and upload.txt (title + description with chapters to paste).
On GitHub the folder becomes the release "weekly-<date>" (see .github/workflows/studio.yml).

State: data/weekly.json  {"made": [{"date": ..., "episodes": [...], "folder": ..., "seconds": ...}]}
"""
from __future__ import annotations

import datetime as dt
import re
import shutil
import subprocess
from pathlib import Path

from . import paths, publish

STATE = paths.DATA / "weekly.json"
MADE = paths.DATA / "weekly-made.json"      # what this run made, for the GitHub release step
MIN_EPISODES = 5
MAX_EPISODES = 14
MIN_SECONDS = 190                           # YouTube treats a vertical video over 3 minutes as a normal (long) video
DAY = 6                                     # Sunday


def load() -> dict:
    return paths.read_json(STATE, {}) or {"made": []}


def candidates(state: dict, posts: dict) -> list[int]:
    """Published episodes not in any weekly video yet, oldest first."""
    done = {n for m in state.get("made", []) for n in m.get("episodes", [])}
    eps = sorted(int(k) for k, v in posts.items() if str(k).isdigit() and v.get("status") == "published" and int(k) not in done)
    return eps[-MAX_EPISODES:]


def clean_title(t: str) -> str:
    return re.sub(r"\s*\|\s*Tiny History\s*$", "", t or "").strip()


def video_for(n: int, tmp: Path) -> Path | None:
    """The episode's MP4: from this computer's output folder, or (on GitHub) from the episode's release."""
    local = dict(publish.episodes()).get(n)
    if local:
        vids = sorted(local.glob("*.mp4"))
        if vids:
            return vids[0]
    if shutil.which("gh"):
        d = tmp / f"ep{n:03d}"
        d.mkdir(parents=True, exist_ok=True)
        subprocess.run(["gh", "release", "download", f"ep-{n:03d}", "--pattern", "*.mp4", "--dir", str(d), "--clobber"],
                       capture_output=True, text=True)
        vids = sorted(d.glob("*.mp4"))
        if vids:
            return vids[0]
    return None


def seconds(video: Path) -> float:
    r = paths.run([paths.ffprobe(), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video])
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def stamp(t: float) -> str:
    t = int(t)
    return f"{t // 60}:{t % 60:02d}" if t < 3600 else f"{t // 3600}:{t // 60 % 60:02d}:{t % 60:02d}"


def upload_text(items: list[dict], posts: dict) -> tuple[str, str]:
    """(title, description). The title leads with the week's most-viewed story."""
    best = max(items, key=lambda i: ((posts.get(str(i["n"])) or {}).get("stats") or {}).get("views") or 0)
    more = len(items) - 1
    from . import show
    if show.fiction():                                      # 2026-12-14: made-up weird stories
        name = show.title_name()
        title = f"{best['title']} + {more} More Weird Stories | {name}"
        if len(title) > 100:
            title = f"{len(items)} Weird Little Stories, Animated | {name}"
        t, chapters = 0.0, []
        for i in items:
            chapters.append(f"{stamp(t)} {i['title']}")
            t += i["seconds"]
        desc = (f"{len(items)} made-up weird stories, animated, in one video.\n\nChapters:\n" + "\n".join(chapters) +
                f"\n\nWhich one was the weirdest? Tell me in the comments!\nA new weird story every day.\n\n"
                f"{show.tag()} #weirdstories #storytime #animation")
        return title, desc
    title = f"{best['title']} + {more} More True Stories | Tiny History"
    if len(title) > 100:
        title = f"{len(items)} True Stories From History | Tiny History"
    t, chapters = 0.0, []
    for i in items:
        chapters.append(f"{stamp(t)} {i['title']}")
        t += i["seconds"]
    desc = (f"{len(items)} true stories from history, animated, in one video.\n\nChapters:\n" + "\n".join(chapters) +
            "\n\nWhich story surprised you most? Tell me in the comments!\nA new Tiny History short every day.\n\n"
            "#history #tinyhistory #historyfacts")
    return title, desc


def make(today: dt.date | None = None, force: bool = False) -> dict | None:
    """Build this week's long video if it is due. Returns what was made, or None (with the reason logged)."""
    log = paths.log("studio")
    today = today or dt.date.today()
    state = load()
    paths.write_json(MADE, [])
    if not STATE.exists():                       # the workflow commits this file, so it must exist
        paths.write_json(STATE, state)
    if not force and today.weekday() != DAY:
        return None
    if any(m.get("date") == today.isoformat() for m in state["made"]):
        return None
    posts = publish.load()
    nums = candidates(state, posts)
    if len(nums) < MIN_EPISODES:
        log.info("weekly video: only %d new episodes, waiting for %d", len(nums), MIN_EPISODES)
        return None
    tmp = paths.DATA / "tmp" / "weekly"
    items = []
    for n in nums:
        v = video_for(n, tmp)
        if v is None:
            log.warning("weekly video: no video found for ep%d, left out", n)
            continue
        items.append({"n": n, "video": v, "seconds": seconds(v),
                      "title": clean_title((posts.get(str(n)) or {}).get("title")) or f"Episode {n}"})
    total = sum(i["seconds"] for i in items)
    if len(items) < MIN_EPISODES or total < MIN_SECONDS:
        log.info("weekly video: %d episodes, %.0f s: too short for a long video yet", len(items), total)
        return None
    folder = paths.OUTPUT / "Weekly" / today.isoformat()
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"Tiny History Weekly {today.isoformat()}.mp4"
    cmd = [paths.ffmpeg(), "-y"]
    for i in items:
        cmd += ["-i", i["video"]]
    norm = "".join(f"[{k}:v]scale=1080:1920,setsar=1,fps=30,format=yuv420p[v{k}];[{k}:a]aresample=48000,"
                   f"aformat=channel_layouts=stereo[a{k}];" for k in range(len(items)))
    joined = "".join(f"[v{k}][a{k}]" for k in range(len(items)))
    cmd += ["-filter_complex", f"{norm}{joined}concat=n={len(items)}:v=1:a=1[v][a]", "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out]
    r = paths.run(cmd)
    if r.returncode != 0 or not out.exists():
        log.error("weekly video: ffmpeg failed: %s", r.stderr[-400:])
        return None
    title, desc = upload_text(items, posts)
    (folder / "upload.txt").write_text(
        "HOW TO POST (about a minute): YouTube Studio -> Create -> Upload video -> pick the MP4 in this folder.\n"
        "Paste the title and description below. Audience: not made for kids. Visibility: Public.\n"
        "It is NOT a Short (it is longer than 3 minutes), so its watch time counts towards the 4,000 hours.\n\n"
        f"TITLE\n{title}\n\nDESCRIPTION\n{desc}\n", encoding="utf-8")
    shutil.rmtree(tmp, ignore_errors=True)
    rec = {"date": today.isoformat(), "episodes": [i["n"] for i in items], "seconds": round(total, 1), "title": title,
           "folder": str(folder.relative_to(paths.ROOT)).replace("\\", "/")}
    state["made"].append(rec)
    paths.write_json(STATE, state)
    paths.write_json(MADE, [rec])
    log.info("weekly video made: %s (%d episodes, %.0f s)", out.name, len(items), total)
    return rec
