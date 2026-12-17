"""Pocket TTS narrator worker (2026-12-16, Joey: "the voice sounds way too AI" -> free human-sounding voices).

Runs in its OWN Python (.venv-pocket), started by toon/voice.py exactly like toon/cb_worker.py:
    <.venv-pocket python> toon/pocket_worker.py job.json
job.json = {"voice": "peter_yearsley" (Pocket catalogue name) or a wav path, "items": [{"text": ..., "out": "path.wav"}, ...]}
Kyutai Pocket TTS: MIT code, CC-BY-4.0 weights; its catalogue voices were donated or are CC0. Every item is written as a
24 kHz mono 16-bit wav; one line per item. Imports nothing from the studio on purpose.
"""
import json
import os
import sys
import time

import numpy as np
import soundfile as sf


def main(job_path: str) -> int:
    job = json.loads(open(job_path, encoding="utf-8").read())
    import torch
    torch.set_num_threads(max(1, min(8, os.cpu_count() or 2)))
    from pocket_tts import TTSModel
    t0 = time.time()
    m = TTSModel.load_model()
    st = m.get_state_for_audio_prompt(job["voice"])
    print(f"model ready {time.time() - t0:.0f}s", flush=True)
    for it in job["items"]:
        torch.manual_seed(int(it.get("seed", 7)))
        x = m.generate_audio(st, it["text"]).detach().cpu().numpy().astype(np.float32).reshape(-1)
        if m.sample_rate != 24000:
            n = int(round(len(x) * 24000 / m.sample_rate))
            x = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)
        sf.write(it["out"], x, 24000, subtype="PCM_16")
        print(f"{time.time() - t0:.0f}s {it['text'][:50]}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
