"""3D speed test on a GitHub computer (2026-12-14). GitHub's free computers have no graphics chip, so this tries the
ways Blender can still draw there and times each one on the same two frames of the 3D test scene:

  eevee        EEVEE (the fast engine), plain background mode
  eevee-xvfb   EEVEE inside a pretend screen (xvfb-run), the old trick for computers with no display
  cycles       Cycles on the CPU with a denoiser (always works, usually slow)

Usage:  python toon3d/bench/run.py <blender> <faces folder> <out folder>
Writes <out>/bench.json and the frames; prints a summary for the run log.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
BLOCKY = HERE.parent / "blocky.py"


def run(name: str, blender: str, faces: str, out: Path, engine: str, wrap: list[str], samples: int, size=(1080, 1920)) -> dict:
    d = out / name
    d.mkdir(parents=True, exist_ok=True)
    plan = json.loads((HERE / "plan.json").read_text(encoding="utf-8"))
    plan.update(faces=faces, out=str(d), engine=engine, samples=samples, size=list(size))
    pf = d / "plan.json"
    pf.write_text(json.dumps(plan), encoding="utf-8")
    cmd = wrap + [blender, "-b", "--factory-startup", "-P", str(BLOCKY), "--", str(pf)]
    t0 = time.time()
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=1500)
        log, code = r.stdout + r.stderr, r.returncode
    except subprocess.TimeoutExpired as e:
        log, code = (e.stdout or "") if isinstance(e.stdout, str) else "", "timeout"
    took = time.time() - t0
    (d / "log.txt").write_text(log, encoding="utf-8", errors="replace")
    frames = sorted(p.name for p in d.glob("still_*.png"))
    # per-frame time from Blender's own "Time:" lines when it prints them
    times = [ln.split("Time:")[1].split("(")[0].strip() for ln in log.splitlines() if "Time:" in ln and "Saved" not in ln]
    res = {"name": name, "engine": engine, "samples": samples, "seconds_total": round(took, 1), "exit": code,
           "frames": frames, "render_times": times[-4:],
           "gpu_lines": [ln for ln in log.splitlines() if any(w in ln.lower() for w in ("gpu", "opengl", "egl", "llvmpipe", "vulkan"))][:8],
           "errors": [ln for ln in log.splitlines() if "error" in ln.lower() or "Traceback" in ln][:8]}
    print(json.dumps(res, indent=1), flush=True)
    return res


def main() -> None:
    blender, faces, out = sys.argv[1], sys.argv[2], Path(sys.argv[3])
    out.mkdir(parents=True, exist_ok=True)
    xv = ["xvfb-run", "-a", "-s", "-screen 0 1920x1080x24"] if shutil.which("xvfb-run") else []
    results = []
    if os.environ.get("BENCH_ROUND") == "2":                    # round 2: smaller pictures and fewer samples
        for name, size, smp in (("e720-s8", (720, 1280), 8), ("e720-s4", (720, 1280), 4), ("e540-s8", (540, 960), 8),
                                ("e1080-s4", (1080, 1920), 4), ("e720-s1", (720, 1280), 1)):
            results.append(run(name, blender, faces, out, "EEVEE", xv, smp, size))
    else:
        results.append(run("eevee", blender, faces, out, "EEVEE", [], 16))
        if xv:
            results.append(run("eevee-xvfb", blender, faces, out, "EEVEE", xv, 16))
        results.append(run("cycles", blender, faces, out, "CYCLES", [], 16))
    (out / "bench.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    print("\nSUMMARY (2 frames each, plus about 10-20 s to build the town):")
    for r in results:
        print(f"  {r['name']:12s} exit={r['exit']}  frames={len(r['frames'])}  total={r['seconds_total']} s  {r['render_times']}")
    print("cpus:", os.cpu_count())


if __name__ == "__main__":
    main()
