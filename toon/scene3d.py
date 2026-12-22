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
FACES_VERSION = 2                  # bump when toon3d/faces.py changes
SKIN3D = {"fair": "#FFDBAC", "light": "#F5C99B", "tan": "#E3AE72", "medium": "#C68642", "olive": "#C9A06A",
          "brown": "#8D5524", "dark": "#5C3A21"}      # warmer than the 2D tones: pale skin looked white in 3D light
SEATS = {"chair", "throne"}       # props a person sits on in 3D (place "ride": the prop's id)
SEAT_Y = 0.9                       # how far behind the stage line a chair stands; its sitter's hips are on the seat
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
    "eat": (126, -36, 118, -36),          # the thing in the hands goes to the mouth (2026-12-19: "no eating is shown")
}
WIGGLE = {   # gestures that keep moving: (which arm values wiggle, amplitude, speed)
    "wave": ((1,), 16, 9.0), "flail": ((0, 2), 40, 11.0), "hammer": ((0,), 32, 9.0), "dig": ((0, 2), 18, 6.0),
    "tremble": ((0, 2), 4, 40.0), "wring": ((1, 3), 10, 7.0), "write": ((1,), 6, 9.0), "cheer": ((0, 2), 8, 6.0),
    "eat": ((0, 2), 9, 15.0),             # chomp chomp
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
def sign_words(text) -> str:
    """At most two short lines of capitals that fit a sign: 'Vote Kevin!' -> 'VOTE\nKEVIN!'."""
    words = str(text).upper().split()[:4]
    if not words:
        return ""
    if len(" ".join(words)) <= 9 or len(words) == 1:
        return " ".join(words)[:12]
    best = min(range(1, len(words)), key=lambda i: abs(len(" ".join(words[:i])) - len(" ".join(words[i:]))))
    return (" ".join(words[:best])[:12] + "\n" + " ".join(words[best:])[:12])


def set_spec(sh: dict) -> dict:
    spec = dict(sh["scene"])
    indoor = spec.get("type") == "indoor"
    out = []
    for pr in spec.get("props") or []:
        x3 = (float(pr.get("x", 0.5)) * WORLD_W - X0) * S
        if pr.get("kind") in SEATS:                         # a chair stands where its sitter is (2026-12-19)
            y3 = SEAT_Y
        elif pr.get("front"):
            y3 = -2.6
        elif pr.get("depth") == "far":
            y3 = 7.5 if indoor else 9.0
        else:
            y3 = 4.2
        col = pr.get("color")
        q = {k: pr.get(k) for k in ("kind", "scale", "flip", "id", "lit", "open")}
        if pr.get("text"):                                  # words on a sign or podium (2026-12-19)
            q["text"] = sign_words(pr["text"])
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
    u = clamp((z - 1.3) / 0.6, 0.0, 1.0)            # tilt eases from 7 to 4 degrees as the camera comes in (2026-12-19:
    pitch = math.radians(7 - 3 * u * u * (3 - 2 * u))  # a hard switch at zoom 1.6 made every zoom glide jerk in one frame)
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


# ---------------------------------------------------------------- how big each body is in 3D (for the cut-off check)
# measured in Blender 2026-12-17 (toon3d blocky Toon / Critter at rest, root at 0): x0, x1, y0, y1, z0, z1 in metres.
# Arms are measured separately (ARM3D), hats add HAT3D.
BODY3D = {"person": (-1.15, 1.15, -0.62, 0.68, 0.0, 5.41), "cat": (-1.0, 1.0, -0.67, 1.52, 0.0, 4.69),
          "dog": (-1.05, 1.05, -1.25, 1.23, 0.0, 4.35), "goose": (-0.95, 0.95, -1.07, 1.34, 0.0, 5.07),
          "duck": (-0.95, 0.95, -1.13, 1.32, 0.0, 4.22), "frog": (-1.2, 1.2, -0.88, 0.73, 0.0, 4.13),
          "shrimp": (-0.8, 0.8, -1.07, 1.57, 0.0, 6.57), "pigeon": (-0.9, 0.9, -1.1, 1.29, 0.0, 4.07),
          "hamster": (-1.1, 1.1, -0.88, 0.8, 0.0, 4.4), "raccoon": (-1.0, 1.0, -0.7, 1.83, 0.0, 4.69),
          "chicken": (-0.9, 0.9, -1.07, 1.29, 0.0, 4.49), "cow": (-1.2, 1.2, -0.97, 0.96, 0.0, 5.04),
          "shark": (-1.0, 1.0, -0.84, 1.81, 0.0, 4.62)}
HEAD3D = {"person": 4.68, "cat": 3.62, "dog": 3.72, "goose": 4.6, "duck": 3.7, "frog": 3.2, "shrimp": 3.75,
          "pigeon": 3.57, "hamster": 3.4, "raccoon": 3.62, "chicken": 3.67, "cow": 4.05, "shark": 3.92}   # head centre
HAT3D = {"tophat": 1.5, "crown": 0.7, "cowboy": 0.9, "cap": 0.5, "helmet": 0.4, "hardhat": 0.5}
ARM3D = 1.9                                           # shoulder to hand


def person_points(tl: dict, sh: dict, who: str, p: dict, t: float) -> list[tuple[float, float, float]]:
    """The corners of one person's 3D box, both hands and the hat top, in the world, as Blender will pose them at t."""
    cast = tl.get("cast") or {}
    order = list(cast.keys())
    depth = DEPTHS[order.index(who) % len(DEPTHS)] if who in order else 0.0
    v = person_frame(p, sh, who, depth, t)
    spec = cast.get(who) or {}
    x0, x1, y0, y1, z0, z1 = BODY3D.get(spec.get("animal") or "person", BODY3D["person"])
    z1 += HAT3D.get(spec.get("hat") or "none", 0.0)
    sc = float(v[4] or 1.0)
    zs = z1 * 0.7                                     # shoulder height
    local = [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
    for side, a in ((1, v[10]), (-1, v[12])):         # arm raised forward by a degrees (0 = down, 90 = straight out)
        a = math.radians(float(a))
        local.append((side * (x1 * 0.9), -ARM3D * math.sin(a), zs - ARM3D * math.cos(a)))
    kind = spec.get("animal") or "person"                 # last: the top of the head (or hat), antennae left out
    local.append((0.0, 0.0, HEAD3D.get(kind, HEAD3D["person"]) + 0.61 + HAT3D.get(spec.get("hat") or "none", 0.0)))
    r = math.radians(float(v[3]))
    cr, sr = math.cos(r), math.sin(r)
    return [(v[0] + sc * (lx * cr - ly * sr), v[1] + sc * (lx * sr + ly * cr), v[2] + sc * lz) for lx, ly, lz in local]


def person_rect(tl: dict, sh: dict, who: str, p: dict, t: float, c3: list[float], k: float = 1.0) -> dict:
    """The screen box of one 3D person, in the same terms as framecheck._measure (areas in mask pixels, k = mask scale)."""
    pts = [project(c3, q) for q in person_points(tl, sh, who, p, t)]
    xs, ys = [q[0] for q in pts], [q[1] for q in pts]
    a0, a1, b0, b1 = min(xs), max(xs), min(ys), max(ys)
    w_, h_ = max(1.0, a1 - a0), max(1.0, b1 - b0)
    k2 = k * k

    def span(lo, hi, c0, c1):
        return max(0.0, min(hi, c1) - max(lo, c0))
    return {"total": w_ * h_ * k2, "inside": span(a0, a1, 0, W) * span(b0, b1, 0, H) * k2,
            "left": span(a0, a1, -1e9, 0) * h_ * k2, "right": span(a0, a1, W, 1e9) * h_ * k2,
            "top": span(a0, a1, 0, W) * span(b0, b1, -1e9, 0) * k2, "w": w_, "h": h_, "top_y": b0}


# ---------------------------------------------------------------- framing for 3D (2026-12-17)
# The old 2D framing measured the 2D drawings (wider bodies, longer arms) and pulled nearly every close-up back to a
# wide shot, so the 3D people were small on a phone (Joey: "make it more engaging"). Here the camera frames the real 3D
# bodies: one person fills most of the height of the picture, a face shot is head and shoulders, a group fits whole,
# and anyone else is kept fully in or fully out of the frame. Returns the 2D camera (cx, cy, zoom); cam3d turns it 3D.
FILL_H = 0.6              # a body shot: the tallest subject fills this share of the picture height
FILL_W = 0.84             # and the subjects (with their hands) fill at most this share of the width
FACE_W = 300.0            # world px a face shot shows across (head and shoulders of a 3D person)
FACE_Y = 0.36             # the face's centre sits this far down the picture (above the captions)


def _dims(tl: dict, who: str) -> tuple[float, float]:
    """(half width, height) of a 3D person in world px."""
    spec = (tl.get("cast") or {}).get(who) or {}
    x0, x1, _, _, _, z1 = BODY3D.get(spec.get("animal") or "person", BODY3D["person"])
    return max(-x0, x1) / S, (z1 + HAT3D.get(spec.get("hat") or "none", 0.0)) / S


def _head_z(tl: dict, who: str) -> float:
    """Height of the head's centre (world px above the floor) of a 3D person, measured in Blender."""
    spec = (tl.get("cast") or {}).get(who) or {}
    return HEAD3D.get(spec.get("animal") or "person", HEAD3D["person"]) / S


def reach3d(tl: dict, sh: dict, who: str) -> float:
    """How far (world px) this person's hands reach out sideways at any moment of the shot (measured once a shot)."""
    cache = sh.setdefault("_reach3d", {})
    if who not in cache:
        t0, t1 = float(sh.get("t0", 0.0)), float(sh.get("t1", 0.0))
        best = 0.0
        for k in range(max(2, min(30, int((t1 - t0) / 0.3) + 1))):
            t = t0 + (t1 - t0) * k / max(1, max(2, min(30, int((t1 - t0) / 0.3) + 1)) - 1)
            p = stage.pose_at(tl, sh, who, t)
            if p is None:
                continue
            v = person_frame(p, sh, who, 0.0, t)
            side = abs(math.sin(math.radians(v[3])))                 # a 3/4 turn shows part of the reach sideways
            for a in (v[10], v[12]):
                best = max(best, ARM3D / S * abs(math.sin(math.radians(min(float(a), 180.0)))) * side)
        cache[who] = best + 25.0
    return cache[who]


def _box(tl, sh, who, p, t, c3):
    """Screen box of one 3D person: left, right, top, bottom, and the top of the head (or hat)."""
    pts = [project(c3, q) for q in person_points(tl, sh, who, p, t)]
    xs, ys = [q[0] for q in pts], [q[1] for q in pts]
    return min(xs), max(xs), min(ys), max(ys), pts[-1][1]


def _bad(box, subject: bool, face: bool, strict: bool = False) -> int:
    """1 when this screen box breaks the framing rules: a subject must be whole (in a face shot its head must not
    leave the top), anyone else fully in or fully out (a sliver at the edge counts as out)."""
    a0, a1, b0 = box[0], box[1], box[2]
    w = max(1.0, a1 - a0)
    inside = max(0.0, min(a1, W) - max(a0, 0.0)) / w
    if subject:
        if face:
            return int(box[4] < (30 if strict else 0))      # the top of the head (or hat) stays in; antennae may not
        m = 30 if strict else -6                           # the plan keeps a margin the check does not need
        return int(a0 < m or a1 > W - m) + int(b0 < (40 if strict else 12))
    # someone else may be partly at the edge (an over-the-shoulder shot, 2026-12-19: up to about half of them), but not
    # mostly in with a slice cut off, which looks like a mistake
    return int((0.42 if strict else 0.5) < inside < (0.99 if strict else 0.96))


def _active_key(sh: dict, t: float) -> dict:
    return stage.cam_keys_at(sh, t)[1]


def _aim(tl, ps, names, z, face, dx):
    """Camera centre (cx, cy) for these subjects at this zoom, clamped like stage.camera_at."""
    if face:
        heads = [(ps[w]["x"], FLOOR_Y - _head_z(tl, w) * float(ps[w].get("scale", 1.0) or 1.0)
                  - float(ps[w].get("lift", 0.0) or 0.0)) for w in names]
        x_ = sum(h[0] for h in heads) / len(heads) + dx
        cy = sum(h[1] for h in heads) / len(heads) + (H / 2 - FACE_Y * H) / z
    else:
        spans = [(ps[w]["x"] - _dims(tl, w)[0], ps[w]["x"] + _dims(tl, w)[0]) for w in names]
        x_ = (min(a for a, _ in spans) + max(b for _, b in spans)) / 2 + dx
        tall = max(_dims(tl, w)[1] * float(ps[w].get("scale", 1.0) or 1.0) + float(ps[w].get("lift", 0.0) or 0.0)
                   for w in names)
        if tall * z <= stage.FEET_Y - 300:
            cy = FLOOR_Y - (stage.FEET_Y - H / 2) / z                   # feet just above the captions
        else:
            cy = (FLOOR_Y - tall) + (H / 2 - 260) / z                   # too tall to fit: keep the head in frame
    cx = clamp(x_, W / 2 / z, WORLD_W - W / 2 / z) if W / z <= WORLD_W else WORLD_W / 2
    cy = clamp(cy, H / 2 / z, stage.WORLD_H - H / 2 / z) if H / z <= stage.WORLD_H else stage.WORLD_H / 2
    return cx, cy


def _want_zoom(tl, sh, key, ps, names, face) -> float:
    lo_d, hi_d = stage._drift_range(sh)
    if face:
        return W / FACE_W
    spans, tall = [], 0.0
    for w in names:
        hw, ht = _dims(tl, w)
        r = reach3d(tl, sh, w)
        s_ = float(ps[w].get("scale", 1.0) or 1.0)
        spans.append((ps[w]["x"] - (hw + r) * s_, ps[w]["x"] + (hw + r) * s_))
        tall = max(tall, ht * s_ + float(ps[w].get("lift", 0.0) or 0.0))
    width = max(1.0, max(b for _, b in spans) - min(a for a, _ in spans))
    z = min(W * FILL_W / width / hi_d, H * FILL_H / max(1.0, tall))
    if key.get("zoom") and key.get("on") != "all":                       # the writer asked to go closer than the fit
        z = min(z * max(1.0, float(key["zoom"]) / 1.3), W * 0.98 / width / hi_d)
    return z


def stay_x(sh: dict, who: str, t: float):
    """While someone walks in from off the set or out of it (and after they left), the spot the camera keeps aiming at
    for them (where they stood, or where they will stand); None otherwise. They are MEANT to cross the frame edge.
    2026-12-19: "I got a handshake and the door" - the narrator walked out, the camera zoomed out to 0.72 to keep him
    whole and then chased him, so the handshake was too small to see and the others got sliced."""
    out = None
    for k in (sh["chars"].get(who) or {}).get("keys") or []:
        if k.get("k") != "move" or k["t"] > t:
            continue
        x0, x1 = float(k.get("x0", 0)), float(k.get("x1", 0))
        off0, off1 = not 0 <= x0 <= stage.WORLD_W, not 0 <= x1 <= stage.WORLD_W
        end = k["t"] + float(k.get("dur", 0) or 0)
        out = x0 if off1 else x1 if (off0 and t <= end) else None
    return out


def coming_or_going(sh: dict, who: str, t: float) -> bool:
    return stay_x(sh, who, t) is not None


def _held_still(sh: dict, poses: dict, t: float) -> dict:
    """The poses the camera aims with: anyone coming or going counts as standing where they stood."""
    out = {}
    for w, p in poses.items():
        x = stay_x(sh, w, t)
        out[w] = p if x is None else dict(p, x=x)
    return out


def _plan_key(tl, sh, key, face) -> list:
    """Zoom and sideways offset for one camera key, chosen once from several moments of the key's time so the
    camera does not chase every wave: the closest framing where nobody is sliced (through the real 3D camera)."""
    nxt = [k["t"] for k in sh["cam"] if k["t"] > key["t"]]
    t0 = max(float(key["t"]), float(sh["t0"]))
    t1 = min(min(nxt) if nxt else float(sh["t1"]), float(sh["t1"]))
    n = max(3, min(9, int((t1 - t0) / 0.3) + 1))
    ts = [t0 + (t1 - t0) * (i + 0.5) / n for i in range(n)] if t1 > t0 + 0.05 else [t0]
    on = key.get("on")
    posed = []
    for tt in ts:
        raw = stage.poses_at(tl, sh, tt)
        ps = _held_still(sh, raw, tt)                                     # aim as if a leaver still stood there
        check = {w: p for w, p in raw.items() if not coming_or_going(sh, w, tt)}    # but nobody minds them crossing
        names = [w for w in (list(ps) if on == "all" else on) if w in ps] or list(ps)
        if names:
            posed.append((tt, ps, names, check))
    if not posed:
        return [1.0, 0.0]
    lo_d, hi_d = stage._drift_range(sh)
    z0 = min(_want_zoom(tl, sh, key, ps, names, face) for _, ps, names, _ in posed) * float(key.get("zk", 1.0) or 1.0)
    idx = int(sh.get("index", 0) or 0)
    best = None
    for f in (1.0, 0.93, 0.86, 0.8, 0.74, 0.68, 0.62, 0.56, 0.5, 0.44, 0.38):
        z = clamp(z0 * f, 0.68, 4.6)
        for dx in (0.0, -40.0, 40.0, -90.0, 90.0, -150.0, 150.0, -220.0, 220.0):
            score = 0
            for tt, ps, names, check in posed:
                cx, cy = _aim(tl, ps, names, z, face, dx / z)
                for zz in (z * lo_d, z * (lo_d + hi_d) / 2, z * hi_d):          # the slow push-in, start to end
                    c3 = cam3d((cx, cy, zz), idx)
                    for w, p in check.items():
                        score += _bad(_box(tl, sh, w, p, tt, c3), w in names, face, strict=True)
                if best is not None and score >= best[0]:
                    break
            if best is None or score < best[0]:
                best = (score, z, dx)
            if score == 0:
                return [round(z, 4), dx]
    return [round(best[1], 4), best[2]]


def frame3d(tl: dict, sh: dict, key: dict, t: float, poses: dict):
    on = key.get("on")
    if on != "all" and any(isinstance(w, str) and (w.startswith("@") or w == "hand") for w in on or []):
        return None                                                      # things and hands: the 2D framing knows them
    names = [w for w in (list(poses) if on == "all" else on) if w in poses] or list(poses)
    if not names:
        return None
    face = key.get("frame") == "face" and on != "all"
    cache = sh.setdefault("_f3", {})
    ck = json.dumps([key.get("t"), on, key.get("zoom"), key.get("zk", 1.0), key.get("frame")], default=str)
    if ck not in cache:
        cache[ck] = _plan_key(tl, sh, key, face)
    z, dx = cache[ck]
    cx, cy = _aim(tl, _held_still(sh, poses, t), names, z, face, dx / z)      # holds still while a leaver walks out
    return cx, cy, z


def cuts3d(tl: dict, sh: dict, t: float, poses: dict, cam: tuple) -> list[tuple[str, str]]:
    """Who is sliced by the frame edge at time t (the same rules the 3D framing uses): [(who, side)]."""
    key = _active_key(sh, t)
    if stage.cam_keys_at(sh, t)[0] is not None and t < float(key["t"]) + float(key.get("ease", 0.0) or 0.0):
        return []                                    # the camera is moving between two framings: edges sweep past people
    on = key.get("on")
    face = key.get("frame") == "face" and on != "all"
    names = [w for w in (list(poses) if on == "all" else on) if w in poses] or list(poses)
    c3 = cam3d(cam, int(sh.get("index", 0) or 0))
    out = []
    for w, p in poses.items():
        if coming_or_going(sh, w, t):
            continue
        bx = _box(tl, sh, w, p, t, c3)
        if _bad(bx, w in names, face):
            out.append((w, "left" if bx[0] < 0 else "right" if bx[1] > W else "top"))
    return out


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


EAT_SECONDS = 1.0


def eat_amount(sh: dict, who: str, t: float) -> float:
    """-1 when not eating; else 0..1 through the bites since the 'eat' gesture began (2026-12-19: the review said
    "no clear eating action": a page held out at the side never read as eaten, so it now goes to the mouth and shrinks)."""
    ch = sh["chars"].get(who) or {}
    g, t0 = (ch.get("init") or {}).get("gesture"), 0.0
    for k in ch.get("keys") or []:
        if k["t"] > t:
            break
        if k.get("k") == "gesture":
            g, t0 = k.get("v"), k["t"]
    return round(clamp((t - t0) / EAT_SECONDS), 3) if g == "eat" else -1.0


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
        sw = 28 * math.sin(p.get("walk", 0.0)) * wa * _gait_k(p)          # a run pumps the arms
        busy = 1.0 if g == "rest" else 0.25
        v[0] -= sw * busy
        v[2] += sw * busy
    return v[0], v[1], v[2], v[3]


def _gait_k(p: dict) -> float:
    """How hard this gait swings, 1 = a walk. 2026-12-19: a run looked like a walk in 3D (the review: "no clear running
    movement"); the 2D gait's arm swing (walk 0.8, run 1.5) now scales legs, arms and bounce."""
    sw = p.get("swing")
    try:
        amp = float(sw[1]) / max(1e-3, float(p.get("walk_amt", 0.0) or 0.0)) if sw else 0.8
    except (TypeError, ValueError, IndexError):
        amp = 0.8
    return clamp(amp / 0.8, 0.0, 2.0) if amp > 0.01 else 1.0


# ---------------------------------------------------------------- smooth motion (2026-12-17)
# Joey: "it looks like stop motion... it needs to be like a smooth animation". The 2D rig's gestures switch in one frame
# (an arm jumped 65 degrees between two frames) and between gestures every joint froze. Now every joint FOLLOWS its
# pose like a spring (it swings in, overshoots a little and settles: follow-through), and everybody breathes, shifts
# weight and looks around a little (life()), so nothing is ever frozen or teleported.
# channel index in a person_frame list -> (spring frequency Hz, damping 0-1; lower = more overshoot)
SPRINGS = {3: (3.0, 0.8),                                   # body turn
           5: (8.0, 0.9),                                   # bob (walk bounce passes, crouch drops ease)
           6: (3.2, 0.7), 7: (2.5, 0.8),                    # waist bend, whole-body side lean
           8: (7.0, 0.9), 9: (7.0, 0.9),                    # legs (walk cycles pass; sitting down eases)
           10: (2.8, 0.6), 11: (2.8, 0.65), 12: (2.8, 0.6), 13: (2.8, 0.65),   # arms: quick, with a little overshoot
           14: (2.6, 0.75), 15: (3.0, 0.75)}                # head turn and nod


def life(who: str, t: float) -> tuple[float, float, float, float, float, float]:
    """Small never-repeating idle motion for one person at time t (seconds): breathing (bob), side weight shift (lean,
    degrees), waist sway, head turn, head nod, arm sway. Each person has their own rhythm (seeded by their id)."""
    import zlib
    sd = zlib.crc32(who.encode("utf-8"))
    ph = [((sd >> (4 * i)) & 0xFF) / 255.0 * math.tau for i in range(7)]
    tau = math.tau
    breathe = 0.022 * math.sin(tau * 0.27 * t + ph[0])
    lean = 1.7 * math.sin(tau * 0.19 * t + ph[1]) + 0.6 * math.sin(tau * 0.47 * t + ph[2])
    sway = 1.3 * math.sin(tau * 0.15 * t + ph[3])
    turn = 8.0 * math.sin(tau * 0.11 * t + ph[4]) + 3.0 * math.sin(tau * 0.33 * t + ph[5])
    nod = 2.5 * math.sin(tau * 0.29 * t + ph[6]) + 1.2 * math.sin(tau * 0.27 * t + ph[0])
    arm = 3.0 * math.sin(tau * 0.27 * t + ph[0] + 0.6)
    return breathe, lean, sway, turn, nod, arm


ANTICIPATE = (10, 12)      # arm swings get a small wind-up first (cartoon anticipation)
WIND_UP = 0.16             # share of the swing the arm first moves the other way
WIND_S = 0.2               # seconds the wind-up takes


def anticipate(seq: list, dt: float) -> list:
    """A big arm swing (a gesture change of 35 degrees or more) first moves a little the other way, like a cartoon
    wind-up, instead of starting cold. Only frames where the arm was holding still are changed."""
    n = max(2, int(round(WIND_S / dt)))
    out = [list(v) if v is not None else None for v in seq]
    for j in ANTICIPATE:
        for i in range(1, len(seq)):
            a, b = seq[i - 1], seq[i]
            if a is None or b is None:
                continue
            d = float(b[j]) - float(a[j])
            if abs(d) < 35:
                continue
            for k in range(1, n + 1):
                c = seq[i - k] if i - k >= 0 else None
                if c is None or abs(float(c[j]) - float(a[j])) > 4:
                    break
                ramp = math.sin(math.pi / 2 * (n - k + 1) / n)            # grows towards the swing
                out[i - k][j] = float(out[i - k][j]) - WIND_UP * d * ramp
    return out


WOBBLE = (2.2, 0.32)       # antennae, tails and floppy ears: a loose, bouncy spring (Hz, damping)


def wobble(seq: list, dt: float) -> list:
    """Adds two follow-through angles (degrees: forward-back, side to side) to each frame for loose parts (a shrimp's
    antennae, a dog's ears and tail): they lag behind when the body moves, turns or bobs and bounce when it stops."""
    out, prev, st = [], None, None
    sub = 4
    h = dt / sub
    w = math.tau * WOBBLE[0]
    for v in seq:
        if v is None:
            out.append(None)
            prev, st = None, None
            continue
        v = list(v)
        if prev is None:
            st = [[0.0, 0.0], [0.0, 0.0]]
        else:
            vx = (float(v[0]) - float(prev[0])) / dt                    # sideways speed on the stage (units/s)
            yaw = math.radians(float(v[3]))
            fwd = (-(float(v[15]) - float(prev[15])) * 0.12 - (float(v[5]) - float(prev[5])) * 75.0
                   - (float(v[6]) - float(prev[6])) * 0.1) / dt - vx * math.sin(yaw) * 4.0     # walking: lean back
            side = (-((float(v[3]) - float(prev[3])) + (float(v[14]) - float(prev[14]))) * 0.1
                    - (float(v[7]) - float(prev[7])) * 0.2) / dt - vx * math.cos(yaw) * 4.0
            for s_, drive in zip(st, (clamp(fwd, -28, 28), clamp(side, -28, 28))):
                for _ in range(sub):
                    s_[1] += (w * w * (drive - s_[0]) - 2 * WOBBLE[1] * w * s_[1]) * h
                    s_[0] += s_[1] * h
        v = v[:19] + [round(clamp(st[0][0], -35, 35), 2), round(clamp(st[1][0], -35, 35), 2)]
        prev = v
        out.append(v)
    return out


def follow(seq: list, dt: float) -> list:
    """seq: one person's frame lists in time order (None while they are off stage). Each SPRINGS channel follows the
    pose instead of jumping to it. Positions, faces and held things are left exactly as they are."""
    out, state = [], None
    sub = 4
    h = dt / sub
    for v in seq:
        if v is None:
            out.append(None)
            state = None
            continue
        v = list(v)
        if state is None:                                   # first frame on stage: start at rest in the pose
            state = {j: [float(v[j]), 0.0] for j in SPRINGS}
        else:
            for j, (hz, zeta) in SPRINGS.items():
                w = math.tau * hz
                x, vel = state[j]
                target = float(v[j])
                if j == 3 and abs(target - x) > 120:           # an about-turn: no spin through the back
                    x = target
                    vel = 0.0
                for _ in range(sub):                            # semi-implicit Euler, stable at these rates
                    vel += (w * w * (target - x) - 2 * zeta * w * vel) * h
                    x += vel * h
                state[j] = [x, vel]
                v[j] = round(x, 4 if j == 5 else 2)
        out.append(v)
    return out


def person_frame(p: dict, sh: dict, who: str, depth: float, t: float) -> list:
    facing = 1 if p.get("facing", 1) >= 0 else -1
    fl = float(p.get("flip", facing) or facing)
    fl = clamp(fl, -1, 1)
    wa = clamp(float(p.get("walk_amt", 0.0) or 0.0))
    turn = clamp(float(p.get("turn", 0.3) or 0.0))
    base = (52 - 46 * turn) * (1 - wa) + 80 * wa                   # 3/4 view standing, nearly side-on walking
    rot = base * (fl if abs(fl) < 1 else facing)
    crouch = float(p.get("crouch", 0.0) or 0.0)
    crouch *= 1.0 - 0.75 * wa              # a 2D gait crouches at each footfall; in 3D that hunched a runner over 36 degrees
    ph = float(p.get("walk", 0.0) or 0.0)
    gk = _gait_k(p) if wa > 0.01 else 1.0
    bob = 0.12 * abs(math.sin(ph)) * wa * gk - crouch * S * 1.6
    bend = float(p.get("bend", 0.0) or 0.0) + float(p.get("lean", 0.0) or 0.0) * facing + crouch * 0.9
    sw = 34 * math.sin(ph) * wa * (1 + 0.6 * (gk - 1))                  # a run: about 52 degrees each way
    l0, l1 = sw + crouch * 1.4, -sw - crouch * 0.4
    if p.get("seated"):
        l0 = l1 = 86
        bob -= 0.1
        if p.get("seat_kind") in SEATS:                     # on a chair or throne: faces the camera, hips on the seat
            rot = 14 * facing
            depth = SEAT_Y - 0.45
    nf, no, ff, fo = _arms(p, t)
    a0f, a0o, a1f, a1o = (nf, no, ff, fo) if facing > 0 else (ff, fo, nf, no)
    lx, ly = p.get("look", (0.0, 0.0)) or (0.0, 0.0)
    hturn = clamp(float(lx) * 34 - rot * 0.15, -50, 50)
    hnod = clamp(float(ly) * 18, -20, 25)
    breathe, lean, sway, look_t, look_n, arm = life(who, t)       # 2026-12-17: nobody stands frozen
    still = 0.0 if p.get("seated") else (1.0 - wa)
    bob += breathe * (0.5 + 0.5 * still)
    bend += sway * still
    hturn += look_t * (0.4 + 0.6 * still)
    hnod += look_n
    a0f += arm
    a1f += arm * 0.8
    from toon3d.faces import FACES, face_name
    face = face_name(_expr_name(sh, who, t))
    if float(p.get("blink", 0.0) or 0.0) > 0.6 and FACES[face]["eyes"] in ("dot", "squint"):
        face = "blink_" + face if "blink_" + face in FACES else "blink"      # the blink keeps the mood (2026-12-19)
    hold = p.get("hold") or None
    hold = None if hold in ("none", "") else hold
    near = 0 if facing > 0 else 1
    if hold and eat_amount(sh, who, t) >= 0:
        near = 2                                          # 2 = at the mouth, being eaten
    x = (float(p["x"]) - X0) * S
    z = float(p.get("lift", 0.0) or 0.0) * S
    return [round(x, 4), depth, round(z, 4), round(rot, 2), round(float(p.get("scale", 1.0) or 1.0), 3), round(bob, 4),
            round(bend, 2), round(lean * still, 2), round(l0, 2), round(l1, 2), round(a0f, 2), round(a0o, 2), round(a1f, 2), round(a1o, 2),
            round(hturn, 2), round(hnod, 2), face, hold, near]


SQUASH3D = 0.8                       # share of the 2D squash a 3D body shows (2026-12-19)


def squash3d(p: dict) -> float:
    """The 2D squash (positive = squashed flat, negative = stretched tall), only at hops, jumps and big reactions."""
    return round(clamp(float(p.get("squash", 0.0) or 0.0), -0.25, 0.3) * SQUASH3D, 3)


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
    fis_all = shot_frames(tl, index, fps, step)
    lo, hi = (part[0], part[1]) if part is not None else (0, len(fis_all))
    # every frame of the shot is posed first (also when the farm draws only a piece), so the springs carry the same
    # motion into every piece and the pieces join without a jump
    raw = [stage.poses_at(tl, sh, fi / fps) for fi in fis_all[:hi]]
    ps_t = {id(ps): fi / fps for ps, fi in zip(raw, fis_all)}
    who_all = sorted({w for ps in raw for w in ps})
    track = {w: wobble(follow(anticipate([person_frame(ps[w], sh, w, depth.get(w, 0.0), fi / fps) if w in ps else None
                                          for ps, fi in zip(raw, fis_all)], step / fps), step / fps), step / fps)
             for w in who_all}
    for w in who_all:                                    # squash on a landing, stretch on a jump or a big reaction
        for v, ps in zip(track[w], raw):
            if v is not None and w in ps:
                v.append(squash3d(ps[w]))
                v.append(max(0.0, eat_amount(sh, w, ps_t[id(ps)])))      # v[22]: how far the bites have gone
    for k, n in enumerate(range(lo, min(hi, len(fis_all))), start=1):
        fi = fis_all[n]
        t = fi / fps
        times.append(t)
        poses = raw[n]
        cam2 = stage.camera_at(tl, sh, t, poses)
        pp = {}
        for w in poses:
            v = track[w][n]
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
        if k > 1 and cut_between(tl, sh, times[-2], t, frames[str(k - 1)]["cam"], frames[str(k)]["cam"], index):
            frames[str(k)]["cut"] = True                 # motion blur never smears across a camera cut (2026-12-19)
    cast = tl.get("cast") or {}
    look = {w: look3d(w, cast.get(w, {}), items.get(w, set())) for w in sh["chars"]}
    return {"story": "shot", "set": set_spec(sh), "seed": seed_for(sh), "people": look, "frames": frames,
            "n_frames": len(frames), "frame_start": 1, "frame_end": len(frames), "fps": fps, "step": step,
            "faces": str(faces_dir()), "out": str(out_dir), "size": list(size), "percent": 100, "samples": samples,
            "walkers": 0 if sh["scene"].get("type") == "indoor" or sh["scene"].get("ground") == "moon"
                       or sh["scene"].get("sky") == "space" else int(settings().get("walkers", 3)),
            "times": times, "motion_blur": motion_blur(step)}


def motion_blur(step: int) -> float:
    """Shutter for Blender's motion blur: half a frame (film look). Frames drawn `step` apart get a shorter shutter so
    the smear stays the same length; single stills (a huge step) get none, since their frames are not neighbours."""
    if step > 1000 or not settings().get("motion_blur", True):
        return 0.0
    return round(0.5 / max(1, step), 3)


def cut_between(tl, sh, ta, tb, ca, cb, index) -> bool:
    """True when the camera jumps (a cut) between two frames rather than gliding: halfway between, a glide is about
    halfway along, a cut is still at one end."""
    jump = math.dist(ca[:3], cb[:3]) + math.dist(ca[3:6], cb[3:6]) + abs(ca[6] - cb[6]) * 0.2
    if jump < 0.6:
        return False
    tm = (ta + tb) / 2
    cm = cam3d(stage.camera_at(tl, sh, tm, stage.poses_at(tl, sh, tm)), index)
    mid = [(a + b) / 2 for a, b in zip(ca, cb)]
    off = math.dist(cm[:3], mid[:3]) + math.dist(cm[3:6], mid[3:6]) + abs(cm[6] - mid[6]) * 0.2
    return off > 0.3 * jump


def is_3d_shot(sh: dict) -> bool:
    return not sh.get("screen") and sh["scene"].get("type") not in ("atlas", "map", "title")


def slept_through(elapsed: float, timeout: float) -> bool:
    """A time-out that came far later than its limit: the computer was asleep, nothing hung."""
    return elapsed > timeout * 1.5 + 60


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
    for attempt in (1, 2):
        t0 = time.monotonic()
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, creationflags=paths.NO_WINDOW)
            break
        except subprocess.TimeoutExpired:
            # 2026-12-21: the PC slept 42 hours in the middle of a shot; the clock ran on, so Blender "timed out after
            # -136840 seconds" and the whole video failed. A real hang is stopped right at the limit: far past it means
            # the computer was asleep, so that shot is drawn once more.
            if attempt == 1 and slept_through(time.monotonic() - t0, timeout):
                continue
            raise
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
    marks = []
    for wname, p in poses.items():
        if p.get("emote"):
            height = 5.9 * float(p.get("scale", 1.0) or 1.0)
            ex, ey, _ = project(c3, ((p["x"] - X0) * S, 0.0, p.get("lift", 0.0) * S + height + 0.5))
            marks.append((p["emote"][0], ex + 60 * z * p["facing"], ey, p["emote"][1]))
    pows = [m for m in marks if str(m[0]).startswith("pow:")]
    for kind, ex, ey, u in sorted(marks, key=lambda m: str(m[0]).startswith("pow:")):   # sound words drawn last
        if not kind.startswith("pow:") and any(abs(ex - px) < 300 * z and abs(ey - py) < 220 * z for _, px, py, _ in pows):
            continue                      # 2026-12-19: a "!" landed on "CHOMP!" and read "C!OMP"
        draw_emote(c, kind, ex, ey, u, z)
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
    plan.update(frames=frames, n_frames=len(ts), frame_end=len(ts), times=list(ts), motion_blur=0.0)
    return plan
