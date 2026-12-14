"""Lets real view numbers steer WHICH topic is written next (added 2026-11-29, Joey: "get enough views to make money").

feedback/youtube.csv (filled from Buffer) says how many views each posted episode got. Each episode belongs to a kind of
story (its series: "Plans That Went Wrong", "Lost and Found", ...) and an era. Kinds and eras that beat the channel's
average move up the backlog; ones that lag move down. Rules, so a few lucky videos cannot take over:
- only episodes at least MIN_AGE_DAYS old count (newer numbers are still growing);
- nothing changes until MIN_EPISODES of them exist;
- a kind's effect is shrunk towards average while it has few episodes, and capped at x0.5 .. x2;
- every EXPLORE-th episode ignores the numbers and takes the backlog's next topic, so new kinds still get tried.
"""
from __future__ import annotations

import csv
import datetime as dt

from . import paths

MIN_AGE_DAYS = 2
MIN_EPISODES = 4
PRIOR = 2.0          # a kind counts as this many "average" episodes before its own numbers
EXPLORE = 3
PULL = {"strange": 1.6, "famous": 0.6}   # backlog "pull" tag -> weight (strange true stories beat textbook events)


def era_of(idea: dict) -> str | None:
    """The idea's era, or worked out from its date ('around 2560 BC' -> ancient, '15 April 1912' -> modern)."""
    if idea.get("era"):
        return idea["era"]
    import re
    d = str(idea.get("date") or "")
    nums = [int(x) for x in re.findall(r"\d{1,4}", d.replace(",", ""))]
    if not nums:
        return None
    if re.search(r"\bBCE?\b", d, re.I):
        return "ancient"
    year = max(nums)                                 # '24 August 79' -> 79, '15 April 1912' -> 1912
    return "ancient" if year < 500 else "medieval" if year < 1500 else "early-modern" if year < 1800 else "modern"


def _views() -> dict[int, float]:
    f = paths.FEEDBACK / "youtube.csv"
    out = {}
    if not f.exists():
        return out
    today = dt.date.today()
    with f.open(encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            try:
                n, v = int(r["episode"]), float(r.get("youtube_views") or "")
                posted = dt.date.fromisoformat((r.get("posted") or "")[:10])
            except (ValueError, KeyError):
                continue
            if (today - posted).days >= MIN_AGE_DAYS:
                out[n] = v
    return out


def _kinds(c: dict) -> dict[int, dict]:
    """episode number -> {"series": ..., "era": ...}, falling back to the backlog idea it was written from."""
    backlog = {i.get("id"): i for i in paths.read_json(paths.SERIES / "backlog.json", []) or []}
    out = {}
    for e in c.get("episodes", []):
        idea = backlog.get(e.get("idea")) or {}
        out[int(e.get("number", 0))] = {"series": e.get("series") or idea.get("series"), "era": e.get("era") or era_of(idea) or era_of(e)}
    return out


def _only(views: dict[int, float], only: set[int] | None) -> dict[int, float]:
    """Just these episodes (2026-12-14: the made-up stories are judged only against each other, not the history ones)."""
    return views if only is None else {n: v for n, v in views.items() if n in only}


def weights(c: dict, only: set[int] | None = None) -> dict[tuple[str, str], float]:
    """{("series", "plans-went-wrong"): 1.4, ("era", "modern"): 0.8, ...}; empty while there is too little data."""
    views = _only(_views(), only)
    kinds = _kinds(c)
    rows = [(views[n], kinds.get(n, {})) for n in views]
    if len(rows) < MIN_EPISODES:
        return {}
    avg = sum(v for v, _ in rows) / len(rows) or 1.0
    out = {}
    for field in ("series", "era"):
        groups: dict[str, list[float]] = {}
        for v, k in rows:
            if k.get(field):
                groups.setdefault(k[field], []).append(v)
        for g, vs in groups.items():
            shrunk = (sum(vs) + PRIOR * avg) / (len(vs) + PRIOR)
            out[(field, g)] = max(0.5, min(2.0, shrunk / avg))
    return out


def rank(free: list[dict], c: dict, only: set[int] | None = None) -> list[dict]:
    """The backlog's free topics, best bet first. Keeps the backlog order when there is no data or on an explore turn."""
    # Strange true stories first, famous textbook events last (2026-12-08, YouTube Shorts research + the channel's own
    # numbers: Napoleon myth 1,615 views, Magna Carta 45, Columbus 129). Backlog ideas carry "pull": "strange" | "famous".
    pull = lambda idea: PULL.get(idea.get("pull"), 1.0)
    w = weights(c, only)
    if not w or len(c.get("episodes", [])) % EXPLORE == EXPLORE - 1:
        return [idea for _, idea in sorted(enumerate(free), key=lambda x: -(pull(x[1]) - 0.02 * x[0]))]

    def score(i_idea):
        i, idea = i_idea
        s = w.get(("series", idea.get("series")), 1.0) * w.get(("era", era_of(idea)), 1.0) * pull(idea)
        return -(s - 0.02 * i)                     # small nudge so the backlog's order still breaks ties
    return [idea for _, idea in sorted(enumerate(free), key=score)]


# a hit gets a follow-up (Joey 2026-11-29: "make a sequel to the winner")
HIT_TIMES = 2.0      # views at least this many times the average of the other episodes ...
HIT_MIN_VIEWS = 300  # ... and at least this many views, so one lucky small number is not a "hit"
SEQUEL_EVERY = 5     # at most one sequel in this many episodes


def winner(c: dict, only: set[int] | None = None) -> dict | None:
    """The posted episode that clearly beat the rest and has no sequel yet, or None.
    {"number", "title", "event", "series", "views", "times"}."""
    views = _only(_views(), only)
    eps = {int(e.get("number", 0)): e for e in c.get("episodes", [])}
    if len(views) < MIN_EPISODES:
        return None
    recent = [e.get("idea") or "" for e in sorted(eps.values(), key=lambda e: e.get("number", 0))[-(SEQUEL_EVERY - 1):]]
    if any(str(i).startswith("sequel-") for i in recent):
        return None
    done = {e.get("idea") for e in eps.values()}
    best = None
    for n, v in views.items():
        others = [x for m, x in views.items() if m != n]
        avg = sum(others) / len(others) if others else 0
        if n in eps and f"sequel-ep{n}" not in done and v >= HIT_MIN_VIEWS and avg > 0 and v >= HIT_TIMES * avg:
            if best is None or v > best["views"]:
                e = eps[n]
                best = {"number": n, "title": e.get("title"), "event": e.get("event"), "series": e.get("series"),
                        "views": int(v), "times": round(v / avg, 1)}
    return best


def summary(c: dict) -> str:
    w = weights(c)
    if not w:
        return "not enough view data yet (needs %d episodes at least %d days old)" % (MIN_EPISODES, MIN_AGE_DAYS)
    return ", ".join(f"{g} x{v:.2f}" for (_, g), v in sorted(w.items(), key=lambda x: -x[1]))
