"""Voices (Kokoro, on this computer), mouth shapes measured from the voice audio, music and sound
effects made from code, and the final mix. Nothing here uses the internet or a paid service."""
from __future__ import annotations

import math
import re
from pathlib import Path

import numpy as np
import soundfile as sf

from . import paths

SR = 48000
TTS_SR = 24000
# Kokoro voice, speaking speed, pitch (1.0 = as made; higher = smaller and brighter)
VOICES = {
    "narrator": {"voice": "am_michael", "speed": 1.04, "pitch": 1.0},    # the voice Joey chose for his TikTok clips
    "mitt": {"voice": "am_puck", "speed": 0.98, "pitch": 1.1},
    "brolly": {"voice": "bf_emma", "speed": 0.96, "pitch": 1.0},
    "tock": {"voice": "am_eric", "speed": 1.12, "pitch": 1.24},
    "dex": {"voice": "am_liam", "speed": 1.0, "pitch": 0.95},
}
_kokoro = None


# ================================================================ voices
def kokoro():
    global _kokoro
    if _kokoro is None:
        from kokoro_onnx import Kokoro
        import os
        d = Path(os.environ["TOON_TTS_DIR"]) if os.environ.get("TOON_TTS_DIR") else (paths.ROOT / paths.config()["tts"]["models_dir"]).resolve()
        _kokoro = Kokoro(str(d / "kokoro-v1.0.onnx"), str(d / "voices-v1.0.bin"))
    return _kokoro


def speakable(text: str) -> str:
    """What the voice reads: shouted words in lower case (so they are not spelled out letter by letter)."""
    t = re.sub(r"\b([A-Z]{2,})\b", lambda m: m.group(1).lower() if m.group(1) not in ("OK", "TV") else m.group(1), text)
    t = t.replace("…", "...").replace("—", ", ")
    return t.strip()


def resample(x: np.ndarray, ratio: float) -> np.ndarray:
    """Stretch x to len(x) * ratio samples (linear; fine for speech and synthesized sound)."""
    n = max(1, int(round(len(x) * ratio)))
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)


def trim(x: np.ndarray, sr: int, thresh: float = 0.012, pad: float = 0.03) -> np.ndarray:
    a = np.abs(x)
    idx = np.where(a > thresh)[0]
    if len(idx) == 0:
        return x
    p = int(pad * sr)
    return x[max(0, idx[0] - p): min(len(x), idx[-1] + p)]


def speak(who: str, text: str, out: Path, speed_k: float = 1.0) -> dict:
    """Make one line of dialogue, save it (48 kHz) and return its measured length and mouth data."""
    v = VOICES[who]
    pitch = v["pitch"]
    samples, rate = kokoro().create(speakable(text), voice=v["voice"], speed=float(np.clip(v["speed"] * speed_k / pitch, 0.6, 1.9)),
                                    lang="en-gb" if v["voice"].startswith("b") else "en-us")
    x = np.asarray(samples, dtype=np.float32)
    x = trim(x, rate)
    x = resample(x, SR / rate / pitch)                     # pitch up/down and convert to 48 kHz in one step
    peak = float(np.max(np.abs(x))) if len(x) else 0.0
    if peak < 1e-4:
        raise RuntimeError(f"the voice for {who} came out silent")
    rms = float(np.sqrt(np.mean(x ** 2)))
    x = x * min(0.1 / max(rms, 1e-6), 0.95 / peak)           # same loudness for every line
    out.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(out), x, SR, subtype="PCM_16")
    return analyse(x, SR) | {"wav": out.name}


_whisper = None


def word_times(wav: Path) -> list:
    """[[start, end, word], ...] heard in one recorded line (speech recognition on this computer), for captions that
    land on the spoken word. Empty if recognition is not available."""
    global _whisper
    try:
        from faster_whisper import WhisperModel
        if _whisper is None:
            try:
                _whisper = WhisperModel("base.en", device="cpu", compute_type="int8", local_files_only=True)
            except Exception:
                _whisper = WhisperModel("base.en", device="cpu", compute_type="int8")
        x, sr = sf.read(str(wav), dtype="float32")
        x = x.mean(axis=1) if x.ndim > 1 else x
        x = resample(x, 16000 / sr)
        segs, _ = _whisper.transcribe(x, word_timestamps=True, vad_filter=False, beam_size=1, language="en")
        return [[round(w.start, 3), round(w.end, 3), w.word.strip()] for s in segs for w in (s.words or [])]
    except Exception:
        return []


def word_pieces(word: str) -> int:
    """How many pieces the speech recogniser's vocabulary splits a word into (2026-12-03): everyday words are 1-2,
    rare names and foreign words 3 or more ("Tenochtitlan" 5, "Troffea" 3, "Rome" 1). 0 when it is not available."""
    global _whisper
    try:
        from faster_whisper import WhisperModel
        if _whisper is None:
            try:
                _whisper = WhisperModel("base.en", device="cpu", compute_type="int8", local_files_only=True)
            except Exception:
                _whisper = WhisperModel("base.en", device="cpu", compute_type="int8")
        ids = _whisper.hf_tokenizer.encode(" " + word, add_special_tokens=False).ids
        return len(ids)
    except Exception:
        return 0


def analyse(x: np.ndarray, sr: int) -> dict:
    """Loudness 60 times a second (drives the mouth size) and mouth shapes 12 times a second."""
    hop = sr // 60
    n = max(1, len(x) // hop)
    fr = x[: n * hop].reshape(n, hop)
    rms = np.sqrt((fr ** 2).mean(axis=1))
    ref = np.percentile(rms, 95) if n > 3 else (rms.max() or 1)
    env = np.clip(rms / max(ref, 1e-6), 0, 1)
    env = np.convolve(env, [0.25, 0.5, 0.25], mode="same")
    vis = []
    win = 1024
    step = sr // 12
    last = None
    for i in range(0, max(1, len(x) - win // 2), step):
        seg = x[i:i + win]
        if len(seg) < 256:
            break
        seg = seg * np.hanning(len(seg))
        e = float(np.sqrt((seg ** 2).mean())) / max(ref * 0.6, 1e-6)
        spec = np.abs(np.fft.rfft(seg))
        freqs = np.fft.rfftfreq(len(seg), 1 / sr)
        cen = float((spec * freqs).sum() / max(spec.sum(), 1e-9))
        low = float(spec[(freqs > 150) & (freqs < 700)].sum() / max(spec[(freqs > 150) & (freqs < 4000)].sum(), 1e-9))
        if e < 0.12:
            v = "M"
        elif cen > 3600:
            v = "C" if e > 0.3 else "F"
        elif e > 0.85 and low < 0.55:
            v = "A"
        elif low > 0.72:
            v = "O" if e > 0.5 else "U"
        else:
            v = "E" if cen > 1700 else "A"
        if v != last:
            vis.append([round(i / sr, 3), v])
            last = v
    return {"dur": round(len(x) / sr, 3), "env": [round(float(a), 3) for a in env], "visemes": vis}


# ================================================================ instruments (additive synthesis, all vectorised)
def _t(d):
    return np.arange(int(d * SR)) / SR


def note_hz(m: float) -> float:
    return 440.0 * 2 ** ((m - 69) / 12)


def pluck(f, d, bright=1.0):
    t = _t(d)
    y = sum((1 / h) * np.sin(2 * np.pi * f * h * t) * np.exp(-t * (3.5 + h * 2.2 / bright)) for h in range(1, 7))
    return (y * np.minimum(1, t / 0.004)).astype(np.float32)


def glock(f, d):
    t = _t(d)
    y = np.sin(2 * np.pi * f * t) * np.exp(-t * 3) + 0.4 * np.sin(2 * np.pi * f * 2.76 * t) * np.exp(-t * 7) \
        + 0.2 * np.sin(2 * np.pi * f * 5.4 * t) * np.exp(-t * 12)
    return (y * np.minimum(1, t / 0.002)).astype(np.float32)


def bass(f, d):
    t = _t(d)
    y = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(4 * np.pi * f * t) + 0.12 * np.sin(6 * np.pi * f * t)
    env = np.minimum(1, t / 0.01) * np.exp(-t * 2.2) * np.minimum(1, (d - t) / 0.03)
    return (y * env).astype(np.float32)


def pad(f, d, att=0.4):
    t = _t(d)
    y = sum((0.6 / h) * (np.sin(2 * np.pi * f * h * t * 1.003) + np.sin(2 * np.pi * f * h * t * 0.997)) for h in range(1, 5))
    env = np.minimum(1, t / att) * np.minimum(1, (d - t) / 0.4)
    return (y * env * (1 + 0.06 * np.sin(2 * np.pi * 5 * t))).astype(np.float32)


def keys(f, d):
    t = _t(d)
    y = sum((0.8 / h ** 1.4) * np.sin(2 * np.pi * f * h * t) * np.exp(-t * (1.6 + h * 0.9)) for h in range(1, 6))
    return (y * np.minimum(1, t / 0.003)).astype(np.float32)


def strings(f, d):
    t = _t(d)
    y = sum((0.7 / h) * np.sin(2 * np.pi * f * h * t + h) for h in range(1, 7))
    trem = 0.6 + 0.4 * np.sin(2 * np.pi * 12 * t)
    env = np.minimum(1, t / 0.08) * np.minimum(1, (d - t) / 0.1)
    return (y * trem * env).astype(np.float32)


def _noise(d, seed=0):
    return np.random.default_rng(seed).standard_normal(int(d * SR)).astype(np.float32)


def _hp(x):
    return np.diff(x, prepend=0).astype(np.float32)


def _lp(x, k=8):
    return np.convolve(x, np.ones(k) / k, mode="same").astype(np.float32)


def kick(d=0.35):
    t = _t(d)
    f = 45 + 80 * np.exp(-t * 30)
    return (np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9)).astype(np.float32)


def snare(d=0.22):
    t = _t(d)
    return (0.5 * _hp(_noise(d, 3)) * np.exp(-t * 18) + 0.4 * np.sin(2 * np.pi * 185 * t) * np.exp(-t * 25)).astype(np.float32)


def hat(d=0.06):
    t = _t(d)
    return (_hp(_hp(_noise(d, 5))) * 0.25 * np.exp(-t * 60)).astype(np.float32)


def put(buf, x, at, gain=1.0):
    i = int(at * SR)
    if i >= len(buf) or i + len(x) <= 0:
        return
    if i < 0:
        x, i = x[-i:], 0
    n = min(len(x), len(buf) - i)
    buf[i:i + n] += x[:n] * gain


# ================================================================ music
CHORDS = {"I": [0, 4, 7], "ii": [2, 5, 9], "iii": [4, 7, 11], "IV": [5, 9, 12], "V": [7, 11, 14], "vi": [9, 12, 16],
          "i": [0, 3, 7], "iv": [5, 8, 12], "v": [7, 10, 14], "VI": [8, 12, 15], "VII": [10, 14, 17], "III": [3, 7, 10]}
MOOD_SPEC = {
    "bouncy": {"bpm": 118, "root": 60, "prog": ["I", "vi", "IV", "V"], "lead": "glock", "comp": "pluck", "drums": True, "gain": 0.9},
    "sneaky": {"bpm": 100, "root": 62, "prog": ["i", "VI", "iv", "V"], "lead": "pluck", "comp": None, "drums": "light", "gain": 0.85},
    "tense": {"bpm": 136, "root": 64, "prog": ["i", "i", "VI", "v"], "lead": None, "comp": "strings", "drums": "pulse", "gain": 0.8},
    "sad": {"bpm": 72, "root": 57, "prog": ["i", "VI", "III", "VII"], "lead": "keys", "comp": "pad", "drums": False, "gain": 0.8},
    "epic": {"bpm": 92, "root": 57, "prog": ["i", "VI", "III", "VII"], "lead": "brass", "comp": "strings", "drums": "timpani", "gain": 0.85},
    "mystery": {"bpm": 84, "root": 62, "prog": ["i", "iv", "i", "V"], "lead": "glock", "comp": "pad", "drums": "light", "gain": 0.75},
}


def brass(f, d):
    t = _t(d)
    y = sum((0.9 / h) * np.sin(2 * np.pi * f * h * t + 0.3 * h) for h in range(1, 9))
    env = np.minimum(1, t / 0.07) * np.minimum(1, (d - t) / 0.12) * (0.85 + 0.15 * np.sin(2 * np.pi * 5 * t))
    return (y * env).astype(np.float32)


def timpani(d=0.8):
    t = _t(d)
    return (np.sin(2 * np.pi * (90 + 20 * np.exp(-t * 8)) * t) * np.exp(-t * 4) + 0.3 * _lp(_noise(d, 13), 30) * np.exp(-t * 20)).astype(np.float32)


def music_segment(mood: str, dur: float, seed: int) -> np.ndarray:
    """A piece of music in one mood, `dur` seconds long. The same seed always gives the same tune."""
    buf = np.zeros(int(dur * SR) + SR, dtype=np.float32)
    spec = MOOD_SPEC.get(mood)
    if spec is None:
        return buf[: int(dur * SR)]
    rnd = np.random.default_rng(seed)
    beat = 60 / spec["bpm"]
    bar = beat * 4
    root = spec["root"]
    scale = [0, 2, 4, 5, 7, 9, 11] if spec["prog"][0] == "I" else [0, 2, 3, 5, 7, 8, 10]
    motif = []                                                                 # a two-bar tune, then repeated
    deg = 4
    for i in range(8):
        deg = int(np.clip(deg + rnd.choice([-2, -1, -1, 1, 1, 2, 0]), 0, 9))
        motif.append((i * 0.5 + (0.25 if rnd.random() < 0.2 else 0), deg, rnd.random() < 0.8))
    nbars = int(math.ceil(dur / bar)) + 1
    for b in range(nbars):
        t0 = b * bar
        ch = CHORDS[spec["prog"][b % len(spec["prog"])]]
        r = root + ch[0]
        put(buf, bass(note_hz(r - 24), beat * 1.9), t0, 0.5)
        put(buf, bass(note_hz(r - 24 + (7 if spec["bpm"] > 90 else 0)), beat * 1.9), t0 + beat * 2, 0.42)
        comp = spec["comp"]
        if comp == "pluck":
            for k in range(8):
                if k % 2 == 1 or k == 0:
                    for n in ch:
                        put(buf, pluck(note_hz(root + n), beat * 0.9, 0.8), t0 + k * beat / 2, 0.07)
        elif comp == "strings":
            for n in ch:
                put(buf, strings(note_hz(root + n - 12), bar), t0, 0.06)
        elif comp == "pad":
            for n in ch:
                put(buf, pad(note_hz(root + n - 12), bar + 0.3), t0, 0.06)
        lead = spec["lead"]
        if lead and b % 4 != 3:
            for (pos, dg, on) in motif[(b % 2) * 4:(b % 2) * 4 + 4]:
                if not on:
                    continue
                m = root + 12 + scale[dg % 7] + 12 * (dg // 7)
                at = t0 + pos * 2 * beat
                if lead == "brass":
                    put(buf, brass(note_hz(m - 12), beat * 1.6), at, 0.07)
                elif lead == "glock":
                    put(buf, glock(note_hz(m), 0.9), at, 0.11)
                elif lead == "keys":
                    put(buf, keys(note_hz(m), 2.0), at, 0.12)
                else:
                    put(buf, pluck(note_hz(m), 0.6, 1.4), at, 0.12)
        dr = spec["drums"]
        if dr is True:
            for k in range(4):
                put(buf, kick(), t0 + k * beat, 0.35 if k % 2 == 0 else 0.0)
                put(buf, snare(), t0 + k * beat, 0.22 if k % 2 == 1 else 0.0)
                put(buf, hat(), t0 + k * beat + beat / 2, 0.5)
        elif dr == "light":
            for k in range(4):
                put(buf, hat(), t0 + k * beat + beat / 2, 0.45)
                if k in (1, 3):
                    put(buf, pluck(note_hz(root - 12 + ch[0]), 0.15, 0.5), t0 + k * beat, 0.18)
        elif dr == "timpani":
            put(buf, timpani(), t0, 0.5)
            put(buf, timpani(0.5), t0 + beat * 2.5, 0.3)
            put(buf, timpani(0.5), t0 + beat * 3, 0.35)
        elif dr == "pulse":
            for k in range(8):
                put(buf, kick(0.2), t0 + k * beat / 2, 0.16)
                put(buf, hat(), t0 + k * beat / 2 + beat / 4, 0.35)
    return buf[: int(dur * SR)] * spec["gain"]


def music_track(timeline: dict, seed: int) -> np.ndarray:
    total = timeline["duration"]
    out = np.zeros(int(total * SR), dtype=np.float32)
    marks = sorted(timeline["music"], key=lambda m: m[0])
    for i, (t0, mood) in enumerate(marks):
        t1 = marks[i + 1][0] if i + 1 < len(marks) else total
        if t1 <= t0 or mood == "stop":
            continue
        seg = music_segment(mood, t1 - t0 + 0.6, seed * 10 + list(MOOD_SPEC).index(mood))
        fade_in = int(0.25 * SR) if i > 0 else int(0.02 * SR)
        seg[:fade_in] *= np.linspace(0, 1, fade_in)
        f = int(0.6 * SR)
        seg[-f:] *= np.linspace(1, 0, f)
        put(out, seg, t0)
    end = timeline.get("end", {}).get("t0", total)
    tail = out[int(end * SR):]
    if len(tail):
        tail *= np.linspace(1, 0, len(tail)) ** 1.5                       # fade out over the end card
    return out


# ================================================================ recorded sounds (Kenney Impact Sounds, CC0; assets/sfx/SOURCES.md)
KENNEY = paths.ROOT / "assets" / "sfx" / "kenney"
STEP_SAMPLE = {"concrete": "footstep_concrete", "wood": "footstep_wood", "grass": "footstep_grass", "snow": "footstep_snow",
               "carpet": "footstep_carpet", "dirt": "footstep_grass"}
# thing kind -> (sample when it is dropped or falls, sample when it is put down gently, low synth thud under it 0-1)
THING_HIT = {"stone": ("impactMining", "impactPlate_heavy", 1.0), "stone_big": ("impactMining", "impactPlate_heavy", 0.9),
             "stone_small": ("impactMining", "impactWood_light", 0.3), "crate": ("impactWood_heavy", "impactWood_medium", 0.5),
             "chest_box": ("impactWood_heavy", "impactWood_medium", 0.6), "log": ("impactWood_heavy", "impactPlank_medium", 0.6),
             "sack": ("impactSoft_heavy", "impactSoft_medium", 0.4), "bucket": ("impactTin_medium", "impactMetal_light", 0.0),
             "suitcase": ("impactSoft_medium", "impactWood_light", 0.2)}
_sample_cache: dict = {}


def sample(group: str, n: int = 0) -> np.ndarray | None:
    """One of the 5 takes of a recorded sound (n picks the take, so repeated steps never sound copy-pasted)."""
    key = (group, n % 5)
    if key not in _sample_cache:
        f = KENNEY / f"{group}_{n % 5:03d}.wav"
        x = None
        if f.exists():
            x, sr = sf.read(str(f), dtype="float32")
            x = x.mean(axis=1) if x.ndim > 1 else x
            if sr != SR:
                x = resample(x, SR / sr)
        _sample_cache[key] = x
    return _sample_cache[key]


def _shorten(x: np.ndarray, d: float) -> np.ndarray:
    n = min(len(x), int(d * SR))
    y = x[:n].copy()
    f = min(n, int(0.06 * SR))
    if f:
        y[-f:] *= np.linspace(1, 0, f)
    return y


def recorded(name: str) -> np.ndarray | None:
    """step:<surface>:<n>, hit:<kind>:<n>, set:<kind>:<n> -> a recorded sound, or None (then the synth one is used)."""
    parts = name.split(":")
    if len(parts) < 2:
        return None
    what, arg = parts[0], parts[1]
    n = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
    if what == "step":
        grp = STEP_SAMPLE.get(arg)
        x = sample(grp, n) if grp else None
        if x is None:
            return None
        if arg == "dirt":                                    # the grass take minus its long rustle: a soft dry step
            x = _lp(_shorten(x, 0.22), 2)
        elif arg == "grass":
            x = _shorten(x, 0.35)
        return (x * 0.9).astype(np.float32)
    if what in ("hit", "set"):
        hit, soft, low = THING_HIT.get(arg, ("impactGeneric_light", "impactGeneric_light", 0.3))
        x = sample(hit if what == "hit" else soft, n)
        if x is None:
            return None
        out = np.zeros(len(x) + int(0.3 * SR), dtype=np.float32)
        put(out, x, 0.0, 1.0 if what == "hit" else 0.7)
        if low:                                              # weight you feel more than hear
            put(out, sfx("thud"), 0.0, low * (0.8 if what == "hit" else 0.45))
        return out
    return None


# ================================================================ sound effects
def sfx(name: str, dur: float = 0.0) -> np.ndarray:
    if ":" in name:
        rec = recorded(name)
        if rec is not None:
            return rec
        name = {"step": "step", "hit": "thud", "set": "thud"}.get(name.split(":")[0], "thud")
    if name == "ding":
        t = _t(2.2)
        y = sum(a * np.sin(2 * np.pi * 1318 * p * t) * np.exp(-t * dcy) for a, p, dcy in ((1, 1, 1.6), (0.5, 2.0, 3), (0.3, 2.76, 5), (0.15, 5.4, 9)))
        return (y * 0.5).astype(np.float32)
    if name == "boing":
        t = _t(0.45)
        f = 180 + 260 * (1 - np.exp(-t * 8)) + 35 * np.sin(2 * np.pi * 14 * t)
        return (np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 6) * 0.6).astype(np.float32)
    if name == "pop":
        t = _t(0.09)
        f = 900 - 6000 * t
        return (np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 45) * 0.6).astype(np.float32)
    if name == "whoosh":
        d = 0.6
        t = _t(d)
        n = _noise(d, 9)
        k = np.sin(np.pi * t / d) ** 2
        return (_lp(n, 6) * k * 0.35 + _lp(n, 30) * k * 0.4).astype(np.float32)
    if name == "thud":
        t = _t(0.4)
        f = 40 + 90 * np.exp(-t * 25)
        return (np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 11) * 0.9 + _lp(_noise(0.4, 2), 40) * np.exp(-t * 30) * 1.5).astype(np.float32)
    if name == "alarm":                                                    # a master-alarm beeping: two tones, 3 s
        d = max(1.0, min(dur or 3.0, 6.0))
        t = _t(d)
        tone = np.where((t * 2.6) % 1.0 < 0.5, 880.0, 660.0)
        gate = ((t * 5.2) % 1.0 < 0.8).astype(np.float32)
        y = (np.sign(np.sin(2 * np.pi * np.cumsum(tone) / SR)) * 0.5 + np.sin(2 * np.pi * np.cumsum(tone) / SR) * 0.5) * gate
        return (_lp(y, 3) * 0.16 * np.minimum(1, (d - t) / 0.2)).astype(np.float32)
    if name == "ring":
        d = 0.9
        t = _t(d)
        gate = (np.sin(2 * np.pi * 22 * t) > 0).astype(np.float32)
        y = (np.sin(2 * np.pi * 2100 * t) + 0.5 * np.sin(2 * np.pi * 3300 * t)) * gate * np.minimum(1, (d - t) / 0.1)
        return (_lp(y, 3) * 0.28).astype(np.float32)
    if name == "tick":
        t = _t(0.05)
        return (_hp(_noise(0.05, 4)) * np.exp(-t * 120) * 0.8).astype(np.float32)
    if name == "sparkle":
        out = np.zeros(int(0.9 * SR), dtype=np.float32)
        for k, m in enumerate((84, 88, 91, 96, 100)):
            put(out, glock(note_hz(m), 0.5), k * 0.06, 0.18)
        return out
    if name in ("slide_up", "slide_down"):
        t = _t(0.45)
        a, b = (500, 1400) if name == "slide_up" else (1400, 380)
        f = a * (b / a) ** (t / 0.45)
        return (np.sin(2 * np.pi * np.cumsum(f) / SR) * np.sin(np.pi * t / 0.45) * 0.28).astype(np.float32)
    if name == "sting":
        out = np.zeros(int(2.4 * SR), dtype=np.float32)
        for m in (52, 55, 58, 64):                                                      # a diminished stab
            put(out, strings(note_hz(m), 1.6), 0, 0.12)
            put(out, pluck(note_hz(m - 12), 1.5, 0.6), 0, 0.2)
        put(out, kick(0.6), 0, 0.8)
        return out
    if name == "rimshot":
        out = np.zeros(int(0.9 * SR), dtype=np.float32)
        put(out, snare(), 0, 0.6)
        put(out, snare(), 0.16, 0.6)
        put(out, kick(), 0.42, 0.7)
        put(out, hat(0.5) * 3, 0.42, 0.7)
        put(out, _hp(_noise(0.5, 8)) * np.exp(-_t(0.5) * 5) * 0.12, 0.42, 1.0)
        return out
    if name == "crickets":
        d = 1.6
        t = _t(d)
        gate = ((np.sin(2 * np.pi * 30 * t) > 0.2) * (np.sin(2 * np.pi * 1.6 * t) > 0)).astype(np.float32)
        return (np.sin(2 * np.pi * 4400 * t) * gate * 0.12 * np.minimum(1, (d - t) / 0.2)).astype(np.float32)
    if name == "wah_wah":
        out = np.zeros(int(2.6 * SR), dtype=np.float32)
        for k, m in enumerate((55, 54, 53, 52)):
            d = 0.5 if k < 3 else 1.2
            t = _t(d)
            f = note_hz(m) * (1 + 0.012 * np.sin(2 * np.pi * 6 * t * (k == 3)))
            y = sum((0.6 / h) * np.sin(2 * np.pi * np.cumsum(f * h) / SR) for h in range(1, 8))
            env = np.minimum(1, t / 0.05) * np.minimum(1, (d - t) / 0.1)
            put(out, (y * env * 0.18).astype(np.float32), k * 0.5)
        return out
    if name == "heartbeat":
        out = np.zeros(int(1.6 * SR), dtype=np.float32)
        for k in range(2):
            put(out, kick(0.3), k * 0.8, 0.6)
            put(out, kick(0.3), k * 0.8 + 0.22, 0.45)
        return out
    if name == "zip":
        t = _t(0.18)
        f = 700 + 4000 * t / 0.18
        return (np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 8) * 0.25 + _hp(_noise(0.18, 6)) * 0.1).astype(np.float32)
    if name == "steps":
        d = max(0.3, dur)
        out = np.zeros(int(d * SR), dtype=np.float32)
        k = 0
        while k * 0.17 < d - 0.05:
            put(out, kick(0.08), k * 0.17, 0.22)
            put(out, hat(0.04), k * 0.17, 0.45)
            k += 1
        return out
    if name == "scratch":
        t = _t(0.5)
        n = _noise(0.5, 11)
        return (_lp(n, 4) * np.abs(np.sin(2 * np.pi * 6 * t)) * 0.5 * np.minimum(1, (0.5 - t) / 0.05)).astype(np.float32)
    if name == "gasp_hit":
        out = np.zeros(int(1.2 * SR), dtype=np.float32)
        for m in (48, 55, 60, 63):
            put(out, strings(note_hz(m), 0.6), 0, 0.1)
        put(out, kick(0.4), 0, 0.7)
        return out
    if name == "drumroll":
        d = max(0.8, dur or 1.2)
        out = np.zeros(int((d + 0.5) * SR), dtype=np.float32)
        k = 0
        while k * 0.045 < d:
            put(out, snare(0.08), k * 0.045, 0.15 + 0.15 * k * 0.045 / d)
            k += 1
        put(out, kick(), d, 0.8)
        return out
    if name == "boom":
        t = _t(2.2)
        y = _lp(_noise(2.2, 21), 60) * 6 * np.exp(-t * 2.2) + np.sin(2 * np.pi * (38 + 40 * np.exp(-t * 6)) * t) * np.exp(-t * 2.5)
        return (np.tanh(y * 1.5) * 0.8).astype(np.float32)
    if name == "thunder":
        t = _t(3.0)
        y = _lp(_noise(3.0, 22), 90) * 8 * (np.exp(-t * 1.2) + 0.5 * np.exp(-((t - 0.6) ** 2) * 20))
        return (np.tanh(y) * 0.7).astype(np.float32)
    if name == "crackle":
        d = max(1.5, dur or 3.0)
        out = np.zeros(int(d * SR), dtype=np.float32)
        out += _lp(_noise(d, 23), 40) * 0.25
        r = np.random.default_rng(24)
        for at in r.uniform(0, d - 0.05, int(d * 14)):
            put(out, _hp(_noise(0.02, int(at * 1000))) * np.exp(-_t(0.02) * 200) * r.uniform(0.3, 1.0), at)
        return out * 0.6
    if name == "bell_toll":
        t = _t(3.5)
        y = sum(a * np.sin(2 * np.pi * 220 * p * t) * np.exp(-t * dcy) for a, p, dcy in ((1, 1, 0.8), (0.6, 2.4, 1.2), (0.4, 3.0, 1.6), (0.25, 4.2, 2.4)))
        return (y * 0.35).astype(np.float32)
    if name in ("waves", "wind"):
        d = max(2.0, dur or 3.0)
        t = _t(d)
        n = _lp(_noise(d, 25 if name == "waves" else 26), 30 if name == "waves" else 12)
        swell = 0.6 + 0.4 * np.sin(2 * np.pi * (0.25 if name == "waves" else 0.4) * t)
        env = np.minimum(1, t / 0.5) * np.minimum(1, (d - t) / 0.5)
        return (n * swell * env * (2.5 if name == "waves" else 1.6)).astype(np.float32)
    if name == "splash":
        t = _t(0.8)
        return (_hp(_noise(0.8, 27)) * 0.5 * np.exp(-t * 5) + _lp(_noise(0.8, 28), 20) * np.exp(-t * 6)).astype(np.float32)
    if name == "cheer":
        d = max(1.5, dur or 2.0)
        t = _t(d)
        y = _lp(_noise(d, 29), 5) * (1 + 0.3 * np.sin(2 * np.pi * 3 * t)) * np.minimum(1, t / 0.2) * np.minimum(1, (d - t) / 0.6)
        return (y * 0.9).astype(np.float32)
    if name == "paper":                                    # a folded sheet opened out: crisp crinkles, then a soft flap
        d = 0.75
        t = _t(d)
        rng = np.random.default_rng(41)
        gate = np.repeat(rng.random(int(d * 40) + 1) ** 3, SR // 40 + 1)[: len(t)]
        y = _hp(_hp(_noise(d, 41))) * gate * 0.15 * np.minimum(1, t / 0.03) * np.minimum(1, (d - t) / 0.2)
        flap = _lp(_noise(0.25, 42), 6) * np.exp(-_t(0.25) * 14) * 0.9
        out = np.zeros(int((d + 0.1) * SR), dtype=np.float32)
        put(out, y.astype(np.float32), 0.0)
        put(out, flap.astype(np.float32), 0.42)
        return out
    if name == "map_hit":                                  # a territory fills in: a soft low hit with a light shimmer on top
        out = np.zeros(int(1.6 * SR), dtype=np.float32)
        put(out, _lp(kick(0.5), 3) * 0.9, 0.0)
        for i, m in enumerate((72, 76, 79, 84)):
            put(out, glock(note_hz(m), 1.1) * 0.12, 0.03 + i * 0.05)
        return out
    if name == "quill":
        t = _t(0.7)
        return (_hp(_noise(0.7, 30)) * 0.25 * (np.sin(2 * np.pi * 7 * t) > 0) * np.minimum(1, (0.7 - t) / 0.1)).astype(np.float32)
    if name == "hoofs":
        d = max(1.0, dur or 2.0)
        out = np.zeros(int(d * SR), dtype=np.float32)
        k = 0
        while k * 0.12 < d:
            put(out, kick(0.06) * 0.7 + 0, k * 0.12 + (0.04 if k % 2 else 0), 0.35)
            k += 1
        return out
    if name == "press":                                   # a wooden screw press: the screw groans as it turns, then the platen bites
        d = max(0.8, dur or 1.2)
        out = np.zeros(int((d + 0.5) * SR), dtype=np.float32)
        t = _t(d)
        f = 70 + 40 * t / d + 18 * np.sin(2 * np.pi * 2.6 * t)
        groan = np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * _lp(np.abs(_noise(d, 61)), 3)
        put(out, (_lp(groan, 4) * 0.22 * np.sin(np.pi * t / d) ** 0.5).astype(np.float32), 0.0)
        hit = sample("impactWood_heavy", 2)
        put(out, hit if hit is not None else sfx("thud"), d - 0.05, 0.9)
        return out
    if name == "paper":                                   # a sheet peeled off the type / lifted up
        d = 0.5
        t = _t(d)
        y = _hp(_noise(d, 62)) * (np.sin(np.pi * t / d) ** 2) * (0.6 + 0.4 * np.sin(2 * np.pi * 23 * t))
        return (y * 0.25).astype(np.float32)
    if name == "creak":
        t = _t(0.9)
        f = 120 + 60 * np.sin(2 * np.pi * 1.2 * t)
        return (np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * 0.08 * np.sin(np.pi * t / 0.9)).astype(np.float32)
    if name == "engine":                                   # a small early petrol engine: a fast uneven chug plus propeller whir
        d = max(1.0, dur or 3.0)
        t = _t(d)
        rate = 18 + 4 * np.minimum(1, t / 1.0)
        ph = np.cumsum(rate) / SR
        pulse = np.maximum(0, np.sin(2 * np.pi * ph)) ** 6
        y = _lp(_noise(d, 41), 10) * pulse * 3.0 + np.sin(2 * np.pi * 52 * t) * pulse * 0.25
        whir = _lp(_noise(d, 42), 4) * (0.4 + 0.2 * np.sin(2 * np.pi * 9 * t)) * 0.35
        env = np.minimum(1, t / 0.4) * np.minimum(1, (d - t) / 0.4)
        return (np.tanh((y + whir) * 1.4) * env * 0.5).astype(np.float32)
    if name == "click":                                    # a camera shutter
        out = np.zeros(int(0.35 * SR), dtype=np.float32)
        put(out, _hp(_noise(0.03, 43)) * np.exp(-_t(0.03) * 150) * 0.9, 0)
        put(out, _hp(_noise(0.04, 44)) * np.exp(-_t(0.04) * 120) * 0.7, 0.09)
        put(out, kick(0.08) * 0.3, 0.0)
        return out
    if name == "crunch":                                   # wood and fabric breaking
        d = 0.9
        out = np.zeros(int(d * SR), dtype=np.float32)
        r = np.random.default_rng(45)
        for at in sorted(r.uniform(0, 0.5, 9)):
            put(out, _hp(_noise(0.05, int(at * 1e4))) * np.exp(-_t(0.05) * 60) * r.uniform(0.4, 0.9), at)
        put(out, sfx("thud") * 0.8, 0.02)
        return out
    if name == "hammer":
        d = max(0.6, dur or 1.4)
        out = np.zeros(int(d * SR), dtype=np.float32)
        k = 0
        while k * 0.42 < d - 0.05:
            put(out, kick(0.06) * 0.5 + 0, k * 0.42, 0.6)
            put(out, (np.sin(2 * np.pi * 1900 * _t(0.12)) * np.exp(-_t(0.12) * 40)).astype(np.float32), k * 0.42, 0.25)
            k += 1
        return out
    if name == "coin":                                     # a thumb-flicked coin spinning in the air
        t = _t(0.9)
        y = np.sin(2 * np.pi * 3200 * t) * np.exp(-t * 6) * (0.5 + 0.5 * np.sin(2 * np.pi * 26 * t))
        return (y * 0.22).astype(np.float32)
    if name == "dig":
        d = max(0.6, dur or 1.5)
        out = np.zeros(int(d * SR), dtype=np.float32)
        k = 0
        while k * 0.5 < d - 0.1:
            put(out, _lp(_noise(0.25, 50 + k), 8) * np.exp(-_t(0.25) * 12) * 1.4, k * 0.5)
            k += 1
        return out
    if name == "step":                                     # one footfall (timed to the drawn foot landing)
        t = _t(0.12)
        return (_lp(_noise(0.12, 61), 6) * np.exp(-t * 55) * 1.2 + np.sin(2 * np.pi * (90 + 60 * np.exp(-t * 40)) * t) * np.exp(-t * 35) * 0.5).astype(np.float32)
    if name == "scrape":                                   # stone or wood dragged over a floor
        d = max(0.3, dur or 1.0)
        t = _t(d)
        n = _lp(_hp(_noise(d, 62)), 3)
        rough = 0.6 + 0.4 * np.abs(np.sin(2 * np.pi * 7 * t + np.sin(2 * np.pi * 1.3 * t) * 3))
        env = np.minimum(1, t / 0.06) * np.minimum(1, (d - t) / 0.12)
        return (n * rough * env * 0.55 + _lp(_noise(d, 63), 25) * env * 0.5).astype(np.float32)
    if name == "stone_crack":                              # a heavy stone hits the floor and splits
        out = np.zeros(int(1.4 * SR), dtype=np.float32)
        put(out, sfx("thud") * 1.2, 0)
        for k, g in ((0, 0.9), (3, 0.5)):                   # recorded stone knocks (Kenney) under the synth crack
            x = sample("impactMining", k)
            if x is not None:
                put(out, x, 0.012 * k, g)
        t = _t(0.25)
        put(out, (_hp(_noise(0.25, 64)) * np.exp(-t * 30) * 0.9).astype(np.float32), 0.0)
        for k, at in enumerate((0.02, 0.05, 0.09, 0.16)):
            put(out, (_hp(_noise(0.05, 65 + k)) * np.exp(-_t(0.05) * 70) * 0.5).astype(np.float32), at)
        tt = _t(1.2)
        put(out, (_lp(_noise(1.2, 70), 12) * np.exp(-tt * 3) * 0.35).astype(np.float32), 0.05)    # grit settling
        return out
    if name == "car_start":                                # starter whirr, then the engine catches
        out = np.zeros(int(2.0 * SR), dtype=np.float32)
        t = _t(0.7)
        whirr = np.sin(2 * np.pi * np.cumsum(30 + 8 * np.sin(2 * np.pi * 9 * t)) / SR) * (np.sin(2 * np.pi * 9 * t) > 0)
        put(out, (_lp(whirr.astype(np.float32), 4) * 0.35), 0)
        put(out, sfx("engine", 1.3) * 1.2, 0.6)
        return out
    if name == "car_door":
        out = np.zeros(int(0.6 * SR), dtype=np.float32)
        put(out, kick(0.2) * 0.8, 0)
        put(out, (_hp(_noise(0.06, 72)) * np.exp(-_t(0.06) * 60) * 0.6).astype(np.float32), 0)
        return out
    if name == "strain":                                   # wood creaking and grit under a heavy load (people stay silent)
        d = max(0.4, dur or 1.0)
        t = _t(d)
        f = 140 + 50 * np.sin(2 * np.pi * 0.9 * t)
        y = np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * 0.05 * np.minimum(1, t / 0.2) * np.minimum(1, (d - t) / 0.2)
        return (_lp(y.astype(np.float32), 6) + _lp(_noise(d, 73), 30) * 0.15).astype(np.float32)
    if name == "tada":
        out = np.zeros(int(1.8 * SR), dtype=np.float32)
        for m in (60, 64, 67, 72):
            put(out, pluck(note_hz(m), 0.2, 1.5), 0, 0.15)
            put(out, pad(note_hz(m), 1.4, 0.02), 0.18, 0.06)
        return out
    return np.zeros(int(0.1 * SR), dtype=np.float32)


# ================================================================ the mix
FX_LEVEL = 0.2        # all sound effects (0.55, then 0.39 on 2026-11-29; 2026-12-04 Joey: background sounds "way too loud", ~6 dB down)
AMBIENT = {"waves", "wind", "crackle", "rain", "crowd", "cheer"}   # long beds under a scene: quieter still
AMBIENT_LEVEL = 0.5       # extra drop for those beds (the sea was the loudest thing after the voice)
MUSIC_LEVEL = 0.2         # 0.42 until 2026-11-30, 0.3 until 2026-12-04


DUCK_HOLD = 0.7    # seconds: a pause shorter than this keeps the music down (2026-12-19: it swelled in every
                   # 0.1-0.3 s gap between lines and pumped, so the narration sounded choppy)


def speech_mask(timeline: dict, n: int) -> np.ndarray:
    """1 while the narrator speaks, also through short pauses between lines."""
    speech = np.zeros(n, dtype=np.float32)
    spans = sorted((ln["t0"], ln["t1"]) for ln in timeline["lines"])
    for i, (a, b) in enumerate(spans):
        if i + 1 < len(spans) and 0 < spans[i + 1][0] - b < DUCK_HOLD:
            b = spans[i + 1][0]
        speech[int(a * SR): int(b * SR)] = 1.0
    return speech


def mix(timeline: dict, audio_dir: Path, out: Path, seed: int) -> dict:
    """Dialogue + music (ducked under speech) + effects -> one 48 kHz stereo WAV. Returns level numbers."""
    total = timeline["duration"]
    n = int(total * SR)
    dia = np.zeros(n, dtype=np.float32)
    for ln in timeline["lines"]:
        x, sr = sf.read(str(audio_dir / ln["wav"]), dtype="float32")
        if x.ndim > 1:
            x = x.mean(axis=1)
        if sr != SR:
            x = resample(x, SR / sr)
        put(dia, x, ln["t0"], 1.0)
    fx = np.zeros(n, dtype=np.float32)
    for s in timeline["sfx"]:
        t0, name, gain = s[0], s[1], s[2] if len(s) > 2 else 0.8
        put(fx, sfx(name, s[3] if len(s) > 3 else 0.0), t0, gain * FX_LEVEL * (AMBIENT_LEVEL if name in AMBIENT else 1.0))
    mus = music_track(timeline, seed) * MUSIC_LEVEL
    # ducking: music drops while anyone is speaking (fast down, slow back up)
    speech = speech_mask(timeline, n)
    hop = 480
    sm = speech[::hop].copy()
    g = np.zeros_like(sm)
    cur = 0.0
    for i, v in enumerate(sm):
        cur += (v - cur) * (0.5 if v > cur else 0.06)
        g[i] = cur
    gi = np.interp(np.arange(n) / hop, np.arange(len(g)), g)
    duck = 1 - 0.8 * gi
    fx_duck = 1 - 0.75 * gi                        # sound effects dip under the narrator too, so no word is drowned
    m = dia + fx * fx_duck.astype(np.float32) + mus * duck.astype(np.float32)
    peak = float(np.max(np.abs(m))) or 1.0
    out.parent.mkdir(parents=True, exist_ok=True)
    m = master(m, out)
    st = np.stack([m, m], axis=1)
    sf.write(str(out), st, SR, subtype="PCM_16")

    def db(x):
        return round(20 * math.log10(max(float(np.sqrt(np.mean(x ** 2))) if len(x) else 0.0, 1e-9)), 1)
    sp = speech > 0
    return {"peak_before_limit": round(peak, 3), "dialogue_db": db(dia[sp]) if sp.any() else -200,
            "music_under_speech_db": db((mus * duck)[sp]) if sp.any() else -200, "music_alone_db": db(mus[~sp]) if (~sp).any() else -200}


LOUDNESS_LUFS = -14.5      # YouTube/TikTok play at about -14; the verify step accepts -18 to -12


def lufs(x: np.ndarray, tmp: Path) -> float | None:
    """Integrated loudness (EBU R128) of a mono mix, measured by ffmpeg."""
    import subprocess
    sf.write(str(tmp), x, SR, subtype="FLOAT")
    try:
        p = subprocess.run([str(paths.ffmpeg()), "-hide_banner", "-nostats", "-i", str(tmp), "-af", "ebur128", "-f", "null", "-"],
                           capture_output=True, text=True, creationflags=getattr(paths, "NO_WINDOW", 0))
        m = re.findall(r"I:\s+(-?[\d.]+) LUFS", p.stderr)
        return float(m[-1]) if m else None
    except Exception:
        return None
    finally:
        tmp.unlink(missing_ok=True)


def master(m: np.ndarray, out: Path) -> np.ndarray:
    """One loudness for every episode, then a look-ahead limiter instead of squashing peaks (no distortion,
    no clipping). Falls back to plain peak normalising if ffmpeg cannot measure."""
    from . import voice
    m = m.astype(np.float32)
    m = m * (0.5 / max(float(np.max(np.abs(m))), 1e-6))
    lu = lufs(m, out.with_name(out.stem + "_measure.wav"))
    if lu is not None:
        m = m * 10 ** ((LOUDNESS_LUFS - lu) / 20)
    m = voice.limit(m, SR, ceiling=10 ** (-2.0 / 20), look=0.006)
    pk = float(np.max(np.abs(m)))
    if pk > 0.8:
        m = m * (0.8 / pk)
    return voice.fade_edges(m, SR, 4)


def silences(wav: Path, min_len: float = 1.2, floor_db: float = -48) -> list[list[float]]:
    """Stretches of near-silence longer than min_len seconds."""
    x, sr = sf.read(str(wav), dtype="float32")
    if x.ndim > 1:
        x = x.mean(axis=1)
    hop = sr // 20
    n = len(x) // hop
    r = np.sqrt((x[: n * hop].reshape(n, hop) ** 2).mean(axis=1))
    quiet = 20 * np.log10(np.maximum(r, 1e-9)) < floor_db
    out, start = [], None
    for i, q in enumerate(list(quiet) + [False]):
        if q and start is None:
            start = i
        elif not q and start is not None:
            if (i - start) * hop / sr >= min_len:
                out.append([round(start * hop / sr, 2), round(i * hop / sr, 2)])
            start = None
    return out
