"""Animated maps: the map is the stage (2026-11-30, Joey's brief from a GeoGlobeTales Short about the Louisiana Purchase).

A scene {"type": "atlas", "map": "louisiana-1803", "view": {...}, "show": {...}} draws a real map (Natural Earth
1:50m coastlines, lakes and rivers, public domain, in assets/geo/) as the backdrop of an ordinary shot, so the cast can
still stand on it, point and react, and the normal camera still frames them. On top of the map:

- view      where the map looks: {"center": "Paris" | [lon, lat], "km": width shown across the screen,
            "at": [world x, world y] (where that centre sits; default the middle of a map-only shot)}
- regions   historical areas from series/maps/<map>.json, shown as "fill" (wipes in from "from"), "outline", "flash"
            (outline traces itself, glows, then stays faint), "dashed" (a modern border for comparison) or "off"
- pins      map pins that drop in and bounce, labels ("place" tags, "region", "water" and "river" names)
- routes    a ship or river boat that bobs along a route, drawing its dashed trail behind it
- overlays  (screen space) "callout" (a price or a year, big and readable) and "document" (a treaty close-up that
            unfolds and gets signed)

Map beats in a shot: {"type": "map", "do": "view"|"region"|"pin"|"unpin"|"label"|"unlabel"|"route", ...} with
"delay"/"dur"/"wait" like prop beats. Inside a narrator line, "map": [...] and "callout": {...} take "word": the event
lands on that spoken word (from the recording's word timings), so reveals, prices and reactions hit the voice.
Everything a future episode needs (places, areas, routes, colours, labels) is configuration in series/maps/.
"""
from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

import numpy as np
import skia

from .draw import INK, WHITE, clamp, ease_back, ease_in_out, ease_out, fill, font, line, oval, poly, rrect, shade, shape, stroke, text

_HOME = Path(__file__).resolve().parents[1]        # map data ships with the code (tests may move paths.ROOT elsewhere)
GEO = _HOME / "assets" / "geo"
MAPS = _HOME / "series" / "maps"
MAP_Z = 0.72                            # map shots are framed wide, so people standing on the map are about 1/5 of the screen
MAP_CAM = (800.0, 1800.0 - (1430.0 - 960.0) / MAP_Z, MAP_Z)   # feet on the same line as every other shot; nothing drifts
MAP_AT = (800.0, MAP_CAM[1] + (820.0 - 960.0) / MAP_Z)        # the view centre sits a little above the middle of the screen


def screen_of(wx: float, wy: float) -> tuple[float, float]:
    """Where a world point lands on screen in a map shot."""
    return (wx - MAP_CAM[0]) * MAP_Z + 540.0, (wy - MAP_CAM[1]) * MAP_Z + 960.0


def world_of(sx: float, sy: float) -> tuple[float, float]:
    return (sx - 540.0) / MAP_Z + MAP_CAM[0], (sy - 960.0) / MAP_Z + MAP_CAM[1]
BBOX = (-140.0, 0.0, 40.0, 72.0)        # lon/lat box of the base map (North America, the Atlantic, western Europe)
WATER = (150, 184, 196)
WATER_LINE = (176, 204, 212)
LAND = (236, 221, 184)
LAND_EDGE = (206, 182, 138)
COAST = (120, 104, 80)
RIVER = (108, 150, 184)
SAFE = (70, 230, 950, 1330)             # labels and key action stay out of the right-side buttons and the caption area
DOS = ("view", "region", "pin", "unpin", "label", "unlabel", "route")
MODES = ("fill", "outline", "flash", "dashed", "off")


# ================================================================ geography
def proj(lon: float, lat: float) -> tuple[float, float]:
    """Mercator, in 'degree' units; y grows downwards like the screen."""
    lat = max(-85.0, min(85.0, lat))
    return lon, -math.degrees(math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)))


def _in_box(coords) -> bool:
    xs = [p[0] for p in coords]
    ys = [p[1] for p in coords]
    return not (max(xs) < BBOX[0] or min(xs) > BBOX[2] or max(ys) < BBOX[1] or min(ys) > BBOX[3])


def _rings(geom):
    if geom["type"] == "Polygon":
        yield from geom["coordinates"]
    elif geom["type"] == "MultiPolygon":
        for pg in geom["coordinates"]:
            yield from pg


def _ring_path(rings) -> skia.Path:
    p = skia.Path()
    for r in rings:
        for i, (lon, lat) in enumerate(r):
            x, y = proj(lon, lat)
            p.moveTo(x, y) if i == 0 else p.lineTo(x, y)
        p.close()
    return p


@lru_cache(maxsize=None)
def _geo(name: str) -> dict:
    return json.loads((GEO / f"{name}.geojson").read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def land() -> skia.Path:
    return _ring_path([r for f in _geo("ne_50m_land")["features"] for r in _rings(f["geometry"]) if _in_box(r)])


@lru_cache(maxsize=None)
def lakes() -> skia.Path:
    """Only lakes big enough to read on a phone (the Great Lakes, Winnipeg, Pontchartrain...)."""
    return _ring_path([r for f in _geo("ne_50m_lakes")["features"] if (f["properties"].get("scalerank") or 9) <= 2
                       for r in _rings(f["geometry"]) if _in_box(r) and len(r) > 12])


@lru_cache(maxsize=None)
def country_rings(name: str) -> tuple:
    fs = [f for f in _geo("ne_50m_admin_0_countries_lakes")["features"] if name in (f["properties"].get("ADMIN"), f["properties"].get("NAME"))]
    if not fs:
        raise ValueError(f"no country {name!r} in Natural Earth")
    return tuple(_ring_path([r]) for f in fs for r in _rings(f["geometry"]) if _in_box(r))


@lru_cache(maxsize=None)
def land_rings() -> tuple:
    return tuple(_ring_path([r]) for f in _geo("ne_50m_land")["features"] for r in _rings(f["geometry"]) if _in_box(r))


def _crop(ring: list, box) -> list:
    """A polygon cut to a rectangle (Sutherland-Hodgman), in projected units."""
    x0, y0, x1, y1 = box
    pts = ring
    for inside, cut in ((lambda p: p[0] >= x0, lambda a, b: (x0, a[1] + (b[1] - a[1]) * (x0 - a[0]) / (b[0] - a[0]))),
                        (lambda p: p[0] <= x1, lambda a, b: (x1, a[1] + (b[1] - a[1]) * (x1 - a[0]) / (b[0] - a[0]))),
                        (lambda p: p[1] >= y0, lambda a, b: (a[0] + (b[0] - a[0]) * (y0 - a[1]) / (b[1] - a[1]), y0)),
                        (lambda p: p[1] <= y1, lambda a, b: (a[0] + (b[0] - a[0]) * (y1 - a[1]) / (b[1] - a[1]), y1))):
        out = []
        for i, b in enumerate(pts):
            a = pts[i - 1]
            if inside(b):
                if not inside(a):
                    out.append(cut(a, b))
                out.append(b)
            elif inside(a):
                out.append(cut(a, b))
        pts = out
        if not pts:
            break
    return pts


def _clip(poly: skia.Path, rings) -> skia.Path:
    """poly cut by a set of land shapes. Each shape is first cropped to the area around poly (the big continent outline
    is too complex for Skia's path maths in one piece), then intersected one at a time."""
    out = skia.Path()
    pb = poly.computeTightBounds()
    box = (pb.left() - 1, pb.top() - 1, pb.right() + 1, pb.bottom() + 1)
    poly = skia.Simplify(poly)
    for r in rings:
        if not skia.Rect.Intersects(pb, r.computeTightBounds()):
            continue
        pts = [r.getPoint(i) for i in range(r.countPoints())]
        cropped = _crop([(q.x(), q.y()) for q in pts], box)
        if len(cropped) < 3:
            continue
        rp = skia.Path()
        rp.addPoly([skia.Point(*q) for q in cropped], True)
        try:
            out.addPath(skia.Op(poly, skia.Simplify(rp), skia.PathOp.kIntersect_PathOp))
        except RuntimeError:
            continue
    return out


@lru_cache(maxsize=None)
def state(name: str) -> skia.Path:
    fs = [f for f in _geo("ne_50m_admin_1_states_provinces_lakes")["features"]
          if f["properties"].get("name") == name and f["properties"].get("iso_a2") == "US"]
    if not fs:
        raise ValueError(f"no US state {name!r} in Natural Earth")
    return _ring_path([r for f in fs for r in _rings(f["geometry"])])


@lru_cache(maxsize=None)
def river(name: str) -> tuple:
    """One river as a single line of (lon, lat) from its source to its mouth: Natural Earth splits rivers into pieces,
    which are joined end to end here (side branches in a delta are left out)."""
    segs = []
    for f in _geo("ne_50m_rivers_lake_centerlines")["features"]:
        if (f["properties"].get("name") or "") == name:
            g = f["geometry"]
            segs += g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]]
    if not segs:
        raise ValueError(f"no river {name!r} in Natural Earth")
    segs = [list(map(tuple, s)) for s in segs]
    chain = max(segs, key=len)
    segs.remove(chain)
    grew = True
    while grew and segs:
        grew = False
        for s in list(segs):
            for cand, at_end in ((s, True), (s[::-1], True), (s, False), (s[::-1], False)):
                if at_end and math.dist(chain[-1], cand[0]) < 0.02:
                    chain = chain + cand[1:]
                elif not at_end and math.dist(chain[0], cand[-1]) < 0.02:
                    chain = cand[:-1] + chain
                else:
                    continue
                segs.remove(s)
                grew = True
                break
    # source first (the end that is furthest from the sea is the higher one; rivers here run south or east)
    if chain[0][1] < chain[-1][1]:
        chain = chain[::-1]
    return tuple(chain)


def river_part(name: str, a, b) -> list:
    """The stretch of a river between the points nearest to a and b, in the order a -> b."""
    ln = river(name)
    ia = min(range(len(ln)), key=lambda i: math.dist(ln[i], a))
    ib = min(range(len(ln)), key=lambda i: math.dist(ln[i], b))
    return list(ln[ia:ib + 1]) if ia <= ib else list(ln[ib:ia + 1])[::-1]


# ================================================================ the map file
@lru_cache(maxsize=None)
def load(name: str) -> dict:
    p = MAPS / f"{name}.json"
    if not p.exists():
        raise ValueError(f"no map {name!r} in series/maps/")
    return json.loads(p.read_text(encoding="utf-8"))


def lonlat(m: dict, where) -> tuple[float, float]:
    if isinstance(where, str):
        return tuple(m["places"][where])
    return float(where[0]), float(where[1])


def _expand(items) -> list:
    pts = []
    for it in items:
        if isinstance(it, dict) and it.get("river"):
            pts += river_part(it["river"], it["from"], it["to"])
        else:
            pts.append(tuple(it))
    return pts


@lru_cache(maxsize=None)
def region(map_name: str, rid: str) -> skia.Path:
    spec = load(map_name)["regions"][rid]
    if spec.get("state"):
        return state(spec["state"])
    p = _ring_path([_expand(spec["poly"])])
    clip = spec.get("clip")
    if clip == "land":
        p = _clip(p, land_rings())
    elif isinstance(clip, str) and clip.startswith("country:"):
        p = _clip(p, country_rings(clip.split(":", 1)[1]))
    return p


@lru_cache(maxsize=None)
def route(map_name: str, rid: str) -> tuple:
    spec = load(map_name)["routes"][rid]
    pts = river_part(spec["river"], spec["from"], spec["to"]) if spec.get("river") else [tuple(p) for p in spec["points"]]
    return tuple(proj(*p) for p in pts)


@lru_cache(maxsize=None)
def river_path(name: str) -> skia.Path:
    p = skia.Path()
    for i, (lon, lat) in enumerate(river(name)):
        x, y = proj(lon, lat)
        p.moveTo(x, y) if i == 0 else p.lineTo(x, y)
    return p


# ================================================================ checks
def validate_scene(spec: dict, tag: str) -> list[str]:
    errs = []
    try:
        m = load(spec.get("map", ""))
    except ValueError as e:
        return [f"{tag}: {e}"]
    v = spec.get("view") or {}
    if not v.get("center") or not isinstance(v.get("km"), (int, float)):
        errs.append(f"{tag}: an atlas needs 'view': {{'center': place or [lon, lat], 'km': width}}")
    elif isinstance(v["center"], str) and v["center"] not in m["places"]:
        errs.append(f"{tag}: view centre {v['center']!r} is not a place in the map")
    show = spec.get("show") or {}
    for rid, mode in (show.get("regions") or {}).items():
        if rid not in m["regions"] or mode not in MODES:
            errs.append(f"{tag}: show region {rid!r}: must be one of {sorted(m['regions'])} with a mode in {MODES}")
    for p in show.get("pins") or []:
        if p not in m["places"]:
            errs.append(f"{tag}: pin {p!r} is not a place in the map")
    for lb in show.get("labels") or []:
        errs += _check_label(m, lb, tag)
    return errs


def _check_label(m, lb, tag) -> list[str]:
    if not isinstance(lb, dict) or not lb.get("text"):
        return [f"{tag}: a label needs 'text'"]
    at = lb.get("at")
    if isinstance(at, str) and at not in m["places"]:
        return [f"{tag}: label at {at!r} is not a place in the map"]
    return []


def validate_event(m: dict, b: dict, tag: str) -> list[str]:
    do = b.get("do")
    if do not in DOS:
        return [f"{tag}: map 'do' must be one of {DOS}"]
    if do == "region" and (b.get("id") not in m["regions"] or b.get("show", "fill") not in MODES):
        return [f"{tag}: region must be one of {sorted(m['regions'])}, show one of {MODES}"]
    if do in ("pin", "unpin") and b.get("place") not in m["places"]:
        return [f"{tag}: pin place must be one of {sorted(m['places'])}"]
    if do == "route" and b.get("id") not in m["routes"]:
        return [f"{tag}: route must be one of {sorted(m['routes'])}"]
    if do == "label":
        return _check_label(m, b.get("label") or {}, tag)
    if do == "view" and isinstance(b.get("center"), str) and b["center"] not in m["places"]:
        return [f"{tag}: view centre {b['center']!r} is not a place"]
    return []


# ================================================================ state over time
def _view0(m, v) -> dict:
    cx, cy = proj(*lonlat(m, v["center"]))
    at = world_of(*v["screen"]) if v.get("screen") else tuple(v.get("at") or MAP_AT)
    return {"x": cx, "y": cy, "km": float(v["km"]), "at": at}


def view_at(sh: dict, t: float) -> dict:
    spec = sh["scene"]
    m = load(spec["map"])
    cur = _view0(m, spec["view"])
    for e in sh.get("atlas") or []:
        if e["do"] != "view" or e["t"] > t:
            continue
        nxt = _view0(m, {"center": e.get("center") or spec["view"]["center"], "km": e.get("km", cur["km"]),
                         "at": e.get("at") or cur["at"], "screen": e.get("screen")})
        u = clamp((t - e["t"]) / max(0.01, e.get("dur", 1.5)))
        u = ease_in_out(u) if e.get("ease", "in_out") == "in_out" else ease_out(u)
        lk = math.log(cur["km"]) + (math.log(nxt["km"]) - math.log(cur["km"])) * u
        cur = {"x": cur["x"] + (nxt["x"] - cur["x"]) * u, "y": cur["y"] + (nxt["y"] - cur["y"]) * u, "km": math.exp(lk),
               "at": tuple(a + (b - a) * u for a, b in zip(cur["at"], nxt["at"]))}
    lat_c = math.degrees(2 * math.atan(math.exp(-math.radians(cur["y"]))) - math.pi / 2)
    width_deg = cur["km"] / (111.32 * math.cos(math.radians(lat_c)))
    cur["s"] = 1080.0 / MAP_Z / width_deg                                # 'km' is the width of the whole screen
    return cur


def to_world(v: dict, x: float, y: float) -> tuple[float, float]:
    return v["at"][0] + (x - v["x"]) * v["s"], v["at"][1] + (y - v["y"]) * v["s"]


def place_world(sh: dict, t: float, where) -> tuple[float, float]:
    m = load(sh["scene"]["map"])
    return to_world(view_at(sh, t), *proj(*lonlat(m, where)))


def _events(sh, kinds):
    return [e for e in sh.get("atlas") or [] if e["do"] in kinds]


def region_states(sh: dict, t: float) -> dict:
    """{region id: (mode, start time, duration, event)} for every region that is on at t (or fading out)."""
    out = {rid: (mode, -9.0, 0.01, {}) for rid, mode in ((sh["scene"].get("show") or {}).get("regions") or {}).items()}
    for e in _events(sh, ("region",)):
        if e["t"] <= t:
            out[e["id"]] = (e.get("show", "fill"), e["t"], float(e.get("dur", 1.2)), e)
    return out


def pins_at(sh: dict, t: float) -> dict:
    out = {p: -9.0 for p in (sh["scene"].get("show") or {}).get("pins") or []}
    for e in _events(sh, ("pin", "unpin")):
        if e["t"] <= t:
            if e["do"] == "pin":
                out[e["place"]] = e["t"]
            else:
                out.pop(e["place"], None)
    return out


def labels_at(sh: dict, t: float) -> list:
    out = {lb["text"]: (lb, -9.0) for lb in (sh["scene"].get("show") or {}).get("labels") or []}
    for e in _events(sh, ("label", "unlabel")):
        if e["t"] <= t:
            lb = e.get("label") or {}
            if e["do"] == "label":
                out[lb["text"]] = (lb, e["t"])
            else:
                out.pop(lb.get("text") or e.get("text"), None)
    return list(out.values())


# ================================================================ drawing
_tex: dict = {}


def _paper_shader() -> skia.Shader:
    if "paper" not in _tex:
        rng = np.random.default_rng(7)
        small = rng.random((48, 48)).astype(np.float32)
        big = np.kron(small, np.ones((8, 8), np.float32))                 # soft blotches
        k = np.ones(9, np.float32) / 9
        for ax in (0, 1):
            big = np.apply_along_axis(lambda r: np.convolve(np.concatenate([r[-8:], r, r[:8]]), k, "same")[8:-8], ax, big)
        fine = rng.random(big.shape).astype(np.float32)
        v = 0.65 * big + 0.35 * fine
        a = np.clip((v - v.min()) / (v.max() - v.min()) * 46, 0, 255).astype(np.uint8)
        img = np.zeros(big.shape + (4,), np.uint8)
        img[..., 0], img[..., 1], img[..., 2] = 90, 64, 34                 # brown ink, premultiplied below
        img[..., :3] = (img[..., :3].astype(np.uint16) * a[..., None] // 255).astype(np.uint8)
        img[..., 3] = a
        im = skia.Image.fromarray(img, colorType=skia.kRGBA_8888_ColorType)
        _tex["paper"] = im.makeShader(skia.TileMode.kRepeat, skia.TileMode.kRepeat, skia.SamplingOptions(skia.FilterMode.kLinear),
                                      skia.Matrix.Scale(2.2, 2.2))
    return _tex["paper"]


def _paint_px(color, a=255, w=None, dash=None):
    p = skia.Paint(Color=skia.Color(*(int(min(255, max(0, q))) for q in color[:3]), int(clamp(a / 255) * 255)), AntiAlias=True)
    if w is not None:
        p.setStyle(skia.Paint.kStroke_Style)
        p.setStrokeWidth(w)
        p.setStrokeJoin(skia.Paint.kRound_Join)
        p.setStrokeCap(skia.Paint.kRound_Cap)
    if dash:
        p.setPathEffect(skia.DashPathEffect.Make(dash, 0))
    return p


def _mapped(path: skia.Path, v: dict) -> skia.Path:
    out = skia.Path(path)
    out.transform(skia.Matrix.Translate(v["at"][0], v["at"][1]).preScale(v["s"], v["s"]).preTranslate(-v["x"], -v["y"]))
    return out


def draw(c: skia.Canvas, t: float, sh: dict) -> None:
    """The whole map layer of an atlas shot, in world coordinates (under the cast)."""
    spec = sh["scene"]
    m = load(spec["map"])
    v = view_at(sh, t)
    big = skia.Rect.MakeLTRB(-3000, -3000, 4600, 5800)
    c.drawRect(big, fill(WATER))
    ld = _mapped(land(), v)
    for o, k in ((44, 0.18), (28, 0.32), (14, 0.5)):                      # water lines along the coast, like an old atlas
        c.drawPath(ld, _paint_px(WATER_LINE, 255 * k + 60, w=2 * o + 3))
        c.drawPath(ld, _paint_px(WATER, 255, w=2 * o - 1))
    c.drawPath(ld, fill(LAND))
    c.save()
    c.clipPath(ld, doAntiAlias=True)
    c.drawPath(ld, _paint_px(LAND_EDGE, 150, w=26))                       # warm shade just inside every coast
    c.restore()
    lk = _mapped(lakes(), v)
    c.drawPath(lk, fill(WATER))
    c.drawPath(lk, _paint_px(COAST, 140, w=2.2))
    # historical areas
    states = region_states(sh, t)
    for rid, (mode, t0, dur, e) in sorted(states.items(), key=lambda kv: kv[1][1]):
        _region(c, t, sh, m, v, rid, mode, t0, dur, e)
    # rivers over the areas
    hi = set((spec.get("show") or {}).get("rivers_hi") or [])
    for rv in m.get("rivers") or []:
        rp = _mapped(river_path(rv), v)
        strong = rv in hi
        c.drawPath(rp, _paint_px(WHITE, 120 if strong else 70, w=(9 if strong else 5)))
        c.drawPath(rp, _paint_px(RIVER, 255, w=(6 if strong else 3)))
    c.drawPath(ld, _paint_px(COAST, 210, w=2.6))                          # crisp coastline
    c.drawPaint(skia.Paint(Shader=_paper_shader(), BlendMode=skia.BlendMode.kMultiply))
    _routes(c, t, sh, m, v)
    for p, tp in pins_at(sh, t).items():
        x, y = to_world(v, *proj(*lonlat(m, p)))
        _pin(c, x, y, t - tp)
    for lb, tl in labels_at(sh, t):
        _label(c, m, v, lb, t - tl)


def _region(c, t, sh, m, v, rid, mode, t0, dur, e):
    spec = m["regions"][rid]
    col, edge = tuple(spec.get("color", (200, 120, 60))), tuple(spec.get("edge", (90, 50, 20)))
    rp = _mapped(region(sh["scene"]["map"], rid), v)
    u = clamp((t - t0) / max(0.01, dur))
    if mode == "off":
        return
    if mode == "fill":
        b = rp.computeTightBounds()
        if u < 1:
            ox, oy = to_world(v, *proj(*lonlat(m, e.get("from") or (b.centerX(), b.centerY())))) if e.get("from") else (b.centerX(), b.centerY())
            far = max(math.dist((ox, oy), q) for q in ((b.left(), b.top()), (b.right(), b.top()), (b.left(), b.bottom()), (b.right(), b.bottom())))
            r = far * ease_out(u) + 1
            c.save()
            c.clipPath(rp, doAntiAlias=True)
            c.drawCircle(ox, oy, r, fill(col, 225))
            c.drawCircle(ox, oy, r, _paint_px(shade(col, 1.35) if max(col) < 200 else (255, 240, 200), 230 * (1 - u), w=34))
            c.restore()
            c.drawPath(rp, _paint_px(edge, 255 * min(1.0, u * 2.5), w=5))
        else:
            c.drawPath(rp, fill(col, 225))
            pulse = clamp(1 - (t - t0 - dur) / 0.8)
            c.save()
            c.clipPath(rp, doAntiAlias=True)
            c.drawPath(rp, _paint_px(shade(col, 1.3) if max(col) < 200 else (255, 236, 190), 150 + 80 * pulse, w=16))
            c.restore()
            c.drawPath(rp, _paint_px(edge, 255, w=5))
        return
    if mode in ("outline", "flash"):
        k = ease_in_out(u)
        p = _paint_px(edge if mode == "outline" else edge, 255, w=12 if mode == "flash" else 6)
        if k < 1:
            p.setPathEffect(skia.TrimPathEffect.Make(0.0, k))
        after = t - t0 - dur
        if mode == "flash":
            glow = 0.5 + 0.5 * math.cos(max(0.0, after) * 2 * math.pi * 1.6) if 0 <= after < 1.2 else (1.0 if after < 0 else 0.0)
            fade = 1.0 if after < 1.2 else 0.45
            c.drawPath(rp, fill(col, (150 * glow + 40) * (fade if after >= 1.2 else 1) * min(1.0, k * 1.5)))
            halo = _paint_px(col, 255 * fade, w=30)
            if k < 1:
                halo.setPathEffect(skia.TrimPathEffect.Make(0.0, k))
            c.drawPath(rp, halo)
            p.setAlphaf(fade)
        c.drawPath(rp, p)
        return
    if mode == "dashed":
        a = clamp(u * 2)
        c.save()
        c.clipPath(rp, doAntiAlias=True)
        b = rp.computeTightBounds()
        step = 16.0
        x = b.left() - b.height()
        while x < b.right():
            c.drawLine(x, b.bottom(), x + b.height(), b.top(), _paint_px(col, 150 * a, w=4))
            x += step
        c.restore()
        c.drawPath(rp, _paint_px(WHITE, 230 * a, w=9))
        c.drawPath(rp, _paint_px(col, 255 * a, w=5, dash=[18, 11]))


def _pin(c, x, y, age):
    if age < 0:
        return
    c.save()                                                              # pins are drawn 1.4x so they read on a phone
    c.translate(x, y)
    c.scale(1.4, 1.4)
    c.translate(-x, -y)
    _pin_body(c, x, y, age)
    c.restore()


def _pin_body(c, x, y, age):
    k = clamp(age / 0.45)
    drop = (1 - ease_out(k)) * 220
    bounce = math.sin(clamp((age - 0.3) / 0.3) * math.pi) * 18 if 0.3 < age < 0.6 else 0
    y0 = y - drop - bounce
    if 0.35 < age < 1.4:                                                  # a ripple where it lands
        r = (age - 0.35) * 120
        c.drawCircle(x, y, r, _paint_px((190, 40, 40), 220 * (1 - (age - 0.35) / 1.05), w=5))
    c.drawOval(skia.Rect.MakeXYWH(x - 16, y - 6, 32, 12), fill(INK, 90 * k))
    head = skia.Path()
    head.moveTo(x, y0)
    head.cubicTo(x - 10, y0 - 22, x - 26, y0 - 40, x - 26, y0 - 58)
    head.arcTo(skia.Rect.MakeXYWH(x - 26, y0 - 84, 52, 52), 180, 180, False)
    head.cubicTo(x + 26, y0 - 40, x + 10, y0 - 22, x, y0)
    head.close()
    shape(c, head, (204, 46, 44), w=5)
    c.drawCircle(x, y0 - 58, 10, fill(WHITE))


def _label_font(kind, size=None):
    return font("lilita", size or {"place": 66, "region": 72, "water": 60, "river": 54, "year": 60}.get(kind, 60))


def label_box(m, v, lb) -> tuple[float, float, float, float]:
    """World box (left, top, right, bottom) of a label, for the safe-area check."""
    x, y = to_world(v, *proj(*lonlat(m, lb["at"])))
    x += float(lb.get("dx", 0))
    y += float(lb.get("dy", 0))
    kind = lb.get("kind", "place")
    f = _label_font(kind, lb.get("size"))
    txt = lb["text"].upper() if kind != "river" else lb["text"]
    sp = 6 if kind in ("region", "water") else 0
    w = f.measureText(txt) + sp * len(txt) + (36 if kind == "place" else 0)
    h = f.getSize() * 1.25
    return x - w / 2, y - h / 2, x + w / 2, y + h / 2


def _spaced(c, s, x, y, f, color, halo, sp, a, halo_w=10):
    w = f.measureText(s) + sp * (len(s) - 1)
    cx = x - w / 2
    for ch in s:
        cw = f.measureText(ch)
        text(c, ch, cx + cw / 2, y, f, color, halo, halo_w, a=a)
        cx += cw + sp


def _label(c, m, v, lb, age):
    if age < 0:
        return
    a = 255 * clamp(age / 0.3)
    kind = lb.get("kind", "place")
    l, tp, r, b = label_box(m, v, lb)
    x, y = (l + r) / 2, (tp + b) / 2
    rise = (1 - ease_out(clamp(age / 0.35))) * 18
    f = _label_font(kind, lb.get("size"))
    base = y + f.getSize() * 0.36 + rise
    if kind == "place":
        shape(c, rrect(l, tp + rise, r, b + rise, 16), (250, 242, 220), outline=INK, w=4, a=a)
        text(c, lb["text"].upper(), x, base, f, (92, 44, 30), a=a)
    elif kind == "region":
        col = tuple(lb.get("color") or (90, 40, 20))
        _spaced(c, lb["text"].upper(), x, base, f, col, (255, 248, 226), 6, a, halo_w=12)
    elif kind == "water":
        _spaced(c, lb["text"].upper(), x, base, f, (64, 104, 124), None, 8, a * 0.85)
    elif kind == "river":
        c.save()
        c.translate(x, y)
        c.rotate(float(lb.get("rot", 0)))
        text(c, lb["text"], 0, f.getSize() * 0.36, f, (40, 84, 130), (232, 242, 246), 9, a=a)
        c.restore()


# ---------------------------------------------------------------- routes, ships and boats
def _along(pts, d):
    """Point and heading at distance d along a polyline."""
    acc = 0.0
    for a, b in zip(pts, pts[1:]):
        seg = math.dist(a, b)
        if acc + seg >= d and seg > 0:
            f = (d - acc) / seg
            return (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f), math.atan2(b[1] - a[1], b[0] - a[0])
        acc += seg
    a, b = pts[-2], pts[-1]
    return b, math.atan2(b[1] - a[1], b[0] - a[0])


def _length(pts):
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))


def route_state(sh: dict, t: float) -> list:
    out = []
    for e in _events(sh, ("route",)):
        if e["t"] <= t:
            u = clamp((t - e["t"]) / max(0.01, float(e.get("dur", 4.0))))
            u = ease_in_out(u) if e.get("ease", "in_out") == "in_out" else (ease_out(u) if e.get("ease") == "out" else u)
            a0, a1 = float(e.get("start", 0.0)), float(e.get("end", 1.0))      # a voyage can be shown from part way
            out.append((e, a0 + (a1 - a0) * u))
    return out


def token_world(sh: dict, t: float) -> dict:
    """Where each moving ship or boat is now (world coordinates), for the camera and the checks."""
    m = load(sh["scene"]["map"])
    v = view_at(sh, t)
    out = {}
    for e, u in route_state(sh, t):
        pts = [to_world(v, *p) for p in route(sh["scene"]["map"], e["id"])]
        (x, y), hd = _along(pts, _length(pts) * u)
        out[e["id"]] = (x, y, hd)
    _ = m
    return out


def _routes(c, t, sh, m, v):
    for e, u in route_state(sh, t):
        pts = [to_world(v, *p) for p in route(sh["scene"]["map"], e["id"])]
        total = _length(pts)
        d = total * u
        trail = skia.Path()
        acc = 0.0
        trail.moveTo(*pts[0])
        for a, b in zip(pts, pts[1:]):
            seg = math.dist(a, b)
            if acc + seg >= d:
                f = (d - acc) / seg if seg else 1
                trail.lineTo(a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
                break
            trail.lineTo(*b)
            acc += seg
        col = tuple(e.get("color") or (176, 52, 40))
        if e.get("trail", True):
            c.drawPath(trail, _paint_px(WHITE, 170, w=13))
            c.drawPath(trail, _paint_px(col, 255, w=7, dash=[22, 14]))
        (x, y), hd = _along(pts, d)
        tok = e.get("token", "ship")
        moving = 0 < u < 1
        face = 1 if math.cos(hd) >= -0.2 else -1
        if tok == "ship":
            _ship(c, x, y, t, face, float(e.get("size", 1.0)), moving)
        elif tok == "boat":
            _flatboat(c, x, y, t, face, float(e.get("size", 1.0)), moving)
        elif tok == "dot":
            c.drawCircle(x, y, 14, fill(col))
            c.drawCircle(x, y, 14, _paint_px(INK, 255, w=4))


def _wake(c, x, y, t, face, s, n=3):
    for i in range(n):
        ph = (t * 1.3 + i / n) % 1
        r = (30 + ph * 70) * s
        a = 200 * (1 - ph)
        c.drawArc(skia.Rect.MakeXYWH(x - face * (20 + ph * 60) * s - r / 2, y - r * 0.18, r, r * 0.36), 0, 180 if face > 0 else 180, False,
                  _paint_px(WHITE, a, w=4 * s))


def _ship(c, x, y, t, face, s, moving):
    """A small three-masted sailing ship that rides the swell: it bobs and rocks, sails swell, a wake trails it."""
    s *= 1.0
    bob = math.sin(t * 3.1) * 5 * s
    rock = math.sin(t * 2.3 + 0.6) * 5
    if moving:
        _wake(c, x, y + 8 * s, t, face, s)
    c.drawOval(skia.Rect.MakeXYWH(x - 70 * s, y - 6 * s, 140 * s, 22 * s), fill((60, 90, 110), 70))
    c.save()
    c.translate(x, y + bob)
    c.rotate(rock)
    c.scale(face * s, s)
    hull = poly([(-76, -22), (78, -22), (60, 8), (-58, 8)])
    shape(c, hull, (122, 78, 48), w=5)
    line(c, -70, -12, 70, -12, (230, 196, 120), 4)
    for mx, h in ((-34, 120), (6, 150), (44, 104)):
        line(c, mx, -22, mx, -22 - h, (90, 60, 36), 6)
        fill_k = 1 + (0.12 * math.sin(t * 4 + mx) if moving else 0)
        sail = skia.Path()
        sail.moveTo(mx - 26, -32 - h * 0.15)
        sail.quadTo(mx + 14 * fill_k, -22 - h * 0.5, mx - 26, -22 - h * 0.85)
        sail.lineTo(mx + 22, -22 - h * 0.85)
        sail.quadTo(mx + 38 * fill_k, -22 - h * 0.5, mx + 22, -32 - h * 0.15)
        sail.close()
        shape(c, sail, (248, 240, 218), w=4)
    fl = skia.Path()                                                      # a little striped flag at the stern
    fl.moveTo(-70, -60)
    for i in range(5):
        fl.lineTo(-70 - i * 8, -60 + math.sin(t * 7 + i) * 3)
    fl.lineTo(-102, -42)
    fl.lineTo(-70, -42)
    fl.close()
    line(c, -70, -22, -70, -64, (90, 60, 36), 4)
    shape(c, fl, (204, 52, 52), w=3)
    line(c, -96, -50, -72, -50, WHITE, 3)
    c.restore()


def _flatboat(c, x, y, t, face, s, moving):
    """A flat river cargo boat: a plank raft with a cabin, barrels and a long steering oar."""
    bob = math.sin(t * 2.4) * 3 * s
    rock = math.sin(t * 1.9) * 2.5
    if moving:
        _wake(c, x, y + 6 * s, t, face, s * 0.8, n=2)
    c.save()
    c.translate(x, y + bob)
    c.rotate(rock)
    c.scale(face * s, s)
    shape(c, rrect(-62, -18, 62, 6, 6), (150, 104, 62), w=5)
    for xx in (-40, -16, 8, 32):
        line(c, xx, -16, xx, 4, (110, 74, 44), 3)
    shape(c, rrect(-34, -56, 18, -18, 4), (170, 122, 74), w=4)
    shape(c, poly([(-40, -56), (-8, -76), (24, -56)]), (122, 82, 50), w=4)
    for bx in (30, 48):
        shape(c, rrect(bx - 9, -42, bx + 9, -18, 4), (186, 132, 70), w=3)
    sweep = math.sin(t * 1.6) * 8
    line(c, -60, -24, -104, -6 + sweep * 0.3, (100, 70, 40), 6)
    c.restore()


# ================================================================ screen overlays: callouts and the treaty close-up
def draw_callout(c, ov: dict, t: float, W: int, H: int) -> None:
    age = t - ov["t"]
    end = ov.get("until", ov["t"] + ov.get("dur", 2.5))
    if age < 0 or t > end + 0.3:
        return
    out = clamp((t - end) / 0.3)
    k = ease_back(clamp(age / 0.35), 2.0)
    a = 255 * (1 - out)
    style = ov.get("style", "price")
    y = float(ov.get("y", 600 if style == "price" else 330))
    x = float(ov.get("x", 500))
    c.save()
    c.translate(x, y)
    sc = (1.6 - 0.6 * k) if age < 0.35 else 1.0
    c.scale(sc * (1 - 0.3 * out), sc * (1 - 0.3 * out))
    c.rotate(-4 if style == "price" else 0)
    if style == "price":
        f = font("lilita", float(ov.get("size", 150)))
        tw = f.measureText(ov["text"])
        if tw > 820:
            f = font("lilita", f.getSize() * 820 / tw)
            tw = 820
        shape(c, rrect(-tw / 2 - 46, -f.getSize() * 0.82, tw / 2 + 46, f.getSize() * 0.42, 26), (40, 120, 70), outline=INK, w=8, a=a)
        text(c, ov["text"], 0, f.getSize() * 0.12, f, (255, 226, 110), INK, 18, a=a)
        if ov.get("sub") and t >= ov.get("sub_t", ov["t"] + 0.6):
            sa = a * clamp((t - ov.get("sub_t", ov["t"] + 0.6)) / 0.25)
            sf = font("lilita", 60)
            sw = sf.measureText(ov["sub"]) + 50
            shape(c, rrect(-sw / 2, f.getSize() * 0.55, sw / 2, f.getSize() * 0.55 + 86, 18), (250, 242, 220), outline=INK, w=6, a=sa)
            text(c, ov["sub"], 0, f.getSize() * 0.55 + 64, sf, (92, 44, 30), a=sa)
    else:                                                                  # a year / date chip
        f = font("lilita", float(ov.get("size", 96)))
        tw = f.measureText(ov["text"])
        shape(c, rrect(-tw / 2 - 34, -f.getSize() * 0.8, tw / 2 + 34, f.getSize() * 0.32, 22), (250, 242, 220), outline=INK, w=7, a=a)
        text(c, ov["text"], 0, f.getSize() * 0.1, f, (176, 52, 40), a=a)
        if ov.get("sub"):
            sf = font("lilita", 40)
            text(c, ov["sub"].upper(), 0, f.getSize() * 0.32 + 52, sf, WHITE, INK, 9, a=a * clamp((age - 0.4) / 0.3))
    c.restore()


def _signature(seed: int, w: float) -> list:
    r = np.random.default_rng(seed)
    pts = []
    n = 90
    loops = int(r.integers(4, 7))
    for i in range(n + 1):
        u = i / n
        x = u * w
        y = math.sin(u * loops * math.tau) * 16 * (0.6 + 0.4 * math.sin(u * 3 + seed)) - math.sin(u * math.pi) * 10
        x += math.cos(u * loops * math.tau) * 10
        pts.append((x, y))
    return pts


def draw_document(c, ov: dict, t: float, W: int, H: int) -> None:
    """Close-up of the treaty: the folded paper opens on a desk, a quill signs it (each 'sign' time is one signature)."""
    if t < ov["t"] - 0.01 or t > ov.get("until", 9e9):
        return
    age = t - ov["t"]
    c.drawRect(skia.Rect.MakeWH(W, H), fill((96, 62, 38)))
    for i in range(0, H, 46):                                             # wood grain of the desk
        line(c, 0, i + math.sin(i) * 8, W, i + 20 + math.cos(i * 0.7) * 10, (84, 52, 30), 5, 150)
    push = 1 + 0.07 * clamp(age / max(0.5, ov.get("until", ov["t"] + 6) - ov["t"]))
    signs = ov.get("sign") or []
    c.save()
    c.translate(W / 2, 880)
    c.scale(push * 0.9, push * 0.9)
    open_k = ease_out(clamp(age / 0.7))
    pw, ph = 760, 1040
    top = -ph / 2
    hh = ph / 2 * (0.12 + 0.88 * open_k)                                  # the lower half swings open
    c.drawRect(skia.Rect.MakeLTRB(-pw / 2 + 18, top + 22, pw / 2 + 18, top + ph / 2 + hh + 22), fill(INK, 70))
    shape(c, rrect(-pw / 2, top, pw / 2, top + ph / 2 + hh, 8), (246, 236, 206), outline=(120, 90, 60), w=5)
    c.save()
    c.clipRect(skia.Rect.MakeLTRB(-pw / 2, top, pw / 2, top + ph / 2 + hh))
    text(c, "TREATY", 0, top + 120, font("lilita", 84), (110, 52, 30))
    text(c, "between the United States of America", 0, top + 176, font("lilita", 34), (110, 80, 56))
    text(c, "and the French Republic", 0, top + 216, font("lilita", 34), (110, 80, 56))
    for i in range(9):                                                    # handwritten clauses
        yy = top + 290 + i * 46
        p = skia.Path()
        p.moveTo(-300, yy)
        for j in range(1, 40):
            p.lineTo(-300 + j * 15.4 * (0.96 if i % 3 == 2 else 1), yy + math.sin(j * 1.7 + i) * 4)
        c.drawPath(p, _paint_px((120, 96, 72), 200, w=4))
    text(c, "Done at Paris, the 30th of April 1803", 0, top + 760, font("lilita", 32), (110, 80, 56))
    slots = [(-300, top + 880), (40, top + 880), (-130, top + 980)]
    for i, (sx, sy) in enumerate(slots[:max(3, len(signs))]):
        line(c, sx, sy + 24, sx + 260, sy + 24, (150, 120, 90), 3)
    pen = None
    for i, ts in enumerate(signs):
        if t < ts:
            if pen is None and t > ts - 0.5:
                pen = (slots[i][0] - 40, slots[i][1] - 120 * (ts - t) / 0.5, False)
            continue
        u = clamp((t - ts) / 0.9)
        pts = _signature(i + 3, 250)
        n = max(2, int(len(pts) * u))
        p = skia.Path()
        sx, sy = slots[i]
        p.moveTo(sx + pts[0][0], sy + pts[0][1])
        for q in pts[1:n]:
            p.lineTo(sx + q[0], sy + q[1])
        c.drawPath(p, _paint_px((30, 30, 70), 255, w=5))
        if u < 1:
            q = pts[n - 1]
            pen = (sx + q[0], sy + q[1], True)
        elif t - ts < 1.3 and pen is None:
            pen = (sx + 260, sy - 60 * (t - ts - 0.9) / 0.4, False)
    c.restore()
    if open_k < 1:                                                        # the fold line's shadow while it opens
        line(c, -pw / 2, top + ph / 2, pw / 2, top + ph / 2, (150, 120, 90), 6, 200 * (1 - open_k))
    if pen:
        _quill(c, pen[0], pen[1], t, pen[2])
    c.restore()


def _quill(c, x, y, t, writing):
    jit = math.sin(t * 38) * 3 if writing else 0
    c.save()
    c.translate(x, y + jit)
    c.rotate(30)
    shape(c, rrect(-10, -150, 230, -50, 46), (40, 44, 60), outline=INK, w=6)          # sleeve, coming from the right
    shape(c, rrect(-24, -144, 14, -56, 10), (246, 240, 226), outline=INK, w=5)         # shirt cuff
    c.restore()
    c.save()
    c.translate(x, y + jit)
    c.rotate(22)
    vane = skia.Path()
    vane.moveTo(0, 0)
    vane.quadTo(-26, -150, 6, -300)
    vane.quadTo(34, -150, 0, 0)
    shape(c, vane, (250, 250, 244), outline=(120, 110, 100), w=4)
    line(c, 0, 0, 4, -290, (160, 150, 140), 3)
    c.drawCircle(0, -2, 4, fill(INK))
    shape(c, oval(10, -92, 40, 32), (250, 214, 186), outline=INK, w=6)                 # the hand round the shaft
    shape(c, oval(-14, -70, 16, 12), (250, 214, 186), outline=INK, w=5)               # fingertips on the quill
    c.restore()


# ================================================================ checks on a finished timeline
def label_problems(tl: dict) -> list[str]:
    """Map labels in map-camera shots that would sit under the Shorts buttons (right side) or the caption/title area
    (bottom), checked at the end of each shot when everything is shown."""
    out = []
    for sh in tl["shots"]:
        if sh["scene"].get("type") != "atlas" or not sh["cam"] or sh["cam"][0]["on"] != "map":
            continue
        t = sh["t1"] - 0.05
        m = load(sh["scene"]["map"])
        v = view_at(sh, t)
        for lb, _ in labels_at(sh, t):
            l, tp, r, b = label_box(m, v, lb)
            (sl, st), (sr, sb) = screen_of(l, tp), screen_of(r, b)
            if sr < 0 or sl > 1080 or sb < 0 or st > 1920:                   # off screen altogether: not seen
                continue
            if sl < SAFE[0] - 30 or sr > SAFE[2] or st < SAFE[1] - 30 or sb > SAFE[3] + 40:
                out.append(f"{sh['id']}: label {lb['text']!r} at ({sl:.0f},{st:.0f})-({sr:.0f},{sb:.0f}) is outside the safe area")
    return out
