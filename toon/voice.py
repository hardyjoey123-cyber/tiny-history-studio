"""The narrator, version 2 (2026-11-29): a storyteller's delivery, still made with Kokoro on this computer.

What changed against the old one-line-at-a-time voice (audio.speak):
- One consistent storyteller voice: a 50/50 blend of am_michael (the channel's voice) and am_puck. Measured on the same
  passage it keeps Michael's pitch (~120 Hz) and clarity, moves more (pitch range 4.3 vs 3.9 semitones) and drifts less
  between lines. `[voice] blend` in config.toml changes it; `[voice] engine = "legacy"` brings the old voice back.
- Lines that belong to one thought are recorded TOGETHER and cut apart in the pauses, so sentences flow into each other
  with natural rhythm instead of every line starting fresh and ending with the same full stop.
- Each line has a `tone` (hook, curious, tense, reveal, quick, warm, wry, excited, calm) that sets its pace and the pause
  around it: quick connecting lines run on, reveals get a beat before them and are read slower.
- `stress`: words that get a natural accent (a small pitch rise and lift, done with pitch-synchronous overlap-add,
  so the word keeps its length and the voice its character).
- Pronunciation: years are read as people say them ("1950" -> "nineteen fifty", not "nineteen hundred fifty"),
  and a lexicon (series/pronounce.json + the script's `pronounce`) fixes names ("Scone" -> skoon).
- Clean sound: proper 24 -> 48 kHz resampling (the old linear stretch left a metallic edge), rumble filter, a little
  presence, gentle compression and one loudness for every line, soft edges (no clicks), no clipping.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import re
from pathlib import Path

import numpy as np
import soundfile as sf

from . import audio, paths

SR = audio.SR
TTS_SR = audio.TTS_SR
NARRATOR = {"blend": {"am_michael": 0.5, "am_puck": 0.5}, "speed": 1.0, "lang": "en-us"}
# tone: (speed, pause before the line in seconds, pause after it when the next line does not flow on)
TONES = {
    "hook": (1.03, 0.0, 0.22),      # curious or urgent, straight in
    "curious": (0.99, 0.0, 0.26),
    "tense": (0.94, 0.08, 0.30),
    "reveal": (0.89, 0.38, 0.42),   # a beat before it, a touch slower
    "quick": (1.09, 0.0, 0.10),     # connecting information: keep moving
    "warm": (0.97, 0.0, 0.26),
    "wry": (1.0, 0.12, 0.26),       # a dry aside, after a small beat
    "excited": (1.07, 0.0, 0.18),
    "calm": (0.95, 0.0, 0.30),
}
GROUP_MAX_LINES = 2       # short sections (2026-11-30 brief): an awkward line is redone with at most one neighbour
GROUP_MAX_CHARS = 170
TAKE_MATCH = 0.9          # a recorded line heard back less well than this gets another take (numbers compared as words)
MAX_RETAKES = 3           # (3 since 2026-12-03, for names) extra takes per section (Chatterbox, different seed); the best one is kept
ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen",
        "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]


# ================================================================ words -> what the voice says
def two_digits(n: int) -> str:
    if n < 20:
        return ONES[n]
    return TENS[n // 10] + ("-" + ONES[n % 10] if n % 10 else "")


def say_year(y: int) -> str:
    """How people read a year: 1950 -> nineteen fifty, 1905 -> nineteen oh five, 1900 -> nineteen hundred,
    2008 -> two thousand eight, 2015 -> twenty fifteen, 476 -> four seventy-six."""
    if 2000 <= y <= 2009:
        return "two thousand" + (" " + ONES[y % 10] if y % 10 else "")
    hi, lo = divmod(y, 100)
    if lo == 0:
        return two_digits(hi) + " hundred"
    tail = ("oh " + ONES[lo]) if lo < 10 else two_digits(lo)
    return (two_digits(hi) + " " + tail) if hi else tail


def spoken(text: str) -> str:
    """The script line as it should be read aloud (the caption keeps the written form)."""
    t = audio.speakable(text)
    t = re.sub(r"\b(\d{1,4})\s*(AD|BC|BCE|CE)\b", lambda m: say_year(int(m.group(1))) + " " + " ".join(m.group(2).upper()), t,
               flags=re.I)
    # years: four digits, not followed by a unit that makes it a quantity
    # (a comma counts as part of the number only with a digit right after it: "1,950" is a quantity, "1950, and" a year)
    t = re.sub(r"(?<!\d)(?<!\d,)\b(1[0-9]{3}|20[0-9]{2})\b(?!\d)(?!,\d)(?!\s*(?:pounds|kg|kilos|feet|foot|metres|meters|miles|people|men|tons|tonnes|years|km|%))",
               lambda m: say_year(int(m.group(1))), t)
    t = re.sub(r"\b(\d{1,2})\s*a\.m\.", lambda m: m.group(1) + " A M", t)
    t = re.sub(r"\b(\d{1,2})\s*p\.m\.", lambda m: m.group(1) + " P M", t)
    t = re.sub(r"\b(\d+)(st|nd|rd|th)\b", lambda m: m.group(1) + m.group(2), t)
    return t


def lexicon(script: dict | None = None) -> dict:
    lex = paths.read_json(paths.ROOT / "series" / "pronounce.json", {}) or {}
    lex = {k: v for k, v in lex.items() if not k.startswith("_")}
    lex.update((script or {}).get("pronounce") or {})
    return lex


def phonemes(text: str, lex: dict, lang: str = "en-us") -> str:
    """Kokoro phonemes for a line, with lexicon words swapped in. A lexicon value in IPA (has a stress mark) is used
    as it is; a plain respelling ("skoon") is phonemized instead of the real spelling."""
    k = audio.kokoro()
    t = spoken(text)
    if not lex:
        return k.tokenizer.phonemize(t, lang)
    pat = re.compile(r"\b(" + "|".join(re.escape(w) for w in sorted(lex, key=len, reverse=True)) + r")\b", re.I)
    out, last = [], 0
    for m in pat.finditer(t):
        if m.start() > last:
            out.append(k.tokenizer.phonemize(t[last:m.start()], lang) if t[last:m.start()].strip(" ") else "")
        key = next(w for w in lex if w.lower() == m.group(1).lower())
        v = lex[key]
        out.append(v if ("ˈ" in v or "ˌ" in v) else k.tokenizer.phonemize(v, lang))
        last = m.end()
    if last < len(t):
        out.append(k.tokenizer.phonemize(t[last:], lang))
    return " ".join(s.strip() for s in out if s.strip()).replace(" ,", ",").replace(" .", ".").replace(" ?", "?").replace(" !", "!")


# ================================================================ the voice
_style_cache: dict = {}


def style(blend: dict) -> np.ndarray:
    key = json.dumps(blend, sort_keys=True)
    if key not in _style_cache:
        k = audio.kokoro()
        tot = sum(blend.values()) or 1.0
        _style_cache[key] = sum(k.get_voice_style(n) * (w / tot) for n, w in blend.items()).astype(np.float32)
    return _style_cache[key]


def settings() -> dict:
    cfg = (paths.config().get("voice") or {}) if hasattr(paths, "config") else {}
    s = dict(NARRATOR)
    if cfg.get("blend"):
        s["blend"] = dict(cfg["blend"])
    if cfg.get("speed"):
        s["speed"] = float(cfg["speed"])
    s["engine"] = cfg.get("engine", "storyteller")
    return s


def synth(ph: str, speed: float, voice: dict) -> np.ndarray:
    k = audio.kokoro()
    x, sr = k.create(ph, voice=style(voice["blend"]), speed=float(np.clip(speed, 0.6, 1.6)), lang=voice.get("lang", "en-us"),
                     is_phonemes=True, sentence_pause=0.0, clause_pause=0.0)
    return np.asarray(x, dtype=np.float32)


# ================================================================ clean sound
def _kaiser_lowpass(cut: float, taps: int = 97, beta: float = 8.0) -> np.ndarray:
    n = np.arange(taps) - (taps - 1) / 2
    h = 2 * cut * np.sinc(2 * cut * n) * np.kaiser(taps, beta)
    return (h / h.sum()).astype(np.float32)


def upsample2(x: np.ndarray) -> np.ndarray:
    """24 kHz -> 48 kHz with a proper anti-imaging filter (band edge 11 kHz)."""
    y = np.zeros(len(x) * 2, dtype=np.float32)
    y[::2] = x
    return (np.convolve(y, _kaiser_lowpass(0.229), mode="same") * 2).astype(np.float32)


def eq(x: np.ndarray, sr: int) -> np.ndarray:
    """Zero-phase tone shaping: 4th-order rumble cut at 70 Hz, a soft dip in the boxy 250-400 Hz range,
    +1.5 dB of presence around 3.5 kHz for clarity on phone speakers."""
    n = 1 << int(np.ceil(np.log2(len(x) + sr)))
    X = np.fft.rfft(x, n)
    f = np.fft.rfftfreq(n, 1 / sr) + 1e-6
    hp = 1 / np.sqrt(1 + (70 / f) ** 8)
    box = 10 ** (-1.2 * np.exp(-0.5 * (np.log2(f / 320) / 0.5) ** 2) / 20)
    pres = 10 ** (1.5 * np.exp(-0.5 * (np.log2(f / 3500) / 0.7) ** 2) / 20)
    return np.fft.irfft(X * hp * box * pres, n)[: len(x)].astype(np.float32)


def _hop_rms(x: np.ndarray, sr: int, hop_s: float = 0.005, win_s: float = 0.02):
    hop, win = max(1, int(sr * hop_s)), max(1, int(sr * win_s))
    c = np.concatenate([[0.0], np.cumsum(x.astype(np.float64) ** 2)])
    centers = np.arange(0, len(x), hop)
    a = np.clip(centers - win // 2, 0, len(x))
    b = np.clip(centers + win // 2, 0, len(x))
    return centers, np.sqrt((c[b] - c[a]) / np.maximum(1, b - a))


def _smooth_gain(g_db: np.ndarray, hop_s: float, attack: float, release: float) -> np.ndarray:
    """Gain curve with attack (gain going down) and release (coming back up), in dB per hop."""
    ka, kr = 1 - np.exp(-hop_s / attack), 1 - np.exp(-hop_s / release)
    out = np.empty_like(g_db)
    cur = 0.0
    for i, g in enumerate(g_db):
        cur += (g - cur) * (ka if g < cur else kr)
        out[i] = cur
    return out


def compress(x: np.ndarray, sr: int, ratio: float = 2.6, knee_db: float = -6.0) -> np.ndarray:
    """Gentle speech compression: loud syllables come down towards the line's typical level, so the volume is steady."""
    centers, r = _hop_rms(x, sr)
    lv = 20 * np.log10(np.maximum(r, 1e-7))
    speech = lv[lv > lv.max() - 30]
    if not len(speech):
        return x
    thr = float(np.median(speech)) + knee_db + 6
    over = np.maximum(0.0, lv - thr)
    g = _smooth_gain(-over * (1 - 1 / ratio), 0.005, 0.008, 0.12)
    return (x * 10 ** (np.interp(np.arange(len(x)), centers, g) / 20)).astype(np.float32)


def limit(x: np.ndarray, sr: int, ceiling: float = 0.7, look: float = 0.005) -> np.ndarray:
    """Look-ahead peak limiter: gain comes down just BEFORE a peak instead of squaring it off (no distortion)."""
    hop = max(1, int(sr * 0.001))
    n = int(np.ceil(len(x) / hop))
    pk = np.abs(np.pad(x, (0, n * hop - len(x)))).reshape(n, hop).max(axis=1)
    need = np.minimum(1.0, ceiling / np.maximum(pk, 1e-9))
    la = max(1, int(look / 0.001))
    need = np.array([need[max(0, i - 1): i + la + 1].min() for i in range(n)])     # see peaks coming (and just gone)
    g_db = 20 * np.log10(need)
    g = 10 ** (_smooth_gain(g_db, 0.001, 0.0015, 0.08) / 20)
    g = np.minimum(g, np.repeat(need, 1))                                          # never let a peak through
    gs = np.interp(np.arange(len(x)), np.arange(n) * hop + hop / 2, g)
    return np.clip(x * gs, -ceiling, ceiling).astype(np.float32)                  # the last fraction of a dB, if any


def speech_level_db(x: np.ndarray, sr: int) -> float:
    _, r = _hop_rms(x, sr, 0.01, 0.03)
    lv = 20 * np.log10(np.maximum(r, 1e-7))
    s = lv[lv > lv.max() - 25]
    return float(np.mean(s)) if len(s) else -90.0


def fade_edges(x: np.ndarray, sr: int, ms: float = 8.0) -> np.ndarray:
    n = min(len(x) // 2, int(sr * ms / 1000))
    if n > 1:
        w = np.sin(np.linspace(0, np.pi / 2, n)) ** 2
        x = x.copy()
        x[:n] *= w
        x[-n:] *= w[::-1]
    return x


def polish(x24: np.ndarray) -> np.ndarray:
    x = upsample2(x24 - float(np.mean(x24)))
    x = eq(x, SR)
    x = compress(x, SR)
    return x


TARGET_DB = -19.0       # every line's speech at the same level (dBFS, speech frames)


def level(x: np.ndarray) -> np.ndarray:
    x = x * 10 ** ((TARGET_DB - speech_level_db(x, SR)) / 20)
    return limit(x, SR, ceiling=0.8)


# ================================================================ emphasis (a natural pitch accent on one word)
def _f0_marks(x: np.ndarray, sr: int):
    """Pitch periods through x: list of (sample position, period in samples, or 0 where unvoiced)."""
    hop, win = int(sr * 0.005), int(sr * 0.04)
    lo, hi = int(sr / 380), int(sr / 65)
    frames = list(range(0, max(1, len(x) - win), hop))
    es = [float(np.sqrt((x[i:i + win] ** 2).mean())) for i in frames]
    emax = max(es) if es else 0.0
    per = []
    for i, e in zip(frames, es):
        if e < 0.06 * emax:
            per.append(0)
            continue
        f = x[i:i + win] * np.hanning(win)
        ac = np.fft.irfft(np.abs(np.fft.rfft(f, 2 * win)) ** 2)[:win]
        ac /= ac[0] + 1e-9
        lag = lo + int(np.argmax(ac[lo:hi]))
        per.append(lag if ac[lag] > 0.3 else 0)
    per = [p if (0 < k < len(per) - 1 and (per[k - 1] or per[k + 1])) or p == 0 else p for k, p in enumerate(per)]
    marks = []
    t = 0
    while t < len(x) - 1:
        p = per[min(len(per) - 1, (t + win // 2) // hop)] if per else 0
        if p:
            if marks and marks[-1][1]:
                c = marks[-1][0] + p                                  # next period, snapped to the nearby peak
                a, b = max(0, c - p // 4), min(len(x), c + p // 4)
            else:
                a, b = t, min(len(x), t + p)
            m = a + int(np.argmax(x[a:b])) if b > a else t
            marks.append((min(m, len(x) - 1), p))
            t = m + max(1, int(p * 0.75))
        else:
            marks.append((t, 0))
            t += hop
    return marks


def accent(x: np.ndarray, sr: int, a: float, b: float, semis: float = 2.2, gain_db: float = 2.0) -> np.ndarray:
    """Raise the pitch of x[a:b] (seconds) along a smooth hump (peak `semis`) and lift it a little, keeping its length.
    Time-domain PSOLA: two-period grains at each pitch mark, re-spaced closer together for a higher pitch.
    Outside the word nothing changes; the edit is crossfaded in where its pitch change is still zero."""
    i0, i1 = int(a * sr), int(b * sr)
    m_ = int(0.08 * sr)
    s0, s1 = max(0, i0 - m_), min(len(x), i1 + m_)
    seg = x[s0:s1].astype(np.float64)
    if i1 - i0 < sr * 0.06:
        return x
    marks = _f0_marks(seg.astype(np.float32), sr)
    w0, w1 = i0 - s0, i1 - s0
    if sum(1 for m, p in marks if p and w0 <= m <= w1) < 4:
        return x
    pos = np.array([m for m, _ in marks], dtype=np.float64)

    def hump(ti):
        u = (ti - w0) / max(1, w1 - w0)
        return float(np.sin(np.pi * u) ** 0.8) if 0 <= u <= 1 else 0.0

    n = len(seg)
    out = np.zeros(n)
    wsum = np.zeros(n)
    ts = float(pos[0])
    uv = int(sr * 0.005)
    while ts < n - 1:
        j = int(np.argmin(np.abs(pos - ts)))
        m, p = marks[j]
        if p:
            L, step = p, p / 2 ** (semis * hump(ts) / 12)
        else:
            L, step = uv, uv
        win = np.hanning(2 * L + 2)[1:-1]
        c = int(round(ts))
        src = np.arange(m - L, m + L)
        dst = np.arange(c - L, c + L)
        ok = (src >= 0) & (src < n) & (dst >= 0) & (dst < n)
        out[dst[ok]] += seg[src[ok]] * win[ok]
        wsum[dst[ok]] += win[ok]
        ts += max(1.0, step)
    alpha = np.clip(wsum / 0.6, 0, 1)
    res = alpha * out / np.maximum(wsum, 1e-6) + (1 - alpha) * seg
    ramp = np.zeros(n)                                                # 0 outside the word, 1 across it, eased in the margins
    e = min(int(0.03 * sr), w0, n - w1)
    ramp[w0:w1] = 1.0
    if e > 1:
        ramp[w0 - e:w0] = np.sin(np.linspace(0, np.pi / 2, e)) ** 2
        ramp[w1:w1 + e] = np.cos(np.linspace(0, np.pi / 2, e)) ** 2
    mixd = seg * (1 - ramp) + res * ramp
    gain = 1 + (10 ** (gain_db / 20) - 1) * np.array([hump(i) for i in range(n)])
    y = x.copy()
    y[s0:s1] = (mixd * gain).astype(np.float32)
    return y


# ================================================================ cutting a recorded group back into lines
def _tokens(s: str) -> list[str]:
    return [w for w in (re.sub(r"[^a-z0-9' ]", " ", spoken(s).lower().replace("-", " "))).split() if w]


def _heard_tokens(words: list) -> list[tuple[float, float, str]]:
    out = []
    for a, b, w in words:
        for tok in _tokens(w):
            out.append((a, b, tok))
    return out


def split_points(x: np.ndarray, sr: int, texts: list[str], words: list) -> list[int] | None:
    """Sample positions where a recording of several lines can be cut between them (in the pause), or None."""
    heard = _heard_tokens(words)
    mine, owner = [], []
    for i, t in enumerate(texts):
        tk = _tokens(t)
        mine += tk
        owner += [i] * len(tk)
    sm = difflib.SequenceMatcher(None, mine, [h[2] for h in heard], autojunk=False)
    match = {}
    for blk in sm.get_matching_blocks():
        for k in range(blk.size):
            match[blk.a + k] = blk.b + k
    if len(match) < len(mine) * 0.6:
        return None
    _, r = _hop_rms(x, sr, 0.005, 0.02)
    hop = int(sr * 0.005)
    cuts = []
    for i in range(len(texts) - 1):
        last = [match[k] for k in range(len(mine)) if owner[k] == i and k in match]
        first = [match[k] for k in range(len(mine)) if owner[k] == i + 1 and k in match]
        if not last or not first:
            return None
        e, s = heard[max(last)][1], heard[min(first)][0]
        a, b = int((min(e, s) - 0.12) * sr) // hop, int((max(e, s) + 0.12) * sr) // hop
        a, b = max(0, a), min(len(r) - 1, b)
        if b <= a:
            return None
        seg = r[a:b + 1]
        quiet = seg < max(seg.min() * 4, 10 ** (-48 / 20))
        best, bl, cur, cl = None, 0, None, 0                       # longest quiet run, cut in its middle
        for j, q in enumerate(quiet):
            if q:
                cur = j if cur is None else cur
                cl += 1
                if cl > bl:
                    best, bl = cur, cl
            else:
                cur, cl = None, 0
        j = (best + bl // 2) if best is not None else int(np.argmin(seg))
        cuts.append((a + j) * hop)
    if any(c2 <= c1 for c1, c2 in zip(cuts, cuts[1:])):
        return None
    return cuts


def trim_soft(x: np.ndarray, sr: int, keep_head: float = 0.03, keep_tail: float = 0.12) -> np.ndarray:
    """Trim silence relative to the line's own loudness (soft word endings stay), keeping a little air."""
    centers, r = _hop_rms(x, sr, 0.005, 0.02)
    lv = 20 * np.log10(np.maximum(r, 1e-7))
    on = np.where(lv > lv.max() - 42)[0]
    if not len(on):
        return x
    a = max(0, int(centers[on[0]] - keep_head * sr))
    b = min(len(x), int(centers[on[-1]] + keep_tail * sr))
    return x[a:b]


# ================================================================ the whole narration of an episode
def plan(script: dict) -> list[dict]:
    """Every narration line with its delivery: text, tone, speed, pauses, stress, and which lines are read together."""
    out = []
    for si, sh in enumerate(script["shots"]):
        for b in sh["beats"]:
            if b.get("type") != "line":
                continue
            tone = b.get("tone") or ("hook" if not out else "warm")
            sp, before, after = TONES.get(tone, TONES["warm"])
            out.append({"text": b["text"], "tone": tone, "speed": round(sp * float(b.get("speed", 1.0)), 3),
                        "pause_before": float(b.get("pause_before", before)), "after": after,
                        "stress": list(b.get("stress") or []), "flow": b.get("flow"), "shot": si})
    # group: consecutive lines in one shot, same speed, no beat before the next one, short enough.
    # 2026-12-19 (Joey: "it needs to talk smoother"): the copying voices (chatterbox, turbo, pocket, qwen) do not change
    # speed by tone, so for them the speed does not split a group: two neighbouring lines are read in one breath and
    # flow into each other instead of each line starting its melody from scratch
    try:
        any_speed = settings()["engine"] == "chatterbox"
    except Exception:
        any_speed = False
    gid, cur = 0, None
    for i, ln in enumerate(out):
        prev = out[i - 1] if i else None
        joins = prev is not None and prev["shot"] == ln["shot"] and (any_speed or prev["speed"] == ln["speed"]) \
            and ln["pause_before"] < 0.15 \
            and prev.get("flow") is not False and ln.get("flow") is not False and cur is not None \
            and len(cur) < GROUP_MAX_LINES and sum(len(out[j]["text"]) for j in cur) + len(ln["text"]) <= GROUP_MAX_CHARS
        if prev is not None and prev.get("flow") is True and prev["speed"] == ln["speed"] and cur is not None and len(cur) < GROUP_MAX_LINES:
            joins = True
        if not joins:
            gid += 1
            cur = []
        cur.append(i)
        ln["group"] = gid
    return out


def record(script: dict, d: Path, speed_k: float = 1.0, redo: set | None = None, old: dict | None = None,
           check=None, progress=None, takes: dict | None = None) -> list[dict]:
    """Record the narration of a whole episode into d/lineNN_*.wav. Returns one dict per line, like audio.speak
    (dur, env, visemes, wav, words) plus `gap` (seconds of pause the timeline should leave after the line) and
    `pause_before`."""
    voice = settings()
    lex = lexicon(script)
    lines = plan(script)
    old = old or {}
    redo = redo or set()
    takes = {int(k): int(v) for k, v in (takes or {}).items()}          # line index -> take number (redo-line asks for a new one)
    groups: dict[int, list[int]] = {}
    for i, ln in enumerate(lines):
        groups.setdefault(ln["group"], []).append(i)
    res: list[dict | None] = [None] * len(lines)
    done = 0

    def group_names(idx: list[int]) -> tuple[float, list[str], list[str]]:
        texts = [lines[i]["text"] for i in idx]
        if voice["engine"] == "chatterbox":
            sp = voice["speed"] * speed_k                    # tone is acted by the voice itself, not by a speed change
            sig = [texts, round(sp, 3), lines[idx[0]]["tone"], cb_ref_id(), {w: cb_say(lex)[w] for w in sorted(cb_say(lex))}, "cb2"]   # cb2 (2026-12-19): line ends no longer cut by the speed-up
            tk = max(takes.get(i, 0) for i in idx)
            if tk:
                sig.append(f"take{tk}")
        else:
            sp = lines[idx[0]]["speed"] * voice["speed"] * speed_k
            sig = [texts, sp, voice["blend"], [lines[i]["stress"] for i in idx], {w: lex[w] for w in sorted(lex)}, "v2"]
        key = hashlib.sha1(json.dumps(sig, sort_keys=True).encode()).hexdigest()[:10]
        return sp, texts, [f"line{i:02d}_{key}_{k}.wav" for k, i in enumerate(idx)]

    def group_seed(idx: list[int], extra: int = 0) -> int:
        return 7 + 1009 * (max(takes.get(i, 0) for i in idx) + extra)

    def cached(idx: list[int], names: list[str]) -> bool:
        return all(n in old and (d / n).exists() for n in names) and not (set(idx) & redo)

    raws: dict[int, np.ndarray] = {}
    if voice["engine"] == "chatterbox":
        todo = [(g, idx) for g, idx in groups.items() if not cached(idx, group_names(idx)[2])]
        if todo:
            got = cb_batch([(" ".join(lines[i]["text"] for i in idx), lines[idx[0]]["tone"], group_seed(idx)) for _, idx in todo],
                           lex, progress=progress)
            if got is None and not _voice_cfg().get("kokoro_fallback", cb_model() == "chatterbox"):
                # 2026-12-16: Joey called the Kokoro voices "so bad"; an episode is better not made than made in them
                raise RuntimeError(f"the narrator voice ({cb_model()}) could not record; see data/chatterbox-error.txt")
            if got is None:                                  # Chatterbox failed: the whole episode in the Kokoro voice
                voice["engine"] = "storyteller"
            else:
                raws = {g: x for (g, _), x in zip(todo, got)}
    for g, idx in groups.items():
        if check:
            check()
        sp, texts, names = group_names(idx)
        if cached(idx, names):
            for i, n in zip(idx, names):
                res[i] = old[n]
            done += len(idx)
            continue
        if voice["engine"] == "chatterbox":
            parts = _record_group_cb(texts, raws[g], sp, lines[idx[0]]["tone"], lex)
        else:
            parts = _record_group(texts, sp, voice, lex)
        for k, (i, n, x) in enumerate(zip(idx, names, parts)):
            ln = lines[i]
            x = stress_words(x, ln, voice["engine"], d / ("_" + n))
            x = fade_edges(level(x), SR, 6)
            d.mkdir(parents=True, exist_ok=True)
            sf.write(str(d / n), x, SR, subtype="PCM_16")
            in_group_next = k < len(idx) - 1
            r = audio.analyse(x, SR) | {"wav": n, "key": n, "who": "narrator", "text": ln["text"], "tone": ln["tone"],
                                         "gap": 0.0 if in_group_next else ln["after"], "pause_before": ln["pause_before"],
                                         "group": ln["group"]}
            r["words"] = audio.word_times(d / n)
            res[i] = r
        done += len(idx)
        if progress:
            progress(done / len(lines) * 100, f"line {done} of {len(lines)}")
    # ---- listen back before anything is drawn (2026-11-30 brief): every line is heard by speech recognition; a section
    # that comes back mumbled, cut short or with extra words gets up to MAX_RETAKES more takes, and the best one is kept
    if voice["engine"] == "chatterbox":
        def names_wrong(rs) -> int:
            return sum(len(name_check(lines[i]["text"], r.get("words") or [], lex)) for i, r in rs)

        def quality(rs) -> float:                        # a wrong name costs more than a slightly mumbled line
            return min(take_score(r) for _, r in rs) - 0.2 * names_wrong(rs)

        for g, idx in groups.items():
            best = quality([(i, res[i]) for i in idx])
            if best >= TAKE_MATCH and not names_wrong([(i, res[i]) for i in idx]):
                continue
            sp, texts, names = group_names(idx)
            for extra in range(1, MAX_RETAKES + 1):
                if check:
                    check()
                if progress:
                    progress(99, f"retake {extra} of line {idx[0] + 1}")
                got = cb_batch([(" ".join(texts), lines[idx[0]]["tone"], group_seed(idx, extra))], lex)
                if not got:
                    break
                parts = _record_group_cb(texts, got[0], sp, lines[idx[0]]["tone"], lex)
                if len(parts) != len(idx):
                    continue
                cand = []
                for i, n, x in zip(idx, names, parts):
                    x = fade_edges(level(stress_words(x, lines[i], voice["engine"], d / ("_s_" + n))), SR, 6)
                    tmp = d / ("_take_" + n)
                    sf.write(str(tmp), x, SR, subtype="PCM_16")
                    r = dict(res[i]) | audio.analyse(x, SR)
                    r["words"] = audio.word_times(tmp)
                    cand.append((i, n, tmp, r))
                score = quality([(c_[0], c_[3]) for c_ in cand])
                if score > best:
                    for i, n, tmp, r in cand:
                        tmp.replace(d / n)
                        r["take"] = extra
                        res[i] = r
                    best = score
                else:
                    for c_ in cand:
                        c_[2].unlink(missing_ok=True)
                if best >= TAKE_MATCH and not names_wrong([(i, res[i]) for i in idx]):
                    break
    report = []
    for i, r in enumerate(res):
        if r is None:
            continue
        r["match"] = round(take_score(r), 2)
        r["names"] = name_check(lines[i]["text"], r.get("words") or [], lex)
        report.append({"line": i + 1, "text": lines[i]["text"], "heard": " ".join(w[2] for w in r.get("words") or []),
                       "match": r["match"], "take": r.get("take", takes.get(i, 0)), "names": r["names"],
                       "seconds": round(float(r.get("dur", 0.0)), 2)})
    paths.write_json(d / "takes.json", report)
    return res  # type: ignore[return-value]


def stress_words(x: np.ndarray, ln: dict, engine: str, tmp: Path) -> np.ndarray:
    """Lean on the line's "stress" words with a natural pitch accent. Kokoro: every stressed line. Chatterbox stresses by
    itself, so only the reveal gets a gentle extra push on the word that makes the answer click (2026-11-30 brief)."""
    if not ln.get("stress") or (engine == "chatterbox" and ln.get("tone") != "reveal"):
        return x
    sf.write(str(tmp), x, SR, subtype="PCM_16")
    words = audio.word_times(tmp)
    tmp.unlink(missing_ok=True)
    soft = engine == "chatterbox"
    for w in ln["stress"]:
        hit = [v for v in words if _tokens(v[2]) and _tokens(w) and _tokens(v[2])[0] == _tokens(w)[0]]
        if hit:
            x = accent(x, SR, hit[0][0], hit[0][1], semis=1.4 if soft else 2.2, gain_db=1.5 if soft else 2.0)
    return x


def _num_words(n: int) -> list[str]:
    if n < 20:
        return [ONES[n]]
    if n < 100:
        tens = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"][n // 10]
        return [tens] + ([ONES[n % 10]] if n % 10 else [])
    if n < 1000:
        return [ONES[n // 100], "hundred"] + (_num_words(n % 100) if n % 100 else [])
    if n < 1_000_000:                                       # 2026-12-19: "four thousand votes" (brain-rot numbers)
        return _num_words(n // 1000) + ["thousand"] + (_num_words(n % 1000) if n % 1000 else [])
    if n < 1_000_000_000:
        return _num_words(n // 1_000_000) + ["million"] + (_num_words(n % 1_000_000) if n % 1_000_000 else [])
    return [str(n)]


# the narrator's running pants ("Huss. Huss. Huss.", Joey's trend voice, 2026-12-16): recognisers hear them as hus,
# us or hoss, so they are left out when a take is judged (no endless retakes over a breath). "hush" is NOT one: a
# take heard as "hush, hush" is a different word and gets another take (the shrimp test, 2026-12-16)
PANTS = {"huss", "hus", "hoss", "huh", "us", "hass"}


def _comparable(tokens: list[str]) -> list[str]:
    """Tokens in a form where the script and the speech recogniser agree: digits become words ("180" = "a hundred and
    eighty", "1500" = "fifteen hundred", "1450s" = "fourteen fifties"), and the little words "a", "and" and a leading
    "one" before hundred/thousand are dropped (people and recognisers use them freely)."""
    out = []
    merged = []
    for t in tokens:                                       # "4,000" is heard as "4" "000": one number again
        if merged and re.fullmatch(r"\d{3}s?", t) and re.fullmatch(r"\d{1,6}", merged[-1]):
            merged[-1] += t
        elif merged and t.startswith("'") and len(t) > 1:   # "o 'clock", "rock 'n": the recogniser split one word
            merged[-1] += t
        else:
            merged.append(t)
    for t in merged:
        m = re.fullmatch(r"(\d{1,9})(s?)", t)
        if not m:
            out.append(t)
            continue
        n, plural = int(m.group(1)), m.group(2)
        if 1100 <= n <= 1999 or plural:
            ws = _tokens(say_year(n)) if 1000 <= n <= 2099 else _num_words(n)
            if plural:
                ws[-1] = ws[-1][:-1] + "ies" if ws[-1].endswith("y") else ws[-1] + "s"
        else:
            ws = _num_words(n)
        out += ws
    keep = []
    for i, t in enumerate(out):
        if t in ("a", "and") or t in PANTS:
            continue
        if t == "one" and i + 1 < len(out) and out[i + 1] in ("hundred", "thousand"):
            continue
        keep.append(t)
    return keep


def take_score(r: dict | None) -> float:
    """How well a recorded line is heard back (0-1): words recognised against the words written, minus a penalty when the
    recording runs far longer than the text needs (Chatterbox sometimes adds a breathy tail or repeats a word)."""
    import difflib
    if not r:
        return 0.0
    mine = _comparable(_tokens(r.get("text", "")))
    heard = _comparable([t for w in r.get("words") or [] for t in _tokens(w[2])])
    if not mine:
        return 1.0
    if not heard:
        return 0.5                                           # recognition unavailable or silent: cannot judge, do not loop
    sim = difflib.SequenceMatcher(None, mine, heard, autojunk=False).ratio()
    # about 13 letters a second for a storyteller; a written pant ("Huss.") takes about half a second to say
    # (2026-12-19: without it every "So I ran. Huss. Huss. Huss." line looked too long and was re-recorded 3 times)
    pants = sum(1 for t in _tokens(r.get("text", "")) if t in PANTS)
    need = sum(len(w) for w in mine) / 13.0 + 0.4 + 0.5 * pants
    if r.get("dur") and r["dur"] > need * 1.9:
        sim -= 0.15
    return max(0.0, min(1.0, sim))


COMMON = {"then", "they", "there", "this", "that", "with", "when", "what", "where", "which", "while", "every", "some",
          "most", "still", "just", "about", "around", "after", "before", "once", "even", "each", "here", "only", "nobody",
          "and", "but", "his", "her", "its", "one", "two", "three", "four", "five", "ten", "now", "today", "so", "imagine",
          "copying", "within", "instead", "first", "nothing", "everyone", "suddenly", "meanwhile"}


def _letters(s: str) -> str:
    return re.sub(r"[^a-z]", "", s.lower())


def _sounds_like(target: str, heard: list[str]) -> float:
    """Best match (0-1) between a word's letters and any run of 1-3 heard words joined together."""
    import difflib
    t = _letters(target)
    if not t:
        return 1.0
    best = 0.0
    for a in range(len(heard)):
        for b in range(a + 1, min(a + 4, len(heard) + 1)):
            if b - a > 1 and any(len(_letters(h)) <= 1 for h in heard[a:b]):
                continue                                  # "P. E. E. S. A": spelled out as letters is never right
            best = max(best, difflib.SequenceMatcher(None, t, _letters("".join(heard[a:b]))).ratio())
    return best


NUMBER_WORDS = {"one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen",
                "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty", "thirty", "forty", "fifty",
                "sixty", "seventy", "eighty", "ninety", "hundred", "thousand", "million", "billion"}
NAME_OK = 0.7             # a name heard back at least this close to the name or its respelling counts as said right


def name_check(text: str, words: list, lex: dict) -> list[str]:
    """Names and hard words that came back wrong from the speech recogniser (2026-12-03, Joey: "I want it to pronounce
    all the words right"). A name counts as said right when what was heard is close to the name itself OR to its
    respelling ("Texcoco" heard as "tess coco"). Capitalised words and every word in the lexicon are checked. A section
    with a wrong name gets retakes like a mumbled one; what is still wrong after that is listed in the quality report."""
    heard = [t for w in words for t in _tokens(w[2])]
    if not heard:
        return []
    say = {k.lower(): v for k, v in cb_say(lex).items()}
    keys = {k.lower() for k in lex}
    out, seen = [], set()
    for m in re.finditer(r"\b[A-Za-z][A-Za-z'-]{2,}\b", text):
        w = m.group(0)
        lw = w.lower()
        if lw in seen:
            continue
        if not (lw in keys or (w[0].isupper() and len(w) >= 4 and lw not in COMMON)):
            continue
        if all(x in NUMBER_WORDS for x in lw.split("-")):    # "Thirty-six" is heard as "36": a number, not a name
            continue
        seen.add(lw)
        score = max(_sounds_like(w, heard), _sounds_like(say.get(lw, ""), heard) if lw in say else 0.0)
        if score < NAME_OK:
            import difflib
            best = max(heard, key=lambda h: difflib.SequenceMatcher(None, lw, h).ratio())
            out.append(f"{w} (heard '{best}')")
    return out


def _record_group(texts: list[str], speed: float, voice: dict, lex: dict) -> list[np.ndarray]:
    """Read several lines in one breath and cut them apart in the pauses; one line alone if that fails."""
    if len(texts) > 1:
        ph = " ".join(phonemes(t, lex) for t in texts)
        x = polish(synth(ph, speed, voice))
        tmp = paths.ROOT / "data" / "_group.wav"
        tmp.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(tmp), x, SR, subtype="PCM_16")
        words = audio.word_times(tmp)
        tmp.unlink(missing_ok=True)
        cuts = split_points(x, SR, texts, words) if words else None
        if cuts:
            bounds = [0] + cuts + [len(x)]
            parts = [x[a:b] for a, b in zip(bounds, bounds[1:])]
            # the very first and last edges are trimmed; the joins keep the natural pause, split in two
            parts[0] = trim_soft(parts[0], SR, keep_tail=10.0)
            parts[-1] = trim_soft(parts[-1], SR, keep_head=10.0)
            return parts
    return [trim_soft(polish(synth(phonemes(t, lex), speed, voice)), SR) for t in texts]


# ================================================================ Chatterbox (engine = "chatterbox", 2026-11-29)
# Joey listened to three readings of the Stone of Destiny passage and chose Chatterbox copying the channel's voice:
# a more human reading (breath, natural stress) in the narrator's own timbre. It runs in its own Python (.venv-tts),
# through toon/cb_worker.py. If it fails, the whole episode is read by the Kokoro storyteller instead.
CB_REF = "series/narrator-voice.wav"      # 12 s of the Kokoro storyteller voice: the timbre Chatterbox copies
# tone -> (exaggeration, cfg weight): more exaggeration = more expressive; a lower cfg lets an expressive read breathe
# 2026-12-03 Joey chose "B - Chatterbox steadier" from 3 test reads (pilots/voice_test.py): the louder tones (0.6-0.7
# with cfg 0.35) sounded over-acted and bad, so every tone now reads at 0.45 / 0.5; the tone still sets speed and pauses.
CB_TONES = {"hook": (0.45, 0.5), "tense": (0.45, 0.5), "reveal": (0.45, 0.5), "excited": (0.45, 0.5), "wry": (0.45, 0.5),
            "quick": (0.45, 0.5), "warm": (0.45, 0.5), "calm": (0.45, 0.5), "curious": (0.45, 0.5)}


# 2026-12-16 (Joey: "the voice sounds way too AI", chose free voices): which program reads the narration.
# [voice] model = "chatterbox" (the original, copies [voice] reference) | "turbo" (Chatterbox Turbo, copies the reference,
# acts [gasp]/[laugh]/[sigh]) | "pocket" (Kyutai Pocket TTS catalogue voice [voice] pocket_voice) | "qwen" (Qwen3-TTS:
# built-in [voice] qwen_speaker, or a new voice from the written [voice] qwen_design). Each runs in its own Python.
CB_MODELS = {"chatterbox": (".venv-tts", "cb_worker.py", "TOON_CB_PYTHON"), "turbo": (".venv-tts", "cb_worker.py", "TOON_CB_PYTHON"),
             "pocket": (".venv-pocket", "pocket_worker.py", "TOON_POCKET_PYTHON"),
             "qwen": (".venv-qwen", "qwen_worker.py", "TOON_QWEN_PYTHON")}


def _voice_cfg() -> dict:
    return (paths.config().get("voice") or {}) if hasattr(paths, "config") else {}


def cb_model() -> str:
    m = _voice_cfg().get("model", "chatterbox")
    return m if m in CB_MODELS else "chatterbox"


def cb_python() -> Path | None:
    import os
    venv, _, env = CB_MODELS[cb_model()]
    if os.environ.get(env):
        p = Path(os.environ[env])
    else:
        v = paths.ROOT / venv
        p = v / "Scripts" / "python.exe" if (v / "Scripts").exists() else v / "bin" / "python"
    return p if p.exists() else None


def cb_ref() -> Path:
    """The voice Chatterbox copies: [voice] reference in config.toml (2026-12-16, Joey picked voice A = the fast young
    storyteller, series/narrator-voice-fast.wav), else the channel's old narrator voice (CB_REF)."""
    cfg = (paths.config().get("voice") or {}) if hasattr(paths, "config") else {}
    return paths.ROOT / (cfg.get("reference") or CB_REF)


def cb_ref_id() -> str:
    """Changes whenever the narrator's voice changes (so finished lines are recorded again)."""
    model, c = cb_model(), _voice_cfg()
    if model == "pocket":
        return "pocket:" + str(c.get("pocket_voice", "peter_yearsley"))
    if model == "qwen":
        f = paths.ROOT / str(c.get("qwen_clone") or "-")
        return "qwen:" + hashlib.sha1(json.dumps([c.get("qwen_speaker"), c.get("qwen_design"), c.get("qwen_style"), c.get("qwen_clone"),
                                                  hashlib.sha1(f.read_bytes()).hexdigest() if f.is_file() else ""]).encode()).hexdigest()[:8]
    f = cb_ref()
    return (("turbo:" if model == "turbo" else "") + hashlib.sha1(f.read_bytes()).hexdigest()[:8]) if f.exists() else "none"


def cb_say(lex: dict) -> dict:
    """Spellings Chatterbox reads right (it reads text, not phonemes): series/say.json + plain respellings in the lexicon."""
    say = {k: v for k, v in (paths.read_json(paths.ROOT / "series" / "say.json", {}) or {}).items() if not k.startswith("_")}
    for k, v in lex.items():
        if "ˈ" in v or "ˌ" in v:
            continue
        if k[:1].islower():                       # an ordinary word ("legion" -> "lee-jun" was read "lead June"):
            continue                              # Chatterbox already says those right
        say.setdefault(k, cb_respell(v))
    return say


def cb_respell(v: str) -> str:
    """A writer's respelling made readable for Chatterbox (2026-12-03). Capital stress syllables were read out as letters
    ("PEE-zuh" came out "P, E, E, S, A"), so the respelling is written in small letters and the syllables are joined
    with hyphens the way a word is: "PEE-zuh" -> "pee-zuh", "tess-KOH-koh" -> "tess-koh-koh"."""
    words = []
    for w in v.split():
        syl = [x for x in w.split("-") if x]
        if any(len(x) > 1 and x.isupper() for x in syl):     # capitals mark stress: read as letters, so drop them
            syl = [x.lower() for x in syl]
        words.append("-".join(syl))
    return " ".join(words)


def cb_text(text: str, lex: dict) -> str:
    t = spoken(text)
    say = cb_say(lex)
    if say:
        pat = re.compile(r"\b(" + "|".join(re.escape(w) for w in sorted(say, key=len, reverse=True)) + r")\b", re.I)
        t = pat.sub(lambda m: next(v for k, v in say.items() if k.lower() == m.group(1).lower()), t)
    return t


def cb_batch(items: list[tuple], lex: dict, progress=None) -> list[np.ndarray] | None:
    """Read (text, tone[, seed]) items with Chatterbox in one run of the worker. None when it cannot."""
    import os
    import subprocess
    import tempfile
    py = cb_python()
    model, c = cb_model(), _voice_cfg()
    if py is None or (model in ("chatterbox", "turbo") and not cb_ref().exists()):
        return None
    (paths.ROOT / "data").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=paths.ROOT / "data") as tmp:
        tmp = Path(tmp)
        job = {"ref": str(cb_ref()), "seed": 7, "items": [], "model": model,
               "voice": str(c.get("pocket_voice", "peter_yearsley")), "speaker": str(c.get("qwen_speaker") or ""),
               "design": str(c.get("qwen_design") or ""), "style": str(c.get("qwen_style") or "")}
        if model == "qwen" and c.get("qwen_clone"):              # Joey's voice 1: read every line in this exact voice
            ref = paths.ROOT / str(c["qwen_clone"])
            if not ref.is_file() or not ref.with_suffix(".txt").is_file():
                return None
            job.update(clone=str(ref), clone_text=ref.with_suffix(".txt").read_text(encoding="utf-8").strip())
        for k, it in enumerate(items):
            text, tone = it[0], it[1]
            ex, cfg = CB_TONES.get(tone, CB_TONES["warm"])
            job["items"].append({"text": cb_text(text, lex), "exaggeration": ex, "cfg": cfg, "out": str(tmp / f"{k:03d}.wav"),
                                 "seed": int(it[2]) if len(it) > 2 else 7})
        (tmp / "job.json").write_text(json.dumps(job), encoding="utf-8")
        env = dict(os.environ, PYTHONIOENCODING="utf-8", TQDM_DISABLE="1")
        try:
            # stderr goes to a file: Chatterbox prints progress bars there, and an unread pipe fills up and freezes it
            with open(tmp / "stderr.txt", "w", encoding="utf-8", errors="replace") as errf:
                p = subprocess.Popen([str(py), str(Path(__file__).with_name(CB_MODELS[model][1])), str(tmp / "job.json")],
                                     stdout=subprocess.PIPE, stderr=errf, text=True, encoding="utf-8", errors="replace",
                                     env=env, creationflags=getattr(paths, "NO_WINDOW", 0))
                n = 0
                for line in p.stdout:
                    if re.match(r"\d+s ", line):              # one line per finished item ("12s They've come...")
                        n += 1
                        if progress:
                            progress(n / len(items) * 100, f"voice: part {n} of {len(items)}")
                rc = p.wait(timeout=3600)
            err = (tmp / "stderr.txt").read_text(encoding="utf-8", errors="replace")
            if rc != 0:
                (paths.ROOT / "data").mkdir(exist_ok=True)
                (paths.ROOT / "data" / "chatterbox-error.txt").write_text(err[-4000:], encoding="utf-8")
                return None
            out = []
            for it in job["items"]:
                x, sr = sf.read(it["out"], dtype="float32")
                if sr != TTS_SR or not len(x):
                    return None
                out.append(x)
            return out
        except Exception as e:
            (paths.ROOT / "data" / "chatterbox-error.txt").write_text(repr(e), encoding="utf-8")
            return None


def tempo(x: np.ndarray, sr: int, f: float) -> np.ndarray:
    """Speed speech up or down without changing its pitch (ffmpeg atempo); used only when the review asks for it."""
    if abs(f - 1.0) < 0.02:
        return x
    import subprocess
    f = min(2.0, max(0.5, f))
    # 2026-12-17 (Joey: the voice should "talk smoother"): rubberband keeps speech clean when sped up; atempo (the old
    # way) smears it. atempo is still used where ffmpeg has no rubberband.
    # 2026-12-19: the filters hold back their last ~0.1 s, so a line ending soon after its last word lost the end of
    # that word (every line ended in a hard cut). Silence is added first and taken off again after.
    pad = int(sr * 0.4)
    xp = np.concatenate([x.astype(np.float32), np.zeros(pad, dtype=np.float32)])
    for af in (f"rubberband=tempo={f:.4f}:transients=mixed:detector=soft:pitchq=quality", f"atempo={f:.4f}"):
        p = subprocess.run([str(paths.ffmpeg()), "-v", "error", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "-",
                            "-af", af, "-f", "f32le", "-"],
                           input=xp.tobytes(), capture_output=True, creationflags=getattr(paths, "NO_WINDOW", 0))
        if p.returncode == 0 and p.stdout:
            y = np.frombuffer(p.stdout, dtype=np.float32).copy()
            return y[:int(len(x) / f + sr * 0.15)]                  # the padding off, a little air left
    return x


def _record_group_cb(texts: list[str], raw: np.ndarray, speed: float, tone: str, lex: dict) -> list[np.ndarray]:
    """Like _record_group, for a Chatterbox recording of the whole group: cut it apart in the pauses."""
    x = polish(tempo(raw, TTS_SR, speed))
    if len(texts) > 1:
        tmp = paths.ROOT / "data" / "_group.wav"
        tmp.parent.mkdir(parents=True, exist_ok=True)
        sf.write(str(tmp), x, SR, subtype="PCM_16")
        words = audio.word_times(tmp)
        tmp.unlink(missing_ok=True)
        cuts = split_points(x, SR, texts, words) if words else None
        if cuts:
            bounds = [0] + cuts + [len(x)]
            parts = [x[a:b] for a, b in zip(bounds, bounds[1:])]
            parts[0] = trim_soft(parts[0], SR, keep_tail=10.0)
            parts[-1] = trim_soft(parts[-1], SR, keep_head=10.0)
            return parts
        single = cb_batch([(t, tone) for t in texts], lex)
        if single:
            return [trim_soft(polish(tempo(s, TTS_SR, speed)), SR) for s in single]
        return [trim_soft(polish(synth(phonemes(t, lex), speed, settings())), SR) for t in texts]
    return [trim_soft(x, SR)]


# ================================================================ the old voice, for comparisons
def legacy_line(text: str, out: Path, speed_k: float = 1.0) -> dict:
    return audio.speak("narrator", text, out, speed_k)
