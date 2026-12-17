"""Chatterbox narrator worker (2026-11-29, Joey chose "Chatterbox copying the channel voice").

Runs in its OWN Python (.venv-tts: Chatterbox needs an older numpy than the studio), started by toon/voice.py:
    <.venv-tts python> toon/cb_worker.py job.json
job.json = {"ref": "series/narrator-voice.wav", "seed": 7, "model": "chatterbox" | "turbo",
            "items": [{"text": ..., "exaggeration": 0.5, "cfg": 0.5, "out": "path.wav"}, ...]}
The model loads once per job; every item is written as a 24 kHz mono 16-bit wav. Prints one line per item.
Imports nothing from the studio on purpose.
"""
import json
import os
import sys
import time

import numpy as np
import soundfile as sf
import torch


def main(job_path: str) -> int:
    job = json.loads(open(job_path, encoding="utf-8").read())
    if os.environ.get("TOON_LOW_PRIORITY") == "1":
        try:
            if os.name == "nt":
                import ctypes
                ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)  # below normal
            else:
                os.nice(10)
        except Exception:
            pass
    torch.set_num_threads(max(1, min(8, os.cpu_count() or 2)))
    turbo = job.get("model") == "turbo"          # 2026-12-16: Chatterbox Turbo (acts [gasp], [laugh], [sigh] tags)
    t0 = time.time()
    if turbo:
        from chatterbox.tts_turbo import ChatterboxTurboTTS
        m = ChatterboxTurboTTS.from_pretrained(device="cpu")
        m.prepare_conditionals(job["ref"])
    else:
        from chatterbox.tts import ChatterboxTTS
        m = ChatterboxTTS.from_pretrained(device="cpu")
    print(f"model ready {time.time() - t0:.0f}s", flush=True)
    for it in job["items"]:
        torch.manual_seed(int(it.get("seed", job.get("seed", 7))))
        if turbo:
            w = m.generate(it["text"], temperature=0.8)
        else:
            w = m.generate(it["text"], audio_prompt_path=job.get("ref"), exaggeration=float(it.get("exaggeration", 0.5)),
                           cfg_weight=float(it.get("cfg", 0.5)))
        x = w.squeeze(0).detach().cpu().numpy().astype(np.float32)
        if m.sr != 24000:
            import torchaudio
            x = torchaudio.functional.resample(torch.from_numpy(x), m.sr, 24000).numpy()
        sf.write(it["out"], x, 24000, subtype="PCM_16")
        print(f"{time.time() - t0:.0f}s {it['text'][:50]}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
