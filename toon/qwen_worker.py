"""Qwen3-TTS narrator worker (2026-12-16, Joey: "the voice sounds way too AI" -> free human-sounding voices).

Runs in its OWN Python (.venv-qwen), started by toon/voice.py exactly like toon/cb_worker.py:
    <.venv-qwen python> toon/qwen_worker.py job.json
job.json = {"clone": "series/voices/qwen-narrator.wav", "clone_text": "its words"  (2026-12-16, Joey's pick: voice 1,
               a voice Qwen designed from a description; the Base model reads every line in exactly that voice), OR
            "speaker": "aiden" (built-in voice), OR "design": "a written description of a new voice" (a new draw each time),
            "style": "how to read", "items": [{"text": ..., "out": "path.wav", "seed": 7}, ...]}
Qwen3-TTS (Apache-2.0). A designed voice copies nobody. Every item is written as a 24 kHz mono 16-bit wav; one line
per item. Imports nothing from the studio on purpose.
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
    from qwen_tts import Qwen3TTSModel
    t0 = time.time()
    clone = bool(job.get("clone"))
    design = not clone and not job.get("speaker")
    repo = ("Qwen/Qwen3-TTS-12Hz-1.7B-Base" if clone else "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign" if design
            else "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice")
    m = Qwen3TTSModel.from_pretrained(repo, device_map="cpu", dtype=torch.float32)
    prompt = m.create_voice_clone_prompt(ref_audio=job["clone"], ref_text=job["clone_text"]) if clone else None
    print(f"model ready {time.time() - t0:.0f}s", flush=True)
    for it in job["items"]:
        torch.manual_seed(int(it.get("seed", 7)))
        if clone:
            wavs, sr = m.generate_voice_clone(text=it["text"], language="English", voice_clone_prompt=prompt)
        elif design:
            wavs, sr = m.generate_voice_design(text=it["text"], instruct=job["design"], language="English")
        else:
            wavs, sr = m.generate_custom_voice(text=it["text"], speaker=job["speaker"], instruct=job.get("style") or None,
                                               language="English")
        x = np.asarray(wavs[0], dtype=np.float32).reshape(-1)
        if sr != 24000:
            n = int(round(len(x) * 24000 / sr))
            x = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)
        sf.write(it["out"], x, 24000, subtype="PCM_16")
        print(f"{time.time() - t0:.0f}s {it['text'][:50]}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
