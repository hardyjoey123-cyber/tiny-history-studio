"""2026-12-03 voice test (Joey: "the narration voice sounds really bad"): the same Ep 27 passage read 3 ways."""
import json, sys
from pathlib import Path
import numpy as np, soundfile as sf
from toon import voice
src = json.load(open(sys.argv[1], encoding="utf-8"))
out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
script = dict(src, shots=src["shots"][:4])                 # the first 4 shots: the opening with the hard names
real = voice.settings
CALM = {k: (0.45, 0.5) for k in voice.CB_TONES}
for name, engine, tones in (

                            ("C - plain voice (Kokoro, no copying)", "storyteller", None),):
    voice.settings = lambda e=engine: dict(real(), engine=e)
    old_tones = dict(voice.CB_TONES)
    if tones:
        voice.CB_TONES.update(tones)
    d = out / ("_work_" + name[0])
    res = voice.record(script, d)
    voice.CB_TONES.clear(); voice.CB_TONES.update(old_tones)
    parts = []
    for r in res:
        x, sr = sf.read(str(d / r["wav"]), dtype="float32")
        parts += [x, np.zeros(int(sr * max(0.25, float(r.get("gap") or 0.3))), np.float32)]
    sf.write(str(out / f"{name}.wav"), np.concatenate(parts), sr)
    print("done", name, flush=True)
