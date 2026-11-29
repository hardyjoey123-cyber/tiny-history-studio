"""Rebuild output/Ep NNN - Title/ delivery folders from the intact working copies in episodes/epNNN (2026-11-29, after a
test run against the real folder wiped output/). Copies each episode's own final.mp4 and remakes cover, captions,
post.txt, reports and phone check. With outdir set, deliver() does NOT touch series memory or the experiment log."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from toon import package, paths, pipeline  # noqa: E402


def main():
    done = []
    for d in sorted((ROOT / "episodes").glob("ep[0-9][0-9][0-9]")):
        n = int(d.name[2:])
        if not (d / "final.mp4").exists() or not (d / "script.json").exists() or not (d / "timeline.json").exists():
            print("skip", d.name, "(no final video)")
            continue
        ep = pipeline.Episode(n, workdir=d)
        title = ep.script.get("title", f"Episode {n}")
        folder = paths.OUTPUT / f"Ep {n:03d} - {package._safe(title)}"
        if folder.exists() and any(folder.glob("*.mp4")):
            print("exists", folder.name)
            continue
        ep.outdir = folder
        video = package.deliver(ep)
        done.append(video)
        print("rebuilt", video)
    print(len(done), "folders rebuilt")


if __name__ == "__main__":
    main()
