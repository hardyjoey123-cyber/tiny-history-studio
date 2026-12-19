"""Cut-off check (2026-12-07, Joey: "stuff is still getting cut off ... it has to stop").

The earlier fixes guessed sizes (an arm box, a "small prop" box) and let big props such as a lighthouse, a wall or a
ship run off the edge. This check does not guess: it draws every person (with hands and what they hold) and every
prop on its own, small, with the real camera, and looks at the pixels. Anything that is partly inside the frame and
partly outside its left, right or top edge is a cut-off. `fix_timeline` then re-frames those shots (zooming out step
by step, or moving the camera so the thing is fully in or fully out) until no shot has one.
"""
from __future__ import annotations

import math

import numpy as np
import skia

from . import hscenes, machines
from . import things as THINGS
from .rigs import CAST
from .stage import FLOOR_Y, W, H, WORLD_W, camera_at, items_at, poses_at, prop_at

GROUND = {"dune", "rail", "fence", "crater", "bridge"}   # ground and long scenery may run on past the edge like a real set
K = 0.12                     # mask scale: 1 mask pixel = about 8 screen pixels
SHARE = 0.03                  # a part this big (share of the object's pixels) on both sides of an edge = cut off
MIN_PX = 4                    # and at least this many mask pixels on each side
WIDEST = 0.68                 # the camera's widest zoom
SOLID = 150                   # only solid paint counts: light beams, smoke, glow and dust may leave the frame
STEP = 0.4                    # seconds between checked moments in a shot

_MW, _MH = int(3 * W * K), int(2 * H * K)          # the frame sits in the middle column, bottom half of the mask


def _surface():
    return skia.Surface(_MW, _MH)


def _begin(surf, cam):
    """A transparent mask canvas with the camera applied; the frame is at x in [W, 2W), y in [H, 2H) (mask units / K)."""
    c = surf.getCanvas()
    c.clear(skia.Color4f(0, 0, 0, 0))
    c.save()
    c.scale(K, K)
    c.translate(W, H)                                          # frame origin inside the mask
    cx, cy, z = cam
    c.translate(W / 2, H / 2)
    c.scale(z, z)
    c.translate(-cx, -cy)
    return c


def _measure(surf) -> dict:
    a = surf.makeImageSnapshot().toarray()[..., 3]
    m = a > SOLID
    total = int(m.sum())
    if total == 0:
        return {"total": 0}
    x0, x1 = int(W * K), int(2 * W * K)
    y0 = int(H * K)
    inside = int(m[y0:, x0:x1].sum())
    cols, rows = np.nonzero(m.any(axis=0))[0], np.nonzero(m.any(axis=1))[0]
    return {"total": total, "inside": inside, "left": int(m[:, :x0].sum()), "right": int(m[:, x1:].sum()),
            "top": int(m[:y0, x0:x1].sum()), "w": (cols[-1] - cols[0] + 1) / K, "h": (rows[-1] - rows[0] + 1) / K,
            "top_y": rows[0] / K - H}                                     # screen y of its highest point


def _sliced(r: dict, cam=(0.0, 0.0, 1.0)) -> list[str]:
    z = cam[2]
    if not r.get("total") or r["inside"] < max(MIN_PX, SHARE * r["total"]):
        return []
    sides = []
    for side in ("left", "right", "top"):
        if r[side] < max(MIN_PX, SHARE * r["total"]):
            continue
        if side in ("left", "right") and r["w"] / z * WIDEST > W * 0.95:   # too wide even for the widest shot: the backdrop
            continue
        if side == "top" and (r["h"] / z * WIDEST > H * 0.8                 # too tall even for the widest shot,
                              or cam[1] + (r["top_y"] - H / 2) / z < 60):  # or it reaches the top of the whole set
            continue
        sides.append(side)
    return sides


# ---------------------------------------------------------------- drawing one object
def _draw_prop(c, sh, p, t, cam):
    indoor = sh["scene"].get("type") == "indoor"
    x, y, s, fade = hscenes.prop_pos(p, indoor)
    gy = y
    y -= float(p.get("air", 0))
    rot = 0.0
    st = prop_at(sh, p["id"], t) if p.get("id") else None
    if st is not None:
        x, y, rot = st["x"], gy - st["air"], st["rot"]
        if st.get("set"):
            p = {**p, **st["set"]}
        p = {**p, "_kin": {}, "_layer": "back"}
    animated = p["kind"] in hscenes.ANIMATED or bool(p.get("fly")) or bool(p.get("id")) or p["kind"] in hscenes.FRONT_LAYER
    if p.get("fly"):
        x += float(p["fly"]) * (t - sh["t0"])
    if fade > 0 and not animated and sh["scene"].get("type") == "outdoor":   # baked into the far layer, which pans slower
        cx, _, z = cam
        half = 540 / max(z, 0.05)
        dx = (cx - WORLD_W / 2) * hscenes.PARALLAX
        x += max(min(dx, cx - half), cx + half - WORLD_W) if half * 2 < WORLD_W else 0.0
    c.save()
    c.translate(x, y)
    if rot:
        ph = hscenes.PIVOT.get(p["kind"], 0.5) * hscenes.PROP_H.get(p["kind"], 300) * s
        c.translate(0, -ph)
        c.rotate(rot * (-1 if p.get("flip") else 1))
        c.translate(0, ph)
    c.scale(s * (-1 if p.get("flip") else 1), s)
    try:
        hscenes.PROP_DRAW[p["kind"]](c, p, t)
    except Exception:
        pass
    c.restore()


def _draw_person(c, sh, t, p, held_things, thing_now):
    from .render import draw_item
    c.save()
    c.translate(p["x"], p["y"] - p["lift"])
    fl = p["flip"]
    c.scale(p["scale"] * (1 if fl >= 0 else -1) * max(abs(fl), 0.4), p["scale"])
    try:
        CAST[p["who"]].draw(c, p)
        if p.get("hands") and p.get("_grip_world"):
            CAST[p["who"]].draw_hands(c, p)
    except Exception:
        pass
    c.restore()
    rig = CAST[p["who"]]
    for it in items_at(sh, t):
        if it.get("who") == p["who"]:
            ix = p["x"] + p["facing"] * rig.shoulder[0] * 1.3 * p["scale"]
            iy = p["y"] - p["lift"] - 150 * p["scale"]
            if it.get("toss") is not None:
                u = it["toss"]
                iy -= 4 * it.get("height", 520) * u * (1 - u)
            try:
                draw_item(c, it["kind"], ix, iy, it["pop"] * 1.3)
            except Exception:
                pass
    for tid in held_things:
        try:
            THINGS.draw(c, thing_now[tid], t)
        except Exception:
            pass


# ---------------------------------------------------------------- checking a shot
def _state(tl, sh, t):
    ctx = {"effects": sh.get("effects") or [], "t0": sh["t0"], "props": {i: prop_at(sh, i, t) for i in sh.get("props") or {}},
           "kin": {}}
    poses = poses_at(tl, sh, t)
    thing_now = THINGS.finish(tl, sh, t, poses)
    try:
        machines.operate(tl, sh, t, poses, ctx)
    except Exception:
        pass
    return poses, thing_now


def _leaving(sh, p, t) -> bool:
    """A prop the script sends off the set (a balloon flying away past the edge or up into the sky) may cross the
    frame edge while it leaves: that is an exit, not a cut-off."""
    if p.get("fly"):
        return True
    pr = (sh.get("props") or {}).get(p.get("id")) if p.get("id") else None
    for k in (pr or {}).get("keys") or []:
        if k["t"] <= t and (("x1" in k and not 0 <= k["x1"] <= WORLD_W) or k.get("a1", 0) > 500):
            return True
    if pr and pr.get("keys") and any(k["t"] <= t for k in pr["keys"]):     # driven or pushed past the end of the set
        if "_pspans" not in sh:
            sh["_pspans"] = prop_spans(sh)
        sp = sh.get("_pspans") or {}
        lo, hi = sp.get(p["id"], (100.0, WORLD_W - 100.0))
        if lo < 0 or hi > WORLD_W:
            return True
    return False


def cuts_at(tl, sh, t, surf=None) -> list[dict]:
    """Everything sliced by the left, right or top frame edge at time t."""
    if sh.get("screen") or sh["scene"].get("type") in ("atlas", "map"):
        return []
    surf = surf or _surface()
    poses, thing_now = _state(tl, sh, t)
    cam = camera_at(tl, sh, t, poses)
    out = []
    if _is3d(sh):
        # 2026-12-17: a 3D shot is checked with the real 3D bodies through the real 3D camera. The 2D drawings and
        # perspective-free framing pulled almost every close-up back to a wide shot, so people looked tiny. Scenery
        # may run past the edge like a real set; only people (with their hands and hats) are checked.
        from . import scene3d
        for w, side in scene3d.cuts3d(tl, sh, t, poses, cam):
            out.append({"t": round(t, 2), "what": w, "kind": "person", "side": side})
        return out
    holders = {}
    for tid, s_ in thing_now.items():
        if s_.get("mode") in ("carry", "grip") and s_.get("held_by"):
            holders.setdefault(s_["held_by"], []).append(tid)
    for w, p in poses.items():
        c = _begin(surf, cam)
        _draw_person(c, sh, t, p, holders.get(w, []), thing_now)
        c.restore()
        r = _measure(surf)
        for side in _sliced(r, cam):
            out.append({"t": round(t, 2), "what": w, "kind": "person", "side": side})
    for tid, s_ in thing_now.items():
        if s_.get("mode") in ("carry", "grip") and s_.get("held_by") in poses:
            continue
        c = _begin(surf, cam)
        try:
            THINGS.draw(c, s_, t)
        except Exception:
            pass
        c.restore()
        for side in _sliced(_measure(surf), cam):
            out.append({"t": round(t, 2), "what": "@" + tid, "kind": "thing", "side": side})
    for i, p in enumerate(sh["scene"].get("props") or []):
        if p["kind"] not in hscenes.PROP_DRAW or p["kind"] in GROUND or _leaving(sh, p, t):
            continue
        c = _begin(surf, cam)
        _draw_prop(c, sh, p, t, cam)
        c.restore()
        for side in _sliced(_measure(surf), cam):
            out.append({"t": round(t, 2), "what": p.get("id") or f"{p['kind']}#{i}", "kind": p["kind"], "side": side})
    return out


def prop_spans(sh, step: float = 0.5) -> dict:
    """Left/right world x that each foreground prop covers at any moment of the shot, measured from its drawing (moving
    and toppling props included). Used by the camera so props end up fully in or fully out. Distant props baked into the
    slower far layer are left out (their place depends on the camera); the check below still catches them."""
    out = {}
    indoor = sh["scene"].get("type") == "indoor"
    surf = _surface()
    z = 0.5
    cam = (WORLD_W / 2, FLOOR_Y - 300, z)
    t0, t1 = float(sh.get("t0", 0)), float(sh.get("t1", 0))
    for i, p in enumerate(sh["scene"].get("props") or []):
        if p["kind"] not in hscenes.PROP_DRAW or p["kind"] in GROUND:
            continue
        animated = p["kind"] in hscenes.ANIMATED or bool(p.get("fly")) or bool(p.get("id"))
        try:
            fade = hscenes.prop_pos(p, indoor)[3]
        except Exception:
            continue
        if fade > 0 and not animated:
            continue
        moving = bool(p.get("id") and (sh.get("props") or {}).get(p["id"], {}).get("keys")) or bool(p.get("fly"))
        n = max(2, int((t1 - t0) / step) + 1) if moving else 1
        lo, hi = None, None
        for k in range(n):
            t = t0 + (t1 - t0) * k / max(1, n - 1)
            c = _begin(surf, cam)
            _draw_prop(c, sh, p, t, cam)
            c.restore()
            a = surf.makeImageSnapshot().toarray()[..., 3] > SOLID
            cols = np.nonzero(a.any(axis=0))[0]
            if not len(cols):
                continue
            wx0 = cam[0] + ((cols[0] / K - W) - W / 2) / z - 12
            wx1 = cam[0] + ((cols[-1] / K - W) - W / 2) / z + 12
            lo, hi = (wx0, wx1) if lo is None else (min(lo, wx0), max(hi, wx1))
        if lo is not None and hi - lo < WORLD_W * 0.9:                    # a whole-width backdrop cannot be kept whole
            out[p.get("id") or f"{p['kind']}#{i}"] = (float(lo), float(hi))
    return out


def _is3d(sh) -> bool:
    from . import paths, scene3d
    try:
        return scene3d.enabled(paths.config()) and scene3d.is_3d_shot(sh)
    except Exception:
        return False


def shot_cuts(tl, sh, step: float = STEP) -> list[dict]:
    if sh.get("screen") or sh["scene"].get("type") in ("atlas", "map"):
        return []
    surf = _surface()
    t0, t1 = float(sh["t0"]), float(sh["t1"])
    n = max(2, int((t1 - t0) / step) + 1)
    out = []
    for k in range(n):
        t = t0 + 0.02 + (t1 - t0 - 0.04) * k / (n - 1)
        out += cuts_at(tl, sh, t, surf)
    return out


def _score(cuts) -> float:
    return sum(5.0 if c["kind"] == "person" else 1.0 for c in cuts)


def _variants(keys):
    """Camera plans to try for a shot that has cut-offs, closest to what the script asked for first."""
    for f in (0.88, 0.76, 0.66, 0.56):                                   # step back a little at a time
        yield f"zoom out x{f}", [{**k, "zk": k.get("zk", 1.0) * f} for k in keys]
    wide = [{**k, "on": "all", "frame": "body", "zoom": None, "zk": 1.0} for k in keys]
    yield "wide shot", wide
    for f in (0.85, 0.7, 0.5):
        yield f"wide shot x{f}", [{**k, "zk": f} for k in wide]
    yield "whole scene", [{**k, "whole": True} for k in wide]             # the camera's widest view shows the whole set


TOP_ROOM = 220                # world y the top of a prop must stay below (the widest shot shows the set from y = 0)


def _prop_width(sh, p) -> float:
    """World width of a prop as drawn at the start of the shot."""
    surf = _surface()
    z = 0.4
    cam = (WORLD_W / 2, FLOOR_Y - 900, z)
    c = _begin(surf, cam)
    _draw_prop(c, sh, p, float(sh.get("t0", 0)), cam)
    c.restore()
    cols = np.nonzero((surf.makeImageSnapshot().toarray()[..., 3] > SOLID).any(axis=0))[0]
    return float((cols[-1] - cols[0] + 1) / K / z) if len(cols) else 400.0


def send_off_fully(sh) -> list[str]:
    """A prop the script sends off the side of the set (a cart swept away by the wave) must end fully out of sight,
    not parked half in the frame at the edge (Ep 25). Its last move is made long enough to clear the set."""
    out = []
    for p in sh["scene"].get("props") or []:
        pr = (sh.get("props") or {}).get(p.get("id")) if p.get("id") else None
        for k in (pr or {}).get("keys") or []:
            if "x1" not in k or 0 <= k["x1"] <= WORLD_W:
                continue
            w = _prop_width(sh, {**p, "id": None}) * 1.6 + 80            # rotated on its way out: allow for that
            want = WORLD_W + w / 2 if k["x1"] > WORLD_W else -w / 2
            if (k["x1"] > WORLD_W and k["x1"] < want) or (k["x1"] < 0 and k["x1"] > want):
                k["x1"] = want
                out.append(f"{p['id']} sent fully off the set")
    return out


def keep_moves_inside(sh) -> list[str]:
    """A named prop that moves but is not sent off the set (the Wright Flyer flying from x 0.12 to 0.86) must start and
    stop far enough inside the set for its whole width to fit, or its wings hang past the end of the set where no
    camera can show them (2026-12-08). Its start point and every stop point are pulled in by just enough."""
    out = []
    for p in sh["scene"].get("props") or []:
        pr = (sh.get("props") or {}).get(p.get("id")) if p.get("id") else None
        keys = [k for k in (pr or {}).get("keys") or [] if "x1" in k]
        if not keys or p["kind"] in GROUND or p["kind"] not in hscenes.PROP_DRAW:
            continue
        if any(not 0 <= k["x1"] <= WORLD_W for k in keys) or p.get("fly"):
            continue                                                    # driven off on purpose: send_off_fully's job
        half = _prop_width(sh, {**p, "id": None}) / 2 + 30
        lo, hi = half, WORLD_W - half
        if hi <= lo:
            continue                                                    # wider than the whole set: nothing to gain
        moved = False
        if "x" in pr.get("init", {}) and not lo <= pr["init"]["x"] <= hi:
            pr["init"]["x"] = min(hi, max(lo, pr["init"]["x"]))
            moved = True
        for k in keys:
            for f in ("x0", "x1"):
                if f in k and not lo <= k[f] <= hi:
                    k[f] = min(hi, max(lo, k[f]))
                    moved = True
        if moved:
            out.append(f"{p['id']} kept inside the set while it moves")
    return out


def _prop_top(sh, p) -> float | None:
    """World y of the highest solid point of a prop at the start of the shot (smaller = higher)."""
    surf = _surface()
    z = 0.4
    cam = (WORLD_W / 2, FLOOR_Y - 900, z)
    c = _begin(surf, cam)
    _draw_prop(c, sh, p, float(sh.get("t0", 0)), cam)
    c.restore()
    rows = np.nonzero((surf.makeImageSnapshot().toarray()[..., 3] > SOLID).any(axis=1))[0]
    if not len(rows):
        return None
    return cam[1] + ((rows[0] / K - H) - H / 2) / z


def keep_props_in_scene(sh) -> list[str]:
    """Slide a standing prop that sticks out past the end of the scene back inside it (Ep 36: the fort wall ran 90 px
    past the right end, so no camera could show it whole). Only props that do not move; returns what moved."""
    moved = send_off_fully(sh) + keep_moves_inside(sh)
    indoor = sh["scene"].get("type") == "indoor"
    for i, p in enumerate(sh["scene"].get("props") or []):              # 2026-12-07 (Ep 25): a prop taller than the whole
        if p["kind"] not in hscenes.PROP_DRAW or p["kind"] in GROUND:    # set (a tower at 1.8x as a tank) is made smaller
            continue                                                     # so a camera can show it whole
        try:
            x, gy, s, fade = hscenes.prop_pos(p, indoor)
        except Exception:
            continue
        if fade > 0:
            continue
        top = _prop_top(sh, p)
        base = gy - float(p.get("air", 0))
        if top is not None and top < TOP_ROOM and base - top > 50:
            k = max(0.3, (base - TOP_ROOM) / (base - top))
            p["scale"] = round(float(p.get("scale", 1.0)) * k, 3)
            moved.append(f"{p.get('id') or p['kind']} made {k:.0%} of its size (taller than the set)")
    spans = prop_spans(sh)
    for i, p in enumerate(sh["scene"].get("props") or []):
        key = p.get("id") or f"{p['kind']}#{i}"
        keys = (sh.get("props") or {}).get(p.get("id"), {}).get("keys") if p.get("id") else None
        if key not in spans or any("x1" in k and not 0 <= k["x1"] <= WORLD_W for k in keys or []):
            continue                                                        # one driven off the set on purpose stays put
        lo, hi = spans[key]
        if hi - lo > WORLD_W - 60:
            continue
        shift = (30 - lo) if lo < 30 else (WORLD_W - 30 - hi) if hi > WORLD_W - 30 else 0.0
        if shift:
            if not (p.get("id") and p["id"] in (sh.get("props") or {})):
                p["x"] = round(float(p.get("x", 0.5)) + shift / (WORLD_W - 200), 4)
            else:                                                          # a named prop: it and its moves shift
                pr = sh["props"][p["id"]]
                pr["init"]["x"] += shift
                for k in pr.get("keys") or []:
                    if "x1" in k:
                        k["x0"], k["x1"] = k["x0"] + shift, k["x1"] + shift
            moved.append(f"{key} {shift:+.0f}px")
    sh.pop("_pspans", None)
    return moved


def fix_shot(tl, sh, step: float = STEP) -> dict | None:
    """Re-frame one shot until nothing is sliced by the frame edge. Keeps the first plan with no cut-offs, otherwise
    the one with the fewest (people count five times). Returns what was done, or None if the shot was already clean."""
    nudged = sh.pop("_nudged", [])
    before = shot_cuts(tl, sh, step)
    if not before:
        return {"before": 0, "after": 0, "fix": "props moved inside the scene: " + ", ".join(nudged), "left": []} if nudged else None
    orig = sh["cam"]
    best = (_score(before), "as written", orig, before)
    for name, keys in _variants(orig):
        sh["cam"] = keys
        cuts = shot_cuts(tl, sh, step)
        if _score(cuts) < best[0]:
            best = (_score(cuts), name, keys, cuts)
        if not cuts:
            break
    sh["cam"] = best[2]
    return {"shot": sh.get("index"), "before": len(before), "after": len(best[3]),
            "fix": best[1] + ("; props moved inside the scene: " + ", ".join(nudged) if nudged else ""),
            "left": sorted({f"{c['what']} ({c['side']})" for c in best[3]})}


def fix_timeline(tl, step: float = STEP) -> list[dict]:
    """Check every shot and re-frame those with cut-offs. Changes tl in place; returns one line per changed shot."""
    from . import people
    people.set_cast(tl.get("cast") or {})
    for sh in tl["shots"]:                                               # first put every prop inside the scene
        if not (sh.get("screen") or sh["scene"].get("type") in ("atlas", "map")):
            sh["_nudged"] = keep_props_in_scene(sh)
    for sh in tl["shots"]:                                               # (scenes can be shared by several shots)
        sh.pop("_pspans", None)
    out = []
    for i, sh in enumerate(tl["shots"]):
        r = fix_shot(tl, sh, step)
        if r:
            r["shot"] = i
            out.append(r)
    return out


def timeline_cuts(tl, step: float = STEP) -> dict[int, list[dict]]:
    from . import people
    people.set_cast(tl.get("cast") or {})
    res = {}
    for i, sh in enumerate(tl["shots"]):
        c = shot_cuts(tl, sh, step)
        if c:
            res[i] = c
    return res






