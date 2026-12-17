"""Render farm on GitHub (2026-12-14) for the 3D look.

GitHub's free computers have no graphics chip, so one of them needs 10-13 s per 3D frame: a 40 s episode would take
hours. The repository is public, so GitHub lends up to 20 computers at once for free. The studio shift therefore splits
the frames to draw into equal pieces, starts the "farm" workflow (.github/workflows/farm.yml) with one computer per
piece, waits, and joins the pieces back into the normal shot files. Everything else (writing, voice, review, booking)
stays in the shift.

How the pieces travel: the shift saves the job (the timeline + who draws what) as one file on the branch "farm-jobs"
(GitHub's contents API; small, no keys inside), the farm computers read it from there, and hand their video pieces back
as run artifacts that the shift downloads with `gh run download`.

Only used on GitHub (TOON_FARM=github in studio.yml). On the PC the shots are drawn one by one by Blender itself.
"""
from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from . import paths

BRANCH = "farm-jobs"
WORKFLOW = "farm.yml"
JOB_RE = re.compile(r"^[A-Za-z0-9_.-]{1,80}$")


def enabled() -> bool:
    return os.environ.get("TOON_FARM") == "github" and bool(os.environ.get("GITHUB_REPOSITORY")) and bool(shutil.which("gh"))


def computers() -> int:
    return max(1, min(19, int(os.environ.get("TOON_FARM_COMPUTERS", "16"))))


# ---------------------------------------------------------------- splitting the work
def split(sizes: list[tuple[int, int]], n: int) -> list[list[dict]]:
    """sizes = [(shot index, frames to draw)]. Returns n (or fewer) pieces of about equal size; a piece is a list of
    segments {"shot", "k0", "k1"} (frames k0..k1-1 of that shot). Long shots are cut between pieces."""
    total = sum(f for _, f in sizes)
    if total == 0:
        return []
    n = max(1, min(n, total))
    per = -(-total // n)                                     # ceil
    pieces: list[list[dict]] = [[]]
    room = per
    for shot, frames in sizes:
        k = 0
        while k < frames:
            if room == 0:
                pieces.append([])
                room = per
            take = min(room, frames - k)
            if take < 8 and frames - k > take and pieces[-1]:    # avoid slivers: start a fresh piece instead
                pieces.append([])
                room = per
                take = min(room, frames - k)
            pieces[-1].append({"shot": shot, "k0": k, "k1": k + take})
            k += take
            room -= take
    return [p for p in pieces if p]


def part_name(seg: dict) -> str:
    return f"s{seg['shot']:02d}_k{seg['k0']:05d}.mp4"


# ---------------------------------------------------------------- the shift's side
def _gh(args: list[str], data: str | None = None, check: bool = True) -> str:
    p = subprocess.run(["gh", *args], input=data, capture_output=True, text=True, timeout=300)
    if check and p.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args[:3])} failed: {(p.stderr or p.stdout)[-300:]}")
    return p.stdout


def _repo() -> str:
    return os.environ["GITHUB_REPOSITORY"]


def _ensure_branch() -> None:
    repo = _repo()
    p = subprocess.run(["gh", "api", f"repos/{repo}/git/ref/heads/{BRANCH}"], capture_output=True, text=True, timeout=120)
    if p.returncode == 0:
        return
    sha = json.loads(_gh(["api", f"repos/{repo}/git/ref/heads/main"]))["object"]["sha"]
    _gh(["api", "-X", "POST", f"repos/{repo}/git/refs", "-f", f"ref=refs/heads/{BRANCH}", "-f", f"sha={sha}"])


def _put_job(job_id: str, job: dict) -> None:
    repo = _repo()
    body = {"message": f"farm job {job_id}", "branch": BRANCH,
            "content": base64.b64encode(json.dumps(job).encode("utf-8")).decode("ascii")}
    _gh(["api", "-X", "PUT", f"repos/{repo}/contents/jobs/{job_id}.json", "--input", "-"], data=json.dumps(body))


def _delete_job(job_id: str) -> None:
    repo = _repo()
    try:
        meta = json.loads(_gh(["api", f"repos/{repo}/contents/jobs/{job_id}.json?ref={BRANCH}"]))
        body = {"message": f"farm job {job_id} done", "branch": BRANCH, "sha": meta["sha"]}
        _gh(["api", "-X", "DELETE", f"repos/{repo}/contents/jobs/{job_id}.json", "--input", "-"], data=json.dumps(body))
    except Exception:
        pass                                                      # leftovers on the job branch do no harm


def _find_run(job_id: str, since: float, wait: float = 240) -> int:
    end = time.time() + wait
    while time.time() < end:
        out = _gh(["run", "list", "--workflow", WORKFLOW, "--limit", "30", "--json", "databaseId,displayTitle"], check=False)
        for r in json.loads(out or "[]"):
            if r.get("displayTitle") == f"farm {job_id}":
                return int(r["databaseId"])
        time.sleep(8)
    raise RuntimeError("the render farm did not start (no run found for " + job_id + ")")


def render(tl: dict, jobs: list[tuple[int, Path]], kind: str, scale: float, fps: int, step: int, preview: bool,
           progress=None, log=print) -> dict:
    """Draw these 3D shots on the farm. jobs = [(shot index, output mp4)]. Returns stats per shot hash."""
    from . import scene3d
    sizes = [(i, len(scene3d.shot_frames(tl, i, fps, step))) for i, _ in jobs]
    pieces = split(sizes, computers())
    if not pieces:
        return {}
    run_tag = os.environ.get("GITHUB_RUN_ID", str(int(time.time())))
    job_id = f"{run_tag}-{tl.get('number', 0)}-{kind}-{int(time.time()) % 100000}"
    assert JOB_RE.match(job_id)
    job = {"tl": tl, "pieces": pieces, "scale": scale, "fps": fps, "step": step, "preview": preview}
    _ensure_branch()
    _put_job(job_id, job)
    t0 = time.time()
    sha = os.environ.get("GITHUB_SHA") or json.loads(_gh(["api", f"repos/{_repo()}/git/ref/heads/main"]))["object"]["sha"]
    _gh(["workflow", "run", WORKFLOW, "--ref", "main", "-f", f"job_id={job_id}", "-f", f"sha={sha}",
         "-f", f"pieces={json.dumps(list(range(len(pieces))))}"])
    run_id = _find_run(job_id, t0)
    log(f"render farm: {len(pieces)} computers drawing {sum(f for _, f in sizes)} frames (run {run_id})")
    limit = float(os.environ.get("TOON_FARM_MINUTES", "75")) * 60
    while True:
        st = json.loads(_gh(["run", "view", str(run_id), "--json", "status,conclusion,jobs"], check=False) or "{}")
        if st.get("status") == "completed":
            break
        if progress:
            js = st.get("jobs") or []
            done = len([j for j in js if j.get("status") == "completed"])
            progress(done / max(1, len(pieces)) * 100, f"render farm: {done} of {len(pieces)} pieces drawn")
        if time.time() - t0 > limit:
            _gh(["run", "cancel", str(run_id)], check=False)
            raise RuntimeError(f"the render farm took longer than {limit / 60:.0f} minutes")
        time.sleep(20)
    if st.get("conclusion") != "success":
        raise RuntimeError(f"the render farm failed ({st.get('conclusion')}); see run {run_id}")
    dl = jobs[0][1].parent / f"_farm_{job_id}"
    shutil.rmtree(dl, ignore_errors=True)
    _gh(["run", "download", str(run_id), "-D", str(dl)])
    found = {f.name: f for f in dl.rglob("*.mp4")}
    stats_all = {}
    for f in dl.rglob("stats.json"):
        stats_all.update(paths.read_json(f, {}) or {})
    out_stats = {}
    for i, out in jobs:
        segs = sorted((s for p in pieces for s in p if s["shot"] == i), key=lambda s: s["k0"])
        files = []
        for s in segs:
            f = found.get(part_name(s))
            if f is None:
                raise RuntimeError(f"the render farm did not return {part_name(s)}")
            files.append(f)
        _join(files, out)
        st_ = [stats_all.get(part_name(s), {}) for s in segs]
        out_stats[tl["shots"][i]["hash"]] = {
            "frames": sum(x.get("frames", 0) for x in st_), "std_min": min([x.get("std_min", 999.0) for x in st_] or [999.0]),
            "diff_max": max([x.get("diff_max", 0.0) for x in st_] or [0.0]), "engine": "3d-farm"}
    shutil.rmtree(dl, ignore_errors=True)
    _delete_job(job_id)
    log(f"render farm: done in {(time.time() - t0) / 60:.1f} min")
    return out_stats


def _join(files: list[Path], out: Path) -> None:
    if len(files) == 1:
        shutil.copyfile(files[0], out)
        return
    lst = out.with_suffix(".parts.txt")
    lst.write_text("".join(f"file '{f.resolve().as_posix()}'\n" for f in files), encoding="utf-8")
    tmp = out.with_suffix(".join.mp4")
    p = paths.run([paths.ffmpeg(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", tmp])
    lst.unlink(missing_ok=True)
    if p.returncode != 0 or not tmp.exists():
        raise RuntimeError("joining the farm's pieces failed: " + (p.stderr or "")[-300:])
    os.replace(tmp, out)


# ---------------------------------------------------------------- a farm computer's side
def draw_piece(job_path: Path, piece: int, out_dir: Path) -> None:
    """python -m toon farm-piece <job.json> <piece> <out folder>: draw one piece of a farm job."""
    from . import scene3d
    job = json.loads(Path(job_path).read_text(encoding="utf-8"))
    tl = job["tl"]
    out_dir.mkdir(parents=True, exist_ok=True)
    stats = {}
    for seg in job["pieces"][piece]:
        f = out_dir / part_name(seg)
        t0 = time.time()
        stats[f.name] = scene3d.render_part(tl, seg["shot"], str(f), job["scale"], job["fps"], job["step"], job["preview"],
                                            part=(seg["k0"], seg["k1"]))
        print(f"piece {piece}: shot {seg['shot'] + 1} frames {seg['k0']}-{seg['k1'] - 1} in {time.time() - t0:.0f} s", flush=True)
    paths.write_json(out_dir / "stats.json", stats)
