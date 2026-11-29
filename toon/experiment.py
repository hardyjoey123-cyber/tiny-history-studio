"""The storytelling experiment (Joey's brief, 2026-11-29): for the next five normally scheduled Shorts, write down which
improvements each one used, and compare how they do at the SAME AGE after posting.

Honest limits, on purpose:
- Buffer (the only analytics this studio can read on its own) gives views, likes and comments. It does NOT give
  "stayed to watch", average percentage viewed or subscribers gained. Those columns stay empty until the numbers are
  copied from YouTube Studio into feedback/youtube-studio.csv (episode,age_hours,stayed_to_watch_pct,avg_pct_viewed,subs_gained).
- Nothing is estimated or invented. Views alone never prove which change worked (five videos, many changes at once).

Files (in feedback/, which the cloud commits back after every shift):
  experiment.json  the record      experiment.md  the readable table (python -m toon experiment rewrites it)
"""
from __future__ import annotations

import csv
import datetime as dt

from . import paths

FILE = paths.FEEDBACK / "experiment.json"
STUDIO_CSV = paths.FEEDBACK / "youtube-studio.csv"
SIZE = 5
AGES = (24, 48, 168)                 # hours after posting at which the numbers are kept
WINDOW = 18                          # a reading up to this many hours after the mark still counts for that mark

IMPROVEMENTS = {
    "open_with_action": "1 opens on action (no cards or logos; date in a small label)",
    "five_hooks": "2 five hooks written, strongest true one is line 1",
    "story_arc": "3 want / problem / try / turn / result",
    "second_complication": "3b a second complication",
    "performed_actions": "4 every line physically performed",
    "framing_mix": "5 mixed shot sizes incl. a close-up or object shot",
    "short_captions": "6 2-4 word captions, key words highlighted, placed clear of faces",
    "three_titles": "7 three titles, strongest chosen",
    "payoff": "8 ending pays off the opening",
    "series": "9 part of a named series",
    "sources_checked": "10 reliable sources + fact-check, staged details listed",
    "video_review": "11 finished video passed the 7-question review",
    # added 2026-11-29 (Joey asked, from a video on viral animated Shorts)
    "minute_long": "12 61 seconds or longer",
    "rehooks": "13 a re-hook about every 10 seconds",
    "comic_beat": "14 one light comic moment",
}


def load() -> dict:
    return paths.read_json(FILE, None) or {"started": dt.date.today().isoformat(), "size": SIZE, "episodes": {},
                                           "note": "Episodes made after the 2026-11-29 storytelling changes; earlier ones are the baseline."}


def used(ep) -> dict:
    """Which improvements this finished episode really has (measured from its script, review and timeline)."""
    s, st = ep.script, ep.state
    tl = ep.tl()
    story = s.get("story") or {}
    issues = (st.get("reviews") or [{}])[-1].get("issues", [])
    kinds = {i.get("kind") for i in issues}
    cl = next((r["checklist"] for r in reversed(st.get("reviews", [])) if r.get("checklist")), None)
    first = tl["shots"][0]
    return {
        "open_with_action": not first.get("screen") and "slow_open" not in kinds and (st.get("opening_motion") or 0) >= 0.6,
        "five_hooks": len(s.get("hooks") or []) >= 5,
        "story_arc": all(str(story.get(k, "")).strip() for k in ("want", "problem", "attempt", "turn", "result")),
        "second_complication": bool(str(story.get("second_complication", "")).strip()),
        "performed_actions": "no_action" not in kinds,
        "framing_mix": not ({"same_framing", "no_closeup"} & kinds),
        "short_captions": not ({"caption_long", "caption_on_face"} & kinds),
        "three_titles": len(s.get("title_options") or []) == 3 and s.get("yt_title") in (s.get("title_options") or []),
        "payoff": bool(s.get("payoff")) and (cl is None or (cl.get("ending_payoff") or {}).get("pass") is not False),
        "series": s.get("series") not in (None, "", "standalone"),
        "sources_checked": len(s.get("sources") or []) >= 2 and bool((s.get("_factcheck") or {}).get("done")),
        "video_review": bool(cl) and all((v or {}).get("pass") for v in cl.values()),
        "minute_long": float(tl.get("duration") or 0) >= 61,
        "rehooks": bool(s.get("rehooks")) and not any("re-hook" in str(x) for x in s.get("_craft_open") or []),
        "comic_beat": bool(str(s.get("comic_beat") or "").strip()),
    }


def record(ep) -> None:
    """Called when a normal episode is delivered. Only the first five after the start are part of the experiment."""
    d = load()
    key = str(ep.n)
    if key not in d["episodes"] and len(d["episodes"]) >= d.get("size", SIZE):
        return
    s = ep.script
    d["episodes"][key] = {"title": s.get("yt_title") or s.get("title"), "series": s.get("series"),
                          "made": dt.datetime.now().isoformat(timespec="minutes"), "used": used(ep),
                          "review_score": (ep.state.get("vision") or {}).get("score"), "restaged": bool(ep.state.get("restaged"))}
    paths.write_json(FILE, d)
    write_md(d)


def snapshot(n: str, v: dict, now: dt.datetime) -> bool:
    """Keep this posted episode's numbers at 24 h, 48 h and 7 days after posting (the first reading inside each window).
    Called by the publisher right after it refreshes an episode's stats. Returns True if something was kept."""
    at, stats = v.get("at"), v.get("stats") or {}
    if not at or not stats:
        return False
    try:
        age = (now - dt.datetime.fromisoformat(at)).total_seconds() / 3600
    except ValueError:
        return False
    snaps = v.setdefault("snapshots", {})
    kept = False
    for mark in AGES:
        if str(mark) not in snaps and mark <= age <= mark + WINDOW:
            snaps[str(mark)] = {"age_hours": round(age, 1), "views": stats.get("views"), "likes": stats.get("likes"),
                                "comments": stats.get("comments")}
            kept = True
    return kept


def studio_numbers() -> dict:
    """Retention numbers copied from YouTube Studio by hand (or by a helper reading YouTube Studio), if any."""
    out: dict = {}
    if not STUDIO_CSV.exists():
        return out
    with STUDIO_CSV.open(encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            if (r.get("episode") or "").strip():
                out.setdefault(r["episode"].strip(), {})[str(r.get("age_hours", "")).strip()] = r
    return out


def write_md(d: dict | None = None) -> str:
    from . import publish
    d = d or load()
    posts = publish.load()
    yt = studio_numbers()
    eps = sorted(d["episodes"], key=int)
    base = [n for n in sorted(posts, key=int) if int(n) < min((int(e) for e in eps), default=10 ** 6)]
    out = ["# Storytelling experiment (started " + d.get("started", "") + ")", "",
           "The next five normally scheduled Shorts after the 2026-11-29 changes. Earlier episodes are the baseline.",
           "Views, likes and comments come from Buffer at the same age after posting. Stayed-to-watch, average percentage viewed",
           "and subscribers gained are NOT available through Buffer: they stay blank until copied from YouTube Studio into",
           "`feedback/youtube-studio.csv`. Five videos with many changes at once cannot prove which change worked.", "",
           "## Improvements used", "", "| Ep | Title | " + " | ".join(k.split()[0] for k in IMPROVEMENTS.values()) + " |",
           "|---|---|" + "---|" * len(IMPROVEMENTS)]
    for n in eps:
        e = d["episodes"][n]
        out.append(f"| {n} | {e.get('title', '')} | " + " | ".join("yes" if e["used"].get(k) else "-" for k in IMPROVEMENTS) + " |")
    out += ["", "Key: " + "; ".join(IMPROVEMENTS.values()), "", "## Numbers at the same age", "",
            "| Ep | Group | Age | Views | Likes | Comments | Stayed to watch | Avg % viewed | Subs gained |", "|---|---|---|---|---|---|---|---|---|"]
    for n in base + eps:
        v = posts.get(n) or {}
        group = "new" if n in eps else "baseline"
        snaps = v.get("snapshots") or {}
        if not snaps:
            out.append(f"| {n} | {group} | - | no same-age reading yet | | | | | |")
        for mark in (str(a) for a in AGES):
            sn = snaps.get(mark)
            if not sn:
                continue
            r = (yt.get(n) or {}).get(mark) or {}
            out.append(f"| {n} | {group} | {mark} h (read at {sn['age_hours']} h) | {sn.get('views')} | {sn.get('likes')} | "
                       f"{sn.get('comments')} | {r.get('stayed_to_watch_pct') or 'n/a'} | {r.get('avg_pct_viewed') or 'n/a'} | "
                       f"{r.get('subs_gained') or 'n/a'} |")
    text = "\n".join(out) + "\n"
    paths.FEEDBACK.mkdir(parents=True, exist_ok=True)
    (paths.FEEDBACK / "experiment.md").write_text(text, encoding="utf-8")
    return text
