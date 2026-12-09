"""Watch-time numbers straight from YouTube (added 2026-11-29, Joey: "do them all").

Buffer only gives views, likes and comments. How much of each Short people watched (average % viewed), the average
seconds watched and subscribers gained come from the free, read-only YouTube Analytics API on Joey's own channel.
They go into feedback/youtube-studio.csv, which the experiment table and the writer already read.

One-time connection (Joey, on this PC): `Connect YouTube numbers.bat` -> python -m toon connect-youtube.
It needs a free Google "OAuth client" (Desktop app) JSON in Downloads; see the README "YouTube watch-time numbers".
Keys: YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN in keys.env (never committed) and as GitHub secrets for the cloud.
Read-only scope; nothing is ever changed on the channel. Honest limits: YouTube's numbers arrive 1-3 days late, and
"stayed to watch" (swipe-away rate) is not in the API, so that column stays blank.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request

from . import paths

SCOPE = "https://www.googleapis.com/auth/yt-analytics.readonly"
TOKEN_URL = "https://oauth2.googleapis.com/token"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
REPORTS = "https://youtubeanalytics.googleapis.com/v2/reports"
KEYS = ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")
FIELDS = ["episode", "age_hours", "stayed_to_watch_pct", "avg_pct_viewed", "subs_gained", "avg_view_seconds", "views", "checked"]
MARKS = (24, 48, 168)
WINDOW = 18
EVERY = 6 * 3600                       # ask YouTube at most this often


def creds() -> dict:
    out = {}
    f = paths.ROOT / "keys.env"
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"')
    for k in KEYS:
        if os.environ.get(k, "").strip():
            out[k] = os.environ[k].strip()
    return {k: out.get(k, "") for k in KEYS}


def ready() -> bool:
    return all(creds().values())


def _post_form(url: str, data: dict) -> dict:
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Google said HTTP {e.code}: {e.read().decode()[:200]}")


def access_token(c: dict) -> str:
    j = _post_form(TOKEN_URL, {"client_id": c["YT_CLIENT_ID"], "client_secret": c["YT_CLIENT_SECRET"],
                               "refresh_token": c["YT_REFRESH_TOKEN"], "grant_type": "refresh_token"})
    if not j.get("access_token"):
        raise RuntimeError("Google did not give an access token (run 'Connect YouTube numbers.bat' again)")
    return j["access_token"]


def video_id(link: str) -> str | None:
    m = re.search(r"(?:v=|/shorts/|youtu\.be/)([A-Za-z0-9_-]{11})", link or "")
    return m.group(1) if m else None


def report(token: str, ids: list[str], start: str, end: str) -> dict[str, dict]:
    """{video id: {"views", "avg_view_seconds", "avg_pct_viewed", "subs_gained"}} for these videos, start..end."""
    q = urllib.parse.urlencode({"ids": "channel==MINE", "startDate": start, "endDate": end, "dimensions": "video",
                                "metrics": "views,averageViewDuration,averageViewPercentage,subscribersGained",
                                "filters": "video==" + ",".join(ids), "maxResults": 200})
    req = urllib.request.Request(f"{REPORTS}?{q}", headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            j = json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"YouTube Analytics said HTTP {e.code}: {e.read().decode()[:200]}")
    cols = [h["name"] for h in j.get("columnHeaders") or []]
    out = {}
    for row in j.get("rows") or []:
        r = dict(zip(cols, row))
        out[r["video"]] = {"views": r.get("views"), "avg_view_seconds": r.get("averageViewDuration"),
                           "avg_pct_viewed": round(float(r.get("averageViewPercentage") or 0), 1),
                           "subs_gained": r.get("subscribersGained")}
    return out


def read_rows() -> list[dict]:
    f = paths.FEEDBACK / "youtube-studio.csv"
    if not f.exists():
        return []
    with f.open(encoding="utf-8-sig") as fh:
        return [r for r in csv.DictReader(fh) if (r.get("episode") or "").strip()]


def _order(r: dict):
    a = str(r.get("age_hours") or "")
    return (int(r["episode"]), 9999 if a == "latest" else int(float(a)) if re.fullmatch(r"\d+(\.\d+)?", a) else 9998)


def write_rows(rows: list[dict]) -> None:
    paths.FEEDBACK.mkdir(parents=True, exist_ok=True)
    with (paths.FEEDBACK / "youtube-studio.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        for r in sorted(rows, key=_order):
            w.writerow({k: r.get(k, "") for k in FIELDS})


def merge(rows: list[dict], n: str, age_h: float, nums: dict, now: dt.datetime) -> list[dict]:
    """Keeps rows Joey typed in; replaces this episode's 'latest' row; adds a 24/48/168 h row once, inside its window."""
    new = {"episode": n, "stayed_to_watch_pct": "", "checked": now.isoformat(timespec="minutes"),
           **{k: nums.get(k, "") for k in ("avg_pct_viewed", "subs_gained", "avg_view_seconds", "views")}}
    rows = [r for r in rows if not (r["episode"] == n and r["age_hours"] == "latest")] + [{**new, "age_hours": "latest"}]
    have = {r["age_hours"] for r in rows if r["episode"] == n}
    for mark in MARKS:
        if mark <= age_h <= mark + WINDOW and str(mark) not in have:
            rows.append({**new, "age_hours": str(mark)})
    return rows


def refresh(now: dt.datetime | None = None, force: bool = False) -> str:
    """Fetch the numbers for every Short posted in the last 60 days. Returns a short note."""
    if not ready():
        return "not connected (run 'Connect YouTube numbers.bat' once)"
    now = now or dt.datetime.now()
    mark = paths.DATA / "analytics.json"
    last = (paths.read_json(mark, {}) or {}).get("at", 0)
    if not force and now.timestamp() - last < EVERY:
        return "checked recently"
    from . import publish
    cut = now - dt.timedelta(days=60)
    eps = {}
    for n, v in publish.load().items():
        # Buffer posts save "link"; Shorts scheduled by hand in YouTube Studio save "url"
        vid = video_id(v.get("link") or v.get("url") or "") if v.get("status") == "published" else None
        try:
            at = dt.datetime.fromisoformat(str(v.get("at") or "")[:19])
        except ValueError:
            continue
        if vid and at >= cut:
            eps[n] = (vid, at)
    if not eps:
        return "no posted Shorts with a YouTube link yet"
    start = min(a for _, a in eps.values()).date().isoformat()
    nums = report(access_token(creds()), [vid for vid, _ in eps.values()], start, now.date().isoformat())
    rows = read_rows()
    got = 0
    for n, (vid, at) in eps.items():
        if vid in nums:
            rows = merge(rows, str(n), (now - at).total_seconds() / 3600, nums[vid], now)
            got += 1
    write_rows(rows)
    paths.write_json(mark, {"at": now.timestamp(), "videos": got})
    try:
        from . import experiment, lengthtest
        experiment.write_md()
        lengthtest.write_md()
    except Exception:
        pass
    return f"watch-time numbers for {got} of {len(eps)} Shorts (YouTube's numbers are 1-3 days behind)"


# ------------------------------------------------------------------ one-time connection on Joey's PC
def _client_file():
    from pathlib import Path
    for folder in (paths.ROOT, Path.home() / "Downloads"):
        found = sorted(folder.glob("client_secret*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        if found:
            return found[0]
    return None


def _save_keys(values: dict) -> None:
    f = paths.ROOT / "keys.env"
    old = f.read_text(encoding="utf-8").splitlines() if f.exists() else []
    lines = [ln for ln in old if ln.split("=", 1)[0].strip() not in values] + [f"{k}={v}" for k, v in values.items()]
    f.write_text("\n".join(lines) + "\n", encoding="utf-8")


def connect(say=print) -> int:
    import http.server
    import secrets
    import shutil
    import subprocess
    import webbrowser
    cf = _client_file()
    if not cf:
        say("No Google client file found. Follow README 'YouTube watch-time numbers' steps 1-4 first: they end with a file\n"
            "called client_secret_....json in your Downloads folder.")
        return 1
    j = json.loads(cf.read_text(encoding="utf-8"))
    j = j.get("installed") or j.get("web") or {}
    cid, csec = j.get("client_id"), j.get("client_secret")
    if not cid or not csec:
        say(f"{cf.name} does not look like a Desktop-app OAuth client file.")
        return 1
    state = secrets.token_urlsafe(16)
    got: dict = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if qs.get("state", [""])[0] == state:
                got.update({k: v[0] for k, v in qs.items()})
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write("<h2>Done. Close this tab and go back to the black window.</h2>".encode())

        def log_message(self, *a):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    srv.timeout = 300
    redirect = f"http://127.0.0.1:{srv.server_port}"
    url = AUTH_URL + "?" + urllib.parse.urlencode({"client_id": cid, "redirect_uri": redirect, "response_type": "code",
                                                    "scope": SCOPE, "access_type": "offline", "prompt": "consent", "state": state})
    say("A browser tab opens. Sign in with the Google account that owns the Tiny History channel and allow\n"
        "'See YouTube Analytics reports' (read-only). If Google warns the app is unverified: Advanced -> Go to ... (it is yours).")
    webbrowser.open(url)
    for _ in range(5):                                   # favicon and other stray requests can arrive first
        srv.handle_request()
        if "code" in got or "error" in got:
            break
    if "code" not in got:
        say("No permission came back (" + got.get("error", "timed out") + "). Nothing was saved.")
        return 1
    tok = _post_form(TOKEN_URL, {"code": got["code"], "client_id": cid, "client_secret": csec, "redirect_uri": redirect,
                                 "grant_type": "authorization_code"})
    if not tok.get("refresh_token"):
        say("Google gave no long-lasting key. Run this again.")
        return 1
    values = {"YT_CLIENT_ID": cid, "YT_CLIENT_SECRET": csec, "YT_REFRESH_TOKEN": tok["refresh_token"]}
    _save_keys(values)
    say("Saved in keys.env (never uploaded).")
    try:
        say(refresh(force=True))
    except Exception as e:
        say(f"First read failed: {e}")
    if shutil.which("gh"):
        login = subprocess.run(["gh", "api", "user", "--jq", ".login"], capture_output=True, text=True).stdout.strip()
        if login:
            for k, v in values.items():
                subprocess.run(["gh", "secret", "set", k, "--repo", f"{login}/tiny-history-studio"], input=v, text=True,
                               capture_output=True)
            say("Also given to the cloud studio as encrypted GitHub secrets.")
    else:
        say("GitHub's 'gh' tool was not found, so the cloud studio does not have the keys yet.")
    return 0
