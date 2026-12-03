"""This PC following the cloud studio ([cloud] producer = "github"): GitHub makes and posts the episodes, this computer
only copies the studio's memory and the finished episodes down, so the status page and the output folder stay current.
Nothing here posts anything or changes the cloud.

Downloads use the GitHub command `gh` when it is installed, otherwise GitHub's web API with the sign-in git already has
(git credential manager), so nothing extra needs installing (2026-11-29)."""
from __future__ import annotations

import json
import re
import shutil
import urllib.request
from pathlib import Path

from . import paths

STATE = ["data/queue.json", "data/posts.json", "data/budget.json", "data/weekly.json", "data/buffer-meter.json", "series/continuity.json", "feedback"]


def gh() -> str | None:
    p = shutil.which("gh") or r"C:\Program Files\GitHub CLI\gh.exe"
    return p if Path(p).exists() or shutil.which("gh") else None


def dest_for(name: str) -> Path | None:
    """Where a release goes: 'Ep 012 - ...' -> output/Ep 012 - ...; 'Weekly 2026-12-06' -> output/Weekly/2026-12-06."""
    if name.startswith("Ep "):
        return paths.OUTPUT / name
    if name.startswith("Weekly "):
        return paths.OUTPUT / "Weekly" / name.split(" ", 1)[1]
    return None


def _repo() -> str | None:
    r = paths.run(["git", "-C", paths.ROOT, "remote", "get-url", "origin"])
    m = re.search(r"github\.com[/:]([^/]+/[^/.]+)", r.stdout or "")
    return m.group(1) if m else None


def _token() -> str | None:
    r = paths.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n", timeout=60)
    for line in (r.stdout or "").splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    return None


def _api(url: str, token: str, accept: str = "application/vnd.github+json") -> bytes:
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}", "Accept": accept,
                                               "User-Agent": "tiny-history-studio"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return r.read()


def download_api() -> list[str]:
    repo, token = _repo(), _token()
    if not repo or not token:
        raise RuntimeError("no GitHub sign-in found for downloads")
    got = []
    for rel in json.loads(_api(f"https://api.github.com/repos/{repo}/releases?per_page=60", token)):
        name = rel.get("name") or rel.get("tag_name", "")
        dest = dest_for(name)
        if dest is None or (dest.exists() and any(dest.glob("*.mp4"))):
            continue
        dest.mkdir(parents=True, exist_ok=True)
        for a in rel.get("assets") or []:
            data = _api(a["url"], token, "application/octet-stream")
            tmp = dest / (a["name"] + ".part")
            tmp.write_bytes(data)
            tmp.replace(dest / a["name"])
        got.append(name)
    return got


def sync() -> str:
    root = paths.ROOT
    if not (root / ".git").exists():
        return "not set up yet (this folder is not linked to GitHub)"
    f = paths.run(["git", "-C", root, "fetch", "-q", "origin"])
    if f.returncode != 0:
        return "could not reach GitHub: " + (f.stderr or "")[-160:]
    for p in STATE:                                   # one at a time: a file the cloud has not made yet must not block the rest
        paths.run(["git", "-C", root, "checkout", "origin/main", "--", p])      # the cloud's memory wins
    exe = gh()
    if not exe:
        try:
            got = download_api()
        except Exception as e:
            return f"memory updated; episodes not downloaded ({e.__class__.__name__}: {str(e)[:120]})"
        return "memory updated; downloaded: " + (", ".join(got) if got else "nothing new")
    r = paths.run([exe, "release", "list", "--limit", "60", "--json", "tagName,name"], cwd=str(root))
    try:
        rel = json.loads(r.stdout or "[]")
    except ValueError:
        return "memory updated; could not list the episodes on GitHub"
    got = []
    for x in rel:
        name = x.get("name") or x["tagName"]
        dest = dest_for(name)
        if dest is None or (dest.exists() and any(dest.glob("*.mp4"))):
            continue
        dest.mkdir(parents=True, exist_ok=True)
        d = paths.run([exe, "release", "download", x["tagName"], "-D", str(dest), "--clobber"], cwd=str(root))
        if d.returncode == 0:
            got.append(name)
    return "memory updated; downloaded: " + (", ".join(got) if got else "nothing new")
