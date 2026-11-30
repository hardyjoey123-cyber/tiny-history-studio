"""Long vs short test (Joey, 2026-11-30: "I want them long but maybe a few can be short till we can see what one does better").

Most episodes are LONG (61-72 s); every `[writer] short_every`-th episode number is SHORT (30-45 s). This file keeps which
was which (feedback/length-test.json, written when an episode is packaged) and compares them in feedback/length-test.md
from the real numbers the studio already collects: Buffer views (feedback/youtube.csv) and, once YouTube Analytics is
connected, average % viewed and seconds watched (feedback/youtube-studio.csv).

Honest limits: only episodes at least MIN_AGE_DAYS old are compared (newer ones have not had their chance yet), views
depend on the topic too, and a handful of videos proves little. The table says how many videos each average is from.
"""
from __future__ import annotations

import csv
import datetime as dt

from . import paths

FILE = paths.FEEDBACK / "length-test.json"
MD = paths.FEEDBACK / "length-test.md"
MIN_AGE_DAYS = 2
TARGET = {"long": "61-72 s", "short": "30-45 s"}


def mode_for(number: int, cfg: dict | None = None) -> str:
    """'short' for every short_every-th episode number (0 = never), otherwise 'long'."""
    every = int(((cfg or paths.config()).get("writer") or {}).get("short_every", 4) or 0)
    return "short" if every > 0 and number % every == 0 else "long"


def record(ep) -> None:
    d = paths.read_json(FILE, {}) or {}
    d[str(ep.n)] = {"length": ep.script.get("length", "long"), "seconds": round(float(ep.tl().get("duration") or 0), 1),
                    "title": ep.script.get("yt_title") or ep.script.get("title", "")}
    paths.write_json(FILE, d)


def _rows(path, key="episode") -> dict:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as fh:
        out = {}
        for r in csv.DictReader(fh):
            out.setdefault(str(r.get(key, "")).strip(), []).append(r)
        return out


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def table(today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    rec = paths.read_json(FILE, {}) or {}
    views = _rows(paths.FEEDBACK / "youtube.csv")
    studio = _rows(paths.FEEDBACK / "youtube-studio.csv")
    out = {"long": [], "short": []}
    for n, e in rec.items():
        v = (views.get(n) or [{}])[-1]
        posted = v.get("posted")
        try:
            age = (today - dt.date.fromisoformat(posted)).days if posted else None
        except ValueError:
            age = None
        st = sorted(studio.get(n) or [], key=lambda r: _num(r.get("age_hours")) or 0)
        last = st[-1] if st else {}
        out.setdefault(e.get("length", "long"), []).append({
            "episode": int(n), "title": e.get("title", ""), "seconds": e.get("seconds"), "age_days": age,
            "views": _num(v.get("youtube_views")), "avg_pct_viewed": _num(last.get("avg_pct_viewed")),
            "avg_seconds": _num(last.get("avg_view_seconds"))})
    return out


def write_md(today: dt.date | None = None) -> str:
    t = table(today)
    lines = ["# Long vs short test", "",
             "Joey, 2026-11-30: most episodes long (61-72 s), every 4th short (30-45 s), to see which does better. "
             f"Averages use only episodes at least {MIN_AGE_DAYS} days old. Rewritten automatically.", "",
             "| Length | Videos compared | Average views | Average % viewed | Average seconds watched |", "|---|---|---|---|---|"]
    for k in ("long", "short"):
        old = [r for r in t.get(k, []) if r["age_days"] is not None and r["age_days"] >= MIN_AGE_DAYS and r["views"] is not None]

        def avg(f):
            xs = [r[f] for r in old if r[f] is not None]
            return f"{sum(xs) / len(xs):,.0f}" if xs else "-"
        lines.append(f"| {k} ({TARGET[k]}) | {len(old)} | {avg('views')} | {avg('avg_pct_viewed')} | {avg('avg_seconds')} |")
    lines += ["", "| Ep | Length | Seconds | Days posted | Views | % viewed | Title |", "|---|---|---|---|---|---|---|"]
    for k in ("long", "short"):
        for r in sorted(t.get(k, []), key=lambda r: r["episode"]):
            f = lambda x: "-" if x is None else (f"{x:,.0f}" if isinstance(x, float) else str(x))
            lines.append(f"| {r['episode']} | {k} | {f(r['seconds'])} | {f(r['age_days'])} | {f(r['views'])} | "
                         f"{f(r['avg_pct_viewed'])} | {r['title']} |")
    n_short = len([r for r in t.get("short", []) if (r["age_days"] or 0) >= MIN_AGE_DAYS])
    lines += ["", "Not enough to decide yet: wait for at least 4 short and 8 long episodes." if n_short < 4 else
              "Enough to compare roughly. Topic matters too, so look at % viewed as well as views before deciding."]
    text = "\n".join(lines) + "\n"
    MD.write_text(text, encoding="utf-8")
    return text
