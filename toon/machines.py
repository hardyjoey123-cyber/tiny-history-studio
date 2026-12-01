"""Machines that WORK on screen (2026-11-30 brief: "if someone pulls a lever, show the hand grip it, the lever move, and
the mechanism respond").

A machine is a scene prop with an "id" and numeric controls (0-1) that prop beats tween like x/air/rot:
    {"type": "prop", "id": "press", "to": {"pull": 1}, "dur": 1.2, "by": "peter", "sfx": "press"}
"by" puts that person's hands on the machine's handle for the move (they reach in just before it and let go after it),
and their body leans into the work. Everything the controls drive (the screw turning, the platen coming down, the
printed page) is drawn by the prop itself in hscenes.py, so the mechanism always answers the hand.
"""
from __future__ import annotations

import math

from .draw import clamp, lerp

# the numeric controls each machine has (all 0-1); prop beats tween them, "set" can jump them
CONTROLS = {
    "printing_press": {"pull", "bed", "printed", "ink"},
    "type_line": {"ink"},
    "scribe_desk": {"written"},           # "by" a scribe: the pen hand follows the line being written
    "lever": {"pull"},
    "pisa_tower": {"floors", "lean", "bend", "weights", "dug"},   # floors 0-1, lean = real tilt / 10 (2026-11-30)
}
DEFAULTS = {"bed": 1.0, "floors": 1.0}
CALM = {"scribe_desk"}    # the press carriage starts under the platen
# handle point of each machine in the prop's own drawing units (origin = middle of its base, y up is negative)
BAR_Y = -262              # printing press: height of the bar where it leaves the screw (prop units)
REACH_IN = 0.3            # seconds the hands take to reach the handle before the move, and to let go after it


def bar_end(pull: float) -> tuple[float, float, float]:
    """Printing press: where the end of the bar (the handle) is for a pull of 0-1, and how near the viewer it is (0-1).
    The bar turns round the upright screw; drawn so the pull reads at phone size: the handle comes from up and back
    (short bar, small knob) down and out towards the pressman standing to the right (long bar, big knob)."""
    u = clamp(pull)
    return 250 + 80 * u, BAR_Y + 72 + 70 * u, u          # chest height of a pressman standing beside it


def handle(kind: str, p: dict) -> tuple[float, float] | None:
    """The handle point in the prop's own units, for the controls in p."""
    if kind == "printing_press":
        x, y, _ = bar_end(float(p.get("pull", 0.0)))
        return x, y
    if kind == "lever":
        a = math.radians(-35 + 70 * clamp(float(p.get("pull", 0.0))))
        return 260 * math.sin(a), -60 - 260 * math.cos(a)
    if kind == "scribe_desk":                                               # the pen point moves along the line being written
        w = clamp(float(p.get("written", 0.0))) * 8
        row = min(7, int(w))
        from .hscenes import DESK_K
        return (14 + 114 * (w - row if w < 8 else 1.0)) * DESK_K, (-392 + row * 8.5) * DESK_K
    return None


def world_handle(spec_p: dict, state: dict, indoor: bool) -> tuple[float, float] | None:
    """The handle in world units for a prop of the scene (spec_p) in its state at this moment (from stage.prop_at)."""
    from . import hscenes
    kind = spec_p["kind"]
    p = {**spec_p, **(state.get("set") or {})}
    h = handle(kind, p)
    if h is None:
        return None
    x, y, s, _ = hscenes.prop_pos(spec_p, indoor)
    x = state["x"]
    y = y - state["air"]
    fl = -1 if spec_p.get("flip") else 1
    return x + h[0] * s * fl, y + h[1] * s


def operate(tl: dict, sh: dict, t: float, poses: dict, ctx: dict) -> None:
    """Hands onto the handle and the body into the work, for everyone operating a machine at time t."""
    ops = sh.get("operate") or []
    if not ops:
        return
    from .rigs import CAST
    spec = sh["scene"]
    indoor = spec.get("type") == "indoor"
    by_id = {p.get("id"): p for p in spec.get("props") or [] if p.get("id")}
    for op in ops:
        who, pid = op["who"], op["id"]
        t0, t1 = op["t0"], op["t1"]
        if not (t0 - REACH_IN <= t <= t1 + REACH_IN) or who not in poses or pid not in by_id:
            continue
        state = (ctx.get("props") or {}).get(pid)
        if state is None:
            continue
        g = world_handle(by_id[pid], state, indoor)
        if g is None:
            continue
        pose = poses[who]
        rig = CAST[who]
        # stand where the arms can work: the handle a forearm's length in front of the chest, never inside the body
        want = 150 * pose["scale"]
        ahead = (g[0] - pose["x"]) * pose["facing"]
        if abs(ahead - want) > 1 and by_id[pid]["kind"] not in CALM:     # (a scribe stands behind his desk)                                          # a step in or back, then the body rides the handle
            kk = min(clamp((t - (t0 - REACH_IN)) / REACH_IN), clamp((t1 + REACH_IN - t) / REACH_IN))
            shift = max(-140.0, min(140.0, want - ahead))
            pose["x"] -= pose["facing"] * shift * (kk * kk * (3 - 2 * kk))
        k = min(clamp((t - (t0 - REACH_IN)) / REACH_IN), clamp((t1 + REACH_IN - t) / REACH_IN))
        k = k * k * (3 - 2 * k)
        u = clamp((t - t0) / max(0.05, t1 - t0))
        effort = math.sin(math.pi * u) if t0 <= t <= t1 else 0.0
        if by_id[pid]["kind"] in CALM:                                    # writing is not heavy work
            effort *= 0.15
        # lean into it: feet apart, knees bend, the waist follows the handle down and round
        pose["stance"] = max(pose.get("stance", 0.0), 22 * k)
        pose["crouch"] = pose.get("crouch", 0.0) + (8 + 14 * effort) * k
        pose["bend"] = pose.get("bend", 0.0) + ((4 if by_id[pid]["kind"] in CALM else 10) + 16 * effort) * k
        pose["lean"] = pose.get("lean", 0.0) + 3 * effort * k
        pts = [(g[0] - 14 * pose["facing"], g[1] + 6), (g[0] + 10 * pose["facing"], g[1] - 4)]
        loc = [rig.to_local(pose, gx, gy) for gx, gy in pts]
        pose["hands"] = loc
        pose["hands_k"] = k
        pose["hands_front"] = True
        pose["_grip_world"] = pts
        pose["_operating"] = pid


def strain_faces(sh: dict) -> list[tuple[str, float, float]]:
    """(who, t0, t1) of every machine move done by someone, for the timeline's effort faces."""
    return [(o["who"], o["t0"], o["t1"]) for o in sh.get("operate") or []]


def lerp_controls(k: dict, s: dict, flags: dict, u_e: float) -> None:
    """Tween a prop key's numeric controls into its flags (called by stage.prop_at)."""
    for name, (a, b) in (k.get("n") or {}).items():
        flags[name] = lerp(a, b, u_e)
