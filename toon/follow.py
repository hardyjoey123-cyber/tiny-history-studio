"""This PC following the cloud studio ([cloud] producer = "github"): GitHub makes and posts the episodes, this computer
only copies the studio's memory and the finished episodes down, so the status page and the output folder stay current.
Nothing here posts anything or changes the cloud."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from . import paths

STATE = ["data/queue.json", "data/posts.json", "data/budget.json", "series/continuity.json", "feedback"]


def gh() -> str | None:
    p = shutil.which("gh") or r"C:\Program Files\GitHub CLI\gh.exe"
    return p if Path(p).exists() or shutil.which("gh") else None


def sync() -> str:
    root = paths.ROOT
    if not (root / ".git").exists():
        return "not set up yet (this folder is not linked to GitHub)"
    f = paths.run(["git", "-C", root, "fetch", "-q", "origin"])
    if f.returncode != 0:
        return "could not reach GitHub: " + (f.stderr or "")[-160:]
    paths.run(["git", "-C", root, "checkout", "origin/main", "--"] + STATE)      # the cloud's memory wins
    exe = gh()
    if not exe:
        return "memory updated; episodes not downloaded (the GitHub command gh is not installed)"
    r = paths.run([exe, "release", "list", "--limit", "60", "--json", "tagName,name"], cwd=str(root))
    try:
        rel = json.loads(r.stdout or "[]")
    except ValueError:
        return "memory updated; could not list the episodes on GitHub"
    got = []
    for x in rel:
        name = x.get("name") or x["tagName"]
        dest = paths.OUTPUT / name
        if not name.startswith("Ep ") or (dest.exists() and any(dest.glob("*.mp4"))):
            continue
        dest.mkdir(parents=True, exist_ok=True)
        d = paths.run([exe, "release", "download", x["tagName"], "-D", str(dest), "--clobber"], cwd=str(root))
        if d.returncode == 0:
            got.append(name)
    return "memory updated; downloaded: " + (", ".join(got) if got else "nothing new")
