"""The Louisiana Purchase map-format test Short (2026-11-30). Never posted: works in pilots/louisiana-1803 and delivers
to output/Pilots/louisiana-1803 (the publisher only reads output/Ep NNN - ...). No AI calls (the review is done by hand).

  .venv\\Scripts\\python.exe pilots\\make_louisiana.py takes      two takes (dry / surprised) of the hook and the reveal
  .venv\\Scripts\\python.exe pilots\\make_louisiana.py voices     record the narration (uses the chosen takes' tones)
  .venv\\Scripts\\python.exe pilots\\make_louisiana.py timeline   time shots, captions and sound to the recording
  .venv\\Scripts\\python.exe pilots\\make_louisiana.py final      draw, encode, check and deliver
  .venv\\Scripts\\python.exe pilots\\make_louisiana.py all
"""
import copy
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from toon import audio, paths, pipeline, voice  # noqa: E402

NAME = "louisiana-1803"
SCRIPT = ROOT / "pilots" / "louisiana-1803-script.json"
TAKE_LINES = {"hook": ["America went to buy one city: New Orleans.", "France offered a whole territory instead."],
              "reveal": ["Did America want the whole of Louisiana?"]}
TAKE_TONES = {"dry": {"hook": ["calm", "wry"], "reveal": ["calm"]},
              "surprised": {"hook": ["hook", "reveal"], "reveal": ["reveal"]}}


def f0_track(x: np.ndarray, sr: int) -> np.ndarray:
    """Rough pitch per 40 ms frame (autocorrelation, 70-300 Hz), voiced frames only."""
    hop, win = int(sr * 0.02), int(sr * 0.04)
    out = []
    for a in range(0, len(x) - win, hop):
        f = x[a:a + win] * np.hanning(win)
        if np.sqrt(np.mean(f ** 2)) < 0.02:
            continue
        ac = np.correlate(f, f, "full")[win - 1:]
        lo, hi = int(sr / 300), int(sr / 70)
        k = lo + int(np.argmax(ac[lo:hi]))
        if ac[k] > 0.35 * ac[0]:
            out.append(sr / k)
    return np.array(out)


def takes():
    base = json.loads(SCRIPT.read_text(encoding="utf-8"))
    tdir = ROOT / "pilots" / NAME / "takes"
    outdir = paths.OUTPUT / "Pilots" / NAME / "voice-takes"
    outdir.mkdir(parents=True, exist_ok=True)
    report = []
    for take, tones in TAKE_TONES.items():
        for part, lines in TAKE_LINES.items():
            s = copy.deepcopy(base)
            s["shots"] = [{"id": part, "scene": base["shots"][0]["scene"], "cam": {"on": "map"},
                           "beats": [{"type": "line", "who": "narrator", "text": t, "tone": tn,
                                      "stress": ["whole"] if "whole" in t else ["one"]} for t, tn in zip(lines, tones[part])]}]
            d = tdir / take / part
            d.mkdir(parents=True, exist_ok=True)
            res = voice.record(s, d)
            wavs = [d / r["wav"] for r in res]
            x = np.concatenate([sf.read(w)[0] for w in wavs])
            if x.ndim > 1:
                x = x.mean(axis=1)
            sr = sf.info(wavs[0]).samplerate
            f0 = f0_track(x.astype(np.float32), sr)
            semis = float(12 * np.log2(np.percentile(f0, 95) / np.percentile(f0, 5))) if len(f0) > 10 else 0.0
            heard = " ".join(w[2] for r in res for w in (r.get("words") or []))
            sf.write(outdir / f"{part}-{take}.wav", x, sr)
            report.append({"take": take, "part": part, "tones": tones[part], "seconds": round(len(x) / sr, 2),
                           "pitch_range_semitones": round(semis, 1), "median_hz": round(float(np.median(f0)), 1) if len(f0) else None,
                           "heard": heard})
            print(report[-1], flush=True)
    paths.write_json(outdir / "takes.json", report)


def episode():
    work = ROOT / "pilots" / NAME
    work.mkdir(parents=True, exist_ok=True)
    s = json.loads(SCRIPT.read_text(encoding="utf-8"))
    s.setdefault("_writer", "given script (map-format test)")
    paths.write_json(work / "script.json", s)
    return pipeline.Episode(int(s["number"]), progress=lambda st, pct, msg="": print(f"[{st} {pct:5.1f}%] {msg}", flush=True),
                            budget=lambda *a, **k: False, workdir=work, outdir=paths.OUTPUT / "Pilots" / NAME)


def main():
    step = sys.argv[1] if len(sys.argv) > 1 else "all"
    if step == "takes":
        takes()
        return
    ep = episode()
    if step in ("voices", "all"):
        ep.undo_from("voices") if "voices" in ep.state["done"] else None
        ep.voices()
    if step in ("voices", "timeline", "all"):
        if "timeline" in ep.state["done"]:
            ep.undo_from("timeline")
        ep.timeline()
        tl = ep.tl()
        print("duration", tl["duration"])
        for sh in tl["shots"]:
            print(f"  {sh['id']:10s} {sh['t0']:6.2f} - {sh['t1']:6.2f}")
        for ln in tl["lines"]:
            print(f"  {ln['t0']:6.2f} {ln['t1']:6.2f}  {ln['text']}")
    if step in ("final", "all"):
        ep.state["done"] = [d for d in ep.state["done"] if d not in ("preview", "review", "final", "verify", "package")] + ["preview", "review"]
        ep.save()
        ep.final()
        ep.verify()
        print(json.dumps(ep.state.get("verify"), indent=1)[:3000])
        out = ep.package()
        print("DELIVERED", out)


if __name__ == "__main__":
    main()
