"""The 3D test clip (2026-12-14): "The Line That Led Nowhere", about 12 seconds, blocky 3D look.

  .venv\\Scripts\\python.exe toon3d\\test_clip.py <work folder> [--percent 100] [--samples 32]

1. records the narrator with the studio's own voice (toon.voice, Chatterbox like the real episodes);
2. writes plan.json with the line times and runs Blender (toon3d/blocky.py) to render the frames;
3. burns in captions (Lilita One, white with a dark outline, key word yellow) and mixes voice + quiet music.
Never posted; the result is <work>/line-test-3d.mp4.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from toon import audio, voice  # noqa: E402
from toon3d import faces  # noqa: E402

BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe")
FPS = 30
LINES = [
    {"text": "One morning, Gus stopped in the square to tie his shoe.", "tone": "hook", "stress": ["shoe"], "key": ["SHOE"]},
    {"text": "A woman stopped behind him. Then a man stopped behind her.", "tone": "quick", "stress": ["behind"], "key": ["BEHIND"]},
    {"text": "By noon, the line wrapped around the whole town.", "tone": "tense", "stress": ["whole"], "key": ["WHOLE", "TOWN"]},
    {"text": "And nobody knew what they were waiting for... not even Gus.", "tone": "reveal", "stress": ["Gus"], "key": ["GUS"]},
]
GAP = 0.25          # seconds between lines
LEAD = 0.15         # silence before line 1
TAIL = 0.9          # the shocked face holds after the last word


def record(work: Path) -> tuple[list[dict], np.ndarray]:
    d = work / "voice"
    d.mkdir(parents=True, exist_ok=True)
    script = {"shots": [{"beats": [{"type": "line", **{k: v for k, v in ln.items() if k != "key"}}]} for ln in LINES]}
    res = voice.record(script, d)
    t = LEAD
    out, parts = [], [np.zeros(int(LEAD * audio.SR), np.float32)]
    for ln, r in zip(LINES, res):
        x, sr = sf.read(str(d / r["wav"]), dtype="float32")
        if x.ndim > 1:
            x = x.mean(axis=1)
        if sr != audio.SR:
            x = np.interp(np.linspace(0, len(x) - 1, int(len(x) * audio.SR / sr)), np.arange(len(x)), x).astype(np.float32)
        dur = len(x) / audio.SR
        words = [(t + a, t + b, w) for a, b, w in (r.get("words") or [])]
        out.append({"t0": t, "t1": t + dur, "words": words, **ln})
        parts += [x, np.zeros(int(GAP * audio.SR), np.float32)]
        t += dur + GAP
    return out, np.concatenate(parts)


def ass_time(t: float) -> str:
    cs = int(round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def captions(lines: list[dict], path: Path) -> None:
    """2-4 word chunks timed to the voice; the key words in yellow."""
    head = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n\n[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
            "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
            "Style: Cap,Lilita One,96,&H00FFFFFF,&H00FFFFFF,&H00201A1A,&H64000000,0,0,0,0,100,100,0,0,1,9,4,2,70,70,520,1\n"
            "Style: Hook,Lilita One,118,&H0046DEFF,&H0046DEFF,&H00201A1A,&H64000000,0,0,0,0,100,100,0,0,1,11,5,8,60,60,190,1\n\n"
            "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    ev = [f"Dialogue: 0,{ass_time(0.0)},{ass_time(2.0)},Hook,,0,0,0,,THE LINE\\NTO NOWHERE"]
    for ln in lines:
        words = ln["words"] or []
        texts = ln["text"].replace("...", " ").split()
        if len(words) != len(texts):                               # timing by share of letters when the recogniser differs
            n = sum(len(w) for w in texts)
            t, words = ln["t0"], []
            for w in texts:
                d = (ln["t1"] - ln["t0"]) * len(w) / n
                words.append((t, t + d, w))
                t += d
        else:
            words = [(a, b, w) for (a, b, _), w in zip(words, texts)]
        chunk = []
        for i, (a, b, w) in enumerate(words):
            chunk.append((a, b, w))
            end_here = len(chunk) >= 3 or w.endswith((".", ",", "?")) or i == len(words) - 1
            if end_here:
                t0 = chunk[0][0]
                t1 = words[i + 1][0] if i + 1 < len(words) else ln["t1"] + 0.15
                txt = " ".join((r"{\c&H0046DEFF&}" + x.upper().strip(".,") + r"{\c&H00FFFFFF&}")
                               if x.upper().strip(".,") in ln["key"] else x.upper().strip(".,") for _, _, x in chunk)
                ev.append(f"Dialogue: 0,{ass_time(t0)},{ass_time(t1)},Cap,,0,0,0,,{txt}")
                chunk = []
    path.write_text(head + "\n".join(ev) + "\n", encoding="utf-8")


def main():
    work = Path(sys.argv[1]).resolve()
    percent = int(sys.argv[sys.argv.index("--percent") + 1]) if "--percent" in sys.argv else 100
    samples = int(sys.argv[sys.argv.index("--samples") + 1]) if "--samples" in sys.argv else 32
    work.mkdir(parents=True, exist_ok=True)
    faces.write_all(work / "faces")
    saved = work / "voice" / "lines.json"
    if "--keep-voice" in sys.argv and saved.exists():                 # re-render the picture only
        lines = json.loads(saved.read_text(encoding="utf-8"))
        voice_track = sf.read(str(work / "voice" / "narration.wav"), dtype="float32")[0]
    else:
        lines, voice_track = record(work)
        saved.write_text(json.dumps(lines), encoding="utf-8")
        sf.write(str(work / "voice" / "narration.wav"), voice_track, audio.SR)
    seconds = lines[-1]["t1"] + TAIL
    print("lines:", [(round(l["t0"], 2), round(l["t1"], 2)) for l in lines], "total", round(seconds, 2))
    frames = work / "frames"
    shutil.rmtree(frames, ignore_errors=True)
    plan = {"fps": FPS, "seconds": seconds, "faces": str(work / "faces"), "out": str(frames), "percent": percent,
            "samples": samples, "lines": [{"t0": l["t0"], "t1": l["t1"]} for l in lines]}
    (work / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    subprocess.run([str(BLENDER), "-b", "--factory-startup", "-P", str(HERE / "blocky.py"), "--", str(work / "plan.json")],
                   check=True, stdout=subprocess.DEVNULL)
    # sound: the narrator over quiet mystery music
    n = int(seconds * audio.SR)
    v = np.zeros(n, np.float32)
    v[:min(n, len(voice_track))] = voice_track[:n]
    music = audio.music_segment("mystery", seconds, 7)[:n]
    mix = v.copy()
    mix[:len(music)] += 0.16 * music
    mix = np.clip(mix, -0.98, 0.98)
    sf.write(str(work / "sound.wav"), mix, audio.SR)
    captions(lines, work / "captions.ass")
    shutil.copy(HERE.parent / "assets" / "fonts" / "LilitaOne-Regular.ttf", work / "LilitaOne-Regular.ttf")
    out = work / "line-test-3d.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-framerate", str(FPS), "-i", "frames/f_%04d.png", "-i", "sound.wav",
                    "-vf", "scale=1080:1920:flags=lanczos,subtitles=captions.ass:fontsdir=.", "-c:v", "libx264", "-pix_fmt",
                    "yuv420p", "-crf", "18", "-preset", "medium", "-c:a", "aac", "-b:a", "192k", "-shortest", out.name],
                   cwd=work, check=True)
    print(out)


if __name__ == "__main__":
    main()
