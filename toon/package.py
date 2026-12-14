"""Everything that goes in a finished episode's folder, plus the series memory (continuity) update."""
from __future__ import annotations

import datetime as dt
import shutil
from pathlib import Path

import numpy as np
import skia

from . import paths, show
from .draw import INK, WHITE, font, text
from .render import draw_logo, save_png

BASE_TAGS = ["#history", "#historytok", "#animation", "#learnontiktok", "#shorts", "#tinyhistory"]
ERA_TAGS = {"ancient": "#ancienthistory", "medieval": "#medievalhistory", "early-modern": "#earlymodernhistory", "modern": "#modernhistory"}
# made-up weird stories (2026-12-14): no history tags; the show's own tag (#weirdlittlestories) goes first
FICTION_TAGS = ["#weirdstories", "#storytime", "#animation", "#shorts"]



def _ui_font() -> str:
    """Segoe UI Bold on Windows; the bundled Lilita One elsewhere (GitHub's Linux machines)."""
    import os
    w = r"C:\Windows\Fonts\segoeuib.ttf"
    return w if os.path.exists(w) else str(paths.ROOT / "assets" / "fonts" / "LilitaOne-Regular.ttf")


def youtube_title(s: dict) -> str:
    """The clickable title the writer made (curiosity, not the plain event name). No " | Tiny History" on the end since
    2026-11-29 (Joey: "do them all"): the Shorts feed shows only the first few words, so the show name only took space
    from the story. The channel name and #tinyhistory carry the brand."""
    return (s.get("yt_title") or s.get("title") or show.title_name()).strip()[:100]


def hashtags(s: dict) -> list[str]:
    """The episode's hashtags (before the part / on-this-day extras)."""
    fiction = show.episode_kind(s) == "fiction"
    era = None if fiction else ERA_TAGS.get(str(s.get("era") or "").lower())
    base = [show.tag()] + FICTION_TAGS if fiction else BASE_TAGS
    own = [t if t.startswith("#") else "#" + t for t in (s.get("hashtags") or [])]
    if fiction:                                                        # never a history or "true story" tag on a made-up story
        own = [t for t in own if not any(w in t.lower() for w in ("histor", "truestory", "realstory", "facts"))]
    return base + ([era] if era else []) + own[:5]


def srt_time(t: float) -> str:
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def make_srt(tl: dict) -> str:
    out, n = [], 1
    for ln in tl["lines"]:
        for ch in ln["chunks"]:
            out.append(f"{n}\n{srt_time(ch['t0'])} --> {srt_time(ch['t1'] + 0.1)}\n{ln['who'].upper()}: {ch['text']}\n")
            n += 1
    return "\n".join(out)


def make_cover(ep, path: Path, title: str) -> None:
    a = ep.cover_frame()
    surf = skia.Surface(a, colorType=skia.kBGRA_8888_ColorType)
    c = surf.getCanvas()
    p = skia.Paint()
    p.setShader(skia.GradientShader.MakeLinear([(0, 0), (0, 700)], [skia.Color(20, 18, 40, 200), skia.Color(20, 18, 40, 0)]))
    c.drawRect(skia.Rect.MakeWH(1080, 700), p)
    draw_logo(c, 500, 330, 0.9)
    f = font("impact.ttf", 96)
    w = f.measureText(title.upper())
    if w > 900:
        f = font("impact.ttf", 96 * 900 / w)
    text(c, title.upper(), 500, 520, f, WHITE, INK, 16)
    hook = (ep.script.get("hook") or "").strip().upper()
    if hook:
        hf = font("lilita", 84)
        if hf.measureText(hook) > 900:
            hf = font("lilita", 84 * 900 / hf.measureText(hook))
        text(c, hook, 500, 625, hf, (255, 222, 70), INK, 14)
    else:
        text(c, f"EPISODE {ep.n}", 500, 600, font("seguibl.ttf", 48), (255, 236, 120), INK, 10)
    save_png(a, path)


def deliver(ep) -> Path:
    s = ep.script
    tl = ep.tl()
    title = s.get("title", f"Episode {ep.n}")
    folder = getattr(ep, "outdir", None) or paths.OUTPUT / f"Ep {ep.n:03d} - {_safe(title)}"
    folder.mkdir(parents=True, exist_ok=True)
    fiction = show.episode_kind(s) == "fiction"
    video = folder / f"{show.title_name() if fiction else 'Tiny History'} Ep {ep.n:03d} - {_safe(title)}.mp4"
    shutil.copy2(ep.dir / "final.mp4", video)
    make_cover(ep, folder / "cover.png", title)
    (folder / "captions.srt").write_text(make_srt(tl), encoding="utf-8")
    tags = hashtags(s)
    if s.get("cliffhanger"):
        tags.append("#tobecontinued")
    if s.get("part") in (1, 2):
        tags.append(f"#part{s['part']}")
    if s.get("on_this_day"):
        tags.append("#onthisday")
    post_title = youtube_title(s)
    if s.get("part") in (1, 2) and "part" not in post_title.lower():
        post_title = youtube_title({**s, "yt_title": f"{(s.get('yt_title') or s.get('title') or '').strip()} (Part {s['part']})"})
    desc = (s.get("logline") or s.get("premise", "")).strip()
    ask = str(s.get("comment_question") or "").strip()
    if ask:                                                            # the first line people read: invite a comment
        desc = f"{ask} Tell me in the comments! {desc}"
    when = "" if fiction else ", ".join(x for x in (s.get("date"), s.get("place")) if x)
    desc += (f" ({when})" if when else "")
    from .writer import series_name
    if series_name(s.get("series")):
        desc += f" Series: {series_name(s.get('series'))}."
    desc += (" A made-up weird story. Follow for a new one every day." if fiction else " Follow for a new true story every day.")
    (folder / "post.txt").write_text(
        f"TITLE\n{post_title}\n\nDESCRIPTION\n{desc}\n\nHASHTAGS\n{' '.join(dict.fromkeys(tags))}\n", encoding="utf-8")
    (folder / "quality-report.md").write_text(report(ep, video), encoding="utf-8")
    try:
        phone_check(tl, folder / "phone-check.jpg", ep.dir / "final.mp4")
    except Exception as e:                                               # a picture for checking, never worth failing an episode
        paths.log("studio").warning("phone check picture failed: %s", e)
    (folder / "script.md").write_text(script_md(s, tl), encoding="utf-8")
    (folder / "shot-list.md").write_text(shot_list_md(s, tl), encoding="utf-8")
    (folder / "sources.md").write_text(sources_md(s), encoding="utf-8")
    opts = [youtube_title(s)] + [o.strip() for o in (s.get("title_options") or [])]
    why = f"\nChosen: {youtube_title(s)}\nWhy: {s['title_reason']}\n" if s.get("title_reason") else ""
    (folder / "titles.txt").write_text("\n".join(dict.fromkeys(opts)) + "\n" + why, encoding="utf-8")
    if not getattr(ep, "outdir", None):
        update_continuity(ep, s)
        try:
            from . import experiment
            experiment.record(ep)
        except Exception as e:                                           # bookkeeping only, never worth failing an episode
            paths.log("studio").warning("experiment log: %s", e)
        try:
            from . import lengthtest                                     # long vs short (2026-11-30)
            lengthtest.record(ep)
            lengthtest.write_md()
        except Exception as e:
            paths.log("studio").warning("length test log: %s", e)
    return video


def video_frame(video: Path, t: float, w: int, h: int):
    """One frame of the FINISHED video file (RGB array), so the phone check shows what viewers get. None if unreadable."""
    import subprocess
    if not video or not Path(video).exists():
        return None
    p = subprocess.run([str(x) for x in (paths.ffmpeg(), "-v", "error", "-ss", f"{max(0.0, t):.3f}", "-i", video, "-frames:v", "1",
                                         "-vf", f"scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-")],
                       capture_output=True, creationflags=paths.NO_WINDOW)
    if p.returncode != 0 or len(p.stdout or b"") != w * h * 3:
        return None
    return np.frombuffer(p.stdout, np.uint8).reshape(h, w, 3)


def phone_check(tl: dict, out: Path, video: Path | None = None) -> None:
    """Key moments at real phone size with the Shorts buttons and title area shaded, to check that captions, faces and the
    action stay clear of them: the first frame, 0.5 s, 1.5 s, the middle of every shot, and the last second. Frames come
    from the finished video file when there is one (2026-11-29), else they are drawn from the timeline."""
    from PIL import Image, ImageDraw, ImageFont
    from .render import render_frame
    times = [(0.0, "first frame"), (0.5, "0.5s"), (1.5, "1.5s")] + [((sh["t0"] + sh["t1"]) / 2, sh["id"]) for sh in tl["shots"]] + \
        [(tl["duration"] - 0.4, "end")]
    w, h = 324, 576
    cols = 6
    rows = (len(times) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * (w + 10) + 10, rows * (h + 40) + 10), (24, 24, 30))
    d = ImageDraw.Draw(sheet)
    try:
        fnt = ImageFont.truetype(_ui_font(), 18)
    except OSError:
        fnt = ImageFont.load_default()
    for i, (t, lab) in enumerate(times):
        fr = video_frame(video, t, w, h)
        if fr is not None:
            im = Image.fromarray(fr).convert("RGBA")
        else:
            a = render_frame(tl, max(0.0, t), w / 1080)
            im = Image.fromarray(a[..., [2, 1, 0]]).convert("RGBA")
        ui = Image.new("RGBA", im.size, (0, 0, 0, 0))
        u = ImageDraw.Draw(ui)
        u.rectangle([int(w * 0.86), int(h * 0.42), w, int(h * 0.86)], fill=(255, 40, 40, 70))     # like / comment / share column
        u.rectangle([0, int(h * 0.82), w, h], fill=(255, 40, 40, 70))                             # channel name and title
        im = Image.alpha_composite(im, ui).convert("RGB")
        x, y = 10 + (i % cols) * (w + 10), 10 + (i // cols) * (h + 40)
        sheet.paste(im, (x, y + 30))
        d.text((x + 4, y + 4), f"{t:.1f}s {lab}"[:30], fill=(255, 230, 120), font=fnt)
    sheet.save(out, quality=86)


def _mmss(t: float) -> str:
    return f"{int(t // 60)}:{t % 60:05.2f}"


def _framing(z: float | None) -> str:
    if z is None:
        return "auto"
    return "close-up" if z >= 1.7 else ("medium" if z >= 1.2 else "wide")


def script_md(s: dict, tl: dict) -> str:
    out = [f"# {s.get('title', '')}", ""]
    if s.get("question"):
        out += [f"**Central question:** {s['question']}", ""]
    if s.get("hooks"):
        out += ["## Five possible hooks", ""] + [f"{i + 1}. {h}" for i, h in enumerate(s["hooks"])]
        out += ["", f"**Chosen:** {s.get('hook_line') or ''}", f"Why: {s.get('hook_reason', '')}", ""]
    out += ["## Narration (as recorded, with timing)", ""]
    for ln in tl["lines"]:
        out.append(f"- `{_mmss(ln['t0'])}` {ln['text']}")
    out += ["", f"Length: {tl['duration']:.1f} s.", ""]
    return "\n".join(out) + "\n"


def shot_list_md(s: dict, tl: dict) -> str:
    out = [f"# Shot list: {s.get('title', '')}", "", "| # | Time | Shot | Framing | What we see | Narration |", "|---|---|---|---|---|---|"]
    by_id = {sh.get("id"): sh for sh in s.get("shots", [])}
    for i, sh in enumerate(tl["shots"]):
        src = by_id.get(sh["id"], {})
        zs = [k.get("zoom") for k in sh["cam"] if k.get("zoom")]
        fr = sorted({_framing(z) for z in zs}) or [_framing(None)]
        on = sh["cam"][0].get("on")
        if isinstance(on, list) and any(str(w).startswith("@") for w in on):
            fr.append("on " + ", ".join(str(w)[1:] for w in on if str(w).startswith("@")))
        said = " ".join(ln["text"] for ln in tl["lines"] if sh["t0"] <= ln["t0"] < sh["t1"])
        if sh.get("photo"):
            said += " [photo freeze]"
        out.append(f"| {i + 1} | {_mmss(sh['t0'])}–{_mmss(min(sh['t1'], tl['duration']))} | {sh['id']} | {', '.join(fr)} | "
                   f"{src.get('does', '').replace('|', '/')} | {said.replace('|', '/')} |")
    out += ["", f"Ending: {tl['duration'] - tl['end']['t0']:.1f} s hold on the last action with the logo (no closing card)."]
    return "\n".join(out) + "\n"


def sources_md(s: dict) -> str:
    if show.episode_kind(s) == "fiction":                              # 2026-12-14: made-up weird stories
        return "\n".join([f"# Story notes: {s.get('title', '')}", "",
                          "This is a made-up story (Joey 2026-12-14: they don't need to be true). No sources, no fact-check.",
                          "", "## Key details", ""] + [f"- {f}" for f in s.get("facts") or ["(none listed)"]]) + "\n"
    out = [f"# Sources and accuracy notes: {s.get('title', '')}", "", "## Documented facts used", ""]
    srcs = s.get("sources") or []
    for f in s.get("facts", []):
        out.append(f"- {f}")
    out += ["", "## Sources", ""]
    if srcs:
        for x in srcs:
            if isinstance(x, dict):
                out.append(f"- {x.get('claim', '')}: {x.get('source', '')}" + (f" <{x['url']}>" if x.get("url") else ""))
            else:
                out.append(f"- {x}")
    else:
        out.append("- (no sources were recorded for this episode)")
    out += ["", "## Reconstructed for the animation (not documented detail)", ""]
    out += [f"- {r}" for r in (s.get("reconstructed") or ["(none listed)"])]
    fc = s.get("_factcheck") or {}
    if fc.get("done"):
        out += ["", "## Automatic fact-check", "", f"Accurate as first written: {'yes' if fc.get('accurate') else 'no'}."]
        out += [f"- {p.get('claim')}: {p.get('issue')} -> {p.get('fix')}" for p in fc.get("problems", [])]
    return "\n".join(out) + "\n"


def report(ep, video: Path) -> str:
    st = ep.state
    s = ep.script
    v = st.get("verify", {})
    lines = [f"# Quality report: Episode {ep.n}, \"{s.get('title', '')}\"", "",
             f"Made {dt.datetime.now():%Y-%m-%d %H:%M}. Script by: {s.get('_writer', 'unknown')}.", "",
             "## Checks on the finished file", ""]
    for k, ok in (v.get("checks") or {}).items():
        lines.append(f"- {'PASS' if ok else 'FAIL'}: {k}")
    lines += ["", f"Length {v.get('duration')} s. Loudness {v.get('loudness_lufs')} LUFS, true peak {v.get('true_peak_dbfs')} dBFS.", ""]
    lv = st.get("levels", {})
    if lv:
        lines.append(f"Mix: dialogue {lv.get('dialogue_db')} dB, music under speech {lv.get('music_under_speech_db')} dB, "
                     f"music on its own {lv.get('music_alone_db')} dB (music is lowered automatically while anyone talks).")
    sp = v.get("speech", {})
    lines += ["", "## Dialogue heard by speech recognition", ""]
    if sp.get("done"):
        lines.append(f"Method: {sp.get('method')}. Average match between script and what was heard: {sp.get('average_match')}")
        for p in sp.get("lines", []):
            lines.append(f"- line {p['line']} {p['who']}: match {p['match']}, heard \"{p['heard']}\"")
    else:
        lines.append(f"Speech recognition NOT done: {sp.get('reason', 'unknown')}. Instead: {sp.get('method', 'nothing')}.")
        for p in sp.get("levels", []):
            lines.append(f"- line {p['line']} {p['who']}: {p['level_db']} dB")
    tk = paths.read_json(ep.dir / "audio" / "takes.json", []) or []
    if tk:                                                       # the listen-back before rendering (2026-11-30)
        lines += ["", "## Voice takes (checked before rendering)", "",
                  "Each section was heard back by speech recognition; sections under 0.9 got up to 2 retakes, the best kept. "
                  "Names listed were heard differently (check by ear; redo with `python -m toon redo-line <ep> <line>`)."]
        for p in tk:
            extra = (f", take {p['take'] + 1}" if p.get("take") else "") + (f", names to check: {'; '.join(p['names'])}" if p.get("names") else "")
            lines.append(f"- line {p['line']}: match {p['match']}{extra}")
    lines += ["", "## Storytelling checklist (the finished video)", ""] + storytelling_md(ep)
    lines += ["", "## Review and repairs", ""]
    for r in st.get("reviews", []):
        vis = (f"visual review done, score {r.get('vision_score')}/10" if r.get("vision_done")
               else f"visual review NOT done ({r.get('vision_reason') or 'not run this round'})")
        lines.append(f"- round {r['round'] + 1}: {len(r['issues'])} issue(s); {vis}")
        for i in r["issues"][:12]:
            lines.append(f"  - [{i.get('source', 'technical check')}] {i.get('kind')}: {i.get('detail')} -> {i.get('fix', 'none')}")
    if st.get("repairs"):
        lines += ["", "Repairs made:"] + [f"- {x}" for x in st["repairs"]]
    else:
        lines += ["", "No repairs were needed."]
    if st.get("manual_review"):
        lines += ["", "## Visual review by Claude during setup", "", st["manual_review"]]
    lines += ["", "## Facts in this episode", ""] + [f"- {f}" for f in s.get("facts", [])]
    fc = s.get("_factcheck") or {}
    lines += ["", "## Fact-check", ""]
    if fc.get("done"):
        lines.append(f"Checked by a separate {fc.get('provider', 'Claude')} call with web search. Accurate as first written: {'yes' if fc.get('accurate') else 'no'}."
                     + (" The problems below were sent back and corrected." if fc.get("corrected") else ""))
        for pr in fc.get("problems", []):
            lines.append(f"- {pr.get('claim')}: {pr.get('issue')} -> {pr.get('fix')}")
        if fc.get("notes"):
            lines.append(f"Notes: {fc['notes']}")
    elif s.get("reserve") or "setup" in str(s.get("_writer", "")):
        lines.append("Written and checked against well-documented sources during setup (no automatic fact-check call).")
    else:
        lines.append(f"NOT done: {fc.get('reason', 'unknown')}")
    lines += ["", "## Notes", "",
              "- All judgments above are internal checks, not audience data. Audience numbers appear here only after a feedback file is added "
              "(see feedback/README.md)."]
    if s.get("_notes"):
        lines.append(f"- Writer's note: {s['_notes']}")
    return "\n".join(lines) + "\n"


def storytelling_md(ep) -> list[str]:
    """The seven questions from Joey's 2026-11-29 brief as the reviewer answered them, plus the measured checks."""
    from .review import CHECKLIST
    st, s = ep.state, ep.script
    out = []
    revs = [r for r in st.get("reviews", []) if r.get("checklist")]
    cl = revs[-1]["checklist"] if revs else None
    if cl:
        for k, q in CHECKLIST.items():
            v = cl.get(k) or {}
            out.append(f"- {'YES' if v.get('pass') else 'NO '} {q} {v.get('note', '')}".rstrip())
    else:
        out.append("- The visual reviewer did not answer the checklist this time (see the review section); measured checks below.")
    measured = {"slow_open": "first second shows action", "no_action": "every line is performed", "too_small": "subject big enough",
                "caption_on_face": "captions clear of faces", "caption_long": "captions 2-4 words", "same_framing": "shot sizes mixed",
                "no_closeup": "has a close-up or object shot", "long_shot": "shots change with the story"}
    last = (st.get("reviews") or [{}])[-1].get("issues", [])
    for kind, name in measured.items():
        n = sum(1 for i in last if i.get("kind") == kind)
        out.append(f"- measured: {name}: {'ok' if not n else f'{n} problem(s) left'}")
    mo = st.get("opening_motion")
    if mo is not None:
        out.append(f"- measured on the finished file: movement in the first second = {mo} (0.6 or more counts as moving)")
    if st.get("cutoffs") is not None:
        cf = st["cutoffs"]
        left = [c for c in cf if c["after"]]
        out.append(f"- {'PASS' if not left else 'WARN'}: cut-off check (people, hands and props vs the frame edge): "
                   f"{len(cf)} shot(s) re-framed" + ("" if not left else "; still cut: " + "; ".join(
                       f"shot {c['shot'] + 1}: {', '.join(c['left'][:3])}" for c in left)))
    if st.get("captions_moved"):
        out.append(f"- captions moved clear of faces or action on {len(st['captions_moved'])} line(s)")
    if st.get("restaged"):
        out.append("- re-staged after the video review: " + "; ".join(st["restaged"]["notes"][:5]))
    if s.get("_craft_open"):
        out += ["- script points the writer did not fix:"] + [f"  - {x}" for x in s["_craft_open"]]
    if s.get("story"):
        st_ = s["story"]
        out.append("- story: " + " -> ".join(f"{k}: {st_[k]}" for k in ("want", "problem", "attempt", "turn", "second_complication", "result")
                                             if st_.get(k)))
    if s.get("payoff"):
        out.append(f"- payoff: {s['payoff']}")
    return out


def update_continuity(ep, s: dict) -> None:
    f = paths.SERIES / "continuity.json"
    c = paths.read_json(f, None) or {"episodes": [], "open_threads": [], "jokes": {}, "day": 412}
    c["episodes"] = [e for e in c["episodes"] if e.get("number") != ep.n]
    c["episodes"].append({"number": ep.n, "title": s.get("title"), "event": s.get("event"), "date": s.get("date"), "place": s.get("place"),
                          "day": s.get("day"), "premise": s.get("premise"),
                          "summary": s.get("summary") or s.get("premise"), "logline": s.get("logline", ""), "series": s.get("series"),
                          "idea": s.get("idea"), "reserve": s.get("reserve"), "jokes": s.get("jokes") or [],
                          "era": s.get("era"), "part": s.get("part") or 0, "next_part": s.get("next_part") or "",
                          "kind": show.episode_kind(s),
                          "threads_opened": s.get("threads_opened") or [], "threads_closed": s.get("threads_closed") or []})
    c["episodes"].sort(key=lambda e: e["number"])
    # everything below is recomputed from the episode list, so making an episode twice never double-counts
    open_: list = []
    jokes: dict = {}
    for e in c["episodes"]:
        open_ = [t for t in open_ if t not in set(e.get("threads_closed") or [])]
        open_ += [t for t in e.get("threads_opened") or [] if t not in open_]
        for j in e.get("jokes") or []:
            jokes[j] = jokes.get(j, 0) + 1
    c["open_threads"], c["jokes"] = open_, jokes
    c["day"] = 0
    paths.write_json(f, c)


def _safe(s: str) -> str:
    return "".join(ch for ch in s if ch.isalnum() or ch in " -'!,.").strip()[:60] or "Episode"
