"""Everything that goes in a finished episode's folder, plus the series memory (continuity) update."""
from __future__ import annotations

import datetime as dt
import shutil
from pathlib import Path

import numpy as np
import skia

from . import paths
from .draw import INK, WHITE, font, text
from .render import draw_logo, save_png

BASE_TAGS = ["#history", "#historytok", "#animation", "#learnontiktok", "#shorts", "#tinyhistory"]
ERA_TAGS = {"ancient": "#ancienthistory", "medieval": "#medievalhistory", "early-modern": "#earlymodernhistory", "modern": "#modernhistory"}



def _ui_font() -> str:
    """Segoe UI Bold on Windows; the bundled Lilita One elsewhere (GitHub's Linux machines)."""
    import os
    w = r"C:\Windows\Fonts\segoeuib.ttf"
    return w if os.path.exists(w) else str(paths.ROOT / "assets" / "fonts" / "LilitaOne-Regular.ttf")


def youtube_title(s: dict) -> str:
    """The clickable title the writer made (curiosity, not the plain event name), with the show name when it fits."""
    base = (s.get("yt_title") or s.get("title") or "Tiny History").strip()
    return f"{base} | Tiny History" if len(base) <= 70 - len(" | Tiny History") else base[:100]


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
    video = folder / f"Tiny History Ep {ep.n:03d} - {_safe(title)}.mp4"
    shutil.copy2(ep.dir / "final.mp4", video)
    make_cover(ep, folder / "cover.png", title)
    (folder / "captions.srt").write_text(make_srt(tl), encoding="utf-8")
    era = ERA_TAGS.get(str(s.get("era") or "").lower())
    tags = BASE_TAGS + ([era] if era else []) + [t if t.startswith("#") else "#" + t for t in (s.get("hashtags") or [])][:5]
    if s.get("cliffhanger"):
        tags.append("#tobecontinued")
    post_title = youtube_title(s)
    desc = (s.get("logline") or s.get("premise", "")).strip()
    when = ", ".join(x for x in (s.get("date"), s.get("place")) if x)
    desc += (f" ({when})" if when else "") + " Follow for a new true story every day."
    (folder / "post.txt").write_text(
        f"TITLE\n{post_title}\n\nDESCRIPTION\n{desc}\n\nHASHTAGS\n{' '.join(dict.fromkeys(tags))}\n", encoding="utf-8")
    (folder / "quality-report.md").write_text(report(ep, video), encoding="utf-8")
    try:
        phone_check(tl, folder / "phone-check.jpg")
    except Exception as e:                                               # a picture for checking, never worth failing an episode
        paths.log("studio").warning("phone check picture failed: %s", e)
    (folder / "script.md").write_text(script_md(s, tl), encoding="utf-8")
    (folder / "shot-list.md").write_text(shot_list_md(s, tl), encoding="utf-8")
    (folder / "sources.md").write_text(sources_md(s), encoding="utf-8")
    opts = [youtube_title(s)] + [f"{o} | Tiny History" if len(o) <= 55 else o for o in (s.get("title_options") or [])]
    (folder / "titles.txt").write_text("\n".join(dict.fromkeys(opts)) + "\n", encoding="utf-8")
    if not getattr(ep, "outdir", None):
        update_continuity(ep, s)
    return video


def phone_check(tl: dict, out: Path) -> None:
    """Key moments at real phone size with the Shorts buttons and title area shaded, to check that captions, faces and the
    action stay clear of them: 0.5 s, 1.5 s, the middle of every shot, and the last second."""
    from PIL import Image, ImageDraw, ImageFont
    from .render import render_frame
    times = [(0.5, "0.5s"), (1.5, "1.5s")] + [((sh["t0"] + sh["t1"]) / 2, sh["id"]) for sh in tl["shots"]] + [(tl["duration"] - 0.4, "end")]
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


def update_continuity(ep, s: dict) -> None:
    f = paths.SERIES / "continuity.json"
    c = paths.read_json(f, None) or {"episodes": [], "open_threads": [], "jokes": {}, "day": 412}
    c["episodes"] = [e for e in c["episodes"] if e.get("number") != ep.n]
    c["episodes"].append({"number": ep.n, "title": s.get("title"), "event": s.get("event"), "date": s.get("date"), "place": s.get("place"),
                          "day": s.get("day"), "premise": s.get("premise"),
                          "summary": s.get("summary") or s.get("premise"), "logline": s.get("logline", ""),
                          "idea": s.get("idea"), "reserve": s.get("reserve"), "jokes": s.get("jokes") or [],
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
