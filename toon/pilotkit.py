"""Pilot kit (2026-11-30, Joey's pilot brief: "one verified question, title + first line + first action promise the same
story, two takes of the opening and the reveal, check the audio, two openings, a first-second strip").

Used by pilots/make_pilot.py; nothing here posts anything. Pieces:
- record_takes   the opening and reveal lines read two ways (conversational / lightly surprised), each scored by speech
                 recognition and the audio check; the better one is used for the episode (both kept as WAVs to compare by ear)
- audio_check    awkward pauses inside a line, long silences between lines, clipped starts/ends, repeated words,
                 and names or numbers the recogniser could not hear
- first_second_strip  6 phone-size frames from 0.0 to 1.0 s of a finished video, Shorts buttons and title area shaded
- reveals_md     the reveal and re-hook lines with their time in the finished video
- same_age       compares two groups of Shorts at the same age on "stayed to watch" and "average percentage viewed"
"""
from __future__ import annotations

import copy
import difflib
import re
from pathlib import Path

import numpy as np

from . import paths

# the two readings of the opening and the reveal; the tone names are voice.TONES / voice.CB_TONES
VARIANTS = {"conversational": {"opening": "warm", "reveal": "warm"},
            "surprised": {"opening": "hook", "reveal": "reveal"}}
PUNCT_END = re.compile(r"[,.;:!?…-]$")
INLINE_GAP = 0.6         # a pause this long inside a line where the script has no punctuation sounds broken
ANY_GAP = 1.2            # a pause this long inside a line is always too long
LINE_GAP = 1.4           # silence between two lines (beyond the pauses the script asks for)


# ---------------------------------------------------------------- audio check
SAME_WORD = {"meters": "metres", "meter": "metre", "m": "metres", "centimeters": "centimetres", "centimeter": "centimetre",
             "cm": "centimetres", "kilometers": "kilometres", "km": "kilometres", "kg": "kilos", "kilograms": "kilos"}


def _comparable(text: str) -> list[str]:
    """Words as the script and the recogniser can both write them ("5.5" = "five and a half", "cm" = "centimetres")."""
    from .voice import _comparable as comp, _tokens
    text = re.sub(r"(\d+)\s*\.5\b", r"\1 and a half", text)
    return [SAME_WORD.get(t, t) for t in comp(_tokens(text))]


def _heard_text(words: list) -> str:
    return " ".join(w[2] for w in words)


def pause_problems(text: str, words: list) -> list[str]:
    """Pauses inside one recorded line: [[start, end, word], ...] as heard."""
    out = []
    for (a0, a1, w), (b0, _, w2) in zip(words, words[1:]):
        gap = b0 - a1
        if gap >= ANY_GAP or (gap >= INLINE_GAP and not PUNCT_END.search(w.strip())):
            out.append(f"{gap:.1f} s pause between '{w.strip()}' and '{w2.strip()}'")
    return out


def repeat_problems(text: str, words: list) -> list[str]:
    """A word said twice in a row that the script does not repeat (Chatterbox sometimes stutters a word)."""
    heard = _comparable(_heard_text(words))
    mine = _comparable(text)
    pairs = {(a, b) for a, b in zip(mine, mine[1:])}
    return [f"'{a}' said twice" for a, b in zip(heard, heard[1:]) if a == b and (a, b) not in pairs]


def missing_problems(text: str, words: list) -> list[str]:
    """Script words the recogniser did not hear: names and numbers first (the ones viewers must catch)."""
    heard = _comparable(_heard_text(words))
    if not heard:
        return []
    mine = _comparable(text)
    out = []
    sm = difflib.SequenceMatcher(None, mine, heard, autojunk=False)
    names = {t.lower() for t in re.findall(r"\b[A-Z][a-z]+\b", text)[1:]}
    for op, i0, i1, j0, j1 in sm.get_opcodes():
        if op in ("delete", "replace"):
            for t in mine[i0:i1]:
                kind = "number" if t in NUMBER_WORDS or t.isdigit() else ("name" if t in names else "word")
                got = " ".join(heard[j0:j1]) if op == "replace" else "nothing"
                out.append(f"unclear {kind} '{t}' (heard {got})")
    return out


NUMBER_WORDS = {"zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
                "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty", "thirty", "forty",
                "fifty", "sixty", "seventy", "eighty", "ninety", "hundred", "thousand", "million", "half"}


def clip_problems(x: np.ndarray, sr: int) -> list[str]:
    """A line that starts or ends in the middle of a sound was cut too tight."""
    if x.ndim > 1:
        x = x.mean(axis=1)
    if len(x) < sr * 0.2:
        return ["recording is shorter than 0.2 s"]
    win = int(sr * 0.02)
    frames = np.sqrt(np.mean(x[: len(x) // win * win].reshape(-1, win) ** 2, axis=1))
    speech = float(np.percentile(frames, 90)) or 1e-9
    out = []
    head, tail = float(np.sqrt(np.mean(x[: int(sr * 0.012)] ** 2))), float(np.sqrt(np.mean(x[-int(sr * 0.02):] ** 2)))
    if head > 0.3 * speech:
        out.append("starts mid-sound (first word may be clipped)")
    if tail > 0.3 * speech:
        out.append("ends mid-sound (last word may be clipped)")
    return out


def audio_check(workdir: Path, tl: dict | None = None, script: dict | None = None) -> list[dict]:
    """Every narration line of a recorded episode: [{"line", "text", "problems": [...]}]. With the timeline, silences
    between lines longer than the script asked for are listed too."""
    import soundfile as sf
    workdir = Path(workdir)
    res = paths.read_json(workdir / "audio" / "lines.json", []) or []
    out = []
    for i, r in enumerate(res):
        words = r.get("words") or []
        probs = pause_problems(r["text"], words) + repeat_problems(r["text"], words) + missing_problems(r["text"], words)
        wav = workdir / "audio" / r["wav"]
        if wav.exists():
            x, sr = sf.read(str(wav), dtype="float32")
            probs += clip_problems(x, sr)
        out.append({"line": i + 1, "text": r["text"], "problems": probs})
    if tl:
        asked = {}
        if script:
            from .voice import plan
            for i, ln in enumerate(plan(script)):
                asked[i] = ln["pause_before"]
        lines = tl["lines"]
        for k in range(1, len(lines)):
            gap = lines[k]["t0"] - lines[k - 1]["t1"]
            if gap > LINE_GAP + asked.get(k, 0.0):
                if k < len(out):
                    out[k]["problems"].append(f"{gap:.1f} s of silence before this line")
    return out


def audio_check_md(rows: list[dict]) -> str:
    bad = [r for r in rows if r["problems"]]
    out = ["# Audio check", "",
           "Each recorded line heard back by speech recognition (Whisper, on this PC) and measured: pauses inside a line "
           f"(over {INLINE_GAP} s without punctuation, or over {ANY_GAP} s), silence between lines (over {LINE_GAP} s more "
           "than the script asks), clipped starts/ends, repeated words, and names/numbers that were not heard. The "
           "recogniser also mishears some words, so these are things to listen to, not verdicts.", ""]
    if not bad:
        out.append("**No problems found on any line.**")
    for r in rows:
        mark = "CHECK" if r["problems"] else "ok"
        out.append(f"- line {r['line']} ({mark}): {r['text']}" + "".join(f"\n  - {p}" for p in r["problems"]))
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- two takes of the opening and the reveal
def take_lines(script: dict) -> dict[str, list[int]]:
    """{"opening": [line numbers], "reveal": [...]} (1-based) from script["takes"], else line 1-2 and the first reveal line."""
    t = script.get("takes") or {}
    lines = [b for sh in script["shots"] for b in sh["beats"] if b.get("type") == "line"]
    rev = t.get("reveal") or [next((i + 1 for i, b in enumerate(lines) if b.get("tone") == "reveal"), 1)]
    return {"opening": list(t.get("opening") or [1, 2]), "reveal": list(rev)}


def _pitch_range(x: np.ndarray, sr: int) -> float:
    hop, win = int(sr * 0.02), int(sr * 0.04)
    f0 = []
    for a in range(0, len(x) - win, hop):
        f = x[a:a + win] * np.hanning(win)
        if np.sqrt(np.mean(f ** 2)) < 0.02:
            continue
        ac = np.correlate(f, f, "full")[win - 1:]
        lo, hi = int(sr / 300), int(sr / 70)
        k = lo + int(np.argmax(ac[lo:hi]))
        if ac[k] > 0.35 * ac[0]:
            f0.append(sr / k)
    if len(f0) < 10:
        return 0.0
    return float(12 * np.log2(np.percentile(f0, 95) / np.percentile(f0, 5)))


def variant_script(script: dict, part: str, nums: list[int], variant: str) -> dict:
    """A small script with only those lines, read in that variant's tone (stress, pauses and flow kept)."""
    lines = [b for sh in script["shots"] for b in sh["beats"] if b.get("type") == "line"]
    s = copy.deepcopy(script)
    beats = []
    for k, n in enumerate(nums):
        b = copy.deepcopy(lines[n - 1])
        b.pop("react", None)
        b["tone"] = VARIANTS[variant][part]
        if k < len(nums) - 1:
            b["flow"] = True                                       # connected thoughts read in one breath
        beats.append(b)
    s["shots"] = [{"id": part, "scene": script["shots"][0]["scene"], "beats": beats}]
    return s


def pick(scores: dict) -> str:
    """The variant to use: the clearer one (speech match, then fewer audio problems); a tie goes to the more lively."""
    return max(scores, key=lambda v: (round(scores[v]["match"], 2), -scores[v]["problems"], scores[v]["pitch_range"]))


def record_takes(script: dict, workdir: Path, outdir: Path) -> dict:
    """Record both variants of the opening and the reveal. Returns {"opening": {...}, "reveal": {...}} with each
    variant's score and the chosen one; WAVs go to outdir/voice-takes/<part>-<variant>.wav."""
    import soundfile as sf
    from . import voice
    outdir = Path(outdir) / "voice-takes"
    outdir.mkdir(parents=True, exist_ok=True)
    report = {}
    for part, nums in take_lines(script).items():
        scores = {}
        for variant in VARIANTS:
            d = Path(workdir) / "takes" / variant / part
            d.mkdir(parents=True, exist_ok=True)
            res = voice.record(variant_script(script, part, nums, variant), d)
            xs = []
            for r in res:
                x, sr = sf.read(str(d / r["wav"]), dtype="float32")
                xs.append(x.mean(axis=1) if x.ndim > 1 else x)
            gap = np.zeros(int(sr * 0.25), np.float32)
            x = np.concatenate([np.concatenate([a, gap]) for a in xs])
            sf.write(str(outdir / f"{part}-{variant}.wav"), x, sr)
            probs = []
            for r, a in zip(res, xs):
                w = r.get("words") or []
                probs += pause_problems(r["text"], w) + repeat_problems(r["text"], w) + missing_problems(r["text"], w) + clip_problems(a, sr)
            scores[variant] = {"tone": VARIANTS[variant][part], "match": min(voice.take_score(r) for r in res),
                               "problems": len(probs), "problem_list": probs, "pitch_range": round(_pitch_range(x, sr), 1),
                               "seconds": round(len(x) / sr, 2), "heard": " ".join(w[2] for r in res for w in (r.get("words") or [])),
                               "wav": f"voice-takes/{part}-{variant}.wav"}
        report[part] = {"lines": nums, "variants": scores, "chosen": pick(scores)}
    paths.write_json(outdir / "takes.json", report)
    return report


def apply_takes(script: dict, report: dict) -> dict:
    """The episode script with the chosen variant's tone on the opening and reveal lines."""
    s = copy.deepcopy(script)
    lines = [b for sh in s["shots"] for b in sh["beats"] if b.get("type") == "line"]
    for part, r in report.items():
        tone = VARIANTS[r["chosen"]][part]
        for n in r["lines"]:
            lines[n - 1]["tone"] = tone
    return s


def takes_md(report: dict) -> str:
    out = ["# Voice takes: opening and reveal", "",
           "Each part was read twice by the Chatterbox narrator: **conversational** (tone `warm`) and **lightly surprised** "
           "(`hook` for the opening, `reveal` for the reveal). Both keep the stressed word and the reveal's short pause. "
           "The clearer take (speech match, then fewer audio problems, then livelier pitch) is used in the preview. "
           "Listen to both in `voice-takes/`.", ""]
    for part, r in report.items():
        out += [f"## {part.title()} (line {', '.join(map(str, r['lines']))}) - chosen: {r['chosen']}", "",
                "| Take | Tone | Speech match | Audio problems | Pitch range | Length | Heard |", "|---|---|---|---|---|---|---|"]
        for v, sc in r["variants"].items():
            out.append(f"| {v} | {sc['tone']} | {sc['match']:.2f} | {sc['problems']} | {sc['pitch_range']} semitones | "
                       f"{sc['seconds']} s | {sc['heard']} |")
        probs = [f"- {v}: {p}" for v, sc in r["variants"].items() for p in sc["problem_list"]]
        out += [""] + (probs or ["No audio problems in either take."]) + [""]
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- first-second strip and reveal timestamps
def first_second_strip(video: Path, out: Path, label: str = "", times=(0.0, 0.2, 0.4, 0.6, 0.8, 1.0)) -> Path:
    """Frames from the first second of a finished video at phone size, with the Shorts buttons and title area shaded."""
    from PIL import Image, ImageDraw, ImageFont
    from .package import _ui_font, video_frame
    w, h = 270, 480
    sheet = Image.new("RGB", (len(times) * (w + 8) + 8, h + 52 + (30 if label else 0)), (24, 24, 30))
    d = ImageDraw.Draw(sheet)
    try:
        fnt = ImageFont.truetype(_ui_font(), 18)
    except OSError:
        fnt = ImageFont.load_default()
    top = 8
    if label:
        d.text((10, 6), label, fill=(255, 255, 255), font=fnt)
        top += 30
    for i, t in enumerate(times):
        fr = video_frame(video, t, w, h)
        im = Image.fromarray(fr).convert("RGBA") if fr is not None else Image.new("RGBA", (w, h), (60, 0, 0, 255))
        ui = Image.new("RGBA", im.size, (0, 0, 0, 0))
        u = ImageDraw.Draw(ui)
        u.rectangle([int(w * 0.86), int(h * 0.42), w, int(h * 0.86)], fill=(255, 40, 40, 70))
        u.rectangle([0, int(h * 0.82), w, h], fill=(255, 40, 40, 70))
        x = 8 + i * (w + 8)
        sheet.paste(Image.alpha_composite(im, ui).convert("RGB"), (x, top + 22))
        d.text((x + 4, top), f"{t:.1f} s", fill=(255, 230, 120), font=fnt)
    sheet.save(out, quality=88)
    return out


def _mmss(t: float) -> str:
    return f"{int(t // 60)}:{t % 60:05.2f}"


def reveals_md(script: dict, tl: dict) -> str:
    """The turn, the reveals and every re-hook with the time it is heard in the finished video."""
    lines = [b for sh in script["shots"] for b in sh["beats"] if b.get("type") == "line"]
    re_ = set(script.get("rehooks") or [])
    out = ["## Reveal and re-hook timestamps", "", "| Time | Line | Kind | Narration |", "|---|---|---|---|"]
    for i, ln in enumerate(tl["lines"]):
        b = lines[i] if i < len(lines) else {}
        kind = []
        if i == 0:
            kind.append("hook")
        if b.get("tone") == "reveal" or i + 1 in take_lines(script)["reveal"]:
            kind.append("REVEAL")
        if i + 1 in re_:
            kind.append("re-hook")
        if kind:
            out.append(f"| {_mmss(ln['t0'])} | {i + 1} | {', '.join(kind)} | {ln['text']} |")
    marks = [0.0] + [ln["t0"] for k, ln in enumerate(tl["lines"]) if k + 1 in re_] + [tl["duration"]]
    gaps = [b - a for a, b in zip(marks, marks[1:])]
    if len(marks) > 2:
        out += ["", f"Longest stretch between re-hooks: {max(gaps):.1f} s."]
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- the publishing test (later)
def same_age(group_a: list[str], group_b: list[str], age_hours: int = 48, studio: dict | None = None) -> dict:
    """Average "stayed to watch" and "average percentage viewed" of two groups of episodes at the SAME age after posting,
    from feedback/youtube-studio.csv (episode,age_hours,stayed_to_watch_pct,avg_pct_viewed,...). Only rows within 18 h
    of the age count; episodes without numbers are left out and counted."""
    from .experiment import WINDOW, studio_numbers
    studio = studio_numbers() if studio is None else studio

    def at(ep: str):
        rows = studio.get(str(ep)) or {}
        best = None
        for age, r in rows.items():
            try:
                a = float(age)
            except ValueError:
                continue
            if age_hours <= a <= age_hours + WINDOW and (best is None or a < best[0]):
                best = (a, r)
        return best[1] if best else None

    def avg(eps):
        got = [r for r in (at(e) for e in eps) if r]
        res = {"episodes": len(eps), "with_numbers": len(got)}
        for f in ("stayed_to_watch_pct", "avg_pct_viewed"):
            vals = []
            for r in got:
                try:
                    vals.append(float(r.get(f)))
                except (TypeError, ValueError):
                    pass
            res[f] = round(sum(vals) / len(vals), 1) if vals else None
        return res

    return {"age_hours": age_hours, "a": avg(group_a), "b": avg(group_b)}
