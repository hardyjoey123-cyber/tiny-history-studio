"""Cartoon Studio command line:  python -m toon <command>

  run [--boot]        start the studio (status page + daily worker). --boot: started by Windows, no browser
  stop | pause | resume
  status              print what the studio is doing
  open                open the status page
  make <n> [script]   make episode n now, in this window (script: a JSON file; otherwise the writer makes one)
  pilot <script> <name>  a test episode kept apart in output/Pilots (never posted)
  cloud               one studio shift on GitHub Actions
  farm-piece <job> <n> <folder>  (GitHub render farm, started by a shift) draw one piece of a 3D episode
  weekly [now]        join the week's Shorts into one long video for Joey to upload (the cloud does it on Sundays)
  sync                (this PC, when the cloud makes the episodes) fetch the cloud's memory and new episodes
  sheets              redraw the character and location sheets
  experiment          rewrite feedback/experiment.md (which improvements the next five Shorts used, numbers at the same age)
  connect-codex       connect the local Codex CLI to your ChatGPT plan
  codex-status        check ChatGPT sign-in without making a model call
  restart             stop the running studio, wait for it, and start the updated version
  connect-youtube     one-time: let the studio read the channel's watch-time numbers (read-only, free)
  analytics           fetch watch-time numbers now (feedback/youtube-studio.csv)
  coach [now]         the Shorts Coach: numbers + online advice -> lessons the writer follows (feedback/coach-report.md)
  same-age <A> <B> [hours]  compare two groups of episodes (comma lists, e.g. 20,21 22,23) at the same age on
                      stayed-to-watch and average % viewed (default 48 h)
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path


def say(*a):
    if sys.stdout:
        print(*a, flush=True)


def main(argv: list[str]) -> int:
    from . import paths
    cmd = argv[0] if argv else "run"
    if cmd == "connect-codex":
        from . import codex_cli
        return codex_cli.connect()
    if cmd == "codex-status":
        from . import codex_cli
        status = codex_cli.login_status()
        say(status["message"])
        return 0 if status["ready"] else 1
    if cmd == "connect-youtube":
        from . import analytics
        return analytics.connect(say)
    if cmd == "analytics":
        from . import analytics
        say(analytics.refresh(force=True))
        return 0
    if cmd == "restart":
        import subprocess
        import time
        from . import worker
        old = paths.read_json(paths.DATA / "studio.json", {}) or {}
        say(worker.remote("stop"))
        deadline = time.monotonic() + 140
        while old.get("pid") and worker.pid_alive(old["pid"]):
            if time.monotonic() >= deadline:
                say("The studio is still stopping. Wait for its current step, then try again.")
                return 1
            time.sleep(1)
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        subprocess.Popen([str(pythonw if pythonw.exists() else sys.executable), "-m", "toon", "run"],
                         cwd=paths.ROOT, creationflags=paths.NO_WINDOW)
        say("Cartoon Studio restarted with the updated settings.")
        return 0
    if cmd == "run":
        from . import worker
        return worker.run(boot="--boot" in argv)
    if cmd in ("stop", "pause", "resume"):
        from . import worker
        say(worker.remote(cmd))
        return 0
    if cmd == "status":
        from . import worker
        say(json.dumps(worker.status(), indent=1)[:4000])
        return 0
    if cmd == "open":
        import webbrowser
        webbrowser.open(f"http://127.0.0.1:{paths.config()['server']['port']}")
        return 0
    if cmd == "coach":                       # coach [now]: once a day by itself (cloud shift); "now" runs it again today
        from . import budget, coach
        cfg = paths.config()
        say(coach.run(lambda: budget.take(cfg), cfg, force="now" in argv))
        if coach.REPORT.exists():
            say(coach.REPORT.read_text(encoding="utf-8"))
        return 0
    if cmd == "experiment":
        from . import experiment
        say(experiment.write_md())
        return 0
    if cmd == "sheets":
        from . import sheets
        sheets.all_sheets()
        say("sheets drawn in", paths.SERIES)
        return 0
    if cmd == "farm-piece":                  # farm-piece <job.json> <piece> <folder>: one piece of a 3D render-farm job (GitHub)
        from . import farm
        farm.draw_piece(Path(argv[1]), int(argv[2]), Path(argv[3]))
        return 0
    if cmd == "cloud":                       # one shift on GitHub Actions (see toon/cloud.py and .github/workflows/studio.yml)
        from . import cloud
        return cloud.run()
    if cmd == "weekly":                      # weekly [now]: join the week's Shorts into one long video (Sundays by itself)
        from . import weekly
        rec = weekly.make(force="now" in argv)
        say(f"made {rec['folder']} ({len(rec['episodes'])} episodes, {rec['seconds']:.0f} s)" if rec else
            "nothing made (not Sunday, already made today, or too few new episodes: see data/studio.log)")
        return 0
    if cmd == "same-age":                  # same-age <A> <B> [hours]: the opening test (2026-11-30 pilot brief)
        from . import pilotkit
        r = pilotkit.same_age(argv[1].split(","), argv[2].split(","), int(argv[3]) if len(argv) > 3 else 48)
        say(json.dumps(r, indent=1))
        return 0
    if cmd == "sync":                      # this PC follows the cloud: fetch its memory and download new episodes
        from . import follow
        say(follow.sync())
        return 0
    if cmd == "pilot":                       # pilot <script.json> <name>: a test episode, kept apart and never posted
        from . import budget, pipeline
        s = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        name = argv[2]
        work = paths.ROOT / "pilots" / name
        work.mkdir(parents=True, exist_ok=True)
        s.setdefault("_writer", "given script")
        paths.write_json(work / "script.json", s)
        ep = pipeline.Episode(int(s.get("number", 0)), progress=lambda st, pct, msg="": say(f"[{st} {pct:5.1f}%] {msg}"),
                              budget=budget.take, workdir=work, outdir=paths.OUTPUT / "Pilots" / name)
        out = ep.run()
        say("FINISHED:", out)
        return 0
    if cmd == "redo-line":                   # redo-line <episode number or work folder> <line> [<line>...]: a new take of
        from . import pipeline              # those narration lines only (next run re-records them, rebuilds the mix)
        where = argv[1]
        work = Path(where) if not where.isdigit() else paths.ep_dir(int(where))
        if not (work / "state.json").exists():
            say(f"no episode work folder at {work}")
            return 1
        st = paths.read_json(work / "state.json", {})
        tune = st.setdefault("tune", {})
        takes = {int(k): int(v) for k, v in (tune.get("takes") or {}).items()}
        for a in argv[2:]:
            i = int(a) - 1
            takes[i] = takes.get(i, 0) + 1
        tune["takes"] = {str(k): v for k, v in takes.items()}
        st["done"] = [x for x in st.get("done", []) if pipeline.STAGES.index(x) < pipeline.STAGES.index("voices")]
        paths.write_json(work / "state.json", st)
        say(f"lines {', '.join(argv[2:])} get a new take next time this episode is made (takes: {tune['takes']})")
        return 0
    if cmd == "make":
        from . import budget, pipeline
        n = int(argv[1])
        d = paths.ep_dir(n)
        d.mkdir(parents=True, exist_ok=True)
        if len(argv) > 2:
            s = json.loads(Path(argv[2]).read_text(encoding="utf-8"))
            s["number"] = n
            s.setdefault("_writer", "given script")
            paths.write_json(d / "script.json", s)
        elif not (d / "script.json").exists():
            from . import writer
            writer.write_episode(n, budget.take)
        ep = pipeline.Episode(n, progress=lambda st, pct, msg="": say(f"[{st} {pct:5.1f}%] {msg}"), budget=budget.take)
        out = ep.run()
        say("FINISHED:", out)
        return 0
    say(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
