"""The Shorts Coach (added 2026-12-01, Joey: "make a agent that works to make my youtube shorts better" -> "Change automatically",
plus "i also want it to look online for things that could help").

Once a day it:
  1. joins every posted Short's numbers (feedback/youtube.csv from Buffer, feedback/youtube-studio.csv from YouTube Analytics)
     with what that Short did (feedback/traits.json, written by the writer: title, first line, length, series, extras);
  2. makes ONE AI call (counts against [writer] max_calls_per_day) that compares hits and flops AND searches the web for
     current, credible advice on YouTube Shorts (retention, hooks, titles, history/education Shorts);
  3. saves at most MAX_LESSONS short lessons plus one small test (one change for the next TEST_EPISODES episodes) in
     feedback/coach.json. The writer reads them in every new script (writer.write_with_ai -> prompt_text), so the changes
     apply automatically: Joey chose "Change automatically".
  4. writes feedback/coach-report.md for Joey in plain words.

Limits: the Coach changes only what the writer is TOLD. It never posts, never changes posting times or config.toml,
never overrides the series bible, the fact-check or the hard script rules, and stays inside the daily AI-call cap.
Older lessons are kept in feedback/coach.json "history" so a change can be traced back.
"""
from __future__ import annotations

import csv
import datetime as dt
import json

from . import paths, show

STATE = paths.FEEDBACK / "coach.json"
REPORT = paths.FEEDBACK / "coach-report.md"
TRAITS = paths.FEEDBACK / "traits.json"
MIN_AGE_DAYS = 2           # newer numbers are still growing
MIN_EPISODES = 3           # below this the Coach only does online research
MAX_LESSONS = 5
MAX_CHARS = 240            # per lesson / test text
TEST_EPISODES = 3
KEEP_HISTORY = 30

SYSTEM = """You are the Shorts Coach for TINY HISTORY, a YouTube Shorts channel of ~60-second code-drawn history cartoons
(one real event per episode, narrator only, characters never talk). Your job: make the next Shorts get more views and
be watched longer.

Do two things:
1. Study the channel's real numbers. Compare the best and worst Shorts (views, average % viewed, average seconds watched,
   subscribers gained) against what each one did (title, first line, length, series, era, extras). Only treat episodes at
   least 2 days old as settled. Few episodes = weak evidence: say so and prefer small, safe changes.
2. Search the web (use the WebSearch tool, 2-5 searches) for CURRENT, credible advice that fits this channel: YouTube
   Shorts retention and the swipe-away rate, hooks in the first 1-3 seconds, titles, loops, length, what history/education
   Shorts channels do that works. Prefer YouTube's own help/creator pages and well-known creator research; skip clickbait.

Then return:
- lessons: at most 5 short, concrete instructions for the SCRIPT WRITER (each under 240 characters), most important
  first. Each says what to do, not vague goals. Keep a previous lesson if it is still supported; drop ones the numbers
  now contradict. Never ask for anything untrue, for fake facts, for talking characters, for prices or for anything the
  writer cannot control (posting times, thumbnails, upload settings).
- test: ONE change to try on the next 3 episodes so its effect can be measured, and what to measure. Leave "change"
  empty if the test that is running has not finished yet.
- online: the useful ideas you found online, each with its source URL.
- report: 4-8 short plain sentences for the channel owner (Joey, prefers simple words): what is working, what you
  changed, what you are testing and what you found online.
Facts and history accuracy always beat growth tricks."""

# 2026-12-14: the channel now makes made-up weird stories ([show] kind = "fiction"). The Coach then looks only at those
# episodes (the true-history ones say nothing about them) and starts its lessons fresh; the old ones stay in "history".
SYSTEM_FICTION = (SYSTEM
                  .replace("TINY HISTORY, a YouTube Shorts channel of ~60-second code-drawn history cartoons\n(one real event per episode, "
                           "narrator only, characters never talk)",
                           "__NAME__, a YouTube Shorts channel of 35-45 second code-drawn cartoons that each tell ONE\nmade-up weird "
                           "story with a twist ending (invented people, never real ones; narrator only, characters never talk)")
                  .replace("series, era, extras", "series, extras")
                  .replace("what history/education\n   Shorts channels do that works",
                           "what animated story /\n   storytime Shorts channels do that works")
                  .replace("Never ask for anything untrue, for fake facts, for talking characters",
                           "Never ask for real people, real events, claims that a story is true, talking characters")
                  .replace("Facts and history accuracy always beat growth tricks.",
                           "Honesty (the stories are fiction and never pretend to be true) and family-friendly stories always "
                           "beat growth tricks."))

SCHEMA = {
    "type": "object",
    "properties": {
        "lessons": {"type": "array", "items": {"type": "object", "properties": {
            "rule": {"type": "string"}, "why": {"type": "string"}, "from": {"type": "string", "enum": ["numbers", "online", "both"]}},
            "required": ["rule", "why", "from"]}},
        "test": {"type": "object", "properties": {
            "change": {"type": "string"}, "measure": {"type": "string"}}, "required": ["change", "measure"]},
        "online": {"type": "array", "items": {"type": "object", "properties": {
            "idea": {"type": "string"}, "url": {"type": "string"}}, "required": ["idea", "url"]}},
        "report": {"type": "string"},
    },
    "required": ["lessons", "test", "online", "report"],
}


# ---------------------------------------------------------------- what each Short did (written by the writer)
def traits_of(script: dict) -> dict:
    """The few things about a script that the Coach compares between hits and flops."""
    lines = [b.get("text", "") for sh in script.get("shots") or [] for b in sh.get("beats") or []
             if isinstance(b, dict) and b.get("type") == "line"]
    extras = [k for k in ("guess", "mascot", "versus", "sequel_of", "on_this_day") if script.get(k)]
    if any(isinstance(sh, dict) and isinstance(sh.get("scene"), dict) and sh["scene"].get("type") == "atlas"
           for sh in script.get("shots") or []):
        extras.append("map")
    if script.get("part"):
        extras.append(f"part {script['part']}")
    return {"title": script.get("yt_title") or script.get("title"), "first_line": lines[0] if lines else "",
            "screen_hook": script.get("hook") or "", "length": script.get("length") or "long", "lines": len(lines),
            "words": sum(len(str(t).split()) for t in lines), "series": script.get("series"), "era": script.get("era"),
            "kind": show.episode_kind(script),
            "extras": extras, "writer": script.get("_writer", "")[:40],
            "coach": (script.get("_coach") or {}).get("version")}


def record(number: int, script: dict) -> None:
    """Called by the writer for every new script. feedback/ is committed by the cloud shift, so this survives."""
    t = paths.read_json(TRAITS, {}) or {}
    t[str(number)] = traits_of(script)
    paths.write_json(TRAITS, t)


def _backfill(traits: dict) -> dict:
    """Older episodes made before the Coach: read their scripts from episodes/ when this computer still has them."""
    for f in sorted(paths.EPISODES.glob("ep*/script.json")):
        try:
            n = str(int(f.parent.name[2:]))
        except ValueError:
            continue
        if n not in traits:
            s = paths.read_json(f)
            if isinstance(s, dict):
                traits[n] = traits_of(s)
    return traits


# ---------------------------------------------------------------- numbers
def _rows(name: str) -> list[dict]:
    f = paths.FEEDBACK / name
    if not f.exists():
        return []
    try:
        with f.open(encoding="utf-8-sig") as fh:
            return [r for r in csv.DictReader(fh) if (r.get("episode") or "").strip().isdigit()]
    except OSError:
        return []


def _num(v):
    try:
        return float(v) if str(v).strip() not in ("", "None") else None
    except ValueError:
        return None


def gather(today: dt.date | None = None) -> list[dict]:
    """One row per posted Short: its numbers plus what it did. Newest last."""
    today = today or dt.date.today()
    traits = _backfill(dict(paths.read_json(TRAITS, {}) or {}))
    studio = {}
    for r in _rows("youtube-studio.csv"):                      # keep the latest reading per episode
        studio[r["episode"]] = r
    cont = {str(e.get("number")): e for e in (paths.read_json(paths.SERIES / "continuity.json", {}) or {}).get("episodes", [])}
    out = []
    rows = list(_rows("youtube.csv"))
    # Buffer's view counts can stop (its call limit); YouTube Analytics also gives views, so episodes it knows but
    # youtube.csv does not are added from data/posts.json with the Analytics view count.
    have = {r["episode"] for r in rows}
    posts = paths.read_json(paths.DATA / "posts.json", {}) or {}
    for n, s in studio.items():
        p = posts.get(n) or {}
        if n in have or p.get("status") != "published" or not (p.get("at") or "")[:10]:
            continue
        if (p.get("at") or "")[:10] > today.isoformat():
            continue
        rows.append({"episode": n, "title": p.get("title", ""), "event": cont.get(n, {}).get("event", ""),
                     "posted": p["at"][:10], "youtube_views": s.get("views", "")})
    for r in rows:
        n = r["episode"]
        try:
            age = (today - dt.date.fromisoformat(r.get("posted", "")[:10])).days
        except ValueError:
            age = None
        s = studio.get(n, {})
        tr = traits.get(n, {})
        c = cont.get(n, {})
        out.append({"episode": int(n), "title": r.get("title", "").replace(" | Tiny History", ""), "event": r.get("event"),
                    "age_days": age, "settled": age is not None and age >= MIN_AGE_DAYS,
                    "views": max((v for v in (_num(r.get("youtube_views")), _num(s.get("views"))) if v is not None),
                                 default=None), "likes": _num(r.get("likes")), "comments": _num(r.get("comments")),
                    "avg_pct_viewed": _num(s.get("avg_pct_viewed")), "avg_view_seconds": _num(s.get("avg_view_seconds")),
                    "subs_gained": _num(s.get("subs_gained")),
                    "series": tr.get("series") or c.get("series"), "era": tr.get("era") or c.get("era"),
                    **{k: tr.get(k) for k in ("first_line", "screen_hook", "length", "words", "extras", "coach") if tr.get(k) is not None}})
    if show.fiction():                                         # only the made-up stories count (2026-12-14)
        mine = show.same_kind_numbers()
        out = [r for r in out if r["episode"] in mine]
    return sorted(out, key=lambda x: x["episode"])


# ---------------------------------------------------------------- state + what the writer sees
def load() -> dict:
    return paths.read_json(STATE, {}) or {}


def _clean(text) -> str:
    return " ".join(str(text or "").split())[:MAX_CHARS]


def prompt_text(number: int | None = None) -> str:
    """The block the writer adds to its prompt. Empty when the Coach has nothing yet."""
    st = load()
    if (st.get("kind") or "history") != show.kind():          # lessons learned on the other show do not apply (2026-12-14)
        return ""
    lessons = [l for l in st.get("lessons") or [] if l.get("rule")][:MAX_LESSONS]
    test = st.get("test") or {}
    in_test = bool(test.get("change")) and number is not None and int(test.get("from_episode", 0)) <= number < \
        int(test.get("from_episode", 0)) + int(test.get("episodes", TEST_EPISODES))
    if not lessons and not in_test:
        return ""
    out = [f"COACH LESSONS (updated {st.get('updated', '?')} from the channel's real numbers and current online advice). "
           "Follow them unless one would break the series bible, the facts or a hard rule above; those always win:"]
    out += [f"- {_clean(l['rule'])}" for l in lessons]
    if in_test:
        out.append(f"THIS EPISODE IS PART OF A TEST. Do this: {_clean(test['change'])}")
    return "\n".join(out)


def stamp(number: int) -> dict:
    """What the Coach told the writer for this episode (stored in the script as _coach)."""
    st = load()
    test = st.get("test") or {}
    f = int(test.get("from_episode", 0) or 0)
    return {"version": st.get("updated"), "test": bool(test.get("change")) and f <= number < f + int(test.get("episodes", TEST_EPISODES))}


def next_episode_number() -> int:
    nums = [int(k) for k in (paths.read_json(TRAITS, {}) or {}) if str(k).isdigit()]
    nums += [int(e.get("number", 0)) for e in (paths.read_json(paths.SERIES / "continuity.json", {}) or {}).get("episodes", [])]
    nums += [int(k) for k in (paths.read_json(paths.DATA / "posts.json", {}) or {}) if str(k).isdigit()]
    return max(nums, default=0) + 1


# ---------------------------------------------------------------- the daily run
def due(today: dt.date | None = None) -> bool:
    return load().get("last_run") != (today or dt.date.today()).isoformat()


def accept(answer: dict, st: dict, rows: list[dict], today: dt.date) -> dict:
    """Check the AI's answer and fold it into the saved state (pure: no files, so tests can call it)."""
    lessons = []
    for l in answer.get("lessons") or []:
        if isinstance(l, dict) and _clean(l.get("rule")):
            lessons.append({"rule": _clean(l["rule"]), "why": _clean(l.get("why")), "from": l.get("from", "numbers")})
    lessons = lessons[:MAX_LESSONS]
    old_test = st.get("test") or {}
    nxt = next_episode_number()
    test_running = bool(old_test.get("change")) and nxt < int(old_test.get("from_episode", 0)) + int(old_test.get("episodes", TEST_EPISODES))
    test = old_test if test_running else None
    t = answer.get("test")
    if not test_running and isinstance(t, dict) and _clean(t.get("change")):
        test = {"change": _clean(t["change"]), "measure": _clean(t.get("measure")), "from_episode": nxt,
                "episodes": TEST_EPISODES, "started": today.isoformat()}
    history = list(st.get("history") or [])
    if st.get("lessons") or st.get("test"):
        history.append({"until": today.isoformat(), "lessons": st.get("lessons"), "test": st.get("test")})
    online = [{"idea": _clean(o.get("idea")), "url": str(o.get("url", ""))[:300]} for o in answer.get("online") or []
              if isinstance(o, dict) and o.get("idea")][:8]
    return {"updated": today.isoformat(), "last_run": today.isoformat(), "lessons": lessons, "test": test,
            "online": online, "report": str(answer.get("report") or "")[:2000],
            "episodes_seen": len(rows), "settled": sum(1 for r in rows if r["settled"]),
            "history": history[-KEEP_HISTORY:]}


def write_report(st: dict) -> str:
    lines = [f"# Shorts Coach report ({st.get('updated', '?')})", "",
             "The Coach reads the Shorts' numbers and current online advice once a day, then changes what the script "
             "writer is told. It never posts or changes posting times.", "", "## In short", "", st.get("report") or "-", "",
             "## What the writer is told now", ""]
    lines += [f"{i}. {l['rule']}  \n   _Why:_ {l.get('why') or '-'} ({l.get('from')})" for i, l in enumerate(st.get("lessons") or [], 1)] or ["(nothing yet)"]
    t = st.get("test")
    lines += ["", "## Test running", ""]
    lines += [f"Episodes {t['from_episode']}-{t['from_episode'] + t['episodes'] - 1}: {t['change']}  \nMeasure: {t.get('measure') or '-'}"] if t else ["(none)"]
    lines += ["", "## Found online", ""]
    lines += [f"- {o['idea']} ({o['url']})" for o in st.get("online") or []] or ["(nothing this time)"]
    lines += ["", f"Episodes with numbers: {st.get('episodes_seen', 0)} ({st.get('settled', 0)} at least {MIN_AGE_DAYS} days old)."]
    text = "\n".join(lines) + "\n"
    REPORT.write_text(text, encoding="utf-8")
    return text


def run(take_budget, cfg: dict | None = None, force: bool = False, today: dt.date | None = None) -> str:
    """One Coach pass. Returns a short note for the log."""
    from . import writer
    cfg = cfg or paths.config()
    today = today or dt.date.today()
    if not force and not due(today):
        return "already ran today"
    if cfg.get("coach", {}).get("enabled") is False:
        return "off ([coach] enabled = false)"
    rows = gather(today)
    settled = [r for r in rows if r["settled"]]
    st = load()
    kind = show.kind(cfg)
    if (st.get("kind") or "history") != kind:                   # the show changed: start fresh, keep the old lessons on file
        hist = list(st.get("history") or []) + [{"until": today.isoformat(), "kind": st.get("kind") or "history",
                                                 "lessons": st.get("lessons"), "test": st.get("test")}]
        st = {**st, "lessons": [], "test": None, "history": hist[-KEEP_HISTORY:]}
    if not take_budget():
        return "no AI calls left today"
    note = ("" if len(settled) >= MIN_EPISODES else
            f"\nONLY {len(settled)} SETTLED EPISODES: the numbers prove almost nothing yet. Lean on the online research and keep lessons modest.")
    prompt = ("THE CHANNEL'S SHORTS (oldest first; views from YouTube via Buffer, % viewed/seconds/subs from YouTube Analytics, "
              "blank = not available yet):\n" + json.dumps(rows, ensure_ascii=False) +
              "\n\nCURRENT LESSONS (keep, change or drop):\n" + json.dumps(st.get("lessons") or [], ensure_ascii=False) +
              "\n\nTEST RUNNING:\n" + json.dumps(st.get("test"), ensure_ascii=False) +
              f"\nNext episode to be written: {next_episode_number()}." + note)
    try:
        ans = writer._call(["--tools", "WebSearch", "--allowedTools", "WebSearch", "--json-schema", json.dumps(SCHEMA)],
                           SYSTEM_FICTION.replace("__NAME__", show.name(cfg)) if kind == "fiction" else SYSTEM, prompt, cfg)
    except writer.WriterUnavailable as e:
        return f"coach call failed: {e}"
    if not isinstance(ans, dict):
        return "coach answer was not usable"
    new = accept(ans, st, rows, today)
    new["kind"] = kind
    paths.write_json(STATE, new)
    write_report(new)
    return f"{len(new['lessons'])} lessons, test={'yes' if new.get('test') else 'no'}, {len(new['online'])} online ideas"
