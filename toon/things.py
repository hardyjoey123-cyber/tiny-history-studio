"""Things people handle (added 2026-11-29): objects with weight that are gripped, lifted, pulled, dragged,
carried, put down, dropped and broken, with the hands locked onto them.

A shot lists its things:  "things": [{"id": "stone", "kind": "stone", "x": 0.52, "air": 70}]
(x 0-1 across the stage like props and people; air = pixels above the floor). Characters act on them through
action beats (`lift`, `pull`, `put_down`, `drop`, `reach`, `drag_to`, and walking while holding one), and a thing can
move on its own with a `thing` beat: {"type": "thing", "id": "stone", "do": "fall", "break": true} (also `move`,
`hide`, `show`).

How it stays believable:
- The OBJECT follows the body (lifted from where it lay to the carrier's chest, slid by the tugs of a pull, dragged
  a step behind the hands), and the HANDS are then placed on its handles by inverse kinematics, so they never float.
- Let go, it is thrown by its last motion and falls under gravity, bounces a little, slides, rocks and settles.
  A breakable thing that lands hard splits into its two pieces, which separate and settle on their own.
Everything is a pure function of time, like the rest of the stage.
"""
from __future__ import annotations

import math

import skia

from .draw import INK, clamp, ease_in_out, ease_out, fill, lerp, line, oval, poly, rrect, shade, shape, stroke
from .scenes import FLOOR_Y, WORLD_W

G = 2700.0                       # gravity, px/s^2 (a person is ~480 px = 1.75 m)
# kind: (width, height, colour, breaks into (share of the width for the left piece) or None)
KINDS = {
    "stone": (180, 76, (196, 150, 110), 0.64),        # the Stone of Destiny: 66 x 27 cm face, iron rings at the ends
    "stone_big": (116, 76, (196, 150, 110), None),
    "stone_small": (64, 76, (196, 150, 110), None),
    "crate": (120, 100, (176, 130, 80), None),
    "sack": (110, 90, (206, 180, 130), None),
    "chest_box": (130, 96, (140, 90, 50), None),
    "bucket": (60, 70, (150, 120, 80), None),
    "log": (200, 44, (140, 96, 60), None),
    "suitcase": (110, 80, (120, 70, 50), None),
}
THING_DO = ("fall", "move", "hide", "show")
# How heavy each thing reads (0 light - 1 very heavy). Sets how long lifting and putting down take, how deep the squat
# and how hard the strain is, whether carrying it slows the walk, and how loud it lands (2026-11-29).
WEIGHT = {"stone": 1.0, "stone_big": 0.85, "stone_small": 0.35, "crate": 0.6, "sack": 0.5, "chest_box": 0.75,
          "bucket": 0.25, "log": 0.65, "suitcase": 0.35}


def weight(kind: str | None) -> float:
    return WEIGHT.get(kind or "", 0.6)


def validate(things, tag: str) -> list[str]:
    errs = []
    if things is None:
        return errs
    if not isinstance(things, list):
        return [f"{tag}: things must be a list"]
    for th in things:
        if not isinstance(th, dict) or not th.get("id") or th.get("kind") not in KINDS:
            errs.append(f"{tag}: each thing needs an 'id' and a kind from {sorted(KINDS)}")
        elif not isinstance(th.get("x", 0.5), (int, float)):
            errs.append(f"{tag}: thing x must be a number 0-1")
    return errs


def world_x(x: float) -> float:
    return 100 + float(x) * (WORLD_W - 200)


def size(kind: str) -> tuple[float, float]:
    w, h, _, _ = KINDS.get(kind, KINDS["crate"])
    return float(w), float(h)


# ================================================================ state through time
def _pose(tl, sh, who, t):
    from . import stage
    return stage.pose_at(tl, sh, who, t)


def _rig(who):
    from .rigs import CAST
    return CAST[who]


CARRY = (46, -150)               # where a carried thing's centre sits, in the carrier's upper-body space


def _anchor(tl, sh, who, t, kind, pose=None):
    """World centre of a thing held by `who` at t (in front of the belly, carried by both hands)."""
    p = pose or _pose(tl, sh, who, t)
    if p is None:
        return None
    rig = _rig(who)
    cx, cy = rig.to_world(p, CARRY[0], CARRY[1])
    return cx, cy


def _ease_heavy(u: float) -> float:
    """Slow to start, slow to finish: heavy things fight back."""
    u = clamp(u)
    return u * u * u * (u * (u * 6 - 15) + 10)


def _tug(u: float, n: int = 3) -> float:
    """Progress of a pull done in n tugs: each tug jerks it along, then it sticks for a moment."""
    u = clamp(u)
    k = u * n
    i = min(n - 1, int(k))
    f = k - i
    return (i + ease_out(clamp(f / 0.55))) / n


def state(tl, sh, tid: str, t: float, poses: dict | None = None, cheap: bool = False, _depth: int = 0) -> dict | None:
    """Where thing `tid` is at time t: x, y (bottom centre, world), rot (degrees), held_by, grips (world points for
    the back and front hand, or None), pieces (after a break), visible."""
    th = (sh.get("things") or {}).get(tid)
    if th is None:
        return None
    s = dict(th["init"])
    w, h = size(s["kind"])
    s.update(held_by=None, grips=None, mode=None, pieces=None, vis=s.get("vis", True))
    phys = None                                                          # (t0, x, air, vx, vy, rot, vr, breaks)
    keys = [k for k in th["keys"] if k["t"] <= t]
    for idx, k in enumerate(keys):
        nxt = th["keys"][th["keys"].index(k) + 1]["t"] if th["keys"].index(k) + 1 < len(th["keys"]) else 9e9
        at = min(t, nxt)                                                 # evaluate this key up to the next one
        do = k["do"]
        u = clamp((at - k["t"]) / max(0.01, k.get("dur", 0.01)))
        if do in ("hide", "show"):
            s["vis"] = do == "show"
            continue
        if do == "move":
            e = ease_in_out(u)
            s["x"] = lerp(k["x0"], k.get("x1", k["x0"]), e)
            s["air"] = lerp(k["a0"], k.get("a1", k["a0"]), e)
            s["rot"] = lerp(k["r0"], k.get("r1", k["r0"]), e)
            phys = None
            continue
        if do in ("fall", "drop"):
            vx, vy = k.get("vx", 0.0), k.get("vy", 0.0)
            if do == "drop" and k.get("who") and not cheap and _depth < 3:   # thrown by the last motion of the hands
                a = state(tl, sh, tid, k["t"] - 1e-3, None, False, _depth + 1)
                b = state(tl, sh, tid, k["t"] - 0.05, None, False, _depth + 1)
                if a and b:
                    vx = (a["x"] - b["x"]) / 0.05 * 0.6
                    vy = -((a["y"] - b["y"]) / 0.05) * 0.6
                    s["x"], s["air"], s["rot"] = a["x"], FLOOR_Y - a["y"], a["rot"]
            phys = (k["t"], s["x"], s["air"], vx, vy, s["rot"], k.get("spin", 0.0), bool(k.get("break")))
            s.update(_simulate(phys, at, s["kind"]))
            s["held_by"] = None
            continue
        who = k.get("who")
        p_at = (poses or {}).get(who) if (poses and abs(at - t) < 1e-6) else None
        if cheap:
            if who and do in ("lift", "carry"):
                s["held_by"] = who
            continue
        if do == "lift":
            # rest -> chest: lifted between 45% and 80% of the action, then carried
            rest = (s["x"], FLOOR_Y - s.get("air", 0.0) - h / 2)
            v = (u - 0.45) / 0.35
            if v <= 0:
                s["held_by"] = who if u >= 0.38 else None
                s["mode"] = "grip" if u >= 0.18 else None
            else:
                an = _anchor(tl, sh, who, at, s["kind"], p_at)
                if an:
                    e = _ease_heavy(v)
                    cx, cy = lerp(rest[0], an[0], e), lerp(rest[1], an[1], e)
                    s["x"], s["air"] = cx, FLOOR_Y - cy - h / 2
                s["held_by"], s["mode"] = who, "carry"
            phys = None
        elif do == "carry":                                                # held from the start of the shot
            an = _anchor(tl, sh, who, at, s["kind"], p_at)
            if an:
                s["x"], s["air"] = an[0], FLOOR_Y - an[1] - h / 2
            s["held_by"], s["mode"] = who, "carry"
            phys = None
        elif do == "put_down":
            t_end = k["t"] + 0.72 * k.get("dur", 1.6)
            an = _anchor(tl, sh, who, min(at, t_end), s["kind"], p_at if at < t_end else None)
            v = clamp(u / 0.72)
            if an:
                floor_air = float(k.get("air", 0.0))                       # set down on the floor, or onto something
                cy = lerp(an[1], FLOOR_Y - floor_air - h / 2, _ease_heavy(v))
                s["x"], s["air"] = an[0], (max(floor_air, FLOOR_Y - cy - h / 2) if v < 1 else floor_air)
            s["held_by"], s["mode"] = (who, "carry") if u < 0.8 else (None, None)
            s["rot"] = 0.0
            phys = None
        elif do == "pull":
            x0, x1 = k["x0"], k["x1"]
            s["x"] = lerp(x0, x1, _tug(u, k.get("tugs", 3)))
            s["held_by"], s["mode"] = who, "pull"
            s["pull_dir"] = 1 if x1 >= x0 else -1
            phys = None
        elif do == "drag":
            p = p_at or _pose(tl, sh, who, at)
            if p is not None:
                gap = k.get("gap", 150.0)
                s["x"] = p["x"] + p["facing"] * gap + math.sin(at * 9.0) * 2.0
                s["air"] = 0.0
                s["rot"] = math.sin(at * 7.0) * 0.6
            s["held_by"], s["mode"] = who, "drag"
            phys = None
        elif do == "reach":
            s["mode"] = "reach"
            s["held_by"] = None
            s["reacher"] = who
        elif do == "release":
            s["held_by"], s["mode"] = None, None
    s["y"] = FLOOR_Y - s.get("air", 0.0)
    return s


def _simulate(phys, t, kind):
    t0, x, air, vx, vy, rot, vr, breaks = phys
    w, h = size(kind)
    dt = 1 / 240
    n = int(max(0.0, t - t0) / dt)
    broken = None
    bounces = 0
    for i in range(n):
        vy -= G * dt
        x += vx * dt
        air += vy * dt
        rot += vr * dt
        if air <= 0:
            air = 0.0
            if vy < -60:
                if breaks and broken is None:
                    broken = t0 + i * dt
                    vy, vx, vr = -vy * 0.08, vx * 0.3, 0.0
                else:
                    vy, vx, vr = -vy * 0.22, vx * 0.55, -vr * 0.3
                bounces += 1
            else:
                vy = 0.0
                vx *= 0.9
                rot *= 0.86
                vr *= 0.8
    out = {"x": x, "air": air, "rot": rot % 360 if abs(rot) > 360 else rot, "broken_at": broken}
    if broken is not None:
        out["pieces"] = _pieces(t - broken, kind)
    return out


def _pieces(dt: float, kind: str):
    """Two pieces after a break: they spring apart, slide, rock and settle."""
    share = KINDS[kind][3] or 0.6
    sp = 1 - math.exp(-dt * 7)
    rock = math.exp(-dt * 3.2) * math.sin(dt * 16)
    return {"share": share, "a_dx": -22 * sp, "b_dx": 58 * sp, "a_rot": -3 * sp + 4 * rock * 0.4, "b_rot": 11 * sp + 9 * rock,
            "b_lift": max(0.0, math.sin(min(dt, 0.25) / 0.25 * math.pi)) * 26}


def grips(s: dict, who_pose: dict, rig) -> list | None:
    """World points where the back and front hand hold the thing."""
    w, h = size(s["kind"])
    cx, cy = s["x"], s["y"] - h / 2
    f = who_pose["facing"]
    mode = s.get("mode")
    if mode in ("carry", "grip"):
        ends = [(cx - w / 2 + 8, cy + 4), (cx + w / 2 - 8, cy + 4)]
        return ends if f > 0 else ends[::-1]
    if mode in ("pull", "reach"):                                            # both hands on the near end
        near = cx - f * (w / 2 - 10)
        if (who_pose["x"] - cx) * f > 0:                                      # standing beyond it, facing it: near end is the other one
            near = cx + f * (w / 2 - 10)
        return [(near - f * 6, cy - 8), (near + f * 6, cy + 14)]
    if mode == "drag":                                                       # the coat's front corners
        end = cx - f * (w / 2 + 70)
        return [(end + f * 6, FLOOR_Y - 34), (end - f * 4, FLOOR_Y - 20)]
    return None


def finish(tl, sh, t: float, poses: dict) -> dict:
    """Work out every thing at time t and put the hands of whoever holds one on it. Returns {id: state}."""
    out = {}
    for tid in (sh.get("things") or {}):
        s = state(tl, sh, tid, t, poses)
        if s is None:
            continue
        out[tid] = s
        holder = s.get("held_by") or s.get("reacher")
        helpers = sh["things"][tid].get("helpers", {})
        for who in [holder] + [h_ for h_, (a, b) in helpers.items() if a <= t < b]:
            if not who or who not in poses:
                continue
            p = poses[who]
            g = grips(s, p, _rig(who))
            if not g:
                continue
            rig = _rig(who)
            k = p.get("grip_k", 1.0)
            loc = [rig.to_local(p, gx, gy) for gx, gy in g]
            p["hands"] = loc
            p["hands_k"] = k
            p["hands_front"] = s.get("mode") in ("carry", "grip")
            p["_grip_world"] = g
    return out


def look_point(tl, sh, tid: str, t: float):
    """A cheap position for eyes and camera (never asks where a body is, so it can't loop)."""
    th = (sh.get("things") or {}).get(tid)
    if th is None:
        return None
    s = state(tl, sh, tid, t, None, cheap=True)
    if s is None:
        return None
    w, h = size(s["kind"])
    if s.get("held_by"):
        from . import stage
        ch = sh["chars"].get(s["held_by"])
        if ch:
            return stage._x_only(ch, t) + 50, FLOOR_Y - 190
    return s["x"], s["y"] - h / 2


# ================================================================ drawing
def _stone_face(c, x0, x1, y0, y1, col, ring_l=True, ring_r=True, crack=False, cross=True):
    shape(c, rrect(x0, y0, x1, y1, 8), col, w=6)
    c.drawRect(skia.Rect.MakeLTRB(x0 + 6, y0 + 6, x1 - 6, y0 + 16), fill(shade(col, 1.12)))
    for i in range(int((x1 - x0) / 26)):                                     # tool marks on the sandstone
        xx = x0 + 14 + i * 26
        line(c, xx, y0 + 26, xx + 8, y1 - 14, shade(col, 0.86), 3)
    if cross:
        cxm = (x0 + x1) / 2
        line(c, cxm - 12, y0 + 30, cxm + 12, y0 + 30, shade(col, 0.7), 5)
        line(c, cxm, y0 + 20, cxm, y0 + 44, shade(col, 0.7), 5)
    for side, on in ((-1, ring_l), (1, ring_r)):
        if on:
            ex = x0 if side < 0 else x1
            c.drawCircle(ex + side * 4, (y0 + y1) / 2 - 4, 14, stroke(INK, 9))
            c.drawCircle(ex + side * 4, (y0 + y1) / 2 - 4, 14, stroke((96, 92, 96), 5))
    if crack:
        p = skia.Path()
        xm = x0 + (x1 - x0) * 0.64
        p.moveTo(xm, y0)
        p.lineTo(xm - 6, y0 + 20)
        p.lineTo(xm + 4, y0 + 40)
        p.lineTo(xm - 4, y1)
        c.drawPath(p, stroke(shade(col, 0.55), 4))


def draw(c, s: dict, t: float, drag_coat: dict | None = None) -> None:
    if not s or not s.get("vis", True):
        return
    kind = s["kind"]
    w, h, col, _ = KINDS[kind]
    x, y = s["x"], s["y"]
    # contact shadow
    k = 1 / (1 + s.get("air", 0.0) / 120)
    c.drawOval(skia.Rect.MakeXYWH(x - w * 0.6 * k, FLOOR_Y - 12, w * 1.2 * k, 26), fill(INK, 60 * k))
    if s.get("mode") == "drag" and drag_coat is not None:                   # the coat it is dragged on
        f = drag_coat["facing"]
        gx = s["x"] - f * (w / 2 + 70)
        coat = poly([(x - f * w * 0.62, FLOOR_Y - 4), (x + f * w * 0.62, FLOOR_Y - 4), (x + f * w * 0.6, FLOOR_Y + 14),
                     (gx, FLOOR_Y - 14), (gx, FLOOR_Y - 40)])
        shape(c, coat, (120, 110, 96), w=5)
        line(c, gx, FLOOR_Y - 40, x - f * w * 0.3, FLOOR_Y - 6, (96, 88, 76), 4)
    pcs = s.get("pieces")
    if kind == "stone" and pcs:
        share = pcs["share"]
        xl, xr = x - w / 2, x + w / 2
        xm = xl + w * share
        for a, b, dx, rot, lift, rl, rr in ((xl, xm, pcs["a_dx"], pcs["a_rot"], 0, True, False),
                                            (xm, xr, pcs["b_dx"], pcs["b_rot"], pcs["b_lift"], False, True)):
            c.save()
            c.translate((a + b) / 2 + dx, y - lift)
            c.rotate(rot)
            _stone_face(c, a - (a + b) / 2, b - (a + b) / 2, -h, 0, col, rl, rr, cross=(a == xl))
            c.restore()
        return
    c.save()
    c.translate(x, y - h / 2)
    c.rotate(s.get("rot", 0.0))
    c.translate(0, h / 2)
    if kind == "stone":
        _stone_face(c, -w / 2, w / 2, -h, 0, col, crack=bool(s.get("mended")))
    elif kind == "stone_big":
        _stone_face(c, -w / 2, w / 2, -h, 0, col, ring_l=True, ring_r=False, crack=False)
        c.drawPath(poly([(w / 2 - 4, -h + 2), (w / 2 - 10, -h + 30), (w / 2 - 2, -16)], close=False), stroke(shade(col, 0.6), 4))
    elif kind == "stone_small":
        _stone_face(c, -w / 2, w / 2, -h, 0, col, ring_l=False, ring_r=True, cross=False)
    elif kind in ("crate", "chest_box", "suitcase"):
        shape(c, rrect(-w / 2, -h, w / 2, 0, 6), col, w=6)
        for yy in (-h * 0.66, -h * 0.33):
            line(c, -w / 2 + 6, yy, w / 2 - 6, yy, shade(col, 0.7), 4)
    elif kind == "sack":
        p = skia.Path()
        p.moveTo(-w / 2, 0)
        p.cubicTo(-w / 2 - 10, -h * 0.7, -w / 4, -h, 0, -h * 1.05)
        p.cubicTo(w / 4, -h, w / 2 + 10, -h * 0.7, w / 2, 0)
        p.close()
        shape(c, p, col, w=6)
    elif kind == "bucket":
        shape(c, poly([(-w / 2, -h), (w / 2, -h), (w / 2 - 8, 0), (-w / 2 + 8, 0)]), col, w=5)
    elif kind == "log":
        shape(c, rrect(-w / 2, -h, w / 2, 0, h / 2), col, w=5)
        shape(c, oval(w / 2 - 10, -h / 2, 12, h / 2 - 2), shade(col, 1.3), w=4)
    c.restore()
