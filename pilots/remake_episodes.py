"""Remake finished-but-not-posted episodes with the current drawing code (2026-12-02, Joey: "i want everthing remade that
hasent been posted yet with all the new upgradens").

  .venv\\Scripts\\python.exe pilots\\remake_episodes.py 19 20 21 ...

For each number: takes the episode's script.json from its GitHub release (ep-NNN), records the narration again here,
and renders it with today's look. Works in pilots/remake-epNNN and delivers to output/Pilots/remake-epNNN (never read by
the publisher). Swapping the result in (release files, Buffer booking, output/Ep NNN folder) is a separate step:
pilots/swap_remakes.py. No AI calls: the review step is skipped, the measured checks (verify) still run.
"""
import json
import sys
import time
import traceback
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def log(st, pct, msg=""):
    print(f"[{time.strftime('%H:%M:%S')} {st} {pct:5.1f}%] {msg}", flush=True)


def release_script(n: int) -> dict:
    from toon import follow
    repo, tok = follow._repo(), follow._token()
    rel = json.loads(follow._api(f"https://api.github.com/repos/{repo}/releases/tags/ep-{n:03d}", tok))
    a = next(a for a in rel["assets"] if a["name"] == "script.json")
    return json.loads(follow._api(a["url"], tok, accept="application/octet-stream"))


def remake(n: int) -> Path:
    from toon import paths, pipeline, stage
    work, out = ROOT / "pilots" / f"remake-ep{n:03d}", paths.OUTPUT / "Pilots" / f"remake-ep{n:03d}"
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    if not (work / "script.json").exists():
        s = release_script(n)
        errs = stage.validate(s)
        if errs:
            raise RuntimeError(f"ep{n}: script problems: {errs[:3]}")
        paths.write_json(work / "script.json", s)
    ep = pipeline.Episode(n, progress=log, budget=lambda *a, **k: False, workdir=work, outdir=out)
    if "voices" not in ep.state["done"]:
        ep.voices()
    if "timeline" not in ep.state["done"]:
        ep.timeline()
    for d in ("preview", "review"):
        if d not in ep.state["done"]:
            ep.state["done"].append(d)
    ep.save()
    if "final" not in ep.state["done"]:
        ep.final()
    if "verify" not in ep.state["done"]:
        ep.verify()
    if "package" not in ep.state["done"]:
        return ep.package()
    return Path(ep.state["output"])


def main():
    for a in sys.argv[1:]:
        n = int(a)
        t0 = time.time()
        try:
            p = remake(n)
            print(f"DONE ep{n}: {p} ({(time.time() - t0) / 60:.1f} min)", flush=True)
        except Exception as e:
            print(f"FAILED ep{n}: {e}\n{traceback.format_exc()}", flush=True)


if __name__ == "__main__":
    main()
