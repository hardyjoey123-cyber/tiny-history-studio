"""Swap remade episodes in (2026-12-02, Joey: "i want everthing remade that hasent been posted yet with all the new
upgradens"). Run after pilots/remake_episodes.py.

  .venv\\Scripts\\python.exe pilots\\swap_remakes.py <number>=<slot> ...      e.g. 19=2026-12-03T11:00 21=2026-12-04T11:00

For each episode:
  1. Buffer: if the episode is already booked (status scheduled, not yet sent), that post is deleted and the remade
     video booked again for the same slot; otherwise the remade video is booked for the given slot. Buffer allows 2
     YouTube posts a day, so the old post is deleted first.
  2. data/posts.json gets the new booking (commit + push it so the cloud knows these slots are taken).
  3. The GitHub release ep-NNN gets the remade files in place of the old ones.
  4. output/Ep NNN - <title> is replaced by the remade folder; the old one goes to archive/replaced/.
Stops at the first Buffer problem and says what state the episode was left in.
"""
import datetime as dt
import json
import shutil
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from toon import follow, paths, publish  # noqa: E402

DELETE = "mutation($i: DeletePostInput!) { deletePost(input: $i) { __typename ... on MutationError { message } } }"


def gh_request(method: str, url: str, token: str, data: bytes | None = None, ctype: str | None = None) -> bytes:
    h = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "User-Agent": "tiny-history-studio"}
    if ctype:
        h["Content-Type"] = ctype
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    with urllib.request.urlopen(req, timeout=900) as r:
        return r.read()


def release(n: int) -> dict:
    return json.loads(follow._api(f"https://api.github.com/repos/{follow._repo()}/releases/tags/ep-{n:03d}", follow._token()))


def swap_release(n: int, src: Path) -> None:
    repo, tok = follow._repo(), follow._token()
    rel = release(n)
    for a in rel["assets"]:
        gh_request("DELETE", f"https://api.github.com/repos/{repo}/releases/assets/{a['id']}", tok)
    for f in sorted(src.iterdir()):
        if not f.is_file() or f.name == "before-after.jpg":
            continue
        name = f.name.replace(" ", ".").replace("'", ".")
        ctype = {".mp4": "video/mp4", ".png": "image/png", ".jpg": "image/jpeg", ".json": "application/json"}.get(f.suffix, "text/plain")
        gh_request("POST", f"https://uploads.github.com/repos/{repo}/releases/{rel['id']}/assets?name={urllib.parse.quote(name)}",
                   tok, f.read_bytes(), ctype)


def swap_folder(n: int, src: Path) -> Path:
    title = release(n)["name"]                                      # "Ep 019 - The First Strike in History"
    dst = paths.OUTPUT / title
    if dst.exists():
        arch = ROOT / "archive" / "replaced" / f"{title} (old look)"
        if arch.exists():
            shutil.rmtree(arch)
        shutil.move(str(dst), str(arch))
    shutil.copytree(src, dst)
    vid = next(dst.glob("*.mp4"))                                   # keep the name the follower and the publisher expect
    want = dst / f"Tiny History {title}.mp4"
    if vid != want:
        vid.rename(want)
    return dst


def book(n: int, folder: Path, slot: str, k: dict, p: dict, state: dict) -> str:
    at = dt.datetime.fromisoformat(slot)
    old = state.get(str(n)) or {}
    if old.get("status") in ("published", "sent_to_buffer", "check"):
        return f"ep{n}: not touched in Buffer (status {old.get('status')})"
    if old.get("status") == "scheduled" and old.get("buffer_id"):
        res = publish.gql(k, DELETE, {"i": {"id": old["buffer_id"]}}).get("deletePost") or {}
        if "Error" in str(res.get("__typename", "")):
            raise RuntimeError(f"ep{n}: Buffer would not delete the old post {old['buffer_id']}: {res}")
        state[str(n)] = {**old, "status": "failed", "error": "old-look post deleted for the remake; booking the remake next"}
        publish.save(state)
        time.sleep(3)
    video = sorted(folder.glob("*.mp4"))[0]
    post = publish.read_post(folder)
    url = publish.host(video, f"tinyhistory/ep{n:03d}", k)
    inp = {"channelId": p["youtube_channel_id"], "text": post["text"], "schedulingType": "automatic",
           "mode": "customScheduled", "needsApproval": False, "source": "tinyhistory",
           "dueAt": dt.datetime.fromtimestamp(at.timestamp(), dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z"),
           "assets": [{"video": {"url": url}}],
           "metadata": {"youtube": {"title": post["title"], "privacy": p["privacy"], "madeForKids": False,
                                    "categoryId": str(p["category_id"]), "notifySubscribers": True,
                                    "embeddable": True, "license": "youtube"}}}
    res = publish.gql(k, publish.CREATE, {"input": inp}).get("createPost") or {}
    bp = res.get("post") or {}
    if not bp.get("id"):
        state[str(n)] = {"status": "failed", "day": at.date().isoformat(), "slot": slot, "title": post["title"],
                         "error": f"remake booking refused: {res.get('message') or res.get('__typename')}"}
        publish.save(state)
        raise RuntimeError(f"ep{n}: Buffer refused the booking: {res}")
    state[str(n)] = {"status": "scheduled", "day": at.date().isoformat(), "slot": slot, "title": post["title"],
                     "buffer_id": str(bp["id"]), "due_ts": at.timestamp(), "next_check": at.timestamp() + 120, "error": "",
                     "remade": dt.date.today().isoformat()}
    publish.save(state)
    time.sleep(3)
    return f"ep{n}: booked {slot} (Buffer post {bp['id']})"


def main():
    cfg = paths.config()
    p = publish.settings(cfg)
    k = publish.keys(p)
    for arg in sys.argv[1:]:
        n_, slot = arg.split("=") if "=" in arg else (arg, "")     # no slot: not booked yet, leave Buffer alone
        n = int(n_)
        src = paths.OUTPUT / "Pilots" / f"remake-ep{n:03d}"
        if not list(src.glob("*.mp4")) or not (src / "post.txt").exists():
            print(f"ep{n}: no finished remake in {src}; skipped", flush=True)
            continue
        state = publish.load()
        if slot:
            print(book(n, src, slot, k, p, state), flush=True)
        elif (state.get(str(n)) or {}).get("status") in ("scheduled", "published", "sent_to_buffer", "check"):
            print(f"ep{n}: already booked in Buffer; give a slot (n=slot) to replace that booking. Skipped.", flush=True)
            continue
        swap_release(n, src)
        print(f"ep{n}: GitHub release ep-{n:03d} now holds the remake", flush=True)
        print(f"ep{n}: output folder {swap_folder(n, src).name} replaced (old one in archive/replaced)", flush=True)


if __name__ == "__main__":
    main()
