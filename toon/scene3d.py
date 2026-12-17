"""3D shots (2026-12-14, Joey: "Yes, switch to 3D", then "the background needs to be better... smooth out the characters").

The writer, the timeline, the voice, captions and review stay exactly as they are. Only the picture changes: for each
shot this module samples the normal 2D timeline frame by frame (where each person stands, which way they face, their
walk, gesture, face and held thing, and the camera), turns that into a 3D plan, and lets Blender draw it with our own
blocky people and places (toon3d/blocky.py, shot mode). On top of Blender's frames it then draws the same 2D layers as
the 2D show: hook words, labels, captions, guess badges, emotes, effects and the ending.

Map and title shots (and atlas maps) stay 2D.

Units: a 2D person is 482 px tall, a 3D person about 5.5 units, so 1 px = S units. The 2D floor line (y = 1800) is the
ground (z = 0); the 2D world x 0..1600 becomes 3D x -9..+9 around the middle of the stage. The 3D camera is placed so
the stage line shows exactly what the 2D camera showed, which keeps the framing rules (nobody cut off) working.
"""
from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import time
from pathlib import Path

import numpy as np
import skia

from . import paths, people, stage
from .draw import clamp, mix, shade
from .scenes import FLOOR_Y, WORLD_W
from .stage import H, W

S = 5.5 / 482                      # 3D units per 2D pixel
X0 = WORLD_W / 2                   # 2D x of the stage centre (3D x = 0)
SENSOR = 36.0                      # mm, fitted to the picture height
FACES_VERSION = 1                  # bump when toon3d/faces.py changes
SKIN3D = {"fair": "#FFDBAC", "light": "#F5C99B", "tan": "#E3AE72", "medium": "#C68642", "olive": "#C9A06A",
          "brown": "#8D5524", "dark": "#5C3A21"}      # warmer than the 2D tones: pale skin looked white in 3D light
DEPTHS = [0.0, 1.4, -1.1, 2.3, -2.0, 0.7, -0.4, 1.9]     # each person stands a little in front of or behind the line

# arm angles per gesture: (near arm forward, near arm out, far arm forward, far arm out) in degrees.
# forward 0 = hanging down, 90 = straight ahead, 180 = straight up; out = away from the body sideways (- = across it)
ARMS = {
    "rest": (2, 4, 2, 4), "hips": (-12, 30, -12, 30), "point": (88, 0, 4, 6), "point_up": (165, 8, 4, 6),
    "point_down": (42, 0, 4, 6), "shrug": (28, 42, 28, 42), "wave": (160, 26, 4, 6), "cheer": (165, 22, 165, 22),
    "facepalm": (150, -28, 4, 6), "think": (122, -32, 20, -14), "cover_eyes": (152, -30, 152, -30),
    "gasp": (112, -32, 112, -32), "tremble": (30, 12, 30, 12), "plead": (72, -12, 72, -12), "cross": (78, -48, 78, -48),
    "reach": (96, 0, 34, 4), "flail": (130, 34, 130, 34), "present": (62, 36, 4, 6), "thumbs_up": (82, 0, 4, 6),
    "droop": (-4, 0, -4, 0), "hammer": (120, 0, 40, 0), "squeeze": (72, -22, 72, -22), "hold_out": (82, 0, 82, 0),
    "grab_high": (170, 10, 170, 10), "toss": (150, 0, 10, 6), "push": (86, -6, 86, -6), "dig": (70, -10, 60, -10),
    "shade_eyes": (152, -22, 4, 6), "sneak": (32, 16, 32, 16), "wipe_brow": (156, -30, 4, 6), "wring": (62, -30, 62, -30),
    "write": (62, -10, 30, 0), "dab": (140, 30, 122, -42),
}
WIGGLE = {   # gestures that keep moving: (which arm values wiggle, amplitude, speed)
    "wave": ((1,), 16, 9.0), "flail": ((0, 2), 40, 11.0), "hammer": ((0,), 32, 9.0), "dig": ((0, 2), 18, 6.0),
    "tremble": ((0, 2), 4, 40.0), "wring": ((1, 3), 10, 7.0), "write": ((1,), 6, 9.0), "cheer": ((0, 2), 8, 6.0),
}


# ---------------------------------------------------------------- where things are
def blender_exe() -> str | None:
    for p in (os.environ.get("TOON_BLENDER"), r"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe",
              str(Path.home() / "blender" / "blender"), shutil.which("blender")):
        if p and Path(p).exists():
            return str(p)
    for d in sorted(Path(r"C:\Program Files\Blender Foundation").glob("Blender */blender.exe"), reverse=True):
        return str(d)
    return None


def available() -> bool:
    return blender_exe() is not None


def faces_dir() -> Path:
    d = paths.ROOT / "data" / "faces3d"
    stamp = d / f"v{FACES_VERSION}.txt"
    if not stamp.exists():
        from toon3d import faces
        faces.write_all(d)
        stamp.write_text("faces for the 3D people", encoding="utf-8")
    return d


def enabled(cfg: dict | None = None) -> bool:
    """The 3D look is on when [video] style = "3d" (2026-12-14) and Blender is installed."""
    cfg = cfg or paths.config()
    return str(cfg.get("video", {}).get("style", "2d")).lower() == "3d"


def settings(cfg: dict | None = None) -> dict:
    cfg = cfg or paths.config()
    v = dict(cfg.get("video3d") or {})
    v.setdefault("samples", 16)
    v.setdefault("render_scale", 1.0)       # Blender draws at this share of the picture size; the frame is scaled up
    v.setdefault("preview_samples", 4)
    v.setdefault("walkers", 3)
    if os.environ.get("GITHUB_ACTIONS") == "true":   # GitHub's computers have no graphics chip: smaller, fewer samples
        v.update(v.get("cloud") or {})
    return v


# ---------------------------------------------------------------- colours of the people
def _hex(rgb) -> str:
    r, g, b = (int(clamp(v, 0, 255)) for v in rgb[:3])
    return f"#{r:02X}{g:02X}{b:02X}"


def look3d(who: str, spec: dict, items: set[str]) -> dict:
    skin = SKIN3D.get(spec.get("skin", "light"), SKIN3D["light"])
    color = people.COLORS.get(spec.get("color", "blue"), people.COLORS["blue"])
    accent = people.COLORS.get(spec.get("accent", "gold"), people.COLORS["gold"])
    outfit = spec.get("outfit", "tunic")
    if outfit in ("suit", "uniform", "dress", "robe", "nightgown", "toga", "spacesuit", "armor"):
        pants = shade(color, 0.78)
    elif outfit == "overalls":
        pants = accent
    else:
        pants = shade(accent, 0.7) if sum(accent) < 600 else (60, 64, 80)
    if outfit == "spacesuit":
        color = pants = (236, 236, 240)
    if outfit == "armor":
        color = (170, 176, 188)
    return {"skin": skin, "shirt": _hex(color), "pants": _hex(pants), "accent": _hex(accent),
            "hair": spec.get("hair", "short"), "hair_color": _hex(people.HAIR_COLORS.get(spec.get("hair_color", "brown"), (110, 72, 44))),
            "beard": spec.get("beard", "none"), "hat": spec.get("hat", "none"), "outfit": outfit,
            "shoes": _hex(shade(color, 0.35)) if outfit != "spacesuit" else "#E5E7EB",
            "items": sorted(i for i in items if i and i != "none"),
            "animal": spec.get("animal") if spec.get("animal") in people.ANIMALS else None}


# ---------------------------------------------------------------- the place
def set_spec(sh: dict) -> dict:
    spec = dict(sh["scene"])
    indoor = spec.get("type") == "indoor"
    out = []
    for pr in spec.get("props") or []:
        x3 = (float(pr.get("x", 0.5)) * WORLD_W - X0) * S
        if pr.get("front"):
            y3 = -2.6
        elif pr.get("depth") == "far":
            y3 = 7.5 if indoor else 9.0
        else:
            y3 = 4.2
        col = pr.get("color")
        q = {k: pr.get(k) for k in ("kind", "scale", "flip", "id", "lit", "open")}
        q.update(x3=round(x3, 3), y3=y3, color3=_hex(people.COLORS[col]) if col in people.COLORS else None)
        out.append(q)
    spec["props3d"] = out
    return spec


def seed_for(sh: dict) -> int:
    """The same place looks the same in every shot of an episode (seeded by its location name)."""
    import hashlib
    key = str(sh.get("location") or json.dumps(sh["scene"], sort_keys=True))
    return int(hashlib.sha1(key.encode()).hexdigest()[:6], 16)


# ---------------------------------------------------------------- the camera
def cam3d(cam2: tuple, index: int) -> list[float]:
    cx, cy, z = cam2
    lens = clamp(30 + 10 * z, 35, 62)
    hv = H / z * S                                    # what the 2D camera shows, measured on the stage line
    dist = hv * lens / SENSOR
    yaw = math.radians((7, -9, 4, -6, 10, -4)[index % 6])
    pitch = math.radians(7 if z < 1.6 else 4)
    tx, ty, tz = (cx - X0) * S, 0.0, (FLOOR_Y - cy) * S
    px = tx + dist * math.sin(yaw) * math.cos(pitch)
    py = ty - dist * math.cos(yaw) * math.cos(pitch)
    pz = max(1.2, tz + dist * math.sin(pitch))
    return [round(v, 4) for v in (px, py, pz, tx, ty, tz, lens)]


def project(c3: list[float], pt: tuple[float, float, float]) -> tuple[float, float, float]:
    """Where a 3D point lands on the full-size picture (x, y in px) and how far away it is."""
    cx, cy, cz, tx, ty, tz, lens = c3
    f = np.array([tx - cx, ty - cy, tz - cz], dtype=float)
    f /= np.linalg.norm(f)
    r = np.cross(f, [0.0, 0.0, 1.0])
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    v = np.array(pt, dtype=float) - [cx, cy, cz]
    zc = max(1e-3, float(v @ f))
    k = lens / SENSOR * H
    return W / 2 + float(v @ r) / zc * k, H / 2 - float(v @ u) / zc * k, zc


# ---------------------------------------------------------------- the people, one frame
def _expr_name(sh: dict, who: str, t: float) -> str:
    ch = sh["chars"].get(who) or {}
    e = (ch.get("init") or {}).get("expr", "neutral")
    for k in ch.get("keys") or []:
        if k["t"] > t:
            break
        if k.get("k") == "expr":
            e = k.get("v", e)
    return e


def _arms(p: dict, t: float) -> tuple[float, float, float, float]:
    ga, gb, gm = p.get("ga") or "rest", p.get("gb") or "rest", clamp(float(p.get("gmix", 1.0) or 0.0))
    a, b = ARMS.get(ga, ARMS["rest"]), ARMS.get(gb, ARMS["rest"])
    v = [a[i] + (b[i] - a[i]) * gm for i in range(4)]
    g = gb if gm >= 0.5 else ga
    if g in WIGGLE:
        idx, amp, sp = WIGGLE[g]
        for i in idx:
            v[i] += amp * math.sin(t * sp + i)
    wa = float(p.get("walk_amt", 0.0) or 0.0)
    if wa > 0.01:                                        # arms swing while walking unless they are busy
        sw = 28 * math.sin(p.get("walk", 0.0)) * wa
        busy = 1.0 if g == "rest" else 0.25
        v[0] -= sw * busy
        v[2] += sw * busy
    return v[0], v[1], v[2], v[3]


def person_frame(p: dict, sh: dict, who: str, depth: float, t: float) -> list:
    facing = 1 if p.get("facing", 1) >= 0 else -1
    fl = float(p.get("flip", facing) or facing)
    fl = clamp(fl, -1, 1)
    wa = clamp(float(p.get("walk_amt", 0.0) or 0.0))
    turn = clamp(float(p.get("turn", 0.3) or 0.0))
    base = (52 - 46 * turn) * (1 - wa) + 80 * wa                   # 3/4 view standing, nearly side-on walking
    rot = base * (fl if abs(fl) < 1 else facing)
    crouch = float(p.get("crouch", 0.0) or 0.0)
    ph = float(p.get("walk", 0.0) or 0.0)
    bob = 0.12 * abs(math.sin(ph)) * wa - crouch * S * 1.6
    bend = float(p.get("bend", 0.0) or 0.0) + float(p.get("lean", 0.0) or 0.0) * facing + crouch * 0.9
    sw = 34 * math.sin(ph) * wa
    l0, l1 = sw + crouch * 1.4, -sw - crouch * 0.4
    if p.get("seated"):
        l0 = l1 = 86
        bob -= 0.1
    nf, no, ff, fo = _arms(p, t)
    a0f, a0o, a1f, a1o = (nf, no, ff, fo) if facing > 0 else (ff, fo, nf, no)
    lx, ly = p.get("look", (0.0, 0.0)) or (0.0, 0.0)
    hturn = clamp(float(lx) * 34 - rot * 0.15, -50, 50)
    hnod = clamp(float(ly) * 18, -20, 25)
    from toon3d.faces import FACES, face_name
    face = face_name(_expr_name(sh, who, t))
    if float(p.get("blink", 0.0) or 0.0) > 0.6 and FACES[face]["eyes"] in ("dot", "squint"):
        face = "blink"
    hold = p.get("hold") or None
    hold = None if hold in ("none", "") else hold
    x = (float(p["x"]) - X0) * S
    z = float(p.get("lift", 0.0) or 0.0) * S
    return [round(x, 4), depth, round(z, 4), round(rot, 2), round(float(p.get("scale", 1.0) or 1.0), 3), round(bob, 4),
            round(bend, 2), 0.0, round(l0, 2), round(l1, 2), round(a0f, 2), round(a0o, 2), round(a1f, 2), round(a1o, 2),
            round(hturn, 2), round(hnod, 2), face, hold, 0 if facing > 0 else 1]


# ---------------------------------------------------------------- one shot -> a Blender plan
def shot_frames(tl: dict, index: int, fps: int, step: int) -> list[int]:
    from .render import frame_ranges
    f0, f1 = frame_ranges(tl, fps)[index]
    return list(range(f0, f1, step))


def build_plan(tl: dict, index: int, fps: int, step: int, size: tuple[int, int], samples: int, out_dir: Path,
               part: tuple[int, int] | None = None) -> dict:
    """part = (k0, k1): only frames k0..k1-1 of the shot (the render farm splits long shots between computers)."""
    sh = tl["shots"][index]
    order = list((tl.get("cast") or {}).keys())
    depth = {w: DEPTHS[order.index(w) % len(DEPTHS)] if w in order else 0.0 for w in sh["chars"]}
    frames, items, times = {}, {w: set() for w in sh["chars"]}, []
    fis = shot_frames(tl, index, fps, step)
    if part is not None:
        fis = fis[part[0]:part[1]]
    for k, fi in enumerate(fis, start=1):
        t = fi / fps
        times.append(t)
        poses = stage.poses_at(tl, sh, t)
        cam2 = stage.camera_at(tl, sh, t, poses)
        pp = {}
        for w, p in poses.items():
            v = person_frame(p, sh, w, depth.get(w, 0.0), t)
            if v[17]:
                items.setdefault(w, set()).add(v[17])
            pp[w] = v
        m = {}
        for pid in sh.get("props") or {}:
            s_ = stage.prop_at(sh, pid, t)
            if s_ is not None:
                m[pid] = [round((float(s_.get("x", X0)) - X0) * S, 4), round(float(s_.get("air", 0.0) or 0.0) * S, 4),
                          round(float(s_.get("rot", 0.0) or 0.0), 2)]
        frames[str(k)] = {"cam": cam3d(cam2, index), "p": pp, "m": m}
    cast = tl.get("cast") or {}
    look = {w: look3d(w, cast.get(w, {}), items.get(w, set())) for w in sh["chars"]}
    return {"story": "shot", "set": set_spec(sh), "seed": seed_for(sh), "people": look, "frames": frames,
            "n_frames": len(frames), "frame_start": 1, "frame_end": len(frames), "fps": fps, "step": step,
            "faces": str(faces_dir()), "out": str(out_dir), "size": list(size), "percent": 100, "samples": samples,
            "walkers": 0 if sh["scene"].get("type") == "indoor" or sh["scene"].get("ground") == "moon"
                       or sh["scene"].get("sky") == "space" else int(settings().get("walkers", 3)),
            "times": times}


def is_3d_shot(sh: dict) -> bool:
    return not sh.get("screen") and sh["scene"].get("type") not in ("atlas", "map", "title")


def run_blender(plan: dict, work: Path, timeout: float) -> None:
    exe = blender_exe()
    if not exe:
        raise RuntimeError("Blender is not installed (needed for the 3D look)")
    work.mkdir(parents=True, exist_ok=True)
    Path(plan["out"]).mkdir(parents=True, exist_ok=True)
    pf = work / "plan.json"
    pf.write_text(json.dumps(plan), encoding="utf-8")
    cmd = [exe, "-b", "--factory-startup", "-P", str(paths.ROOT / "toon3d" / "blocky.py"), "--", str(pf)]
    if os.name != "nt" and not os.environ.get("DISPLAY") and shutil.which("xvfb-run"):
        cmd = ["xvfb-run", "-a", "-s", "-screen 0 1280x720x24"] + cmd      # about 20% faster on a computer with no screen
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, creationflags=paths.NO_WINDOW)
    (work / "blender.log").write_text((p.stdout or "")[-20000:] + "\n" + (p.stderr or "")[-8000:], encoding="utf-8", errors="replace")
    if p.returncode != 0:
        tail = [ln for ln in (p.stdout + p.stderr).splitlines() if ln.strip()][-6:]
        raise RuntimeError("Blender failed: " + " | ".join(tail)[-400:])


# ---------------------------------------------------------------- 2D layers on top of the 3D picture
def compose(img: np.ndarray, tl: dict, sh: dict, t: float, c3: list[float], scale: float, overlays: bool = True) -> np.ndarray:
    """img: Blender's frame (RGBA, any size). Returns the finished frame (BGRA, W*scale x H*scale) with the 2D layers."""
    from . import atlas, hscenes
    from .render import _overlays, draw_emote, draw_item, whip_at
    from .rigs import CAST
    w, h = int(round(W * scale)), int(round(H * scale))
    a = np.zeros((h, w, 4), dtype=np.uint8)
    surf = skia.Surface(a, colorType=skia.kBGRA_8888_ColorType)
    c = surf.getCanvas()
    c.scale(scale, scale)
    pic = skia.Image.fromarray(np.ascontiguousarray(img), colorType=skia.kRGBA_8888_ColorType)
    whip, d = whip_at(tl, sh, t)
    if whip > 0.001:                                     # whip pan: the picture smears sideways
        c.saveLayer(None, skia.Paint(ImageFilter=skia.ImageFilters.Blur(110 * whip, 3 * whip)))
        c.translate(W / 2, H / 2)
        c.scale(1 + 0.3 * whip, 1 + 0.3 * whip)
        c.translate(-W / 2 + d * 380 * whip, -H / 2)
    c.drawImageRect(pic, skia.Rect.MakeWH(W, H), skia.SamplingOptions(skia.CubicResampler.Mitchell()))
    if whip > 0.001:
        c.restore()
    poses = stage.poses_at(tl, sh, t)
    cam2 = stage.camera_at(tl, sh, t, poses)
    cx, cy, z = cam2
    c.save()                                              # world-space 2D extras (small items, bursts), 2D camera
    c.translate(W / 2, H / 2)
    c.scale(z, z)
    c.translate(-cx, -cy)
    for e in sh.get("effects") or []:
        try:
            hscenes._effect(c, t, e)
        except Exception:
            pass
    for it in stage.items_at(sh, t):
        if it.get("who") in poses:
            p = poses[it["who"]]
            ix = p["x"] + p["facing"] * 70 * p["scale"]
            iy = p["y"] - p["lift"] - 150 * p["scale"]
            if it.get("toss") is not None:
                u = it["toss"]
                iy -= 4 * it.get("height", 520) * u * (1 - u)
            draw_item(c, it["kind"], ix, iy, it["pop"] * 1.3)
        elif not it.get("who"):
            draw_item(c, it["kind"], it["x"], it["y"], it["pop"] * 1.5, it.get("rot", 0))
    c.restore()
    for ov in sh.get("overlays") or []:
        if ov["kind"] == "document":
            atlas.draw_document(c, ov, t, W, H)
    hscenes.screen_effect(c, t, sh.get("effects"), W, H)
    for wname, p in poses.items():
        if p.get("emote"):
            height = 5.9 * float(p.get("scale", 1.0) or 1.0)
            ex, ey, _ = project(c3, ((p["x"] - X0) * S, 0.0, p.get("lift", 0.0) * S + height + 0.5))
            draw_emote(c, p["emote"][0], ex + 60 * z * p["facing"], ey, p["emote"][1], z)
    _overlays(c, tl, sh, t, None, overlays, cam2, poses)
    return a


def _read_png(path: Path) -> np.ndarray:
    from PIL import Image
    with Image.open(path) as im:
        return np.asarray(im.convert("RGBA"))


# ---------------------------------------------------------------- the studio's entry points
def render_shot(tl_path: str, index: int, out_path: str, scale: float, fps: int, step: int = 1, preview: bool = False) -> dict:
    """Same job as render.render_shot (one shot -> an mp4 without sound), drawn in 3D."""
    from .render import render_shot as render_2d
    tl = json.loads(Path(tl_path).read_text(encoding="utf-8"))
    sh = tl["shots"][index]
    if not is_3d_shot(sh):
        return render_2d(tl_path, index, out_path, scale, fps, step)
    return render_part(tl, index, out_path, scale, fps, step, preview)


def render_part(tl: dict, index: int, out_path: str, scale: float, fps: int, step: int = 1, preview: bool = False,
                part: tuple[int, int] | None = None) -> dict:
    """A 3D shot (or frames k0..k1-1 of it) -> an mp4 without sound."""
    sh = tl["shots"][index]
    cfg = settings()
    out = Path(out_path)
    work = out.parent / f"_3d_{out.stem}"
    if work.exists():
        shutil.rmtree(work, ignore_errors=True)
    rs = float(cfg["render_scale"])
    size = (int(round(W * scale * rs / 2)) * 2, int(round(H * scale * rs / 2)) * 2)
    samples = int(cfg["preview_samples"] if preview else cfg["samples"])
    plan = build_plan(tl, index, fps, step, size, samples, work / "frames", part)
    t0 = time.time()
    run_blender(plan, work, timeout=600 + plan["n_frames"] * float(cfg.get("seconds_per_frame_max", 90)))
    took = time.time() - t0
    w, h = int(round(W * scale)), int(round(H * scale))
    tmp = out.with_suffix(".part.mp4")
    cmd = [paths.ffmpeg(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{w}x{h}", "-r", str(fps // step),
           "-i", "-", "-c:v", "libx264", "-preset", "medium" if scale >= 1 else "veryfast", "-crf", "18" if scale >= 1 else "26",
           "-pix_fmt", "yuv420p", "-threads", "2", str(tmp)]
    p = subprocess.Popen([str(x) for x in cmd], stdin=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=paths.NO_WINDOW)
    stats = {"frames": 0, "std_min": 999.0, "diff_max": 0.0, "blender_seconds": round(took, 1), "engine": "3d"}
    prev = None
    try:
        for k, t in enumerate(plan["times"], start=1):
            png = work / "frames" / f"f_{k:04d}.png"
            if not png.exists():
                raise RuntimeError(f"Blender did not draw frame {k} of shot {index + 1}")
            a = compose(_read_png(png), tl, sh, t, plan["frames"][str(k)]["cam"], scale)
            p.stdin.write(a.tobytes())
            stats["frames"] += 1
            if k % 5 == 1 and ((k - 1) + (part[0] if part else 0)) * step >= 9:
                g = a[::8, ::8, :3].astype(np.float32)
                stats["std_min"] = min(stats["std_min"], float(g.std()))
                if prev is not None:
                    stats["diff_max"] = max(stats["diff_max"], float(np.abs(g - prev).mean()))
                prev = g
        p.stdin.close()
        err = p.stderr.read().decode(errors="replace")
        if p.wait() != 0:
            raise RuntimeError("ffmpeg could not encode the shot: " + err[-300:])
    except BaseException:
        p.kill()
        raise
    os.replace(tmp, out)
    shutil.rmtree(work, ignore_errors=True)
    return stats


def stills(tl: dict, times: list[float], scale: float, work: Path, samples: int | None = None, overlays: bool = True) -> list[np.ndarray]:
    """Finished single frames at these times (for the cover picture and checks). One Blender run per shot."""
    from .render import render_frame
    cfg = settings()
    out: dict[float, np.ndarray] = {}
    by_shot: dict[int, list[float]] = {}
    for t in times:
        sh = stage.shot_at(tl, t)
        if is_3d_shot(sh):
            by_shot.setdefault(sh["index"], []).append(t)
        else:
            out[t] = render_frame(tl, t, scale, overlays=overlays)
    for idx, ts in by_shot.items():
        sh = tl["shots"][idx]
        d = work / f"_still_{idx:02d}"
        shutil.rmtree(d, ignore_errors=True)
        rs = float(cfg["render_scale"])
        size = (int(round(W * scale * rs / 2)) * 2, int(round(H * scale * rs / 2)) * 2)
        plan = build_plan_times(tl, idx, ts, size, int(samples or cfg["samples"]), d / "frames")
        plan["stills"] = list(range(1, len(ts) + 1))
        run_blender(plan, d, timeout=600 + 120 * len(ts))
        for k, t in enumerate(ts, start=1):
            img = _read_png(d / "frames" / f"still_{k:04d}.png")
            out[t] = compose(img, tl, sh, t, plan["frames"][str(k)]["cam"], scale, overlays=overlays)
        shutil.rmtree(d, ignore_errors=True)
    return [out[t] for t in times]


def build_plan_times(tl: dict, index: int, ts: list[float], size, samples: int, out_dir: Path) -> dict:
    """Like build_plan, for a few chosen moments of one shot (frame k = the k-th time)."""
    fps = int(tl.get("fps", 30))
    plan = build_plan(tl, index, fps, 10 ** 9, size, samples, out_dir)      # set, people, looks (one frame)
    sh = tl["shots"][index]
    order = list((tl.get("cast") or {}).keys())
    depth = {w: DEPTHS[order.index(w) % len(DEPTHS)] if w in order else 0.0 for w in sh["chars"]}
    frames = {}
    for k, t in enumerate(ts, start=1):
        poses = stage.poses_at(tl, sh, t)
        cam2 = stage.camera_at(tl, sh, t, poses)
        pp = {w: person_frame(p, sh, w, depth.get(w, 0.0), t) for w, p in poses.items()}
        for w, v in pp.items():
            if v[17] and v[17] not in plan["people"][w]["items"]:
                plan["people"][w]["items"].append(v[17])
        m = {}
        for pid in sh.get("props") or {}:
            s_ = stage.prop_at(sh, pid, t)
            if s_ is not None:
                m[pid] = [(float(s_.get("x", X0)) - X0) * S, float(s_.get("air", 0.0) or 0.0) * S, float(s_.get("rot", 0.0) or 0.0)]
        frames[str(k)] = {"cam": cam3d(cam2, index), "p": pp, "m": m}
    plan.update(frames=frames, n_frames=len(ts), frame_end=len(ts), times=list(ts))
    return plan
