"""Make the animation + voice preview (2026-11-29) without the AI review step, so no AI calls are spent.
Kept apart from the automatic queue: works in pilots/stone-1950, delivers to output/Pilots/stone-1950 (the publisher only
reads output/Ep NNN - ...).   .venv\\Scripts\\python.exe pilots\\make_preview.py [voices|timeline|final|all]"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from toon import paths, pipeline  # noqa: E402



def main():
    # make_preview.py [step] [script.json name]   (default: the Stone of Destiny preview; 2026-11-30: any script)
    step = sys.argv[1] if len(sys.argv) > 1 else "all"
    NAME = sys.argv[3] if len(sys.argv) > 3 else "stone-1950"
    src = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "pilots" / "stone-1950-script.json"
    work = ROOT / "pilots" / NAME
    work.mkdir(parents=True, exist_ok=True)
    s = json.loads(src.read_text(encoding="utf-8"))
    s.setdefault("_writer", "given script (preview)")
    paths.write_json(work / "script.json", s)
    ep = pipeline.Episode(int(s["number"]), progress=lambda st, pct, msg="": print(f"[{st} {pct:5.1f}%] {msg}", flush=True),
                          budget=lambda *a, **k: False, workdir=work, outdir=paths.OUTPUT / "Pilots" / NAME)
    for st in ("voices", "timeline", "preview", "review", "final", "verify", "package"):
        if step in ("voices", "all") and st == "voices":
            ep.undo_from("voices") if "voices" in ep.state["done"] else None
        if step == "timeline" and st == "timeline":
            ep.undo_from("timeline")
        if step == "final" and st == "final":
            ep.undo_from("final")
    if step in ("voices", "all"):
        ep.voices()
    if step in ("voices", "timeline", "all"):
        ep.timeline()
        tl = ep.tl()
        print("duration", tl["duration"], "lines", [(round(l["t0"], 2), round(l["t1"], 2)) for l in tl["lines"]])
        print("levels", ep.state.get("levels"))
    if step in ("final", "all"):
        ep.state["done"] = [d for d in ep.state["done"] if d not in ("final", "verify", "package")] + ["preview", "review"]
        ep.save()
        ep.final()
        ep.verify()
        print(json.dumps(ep.state.get("verify"), indent=1)[:3000])
        out = ep.package()
        print("DELIVERED", out)


if __name__ == "__main__":
    main()
