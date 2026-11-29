"""Before/after narrator comparison (2026-11-29): the same passage read by the old voice system (am_michael, one line at a
time, fixed 0.3 s gaps, linear resampling) and by the new storyteller system (as recorded for the stone-1950 preview,
with its real pauses). Both are set to the same loudness so only the delivery differs.
   .venv\\Scripts\\python.exe pilots\\voice_comparison.py  -> output/Pilots/stone-1950/voice-comparison.mp4 (+ .wav files)"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import skia
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from toon import audio, paths, voice  # noqa: E402
from toon.draw import font, text  # noqa: E402

SR = audio.SR
WORK = ROOT / "pilots" / "stone-1950"
OUT = paths.OUTPUT / "Pilots" / "stone-1950"
N_LINES = 5
tl = json.loads((WORK / "timeline.json").read_text(encoding="utf-8"))
lines = tl["lines"][:N_LINES]


def to_lufs(x, target=-16.0):
    lu = audio.lufs(x, WORK / "_cmp_measure.wav")
    return (x * 10 ** ((target - lu) / 20)).astype(np.float32) if lu is not None else x


# ---- new: the episode's own recordings at their timeline positions
t0 = lines[0]["t0"]
end = lines[-1]["t1"] + 0.6
new = np.zeros(int((end - t0) * SR), np.float32)
for ln in lines:
    x, _ = sf.read(str(WORK / "audio" / ln["wav"]), dtype="float32")
    audio.put(new, x, ln["t0"] - t0)
new = to_lufs(new)

# ---- old: the previous system, line by line
parts = []
tmp = WORK / "_old_line.wav"
for ln in lines:
    audio.speak("narrator", ln["text"], tmp)
    x, _ = sf.read(str(tmp), dtype="float32")
    parts += [x, np.zeros(int(0.3 * SR), np.float32)]
tmp.unlink(missing_ok=True)
old = to_lufs(np.concatenate(parts + [np.zeros(int(0.3 * SR), np.float32)]))

OUT.mkdir(parents=True, exist_ok=True)
sf.write(str(OUT / "voice-before.wav"), old, SR, subtype="PCM_16")
sf.write(str(OUT / "voice-after.wav"), new, SR, subtype="PCM_16")


def card(path, title, sub, lines_txt):
    surf = skia.Surface(1080, 1920)
    c = surf.getCanvas()
    c.clear(skia.Color(28, 26, 40))
    text(c, title, 540, 520, font("lilita", 120), (255, 214, 90), (20, 20, 30), 10)
    text(c, sub, 540, 640, font("lilita", 46), (230, 230, 240))
    y = 820
    for s in lines_txt:
        text(c, s, 540, y, font("lilita", 40), (200, 200, 214))
        y += 62
    surf.makeImageSnapshot().save(str(path), skia.kPNG)


card(WORK / "_before.png", "BEFORE", "old voice: am_michael, one line at a time",
     ["each line recorded alone", "same rhythm every sentence", "fixed 0.3 s gaps", '"1950" read as "nineteen hundred fifty"'])
card(WORK / "_after.png", "AFTER", "storyteller voice (Michael + Puck blend)",
     ["a thought recorded in one breath", "tone per line: hook, wry, reveal...", "stressed words, natural pauses",
      "years and names said right, cleaner sound"])
segs = []
for name, img, wav in (("before", WORK / "_before.png", OUT / "voice-before.wav"), ("after", WORK / "_after.png", OUT / "voice-after.wav")):
    seg = WORK / f"_cmp_{name}.mp4"
    subprocess.run([paths.ffmpeg(), "-y", "-loglevel", "error", "-loop", "1", "-framerate", "30", "-i", str(img), "-i", str(wav),
                    "-c:v", "libx264", "-tune", "stillimage", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                    "-shortest", str(seg)], check=True, creationflags=paths.NO_WINDOW)
    segs.append(seg)
lst = WORK / "_cmp.txt"
lst.write_text("".join(f"file '{s.as_posix()}'\n" for s in segs), encoding="utf-8")
subprocess.run([paths.ffmpeg(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy",
                str(OUT / "voice-comparison.mp4")], check=True, creationflags=paths.NO_WINDOW)
for f in segs + [lst, WORK / "_before.png", WORK / "_after.png"]:
    f.unlink(missing_ok=True)
print("before", round(len(old) / SR, 1), "s   after", round(len(new) / SR, 1), "s ->", OUT / "voice-comparison.mp4")
