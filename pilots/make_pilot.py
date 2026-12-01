"""Make a pilot with the full pilot brief (2026-11-30): two voice takes of the opening and reveal, audio check, the usual
preview, a second version of the same opening with an action close-up, first-second phone strips, a shot list with
reveal timestamps, and sources. Never posted: works in pilots/<name> and delivers to output/Pilots/<name> (the publisher
only reads output/Ep NNN - ...). No AI calls (the AI review step is skipped; the checks below are measured).

  .venv\\Scripts\\python.exe pilots\\make_pilot.py all <script.json> <name>
  steps: takes | voices | final | closeup | all

The script may hold "closeup_cam": the camera of shot 1 for the action close-up version (default: tight on the first
shot's hands/object).
"""
import copy
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from toon import package, paths, pilotkit, pipeline  # noqa: E402


def log(st, pct, msg=""):
    print(f"[{st} {pct:5.1f}%] {msg}", flush=True)


def episode(work: Path, out: Path, script: dict) -> pipeline.Episode:
    work.mkdir(parents=True, exist_ok=True)
    script.setdefault("_writer", "given script (pilot)")
    paths.write_json(work / "script.json", script)
    return pipeline.Episode(int(script["number"]), progress=log, budget=lambda *a, **k: False, workdir=work, outdir=out)


def render(ep: pipeline.Episode, from_stage: str = "timeline"):
    if from_stage in ep.state["done"]:
        ep.undo_from(from_stage)
    if "voices" not in ep.state["done"]:
        ep.voices()
    ep.timeline()
    ep.state["done"] = [d for d in ep.state["done"] if d not in ("preview", "review", "final", "verify", "package")] + ["preview", "review"]
    ep.save()
    ep.final()


def cut(src: Path, dst: Path, seconds: float):
    subprocess.run([str(paths.ffmpeg()), "-v", "error", "-y", "-i", str(src), "-t", f"{seconds:.2f}", "-c:v", "libx264", "-crf", "18",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", str(dst)], check=True, creationflags=paths.NO_WINDOW)


def side_by_side(a: Path, b: Path, dst: Path):
    vf = ("[0:v]scale=540:960,drawtext=text='USUAL':x=20:y=20:fontsize=40:fontcolor=white:borderw=3[l];"
          "[1:v]scale=540:960,drawtext=text='ACTION CLOSE-UP':x=20:y=20:fontsize=40:fontcolor=white:borderw=3[r];[l][r]hstack[v]")
    p = subprocess.run([str(paths.ffmpeg()), "-v", "error", "-y", "-i", str(a), "-i", str(b), "-filter_complex", vf, "-map", "[v]",
                        "-map", "0:a", "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", str(dst)],
                       creationflags=paths.NO_WINDOW)
    if p.returncode:                                         # ffmpeg built without drawtext: same, without the labels
        vf = "[0:v]scale=540:960[l];[1:v]scale=540:960[r];[l][r]hstack[v]"
        subprocess.run([str(paths.ffmpeg()), "-v", "error", "-y", "-i", str(a), "-i", str(b), "-filter_complex", vf, "-map", "[v]",
                        "-map", "0:a", "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", str(dst)],
                       check=True, creationflags=paths.NO_WINDOW)


def main():
    step = sys.argv[1] if len(sys.argv) > 1 else "all"
    src = Path(sys.argv[2])
    name = sys.argv[3]
    work, out = ROOT / "pilots" / name, paths.OUTPUT / "Pilots" / name
    out.mkdir(parents=True, exist_ok=True)
    base = json.loads(src.read_text(encoding="utf-8"))
    report_file = work / "takes-report.json"

    if step in ("takes", "all"):
        work.mkdir(parents=True, exist_ok=True)
        rep = pilotkit.record_takes(base, work, out)
        paths.write_json(report_file, rep)
        (out / "voice-takes.md").write_text(pilotkit.takes_md(rep), encoding="utf-8")
        print(json.dumps({k: v["chosen"] for k, v in rep.items()}))

    rep = paths.read_json(report_file, None)
    script = pilotkit.apply_takes(base, rep) if rep else base

    if step in ("voices", "final", "all"):
        ep = episode(work, out, copy.deepcopy(script))
        if step in ("voices", "all") and "voices" in ep.state["done"]:
            ep.undo_from("voices")
        render(ep)
        ep.verify()
        print(json.dumps(ep.state.get("verify"), indent=1)[:2000])
        video = ep.package()
        tl = ep.tl()
        sl = out / "shot-list.md"
        sl.write_text(sl.read_text(encoding="utf-8") + "\n" + pilotkit.reveals_md(script, tl), encoding="utf-8")
        (out / "audio-check.md").write_text(pilotkit.audio_check_md(pilotkit.audio_check(work, tl, script)), encoding="utf-8")
        pilotkit.first_second_strip(work / "final.mp4", out / "first-second-usual.jpg", "Usual framing: 0.0-1.0 s at phone size")
        print("DELIVERED", video)

    if step in ("closeup", "all"):
        cw = ROOT / "pilots" / (name + "-closeup")
        if cw.exists():
            shutil.rmtree(cw)
        cw.mkdir(parents=True)
        for part in ("audio", "shots"):
            shutil.copytree(work / part, cw / part)
        shutil.copy2(work / "state.json", cw / "state.json")
        s2 = copy.deepcopy(script)
        first = s2["shots"][0]
        first["cam"] = s2.get("closeup_cam") or {**first.get("cam", {}), "frame": "hands", "zoom": 2.4}
        first["does"] = "ACTION CLOSE-UP version: " + first.get("does", "")
        ep2 = episode(cw, out / "_closeup", s2)
        render(ep2)
        tl1 = paths.read_json(work / "timeline.json", {})
        end = tl1["shots"][1]["t1"] if len(tl1["shots"]) > 1 else 6.0       # the opening = the hook and the question shot
        cut(work / "final.mp4", out / "opening-usual.mp4", end)
        cut(cw / "final.mp4", out / "opening-closeup.mp4", end)
        side_by_side(out / "opening-usual.mp4", out / "opening-closeup.mp4", out / "opening-compare.mp4")
        pilotkit.first_second_strip(cw / "final.mp4", out / "first-second-closeup.jpg", "Action close-up: 0.0-1.0 s at phone size")
        shutil.copy2(cw / "final.mp4", out / "preview-closeup-opening.mp4")
        shutil.rmtree(out / "_closeup", ignore_errors=True)
        print("OPENINGS", out)


if __name__ == "__main__":
    main()
