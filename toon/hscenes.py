"""Period scenes for history episodes, built from a short description in the script:

  {"type": "outdoor", "sky": "night", "far": "city_old", "ground": "cobbles", "weather": "smoke", "glow": "fire",
   "props": [{"kind": "house_old", "x": 0.2}, {"kind": "fire", "x": 0.25}, {"kind": "cathedral", "x": 0.8, "depth": "far"}]}

Types: outdoor (also sea and space through sky/far/ground), indoor, map, title.
World size and floor line match scenes.py so the camera code works unchanged. map and title scenes are drawn
straight onto the screen (no camera, no characters).
"""
from __future__ import annotations

import hashlib
import json
import math
import random

import skia

from .draw import INK, WHITE, clamp, ease_back, ease_in_out, ease_out, fill, font, line, linear, mix, oval, poly, radial, rrect, shade, shape, stroke, text
from .people import COLORS
from .scenes import FLOOR_Y, WORLD_H, WORLD_W

HORIZON = 1580             # 2026-12-01: was 1460; less bare ground between the people and the town
INDOOR_DEPTH = 230         # how far the back wall is behind the people standing in a room
SKIES = {"day": [(110, 180, 236), (206, 232, 246)], "dawn": [(120, 140, 200), (250, 196, 160)], "dusk": [(70, 70, 140), (246, 150, 100)],
         "night": [(16, 20, 54), (44, 52, 100)], "storm": [(70, 76, 92), (140, 146, 156)], "space": [(4, 6, 18), (14, 16, 40)]}
FARS = ["none", "hills", "mountains", "city_old", "city_timber", "city_italian", "city_modern", "desert", "sea", "forest", "earth"]
GROUNDS = {"grass": (110, 160, 80), "sand": (226, 196, 140), "snow": (236, 240, 248), "dirt": (150, 112, 74), "cobbles": (164, 150, 132),
           "deck": (160, 112, 70), "moon": (170, 170, 176), "ice": (200, 226, 240), "mud": (110, 86, 60)}
WEATHERS = ["none", "rain", "snow", "fog", "smoke", "embers"]
STYLES = {"palace": (150, 60, 70), "hall": (120, 104, 90), "room": (190, 160, 120), "workshop": (140, 110, 80), "church": (170, 166, 150),
          "cabin": (130, 90, 60), "office": (176, 180, 170), "lab": (200, 210, 214), "bakery": (196, 150, 104), "cell": (110, 110, 116),
          "abbey": (120, 116, 128), "spacecraft": (150, 156, 166), "print_shop": (226, 212, 180), "scriptorium": (168, 158, 140)}
FLOORS = {"wood": (150, 104, 64), "stone": (130, 128, 124), "tile": (200, 190, 170), "carpet": (150, 50, 60), "metal": (104, 108, 118)}
PROPS = ["castle", "house_old", "house", "cottage", "tent", "pyramid", "temple", "tree", "pine", "palm", "factory", "wall", "tower",
         "cannon", "wagon", "statue", "rocket", "plane", "train", "lighthouse", "windmill", "bridge", "oven", "bed", "table", "throne",
         "desk", "bookshelf", "barrel", "column", "window", "banner", "ruins", "cathedral", "church", "ship", "crowd", "campfire",
         "fire", "flag", "well", "fence", "gunpowder", "door", "lamp", "printing_press", "boat", "moon_lander", "telescope_big", "stall", "bicycle",
         "wright_flyer", "rail", "box_camera", "shed", "chest", "dune", "car", "coronation_chair", "altar",
         "control_panel", "crater", "boulder", "type_case", "type_line", "scribe_desk", "lever", "pisa_tower",
         "sign", "podium", "chair"]
ANIMATED = {"ship", "boat", "windmill", "fire", "campfire", "crowd", "flag", "factory", "lighthouse", "oven", "rocket", "lamp",
            "control_panel", "scribe_desk"}
BIG = {"pisa_tower", "castle", "pyramid", "temple", "factory", "tower", "lighthouse", "windmill", "cathedral", "church", "ship", "bridge", "ruins", "dune"}
EFFECTS = ["explosion", "fireworks", "flash", "smoke_puff", "splash", "sparkle", "dust", "lightning", "gust", "ash", "sand", "alarm",
           "confetti"]
PROP_H = {"pisa_tower": 600, "printing_press": 680, "type_line": 420, "type_case": 470, "scribe_desk": 300, "lever": 330, "car": 390, "coronation_chair": 560, "altar": 160, "wright_flyer": 440, "rail": 40, "box_camera": 330, "chest": 150, "ship": 700, "boat": 200, "plane": 260, "rocket": 760,
          "cannon": 160, "wagon": 260, "barrel": 120, "shed": 420, "control_panel": 430, "crater": 60, "boulder": 150,
          "sign": 580, "podium": 330, "chair": 330}
# half-width of the soft shadow under props that stand on the floor (2026-11-30: depth, things sit on the ground)
SHADOW_W = {"pisa_tower": 130, "printing_press": 300, "type_line": 340, "type_case": 240, "scribe_desk": 200, "lever": 90, "table": 220, "desk": 200, "bookshelf": 200,
            "throne": 150, "chest": 120, "barrel": 60, "cannon": 160, "wagon": 220, "cart": 200, "statue": 120, "coronation_chair": 180,
            "altar": 190, "car": 260, "control_panel": 260, "oven": 200, "bed": 250, "box_camera": 80, "well": 120, "stall": 200,
            "bicycle": 120, "boulder": 130, "moon_lander": 200, "telescope_big": 140, "house_old": 250, "house": 250, "cottage": 230,
            "tent": 200, "tree": 110, "pine": 90, "palm": 80, "shed": 220, "wright_flyer": 400}
PIVOT = {"wright_flyer": 0.45, "rail": 0.0, "car": 0.15}
FRONT_LAYER = {"car"}                                   # drawn twice: inside behind the people, bodywork in front of them            # where a turning prop turns (share of its height above the ground)


def validate_scene(spec, tag: str) -> list[str]:
    if not isinstance(spec, dict):
        return [f"{tag}: scene must be an object"]
    t = spec.get("type")
    errs = []
    if t not in ("outdoor", "indoor", "map", "title", "atlas"):
        return [f"{tag}: scene type must be outdoor, indoor, map, title or atlas"]
    if t == "atlas":                                                      # a real map as the stage (toon/atlas.py)
        from . import atlas
        return atlas.validate_scene(spec, tag)
    if t == "outdoor":
        if spec.get("sky", "day") not in SKIES:
            errs.append(f"{tag}: sky must be one of {sorted(SKIES)}")
        if spec.get("far", "hills") not in FARS:
            errs.append(f"{tag}: far must be one of {FARS}")
        if spec.get("ground", "grass") not in GROUNDS:
            errs.append(f"{tag}: ground must be one of {sorted(GROUNDS)}")
    if t == "indoor":
        if spec.get("style", "room") not in STYLES:
            errs.append(f"{tag}: style must be one of {sorted(STYLES)}")
        if spec.get("floor", "wood") not in FLOORS:
            errs.append(f"{tag}: floor must be one of {sorted(FLOORS)}")
        if spec.get("light", "day") not in ("day", "candle", "night"):
            errs.append(f"{tag}: light must be day, candle or night")
    if t in ("outdoor", "indoor"):
        if spec.get("weather", "none") not in WEATHERS:
            errs.append(f"{tag}: weather must be one of {WEATHERS}")
        for p in spec.get("props") or []:
            if not isinstance(p, dict) or p.get("kind") not in PROPS:
                errs.append(f"{tag}: prop kind must be one of {PROPS}")
            elif not isinstance(p.get("x", 0.5), (int, float)):
                errs.append(f"{tag}: prop x must be a number 0-1")
            elif p.get("color") and p["color"] not in COLORS:
                errs.append(f"{tag}: prop color must be one of {sorted(COLORS)}")
    if t == "map":
        pts = spec.get("points") or []
        if not pts:
            errs.append(f"{tag}: a map needs 'points' [{{name, x, y}}]")
        names = {p.get("name") for p in pts if isinstance(p, dict)}
        for r in spec.get("route") or []:
            if r not in names:
                errs.append(f"{tag}: route stop {r!r} is not one of the points")
    if t == "title" and not spec.get("text"):
        errs.append(f"{tag}: a title scene needs 'text' (e.g. the year)")
    return errs


def scene_key(spec: dict) -> str:
    return hashlib.sha1(json.dumps(spec, sort_keys=True).encode()).hexdigest()[:10]


def colr(p: dict, default):
    return COLORS.get(p.get("color"), default) if p.get("color") else default


def _rnd(spec, salt=0):
    return random.Random(scene_key(spec) + str(salt))


# ================================================================ backgrounds
def _sky(c, spec):
    sky = spec.get("sky", "day")
    c.drawRect(skia.Rect.MakeLTRB(0, 0, WORLD_W, HORIZON + 40), linear((0, 300), (0, HORIZON), SKIES.get(sky, SKIES["day"])))
    r = _rnd(spec, 1)
    if sky in ("night", "space"):
        for _ in range(140 if sky == "space" else 70):
            c.drawCircle(r.uniform(0, WORLD_W), r.uniform(0, HORIZON - 200), r.uniform(1.5, 4.5), fill(WHITE, r.uniform(120, 240)))
        if sky == "night" and spec.get("far") != "earth":
            c.drawCircle(1180, 620, 120, fill((250, 244, 214, 40)))
            c.drawCircle(1180, 620, 64, fill((250, 244, 214)))
    elif sky in ("day", "dawn"):
        c.drawCircle(1150, 640, 260, radial((1150, 640), 260, [(255, 246, 200, 140), (255, 246, 200, 0)]))
        c.drawCircle(1150, 640, 74, fill((255, 240, 170)))
    elif sky == "dusk":
        c.drawCircle(400, HORIZON - 40, 300, radial((400, HORIZON - 40), 300, [(255, 210, 140, 160), (255, 210, 140, 0)]))
        c.drawCircle(400, HORIZON - 40, 140, fill((255, 200, 130)))
    if sky in ("day", "dawn", "dusk"):                                   # soft rays of light
        sx, sy = (1150, 640) if sky != "dusk" else (400, HORIZON - 40)
        for i in range(6):
            a = math.radians(70 + i * 14 + r.uniform(-4, 4))
            w = math.radians(r.uniform(2.5, 5))
            c.drawPath(poly([(sx, sy), (sx + math.cos(a - w) * 2600, sy + math.sin(a - w) * 2600), (sx + math.cos(a + w) * 2600, sy + math.sin(a + w) * 2600)]),
                       fill((255, 244, 210), 26))
    if sky in ("day", "dawn", "dusk", "storm"):
        for i in range(5):
            _cloud(c, r.uniform(80, 1520), r.uniform(300, 860), r.uniform(0.7, 1.3), sky, r)   # high in the sky, clear of buildings
    if spec.get("glow") == "fire":
        c.drawRect(skia.Rect.MakeLTRB(0, 600, WORLD_W, HORIZON + 40),
                   linear((0, 600), (0, HORIZON), [(255, 120, 40, 0), (255, 110, 40, 170)]))


CLOUD = {"day": ((252, 252, 255), (206, 218, 238), (255, 255, 255)), "dawn": ((250, 214, 210), (196, 170, 200), (255, 240, 200)),
         "dusk": ((240, 150, 140), (170, 100, 120), (255, 226, 150)), "storm": ((120, 124, 136), (80, 84, 96), (160, 164, 176))}


def _cloud(c, cx, cy, s, sky, r):
    """A puffy cartoon cloud: rounded lumps on a flat-ish base, shaded underneath, with curved highlight strokes."""
    base, under, hi = CLOUD.get(sky, CLOUD["day"])
    lumps = [(-150, 10, 70), (-80, -30, 90), (10, -50, 110), (110, -20, 85), (180, 15, 60)]
    p = skia.Path()
    for dx, dy, rr in lumps:
        p.addOval(skia.Rect.MakeLTRB(cx + (dx - rr) * s, cy + (dy - rr) * s, cx + (dx + rr) * s, cy + (dy + rr) * s))
    p.addRoundRect(skia.Rect.MakeLTRB(cx - 210 * s, cy - 10 * s, cx + 240 * s, cy + 60 * s), 40 * s, 40 * s)
    c.save()
    c.clipPath(p, True)
    c.drawPaint(fill(under))
    c.save()
    c.translate(-14 * s, -26 * s)
    c.drawPath(p, fill(base))
    c.restore()
    for dx, dy, rr in lumps[1:4]:                                       # crescent highlights on the top lumps
        a = skia.Path()
        a.addArc(skia.Rect.MakeLTRB(cx + (dx - rr * 0.7) * s, cy + (dy - rr * 0.7) * s, cx + (dx + rr * 0.7) * s, cy + (dy + rr * 0.7) * s), 200, 80)
        c.drawPath(a, stroke(hi, 9 * s, 230))
    c.restore()
    for k in range(3):                                                  # loose highlight dashes floating beside it
        x, y = cx + r.uniform(-220, 220) * s, cy + r.uniform(60, 110) * s
        d = skia.Path()
        d.moveTo(x - 50 * s, y)
        d.quadTo(x, y - 12 * s, x + 50 * s, y)
        c.drawPath(d, stroke(hi if sky != "storm" else under, 8 * s, 170))


# ---------------------------------------------------------------- painted towns (2026-12-01 look upgrade)
# Each far town is two rows of houses: the back row taller, hazier and bluer (air between us and it), the front row
# warmer and clearer. Every place gets its own colours instead of the old grey blocks.
TOWNS = {
    "city_old": {"walls": [(214, 196, 164), (196, 172, 140), (226, 214, 186), (184, 164, 146), (204, 186, 170), (170, 150, 128)],
                 "roofs": [(150, 70, 56), (120, 84, 70), (96, 92, 104), (136, 96, 70)], "spire": 0.18, "timber": 0.0, "pitch": 1.0},
    "city_timber": {"walls": [(238, 228, 204), (232, 216, 184), (224, 204, 172), (240, 234, 218), (226, 212, 196)],
                    "roofs": [(172, 72, 52), (150, 62, 46), (124, 72, 62), (160, 92, 60)], "spire": 0.12, "timber": 1.0, "pitch": 1.25},
    "city_italian": {"walls": [(222, 170, 100), (232, 196, 140), (206, 140, 96), (236, 214, 170), (214, 120, 80), (224, 186, 150)],
                     "roofs": [(186, 90, 60), (170, 80, 50), (196, 108, 72)], "spire": 0.0, "timber": 0.0, "pitch": 0.45,
                     "campanile": 0.12, "cypress": 0.35},
}
TOWN_FARS = set(TOWNS)


def _town_house(c, x, w, h, wall, roof, st, r, night, front):
    """One town house standing on the horizon: wall, roof, windows (lit at night), timber frame, door on the front row."""
    base = HORIZON + 40
    top = HORIZON - h
    c.drawRect(skia.Rect.MakeLTRB(x, top, x + w, base), fill(wall))
    c.drawRect(skia.Rect.MakeLTRB(x + w * 0.72, top, x + w, base), fill(shade(wall, 0.86)))        # shadow side
    rh = w * 0.42 * st["pitch"]
    c.drawPath(poly([(x - 8, top + 2), (x + w / 2, top - rh), (x + w + 8, top + 2)]), fill(roof))
    c.drawPath(poly([(x + w / 2, top - rh), (x + w + 8, top + 2), (x + w / 2, top + 2)]), fill(shade(roof, 0.82)))
    if r.random() < 0.3:                                                    # chimney
        cx_ = x + w * r.uniform(0.2, 0.7)
        c.drawRect(skia.Rect.MakeLTRB(cx_, top - rh * 0.8, cx_ + 14, top - rh * 0.3), fill(shade(roof, 0.7)))
    if st["timber"] and r.random() < 0.85:                                  # half-timbered: dark posts, rails and braces
        beam = (98, 66, 46) if not night else (40, 30, 30)
        for bx in (x + 3, x + w / 2 - 3, x + w - 9):
            c.drawRect(skia.Rect.MakeLTRB(bx, top, bx + 6, base), fill(beam))
        for yy in range(int(top), int(HORIZON), 46):
            c.drawRect(skia.Rect.MakeLTRB(x, yy, x + w, yy + 5), fill(beam))
            c.drawPath(poly([(x + 6, yy + 46), (x + 12, yy + 46), (x + w / 2 - 2, yy + 6), (x + w / 2 - 8, yy + 6)]), fill(beam))
    win_k = (255, 214, 120) if night else shade(wall, 0.55)
    for wy in range(int(top + 22), int(HORIZON - 20), 46):
        for wx in range(int(x + 12), int(x + w - 18), 28):
            if r.random() < (0.55 if night else 0.75):
                if st["pitch"] < 0.6:                                       # Italian: arched windows with shutters
                    c.drawRoundRect(skia.Rect.MakeXYWH(wx, wy, 12, 20), 6, 6, fill(win_k, 230))
                    c.drawRect(skia.Rect.MakeXYWH(wx - 4, wy, 3, 20), fill((90, 120, 90), 200))
                else:
                    c.drawRect(skia.Rect.MakeXYWH(wx, wy, 12, 18), fill(win_k, 230 if night else 200))
    if front and h > 120:
        dx = x + w * r.uniform(0.25, 0.55)
        c.drawRoundRect(skia.Rect.MakeLTRB(dx, HORIZON - 44, dx + 24, base), 8, 8, fill(shade(wall, 0.45)))


def _town(c, spec, far, r, night, tint):
    st = TOWNS[far]
    for row, (hmin, hmax, haze, gap) in enumerate(((220, 380, 0.5, -20), (140, 260, 0.16, -6))):
        x = -r.uniform(0, 80)
        while x < WORLD_W:
            w = r.uniform(80, 150) if row else r.uniform(100, 170)
            h = r.uniform(hmin, hmax)
            wall = r.choice(st["walls"])
            roof = r.choice(st["roofs"])
            if night:
                wall, roof = shade(wall, 0.36), shade(roof, 0.36)
            wall, roof = tint(wall, haze), tint(roof, haze)
            if row == 0 and r.random() < st["spire"]:                       # a church spire over the roofs
                sx = x + w * 0.5
                k = tint(shade((190, 180, 170), 0.36 if night else 1.0), haze)
                c.drawRect(skia.Rect.MakeLTRB(sx - 24, HORIZON - h - 160, sx + 24, HORIZON + 40), fill(k))
                c.drawPath(poly([(sx - 30, HORIZON - h - 160), (sx, HORIZON - h - 330), (sx + 30, HORIZON - h - 160)]),
                           fill(tint(shade((96, 104, 120), 0.4 if night else 1.0), haze)))
            if row == 0 and r.random() < st.get("campanile", 0):            # a square bell tower with an open top
                sx = x + w * 0.5
                k = tint(shade((214, 168, 120), 0.36 if night else 1.0), haze)
                c.drawRect(skia.Rect.MakeLTRB(sx - 30, HORIZON - h - 200, sx + 30, HORIZON + 40), fill(k))
                c.drawRoundRect(skia.Rect.MakeLTRB(sx - 14, HORIZON - h - 186, sx + 14, HORIZON - h - 140), 12, 12, fill(shade(k, 0.5)))
                c.drawPath(poly([(sx - 36, HORIZON - h - 200), (sx, HORIZON - h - 236), (sx + 36, HORIZON - h - 200)]), fill(tint((176, 86, 56), haze)))
            _town_house(c, x, w, h, wall, roof, st, r, night, front=row == 1)
            if row == 1 and r.random() < st.get("cypress", 0):              # tall dark cypress between houses
                cx_ = x + w + 6
                k = tint((52, 86, 58) if not night else (20, 32, 26), haze)
                c.drawPath(oval(cx_, HORIZON - 90, 22, 150), fill(k))
            x += w + gap + r.uniform(0, 14)
    c.drawRect(skia.Rect.MakeLTRB(0, HORIZON - 120, WORLD_W, HORIZON + 40),                  # haze where the town meets the ground
               linear((0, HORIZON - 120), (0, HORIZON + 40), [(*tint((255, 255, 255), 0.0), 0), (*SKIES.get(spec.get("sky", "day"), SKIES["day"])[1], 90)]))


def _far(c, spec):
    far = spec.get("far", "hills")
    sky = spec.get("sky", "day")
    night = sky in ("night", "space", "storm")
    r = _rnd(spec, 2)
    base = SKIES.get(sky, SKIES["day"])[1]
    tint = lambda k, f=0.35: mix(k, base, f)
    if far in TOWN_FARS:
        _town(c, spec, far, r, night, tint)
        return
    if far == "hills":
        for i, (y, k) in enumerate(((HORIZON - 120, (120, 170, 110)), (HORIZON - 40, (100, 150, 90)))):
            p = skia.Path()
            p.moveTo(0, HORIZON + 40)
            for x in range(0, WORLD_W + 100, 100):
                p.lineTo(x, y + math.sin(x / 210 + i * 2) * 60)
            p.lineTo(WORLD_W, HORIZON + 40)
            p.close()
            c.drawPath(p, fill(tint(shade(k, 0.6 if night else 1.0), 0.45 - i * 0.2)))
    elif far == "mountains":
        x = -100
        while x < WORLD_W:
            w, h = r.uniform(300, 500), r.uniform(380, 640)
            k = tint((100, 110, 140) if not night else (40, 46, 70), 0.3)
            c.drawPath(poly([(x, HORIZON + 40), (x + w / 2, HORIZON - h), (x + w, HORIZON + 40)]), fill(k))
            c.drawPath(poly([(x + w / 2 - w * 0.12, HORIZON - h + h * 0.24), (x + w / 2, HORIZON - h), (x + w / 2 + w * 0.12, HORIZON - h + h * 0.24)]),
                       fill((240, 244, 250)))
            x += w * 0.7
    elif far in ("city_old", "city_modern"):
        x = 0
        while x < WORLD_W:
            if far == "city_old":
                w, h = r.uniform(90, 150), r.uniform(160, 320)
                k = tint((110, 96, 90) if not night else (36, 34, 50), 0.25)
                c.drawRect(skia.Rect.MakeLTRB(x, HORIZON - h, x + w, HORIZON + 40), fill(k))
                c.drawPath(poly([(x - 10, HORIZON - h), (x + w / 2, HORIZON - h - 70), (x + w + 10, HORIZON - h)]), fill(shade(k, 0.8)))
                if r.random() < 0.25:
                    c.drawRect(skia.Rect.MakeLTRB(x + w * 0.4, HORIZON - h - 150, x + w * 0.6, HORIZON - h), fill(k))
                    c.drawPath(poly([(x + w * 0.36, HORIZON - h - 150), (x + w / 2, HORIZON - h - 240), (x + w * 0.64, HORIZON - h - 150)]), fill(shade(k, 0.8)))
            else:
                w, h = r.uniform(90, 170), r.uniform(260, 620)
                k = tint((90, 110, 140) if not night else (30, 36, 70), 0.25)
                c.drawRect(skia.Rect.MakeLTRB(x, HORIZON - h, x + w, HORIZON + 40), fill(k))
            for wy in range(int(HORIZON - h + 30), int(HORIZON), 44):
                for wx in range(int(x + 14), int(x + w - 18), 30):
                    if r.random() < (0.5 if night else 0.25):
                        c.drawRect(skia.Rect.MakeXYWH(wx, wy, 14, 20), fill((255, 214, 120) if night else (220, 230, 240), 220 if night else 140))
            x += w + r.uniform(4, 20)
    elif far == "desert":
        for i, y in enumerate((HORIZON - 70, HORIZON - 10)):
            p = skia.Path()
            p.moveTo(0, HORIZON + 40)
            for x in range(0, WORLD_W + 100, 80):
                p.lineTo(x, y + math.sin(x / 160 + i * 3) * 40)
            p.lineTo(WORLD_W, HORIZON + 40)
            p.close()
            c.drawPath(p, fill(tint((226, 186, 120), 0.4 - i * 0.2)))
    elif far == "sea":
        k = (40, 90, 150) if not night else (16, 30, 60)
        c.drawRect(skia.Rect.MakeLTRB(0, HORIZON - 160, WORLD_W, HORIZON + 40), linear((0, HORIZON - 160), (0, HORIZON), [shade(k, 1.2), k]))
        for i in range(12):
            y = HORIZON - 140 + i * 14
            line(c, r.uniform(0, 1400), y, r.uniform(0, 1600), y, (220, 236, 250), 3, 70)
    elif far == "forest":                                                # layered leafy canopy, darker at the back
        for row, (y0, k0) in enumerate(((HORIZON - 330, (70, 104, 70)), (HORIZON - 200, (90, 128, 76)), (HORIZON - 80, (110, 146, 80)))):
            k = tint(shade(k0, 0.5) if night else k0, 0.35 - row * 0.12)
            for i in range(14):
                x = i * 125 + r.uniform(-30, 30) + row * 40
                line(c, x, y0 + 60, x, HORIZON + 40, shade(k, 0.6), 22)
                for dx, dy, rr in ((-50, 0, 70), (40, -20, 80), (0, -70, 70), (60, 30, 55)):
                    c.drawCircle(x + dx, y0 + dy, rr, fill(k))
                    c.drawCircle(x + dx - 12, y0 + dy - 14, rr * 0.6, fill(shade(k, 1.12), 160))
    elif far == "earth":
        c.drawCircle(1100, 760, 210, fill((60, 120, 210)))
        for dx, dy, rr in ((-60, -40, 70), (40, 50, 60), (90, -90, 40)):
            c.drawCircle(1100 + dx, 760 + dy, rr, fill((90, 160, 90)))
        c.drawCircle(1100, 760, 210, stroke((200, 230, 255), 10, 160))


def _ground(c, spec):
    g = spec.get("ground", "grass")
    k = GROUNDS.get(g, GROUNDS["grass"])
    if spec.get("sky") in ("night", "storm"):
        k = shade(k, 0.6)
    c.drawRect(skia.Rect.MakeLTRB(0, HORIZON, WORLD_W, WORLD_H), linear((0, HORIZON), (0, WORLD_H), [shade(k, 0.9), shade(k, 1.15)]))
    r = _rnd(spec, 3)
    if g == "cobbles":                                                  # hand-drawn stones, bigger towards the camera
        y = HORIZON + 6
        row = 0
        while y < WORLD_H:
            depth = (y - HORIZON) / (WORLD_H - HORIZON)
            h = 10 + 70 * depth
            x = -r.uniform(0, 60)
            while x < WORLD_W:
                w = h * r.uniform(1.3, 2.0)
                kk = shade(k, r.uniform(0.95, 1.05))
                c.drawRoundRect(skia.Rect.MakeXYWH(x + 3, y + 2, w - 6, h - 4), h * 0.35, h * 0.35, fill(kk))
                c.drawRoundRect(skia.Rect.MakeXYWH(x + 3, y + 2, w - 6, h - 4), h * 0.35, h * 0.35, stroke(shade(k, 0.74), 1 + 1.6 * depth, 120))
                c.drawLine(x + w * 0.25, y + h * 0.3, x + w * 0.6, y + h * 0.25, stroke(shade(k, 1.15), 1 + 2 * depth, 70))
                x += w
            y += h
            row += 1
    elif g == "deck":
        for i in range(-10, 26):
            line(c, 800 + (i * 90 - 800) * 0.3, HORIZON, i * 90 + (i * 90 - 800) * 0.8, WORLD_H, shade(k, 0.7), 5, 200)
        c.drawRect(skia.Rect.MakeLTRB(0, HORIZON - 60, WORLD_W, HORIZON), fill(shade(k, 0.8)))
        for x in range(0, WORLD_W, 80):
            line(c, x, HORIZON - 60, x, HORIZON, shade(k, 0.6), 8)
        line(c, 0, HORIZON - 60, WORLD_W, HORIZON - 60, shade(k, 0.55), 10)
    elif g == "moon":                                                     # small craters with a lit rim, and pebbles
        for _ in range(26):
            x, y, rr = r.uniform(0, WORLD_W), r.uniform(HORIZON + 30, WORLD_H), r.uniform(20, 70)
            depth = (y - HORIZON) / (WORLD_H - HORIZON)
            rr *= 0.6 + depth
            c.drawOval(skia.Rect.MakeXYWH(x, y, rr * 2, rr * 0.7), fill(shade(k, 0.78)))
            c.drawArc(skia.Rect.MakeXYWH(x, y, rr * 2, rr * 0.7), 10, 160, False, stroke(shade(k, 1.25), 3 + 5 * depth, 220))
        for _ in range(80):
            x, y = r.uniform(0, WORLD_W), r.uniform(HORIZON + 10, WORLD_H)
            c.drawCircle(x, y, r.uniform(3, 9) * (0.5 + (y - HORIZON) / (WORLD_H - HORIZON)), fill(shade(k, 0.7)))
    elif g in ("grass", "dirt", "sand", "snow", "mud"):
        for _ in range(60):
            x, y = r.uniform(0, WORLD_W), r.uniform(HORIZON + 20, WORLD_H)
            c.drawOval(skia.Rect.MakeXYWH(x, y, r.uniform(20, 60), r.uniform(5, 12)), fill(shade(k, 0.88), 160))
        if g == "grass":                                                 # painted grass strokes, light and dark
            for _ in range(700):
                y = r.uniform(HORIZON + 10, WORLD_H)
                depth = (y - HORIZON) / (WORLD_H - HORIZON)
                x = r.uniform(0, WORLD_W)
                h = 10 + 40 * depth
                kk = shade(k, r.choice([0.75, 0.85, 1.15, 1.25]))
                line(c, x, y, x + r.uniform(-8, 8) * depth, y - h, kk, 2 + 4 * depth, 200)
    line(c, 0, HORIZON, WORLD_W, HORIZON, shade(k, 0.7), 4, 160)
    if g not in ("deck", "moon"):
        haze = SKIES.get(spec.get("sky", "day"), SKIES["day"])[1]
        c.drawRect(skia.Rect.MakeLTRB(0, HORIZON, WORLD_W, HORIZON + 240), linear((0, HORIZON), (0, HORIZON + 240), [(*haze, 120), (*haze, 0)]))
    c.drawRect(skia.Rect.MakeLTRB(0, FLOOR_Y + 120, WORLD_W, WORLD_H),
               linear((0, FLOOR_Y + 120), (0, WORLD_H), [(*shade(k, 0.45), 0), (*shade(k, 0.45), 120)]))


def _indoor(c, spec):
    style = spec.get("style", "room")
    k = COLORS.get(spec.get("wall"), STYLES.get(style, STYLES["room"])) if spec.get("wall") else STYLES.get(style, STYLES["room"])
    c.drawRect(skia.Rect.MakeLTRB(0, 0, WORLD_W, FLOOR_Y), linear((0, 0), (0, FLOOR_Y), [shade(k, 0.7), k]))
    if style == "abbey":                                                    # Gothic: pointed arches, tall windows, night
        dark = shade(k, 0.45)
        c.drawRect(skia.Rect.MakeLTRB(0, 0, WORLD_W, FLOOR_Y), linear((0, 0), (0, FLOOR_Y), [shade(k, 0.28), shade(k, 0.62)]))
        for i, x in enumerate(range(-140, WORLD_W + 200, 420)):
            ar = skia.Path()                                                 # an arch bay with a moonlit lancet window
            ar.moveTo(x + 40, FLOOR_Y - INDOOR_DEPTH)
            ar.lineTo(x + 40, 900)
            ar.quadTo(x + 40, 560, x + 210, 420)
            ar.quadTo(x + 380, 560, x + 380, 900)
            ar.lineTo(x + 380, FLOOR_Y - INDOOR_DEPTH)
            ar.close()
            c.drawPath(ar, fill(shade(k, 0.38)))
            c.drawPath(ar, stroke(shade(k, 0.2), 8))
            win = skia.Path()
            win.moveTo(x + 150, 1250)
            win.lineTo(x + 150, 820)
            win.quadTo(x + 150, 690, x + 210, 640)
            win.quadTo(x + 270, 690, x + 270, 820)
            win.lineTo(x + 270, 1250)
            win.close()
            c.drawPath(win, linear((0, 640), (0, 1250), [(90, 120, 190), (40, 60, 120)]))
            c.save()
            c.clipPath(win, True)
            for gy_ in range(660, 1250, 70):
                line(c, x + 140, gy_, x + 280, gy_ + 20, (30, 34, 60), 5)
            line(c, x + 210, 640, x + 210, 1250, (30, 34, 60), 7)
            for j, (cx_, cy_) in enumerate(((x + 180, 760), (x + 240, 900), (x + 180, 1060), (x + 240, 1160))):
                c.drawCircle(cx_, cy_, 16, fill([(170, 60, 70), (70, 120, 190), (200, 170, 70), (80, 150, 100)][j % 4], 150))
            c.restore()
            c.drawPath(win, stroke(INK, 7))
            beam = poly([(x + 150, 1250), (x + 270, 1250), (x + 470, FLOOR_Y + 40), (x + 200, FLOOR_Y + 40)])   # moonlight
            c.drawPath(beam, fill((150, 180, 240), 34))
        for x in range(70, WORLD_W, 420):                                    # clustered stone pillars
            shape(c, rrect(x, 300, x + 90, FLOOR_Y - INDOOR_DEPTH + 10, 10), shade(k, 0.72), outline=dark, w=6)
            line(c, x + 30, 320, x + 30, FLOOR_Y - INDOOR_DEPTH, shade(k, 0.6), 5)
            line(c, x + 62, 320, x + 62, FLOOR_Y - INDOOR_DEPTH, shade(k, 0.85), 5)
            shape(c, rrect(x - 16, 300, x + 106, 336, 6), shade(k, 0.8), outline=dark, w=5)
    elif style in ("palace", "church", "hall"):
        _hall_walls(c, spec, k, style)
    elif style in ("cabin", "bakery", "workshop"):
        _plank_walls(c, spec, k, style)
    elif style in ("office", "lab", "room"):
        _plain_walls(c, spec, k, style)
    elif style == "spacecraft":
        _spacecraft_walls(c, spec, k)
    elif style == "print_shop":
        _print_shop_walls(c, spec, k)
    elif style == "scriptorium":
        _scriptorium_walls(c, spec, k)
    elif style == "cell":
        for y in range(100, FLOOR_Y, 90):
            for x in range(0 if (y // 90) % 2 else -60, WORLD_W, 120):
                c.drawRect(skia.Rect.MakeXYWH(x, y, 116, 86), stroke(shade(k, 0.7), 4))
    fk = FLOORS.get(spec.get("floor", "wood"), FLOORS["wood"])
    if style == "abbey":
        fk = shade(fk, 0.62)
    if style == "spacecraft" and "floor" not in spec:
        fk = FLOORS["metal"]
    seam = FLOOR_Y - INDOOR_DEPTH
    c.drawRect(skia.Rect.MakeLTRB(0, seam, WORLD_W, WORLD_H), linear((0, seam), (0, WORLD_H), [shade(fk, 0.8), shade(fk, 1.15)]))
    for i in range(-10, 26):
        line(c, 800 + (i * 100 - 800) * 0.35, seam, i * 100 + (i * 100 - 800) * 0.75, WORLD_H, shade(fk, 0.8), 4, 150)
    if fk == FLOORS["metal"]:                                              # deck plates with a raised tread pattern
        r = _rnd(spec, 21)
        for y in range(seam + 40, WORLD_H, 150):
            line(c, 0, y, WORLD_W, y, shade(fk, 0.7), 5, 200)
        for _ in range(160):
            x, y = r.uniform(0, WORLD_W), r.uniform(seam + 20, WORLD_H)
            line(c, x, y, x + 18, y - 10, shade(fk, 1.25), 4, 150)
    line(c, 0, seam, WORLD_W, seam, shade(fk, 0.55), 8)
    c.drawRect(skia.Rect.MakeLTRB(0, seam, WORLD_W, seam + 60), linear((0, seam), (0, seam + 60), [(0, 0, 0, 70), (0, 0, 0, 0)]))


# ---------------------------------------------------------------- richer rooms (2026-12-01, second look upgrade)
def _plaster(c, k, seam, seed):
    """Soft blotches and a few hairline cracks so a wall reads as plaster or stone, not a flat colour."""
    r = random.Random(seed)
    for _ in range(70):
        x, y = r.uniform(0, WORLD_W), r.uniform(0, seam)
        c.drawPath(oval(x, y, r.uniform(30, 90), r.uniform(10, 28)), fill(shade(k, r.choice((0.9, 0.94, 1.06))), 70))
    for _ in range(6):
        x, y = r.uniform(0, WORLD_W), r.uniform(200, seam - 200)
        pth = skia.Path()
        pth.moveTo(x, y)
        for _j in range(4):
            x, y = x + r.uniform(-18, 18), y + r.uniform(14, 30)
            pth.lineTo(x, y)
        c.drawPath(pth, stroke(shade(k, 0.7), 3, 150))


def _ceiling_beams(c, top=0, depth=150, k=(96, 64, 42)):
    """Heavy wooden beams across the top of the room with the joist ends showing."""
    c.drawRect(skia.Rect.MakeLTRB(0, top, WORLD_W, top + depth), fill(shade(k, 0.7)))
    for x in range(-40, WORLD_W + 120, 160):
        shape(c, rrect(x, top + depth - 46, x + 70, top + depth + 14, 6), k, w=5)
    shape(c, rrect(-20, top + depth, WORLD_W + 20, top + depth + 54, 4), shade(k, 1.1), w=6)
    _grain(c, 0, top + depth + 8, WORLD_W, top + depth + 48, k, seed=4)


def _wainscot(c, seam, k, h=260):
    """Wooden panelling along the bottom of the wall."""
    y0 = seam - h
    c.drawRect(skia.Rect.MakeLTRB(0, y0, WORLD_W, seam), fill(k))
    for x in range(20, WORLD_W, 200):
        shape(c, rrect(x, y0 + 40, x + 160, seam - 30, 8), shade(k, 1.08), outline=shade(k, 0.6), w=4)
        line(c, x + 8, y0 + 48, x + 8, seam - 38, shade(k, 1.25), 3, 160)
    shape(c, rrect(-20, y0 - 10, WORLD_W + 20, y0 + 14, 3), shade(k, 1.15), w=5)


def _sconce(c, x, y):
    """An iron wall bracket with a candle and its warm halo."""
    c.drawCircle(x, y - 40, 120, fill((255, 210, 130), 46))
    c.drawCircle(x, y - 40, 60, fill((255, 220, 150), 60))
    shape(c, rrect(x - 26, y + 10, x + 26, y + 24, 4), (60, 52, 50), w=4)
    line(c, x, y + 24, x, y + 64, (60, 52, 50), 8)
    shape(c, rrect(x - 9, y - 30, x + 9, y + 10, 3), (246, 238, 214), w=4)
    shape(c, oval(x, y - 44, 9, 16), (255, 200, 80), w=3)


def _banner_hang(c, x, y, w, h, k, emblem):
    """A swallow-tailed cloth banner on a pole with a simple emblem."""
    pth = poly([(x - w / 2, y), (x + w / 2, y), (x + w / 2, y + h), (x, y + h - 50), (x - w / 2, y + h)])
    shape(c, pth, k, w=6)
    c.drawRect(skia.Rect.MakeLTRB(x - w / 2 + 12, y + 14, x - w / 2 + 22, y + h - 30), fill(shade(k, 1.25), 120))
    shape(c, rrect(x - w / 2 - 20, y - 14, x + w / 2 + 20, y + 4, 6), (110, 80, 50), w=5)
    if emblem == "cross":
        c.drawRect(skia.Rect.MakeXYWH(x - 10, y + 50, 20, 110), fill((236, 196, 90)))
        c.drawRect(skia.Rect.MakeXYWH(x - 40, y + 86, 80, 20), fill((236, 196, 90)))
    else:
        c.drawCircle(x, y + h * 0.4, w * 0.22, fill((236, 196, 90)))
        c.drawCircle(x, y + h * 0.4, w * 0.22, stroke(INK, 4))


def _hall_walls(c, spec, k, style):
    """A guildhall / palace / church: plaster wall, ceiling beams, tall windows with shafts of light, banners between
    pillars, candles on the walls and panelling below."""
    seam = FLOOR_Y - INDOOR_DEPTH
    wall = k if spec.get("wall") else {"palace": (214, 190, 170), "church": (196, 190, 176), "hall": (206, 190, 160)}[style]
    c.drawRect(skia.Rect.MakeLTRB(0, 0, WORLD_W, seam), linear((0, 0), (0, seam), [shade(wall, 0.66), wall]))
    _plaster(c, wall, seam, 31)
    _ceiling_beams(c, 0, 180, (90, 60, 40) if style != "palace" else (110, 50, 50))
    for wx in (330, 1130):
        _window_light(c, wx, 470, 150, 420, arch=True, light=(255, 232, 176))
    for x in (90, 730, 1530):                                                # pillars
        shape(c, rrect(x - 40, 230, x + 40, seam + 6, 6), shade(wall, 1.12), outline=shade(wall, 0.55), w=5)
        c.drawRect(skia.Rect.MakeLTRB(x + 8, 240, x + 30, seam), fill(shade(wall, 0.85), 160))
        shape(c, rrect(x - 58, 220, x + 58, 262, 6), shade(wall, 1.2), outline=shade(wall, 0.55), w=5)
    colours = {"palace": ((150, 36, 48), (40, 56, 110)), "church": ((120, 30, 40), (120, 30, 40)),
               "hall": ((40, 80, 130), (140, 40, 40))}[style]
    for i, x in enumerate((530, 930)):
        _banner_hang(c, x, 400, 130, 330, colours[i % 2], "cross" if style == "church" else "disc")
    for x, y in ((530, 960), (930, 960), (1350, 900)):
        _sconce(c, x, y)
    _wainscot(c, seam, (110, 74, 46) if style != "church" else (130, 120, 104))


def _plank_walls(c, spec, k, style):
    """A cabin / workshop / bakery: planks with knots, a small window with light, shelves of pots and jars, hanging
    herbs or tools."""
    seam = FLOOR_Y - INDOOR_DEPTH
    wood = k if spec.get("wall") else {"cabin": (150, 104, 66), "workshop": (150, 112, 76), "bakery": (206, 170, 120)}[style]
    c.drawRect(skia.Rect.MakeLTRB(0, 0, WORLD_W, seam), linear((0, 0), (0, seam), [shade(wood, 0.62), wood]))
    r = random.Random(17)
    for i, x in enumerate(range(0, WORLD_W, 120)):                           # vertical planks, each a little different
        c.drawRect(skia.Rect.MakeLTRB(x, 0, x + 120, seam), fill(shade(wood, r.uniform(0.9, 1.08)), 120))
        line(c, x, 0, x, seam, shade(wood, 0.6), 5)
        for _ in range(2):
            ky = r.uniform(200, seam - 100)
            c.drawPath(oval(x + 60 + r.uniform(-24, 24), ky, 9, 14), stroke(shade(wood, 0.6), 3))
        _grain(c, x + 10, 0, x + 110, seam, wood, seed=i, n=2)
    _ceiling_beams(c, 0, 120, (86, 58, 38))
    _window_light(c, 980, 560, 210, 220, light=(255, 230, 170))
    for x0, y0 in ((160, 880), (1320, 1000)):                               # shelves with pots and jars
        shape(c, rrect(x0, y0, x0 + 300, y0 + 20, 4), (100, 70, 44), w=5)
        for j, (dx, kind) in enumerate(((20, "jar"), (90, "pot"), (170, "jar"), (230, "pot"))):
            col = [(190, 120, 80), (110, 130, 160), (200, 180, 140), (140, 90, 60)][j]
            if kind == "jar":
                shape(c, rrect(x0 + dx, y0 - 70, x0 + dx + 46, y0, 10), col, w=4)
                shape(c, rrect(x0 + dx + 6, y0 - 84, x0 + dx + 40, y0 - 68, 4), shade(col, 0.7), w=4)
            else:
                shape(c, oval(x0 + dx + 30, y0 - 30, 34, 30), col, w=4)
    for x in (640, 700, 760):                                                # hanging herbs, or tools in a workshop
        line(c, x, 300, x, 560, (80, 60, 40), 4)
        if style == "workshop":
            shape(c, rrect(x - 8, 560, x + 8, 640, 3), (120, 90, 60), w=3)
            shape(c, rrect(x - 26, 548, x + 26, 572, 4), (150, 152, 160), w=3)
        else:
            for j in range(5):
                c.drawPath(oval(x + (j - 2) * 9, 580 + abs(j - 2) * 6, 8, 26), fill((90, 130, 70)))
            c.drawPath(oval(x, 570, 26, 12), stroke(INK, 3))


def _plain_walls(c, spec, k, style):
    """An office / room / lab: painted wall with panelling, a window with light, framed pictures and a clock."""
    seam = FLOOR_Y - INDOOR_DEPTH
    c.drawRect(skia.Rect.MakeLTRB(0, 0, WORLD_W, seam), linear((0, 0), (0, seam), [shade(k, 0.72), k]))
    _plaster(c, k, seam, 41)
    shape(c, rrect(-20, 200, WORLD_W + 20, 232, 3), shade(k, 1.15), outline=shade(k, 0.6), w=5)     # picture rail
    _window_light(c, 1060, 520, 260, 360, light=(255, 238, 190))
    for x, y, w, h, col in ((240, 760, 170, 210, (120, 150, 110)), (520, 820, 120, 150, (170, 120, 90))):
        shape(c, rrect(x, y, x + w, y + h, 4), (130, 96, 50), w=6)
        c.drawRect(skia.Rect.MakeLTRB(x + 16, y + 16, x + w - 16, y + h - 16), linear((0, y), (0, y + h), [shade(col, 1.2), col]))
        c.drawPath(oval(x + w / 2, y + h * 0.65, w * 0.3, h * 0.18), fill(shade(col, 0.7)))
    cx_, cy_ = 1500, 720                                                     # a wall clock
    shape(c, oval(cx_, cy_, 56, 56), (246, 240, 226), outline=(110, 80, 50), w=8)
    line(c, cx_, cy_, cx_, cy_ - 34, INK, 5)
    line(c, cx_, cy_, cx_ + 24, cy_ + 8, INK, 5)
    _wainscot(c, seam, shade(k, 0.6) if style != "lab" else (200, 204, 210), h=300)


def _spacecraft_walls(c, spec, k):
    """Inside a spacecraft (a lunar module or capsule): riveted metal panels, two angled windows onto black space
    (the grey Moon below by default, "outside": "earth" shows Earth, "space" only stars), banks of switches and gauges."""
    top = FLOOR_Y - INDOOR_DEPTH
    r = _rnd(spec, 20)
    c.drawRect(skia.Rect.MakeLTRB(0, 0, WORLD_W, top), linear((0, 0), (0, top), [shade(k, 0.55), shade(k, 0.95)]))
    for x in range(0, WORLD_W, 360):                                       # wall panels with rivets
        shape(c, rrect(x + 14, 60, x + 346, top - 20, 18), shade(k, r.uniform(0.86, 1.0)), outline=shade(k, 0.55), w=6)
        for yy in (84, top - 44):
            for xx in (x + 40, x + 320):
                c.drawCircle(xx, yy, 7, fill(shade(k, 0.6)))
    outside = spec.get("outside", "moon")
    for wx in (420, 1180):                                                 # two angled windows, like the lunar module's
        win = poly([(wx - 210, 430), (wx + 210, 430), (wx + 150, 860), (wx - 150, 860)])
        c.save()
        c.clipPath(win, True)
        c.drawRect(skia.Rect.MakeLTRB(wx - 220, 420, wx + 220, 870), linear((0, 420), (0, 870), [(4, 6, 18), (16, 18, 44)]))
        for _ in range(40):
            c.drawCircle(r.uniform(wx - 210, wx + 210), r.uniform(430, 860), r.uniform(1.5, 4), fill(WHITE, r.uniform(120, 255)))
        if outside == "moon":                                              # the grey surface below
            c.drawPath(poly([(wx - 230, 760), (wx - 60, 730), (wx + 120, 750), (wx + 230, 720), (wx + 230, 880), (wx - 230, 880)]),
                       fill((168, 168, 174)))
            for _ in range(6):
                cx_, cy_ = r.uniform(wx - 200, wx + 200), r.uniform(780, 850)
                c.drawOval(skia.Rect.MakeXYWH(cx_, cy_, r.uniform(30, 70), r.uniform(10, 18)), fill((130, 130, 138)))
        elif outside == "earth":
            c.drawCircle(wx + 60, 640, 120, fill((60, 120, 210)))
            for dx, dy, rr in ((-40, -30, 40), (30, 40, 34)):
                c.drawCircle(wx + 60 + dx, 640 + dy, rr, fill((90, 160, 90)))
        c.restore()
        c.drawPath(win, stroke(shade(k, 0.4), 26))
        c.drawPath(win, stroke(INK, 7))
        line(c, wx - 150, 470, wx - 60, 470, WHITE, 8, 90)                 # a glint on the glass
    for x0 in (30, 760, 1450):                                             # switch panels
        shape(c, rrect(x0, 960, x0 + 300, 1240, 14), (70, 74, 84), outline=INK, w=6)
        for row in range(3):
            for col in range(5):
                cx_, cy_ = x0 + 40 + col * 55, 1000 + row * 80
                c.drawCircle(cx_, cy_, 13, fill((200, 200, 206)))
                line(c, cx_, cy_, cx_ + 6, cy_ - 26, (230, 230, 236), 7)
        for i in range(4):
            c.drawCircle(x0 + 60 + i * 60, 1220, 9, fill([(90, 220, 120), (250, 200, 60), (90, 220, 120), (240, 240, 240)][i]))
    for y in (300, 330):                                                    # a cable run along the ceiling
        line(c, 0, y, WORLD_W, y + 10, (60, 62, 70), 12)


# buildings and trees standing next to people are drawn bigger than their basic drawing, so people look human-sized
NEAR_SCALE = {"house_old": 1.8, "house": 1.8, "cottage": 1.7, "tent": 1.4, "tree": 1.7, "pine": 1.7, "palm": 1.5, "wall": 1.4,
              "statue": 1.4, "well": 1.2, "church": 1.6, "tower": 1.5, "door": 1.3, "window": 1.0, "column": 1.2, "stall": 1.3,
              "wright_flyer": 1.25, "shed": 1.5}


def prop_pos(p: dict, indoor: bool) -> tuple[float, float, float, float]:
    """(x, ground y, scale, fade) for a prop."""
    kind = p["kind"]
    far = p.get("depth", "far" if (kind in BIG and not indoor) else "near") == "far"
    x = 100 + float(p.get("x", 0.5)) * (WORLD_W - 200)
    s = float(p.get("scale", 1.0)) * (1.0 if (far or indoor) else NEAR_SCALE.get(kind, 1.0))
    if p.get("front") and p.get("depth", "near") == "near":               # in front of the people: nearer, so lower and bigger
        return x, FLOOR_Y + 40, s * 1.08, 0.0
    if indoor and p.get("depth") == "near":                               # standing in the room with the people
        return x, FLOOR_Y - 70, s, 0.0
    if indoor:
        return x, FLOOR_Y - INDOOR_DEPTH + 10, s, 0.0                      # against the wall, behind the people
    if far:
        if kind in ("ship", "boat"):
            return x, HORIZON - 50, s * 0.62, 0.2                            # afloat on the distant water
        return x, HORIZON + 30, s * 0.62, 0.28
    return x, FLOOR_Y - 70, s, 0.0


def back(c, spec, layer: str = "all"):
    """The still background of a scene. layer "far" = sky + distant town and props, "near" = the ground and the props
    standing on it (drawn on a transparent canvas), "all" = both (2026-12-01: split so the far layer can move slower)."""
    t = spec.get("type")
    if t == "indoor":
        if layer != "near":
            _indoor(c, spec)
            _props(c, spec, None)
        return
    if layer in ("all", "far"):
        _sky(c, spec)
        blur = skia.Paint(ImageFilter=skia.ImageFilters.Blur(5.0, 5.0))      # distant things are softly out of focus
        c.saveLayer(None, blur)
        _far(c, spec)
        _props(c, spec, None, which="far")
        c.restore()
    if layer in ("all", "near"):
        _ground(c, spec)
        _props(c, spec, None, which="near")


def live(c, t, spec, ctx):
    from . import ambient
    ambient.draw(c, t, spec)                                              # birds, smoke, far walkers, dust, candles
    _props(c, spec, t, ctx=ctx)
    for e in ctx.get("effects") or []:
        _effect(c, t, e)


def _props(c, spec, t, which: str = "all", ctx: dict | None = None):
    indoor = spec.get("type") == "indoor"
    sky = SKIES.get(spec.get("sky", "day"), SKIES["day"])[1]
    items = sorted(spec.get("props") or [], key=lambda p: (bool(p.get("id")), prop_pos(p, indoor)[1]))   # moving props in front
    moving = (ctx or {}).get("props") or {}
    for p in items:
        if p.get("front"):                                                  # drawn over the people instead (front_props)
            continue
        animated = p["kind"] in ANIMATED or (p["kind"] == "rocket" and p.get("lit")) or bool(p.get("fly")) or bool(p.get("id")) \
            or p["kind"] in FRONT_LAYER
        if (t is None) == animated:
            continue
        x, y, s, fade = prop_pos(p, indoor)
        y -= float(p.get("air", 0))
        rot = 0.0
        st = moving.get(p.get("id")) if p.get("id") else None
        if st is not None:                                                  # keyframed by the script (prop beats)
            x = st["x"]
            y = prop_pos(p, indoor)[1] - st["air"]
            rot = st["rot"]
            if st.get("set"):
                p = {**p, **st["set"]}
            p = {**p, "_kin": ((ctx or {}).get("kin") or {}).get(p.get("id"), {}), "_layer": "back"}
            if st["air"] > 20 and p.get("bob", True):                       # flying things never hang perfectly still
                y -= math.sin((t or 0.0) * 3.1) * 7
                rot += math.sin((t or 0.0) * 2.3) * 1.2
        if p.get("fly") and t is not None:                                  # a plane crossing the sky during the shot
            x += float(p["fly"]) * (t - (ctx or {}).get("t0", 0.0))
            y -= math.sin((t - (ctx or {}).get("t0", 0.0)) * 2.0) * 10
        if (which == "far" and fade == 0) or (which == "near" and fade > 0):
            continue
        if fade > 0:
            c.saveLayer(None, None)                                         # distant things get a little sky-coloured haze
        sw = SHADOW_W.get(p["kind"])
        if sw and fade == 0 and not p.get("fly"):                          # soft contact shadow: props sit ON the floor
            base = prop_pos(p, indoor)[1]
            k_ = 1 / (1 + max(0.0, base - y) / 160)
            c.drawOval(skia.Rect.MakeXYWH(x - sw * s * 1.08, base - 16 * s, sw * s * 2.16, 38 * s), fill(INK, 78 * k_))
        c.save()
        water = p["kind"] in ("ship", "boat") and st is not None and (st["air"] < 0 or p.get("waterline"))
        if water:                                                           # sinking: the sea hides what is below the waterline
            wl = prop_pos(p, indoor)[1] + 22 * s
            c.clipRect(skia.Rect.MakeLTRB(-100000, -100000, 100000, wl))
        c.translate(x, y)
        if rot:
            ph = PIVOT.get(p["kind"], 0.5) * PROP_H.get(p["kind"], 300) * s
            c.translate(0, -ph)
            c.rotate(rot * (-1 if p.get("flip") else 1))
            c.translate(0, ph)
        c.scale(s * (-1 if p.get("flip") else 1), s)
        PROP_DRAW[p["kind"]](c, p, t or 0.0)
        c.restore()
        if water and st["air"] < -10:                                       # churned water where the hull goes under
            for i in range(7):
                wob = math.sin((t or 0.0) * 4 + i * 1.7) * 6 * s
                c.drawPath(oval(x - 420 * s + i * 140 * s, wl + wob, 80 * s, 13 * s), fill((226, 238, 246), 220))
        if fade > 0:
            haze = fill(sky, 255 * fade * 0.6)
            haze.setBlendMode(skia.BlendMode.kSrcATop)
            c.drawPaint(haze)
            c.restore()


# ================================================================ props (drawn at the origin, standing on y = 0)
def _house_old(c, p, t):
    k = colr(p, (236, 222, 196))
    shape(c, rrect(-150, -300, 150, 0, 4), k, w=6)
    for x in (-150, -50, 50, 150):
        line(c, x, -300, x, 0, (90, 60, 40), 12)
    line(c, -150, -160, 150, -160, (90, 60, 40), 12)
    line(c, -150, -300, -50, -160, (90, 60, 40), 8)
    line(c, 50, -160, 150, -300, (90, 60, 40), 8)
    shape(c, poly([(-180, -296), (0, -470), (180, -296)]), (120, 70, 50), w=6)
    shape(c, rrect(-30, -110, 30, 0, 6), (100, 64, 40), w=5)
    shape(c, rrect(-120, -260, -70, -200, 3), (250, 220, 140) if p.get("lit") else (90, 110, 130), w=5)


def _house(c, p, t):
    k = colr(p, (220, 200, 170))
    shape(c, rrect(-130, -240, 130, 0, 4), k, w=6)
    shape(c, poly([(-160, -236), (0, -380), (160, -236)]), (170, 80, 60), w=6)
    shape(c, rrect(-26, -110, 26, 0, 4), (110, 74, 44), w=5)
    for x in (-90, 60):
        shape(c, rrect(x, -190, x + 40, -140, 3), (250, 220, 140) if p.get("lit") else (120, 150, 180), w=4)


def _cottage(c, p, t):
    shape(c, rrect(-120, -180, 120, 0, 10), colr(p, (230, 220, 200)), w=6)
    shape(c, poly([(-150, -170), (0, -320), (150, -170)]), (200, 170, 90), w=6)
    shape(c, rrect(-24, -100, 24, 0, 12), (110, 74, 44), w=5)


def _castle(c, p, t):
    k = colr(p, (170, 166, 160))
    shape(c, rrect(-300, -420, 300, 0, 2), k, w=8)
    for x in (-300, 180):
        shape(c, rrect(x, -620, x + 120, 0, 2), shade(k, 0.95), w=8)
        for i in range(3):
            shape(c, rrect(x + i * 44 - 4, -660, x + i * 44 + 30, -620, 2), shade(k, 0.95), w=6)
        shape(c, rrect(x + 44, -540, x + 76, -480, 14), INK, outline=None)
    for i in range(7):
        shape(c, rrect(-180 + i * 52, -460, -150 + i * 52, -420, 2), k, w=6)
    d = skia.Path()
    d.moveTo(-70, 0)
    d.lineTo(-70, -150)
    d.cubicTo(-70, -230, 70, -230, 70, -150)
    d.lineTo(70, 0)
    d.close()
    shape(c, d, (70, 50, 40), w=6)


def _tower(c, p, t):
    k = colr(p, (170, 160, 150))
    shape(c, rrect(-80, -560, 80, 0, 4), k, w=7)
    shape(c, poly([(-100, -556), (0, -720), (100, -556)]), (120, 70, 60), w=7)
    shape(c, rrect(-18, -460, 18, -400, 9), INK, outline=None)


def _tent(c, p, t):
    k = colr(p, (230, 220, 190))
    shape(c, poly([(-170, 0), (0, -260), (170, 0)]), k, w=7)
    shape(c, poly([(-40, 0), (0, -120), (40, 0)]), shade(k, 0.6), w=5)
    line(c, 0, -260, 0, -320, INK, 6)


def _pyramid(c, p, t):
    shape(c, poly([(-420, 0), (0, -520), (420, 0)]), colr(p, (226, 190, 120)), w=8)
    c.drawPath(poly([(0, -520), (420, 0), (60, 0)]), fill((190, 150, 90), 120))
    for i in range(1, 9):
        y = -520 + i * 58
        line(c, -420 * i / 9 + 6, y, 420 * i / 9 - 6, y, (170, 140, 90), 3, 160)


def _temple(c, p, t):
    k = colr(p, (236, 230, 214))
    shape(c, rrect(-320, -40, 320, 0, 2), k, w=6)
    for x in range(-280, 300, 80):
        shape(c, rrect(x - 18, -380, x + 18, -40, 4), k, w=5)
    shape(c, rrect(-320, -420, 320, -380, 2), k, w=6)
    shape(c, poly([(-340, -420), (0, -540), (340, -420)]), k, w=6)


def _column(c, p, t):
    k = colr(p, (236, 230, 214))
    shape(c, rrect(-40, -520, 40, 0, 4), k, w=6)
    shape(c, rrect(-60, -560, 60, -520, 4), k, w=6)
    shape(c, rrect(-60, -30, 60, 0, 4), k, w=6)


def _tree(c, p, t):
    shape(c, rrect(-24, -200, 24, 0, 8), (120, 84, 54), w=6)
    k = colr(p, (80, 150, 80))
    for dx, dy, r in ((-70, -260, 90), (70, -260, 90), (0, -340, 110)):
        shape(c, oval(dx, dy, r, r), k, w=6)


def _pine(c, p, t):
    shape(c, rrect(-18, -80, 18, 0, 6), (120, 84, 54), w=5)
    k = colr(p, (50, 120, 80))
    for i, (w, y) in enumerate(((130, -60), (100, -180), (70, -290))):
        shape(c, poly([(-w, y), (0, y - 170), (w, y)]), k, w=6)


def _palm(c, p, t):
    tr = skia.Path()
    tr.moveTo(-14, 0)
    tr.cubicTo(-10, -150, 30, -260, 40, -360)
    c.drawPath(tr, stroke(INK, 34))
    c.drawPath(tr, stroke((150, 110, 70), 24))
    for ang in (-160, -120, -60, -20, 20):
        a = math.radians(ang)
        lf = skia.Path()
        lf.moveTo(40, -360)
        lf.quadTo(40 + math.cos(a) * 100, -360 + math.sin(a) * 100 - 40, 40 + math.cos(a) * 190, -360 + math.sin(a) * 190 + 30)
        c.drawPath(lf, stroke(INK, 26))
        c.drawPath(lf, stroke(colr(p, (70, 150, 80)), 18))


def _factory(c, p, t):
    k = colr(p, (150, 90, 70))
    shape(c, rrect(-300, -260, 300, 0, 2), k, w=7)
    for i in range(4):
        shape(c, poly([(-300 + i * 150, -260), (-300 + i * 150, -340), (-150 + i * 150, -260)]), shade(k, 0.9), w=6)
    for x in (-220, 180):
        shape(c, rrect(x, -560, x + 50, -260, 2), shade(k, 0.8), w=6)
        for i in range(5):                                   # smoke
            u = ((t * 0.25 + i / 5) % 1.0)
            c.drawCircle(x + 25 + u * 120 + math.sin(t + i) * 10, -580 - u * 400, 30 + u * 60, fill((120, 120, 130), 200 * (1 - u)))
    for x in range(-260, 260, 90):
        shape(c, rrect(x, -180, x + 50, -110, 3), (250, 210, 120), w=4)


def _wall(c, p, t):
    k = colr(p, (160, 150, 140))
    shape(c, rrect(-360, -260, 360, 0, 2), k, w=7)
    for row in range(5):
        y = -260 + row * 52
        line(c, -360, y, 360, y, shade(k, 0.75), 4)
        for x in range(-360 + (40 if row % 2 else 0), 360, 80):
            line(c, x, y, x, y + 52, shade(k, 0.75), 4)


def _cannon(c, p, t):
    shape(c, rrect(-40, -150, 200, -90, 30), (60, 60, 70), w=6)
    for dx in (-10, 110):
        shape(c, oval(dx, -60, 60, 60), (120, 84, 54), w=6)
        c.drawCircle(dx, -60, 12, fill(INK))


def _wagon(c, p, t):
    shape(c, rrect(-180, -200, 180, -90, 6), colr(p, (150, 104, 64)), w=6)
    c.drawPath(poly([(-180, -200), (-150, -330), (150, -330), (180, -200)]), fill((236, 226, 200)))
    c.drawPath(poly([(-180, -200), (-150, -330), (150, -330), (180, -200)], close=False), stroke(INK, 6))
    for dx in (-110, 110):
        shape(c, oval(dx, -60, 62, 62), (130, 90, 56), w=6)
        for a in range(0, 180, 45):
            r_ = math.radians(a)
            line(c, dx - math.cos(r_) * 56, -60 - math.sin(r_) * 56, dx + math.cos(r_) * 56, -60 + math.sin(r_) * 56, INK, 4)


def _cart(c, p, t):
    _wagon(c, p, t)


def _statue(c, p, t):
    k = colr(p, (180, 190, 190))
    shape(c, rrect(-90, -160, 90, 0, 4), (200, 196, 186), w=6)
    shape(c, rrect(-40, -420, 40, -160, 20), k, w=6)
    shape(c, oval(0, -460, 44, 44), k, w=6)
    line(c, 40, -380, 110, -500, INK, 18)
    line(c, 40, -380, 110, -500, k, 10)


def _rocket(c, p, t):
    shape(c, rrect(-60, -620, 60, -80, 30), colr(p, (236, 236, 240)), w=7)
    shape(c, poly([(-60, -600), (0, -760), (60, -600)]), (210, 60, 60), w=7)
    for s in (-1, 1):
        shape(c, poly([(s * 60, -260), (s * 140, -80), (s * 60, -120)]), (210, 60, 60), w=6)
    shape(c, oval(0, -460, 26, 26), (120, 180, 230), w=6)
    if p.get("lit"):
        k = 1 + 0.2 * math.sin(t * 30)
        c.drawPath(poly([(-40, -80), (0, 160 * k), (40, -80)]), fill((255, 180, 60)))
        for i in range(8):
            u = (t * 0.8 + i / 8) % 1
            c.drawCircle(math.sin(i * 2.3) * u * 300, 60 + u * 80, 60 + u * 100, fill((230, 230, 230), 220 * (1 - u)))


def _plane(c, p, t):
    k = colr(p, (220, 200, 140))
    shape(c, rrect(-200, -170, 160, -120, 25), k, w=6)
    for y in (-210, -110):
        shape(c, rrect(-60, y - 14, 60, y + 4, 6), shade(k, 0.9), w=5)
    line(c, -40, -206, -40, -110, INK, 5)
    line(c, 40, -206, 40, -110, INK, 5)
    shape(c, poly([(-200, -170), (-250, -230), (-200, -130)]), shade(k, 0.9), w=5)
    shape(c, oval(170, -145, 8, 50), (120, 90, 60), w=4)
    for dx in (-30, 30):
        shape(c, oval(dx, -40, 30, 30), INK, outline=None)
        line(c, dx, -110, dx, -60, INK, 5)


def _train(c, p, t):
    k = colr(p, (60, 60, 70))
    shape(c, rrect(-260, -260, 120, -60, 10), k, w=7)
    shape(c, rrect(120, -360, 260, -60, 8), shade(k, 1.3), w=7)
    shape(c, rrect(-200, -380, -150, -260, 4), k, w=6)
    shape(c, poly([(-280, -60), (-330, 0), (-260, -40)]), (190, 60, 50), w=5)
    for dx in (-200, -90, 20, 190):
        shape(c, oval(dx, -50, 48, 48), (190, 60, 50), w=6)


def _lighthouse(c, p, t):
    shape(c, poly([(-90, 0), (-56, -600), (56, -600), (90, 0)]), (240, 240, 240), w=7)
    for y in (-150, -350):
        c.drawPath(poly([(-84, y), (-74, y - 80), (74, y - 80), (84, y)]), fill((210, 60, 60)))
    shape(c, rrect(-60, -700, 60, -600, 10), (255, 230, 140), w=7)
    shape(c, poly([(-70, -700), (0, -780), (70, -700)]), (210, 60, 60), w=6)
    a = t * 1.4
    beam = poly([(0, -650), (math.cos(a) * 900, -650 + math.sin(a) * 120 - 60), (math.cos(a) * 900, -650 + math.sin(a) * 120 + 60)])
    c.drawPath(beam, fill((255, 240, 180), 60))


def _windmill(c, p, t):
    shape(c, poly([(-90, 0), (-60, -420), (60, -420), (90, 0)]), colr(p, (230, 220, 200)), w=7)
    shape(c, poly([(-80, -416), (0, -500), (80, -416)]), (150, 90, 60), w=6)
    c.save()
    c.translate(0, -430)
    c.rotate(t * 40)
    for i in range(4):
        c.save()
        c.rotate(i * 90)
        shape(c, rrect(-18, -330, 18, -20, 4), (236, 226, 200), w=5)
        c.restore()
    c.restore()
    c.drawCircle(0, -430, 16, fill(INK))


def _bridge(c, p, t):
    k = colr(p, (160, 150, 140))
    d = skia.Path()
    d.moveTo(-460, -220)
    d.lineTo(460, -220)
    d.lineTo(460, 0)
    for i in range(3, -1, -1):
        x = -460 + i * 230
        d.lineTo(x + 200, 0)
        d.cubicTo(x + 200, -150, x + 30, -150, x + 30, 0)
    d.lineTo(-460, 0)
    d.close()
    shape(c, d, k, w=7)


def _oven(c, p, t):
    shape(c, rrect(-170, -300, 170, 0, 30), colr(p, (170, 120, 90)), w=7)
    m = skia.Path()
    m.moveTo(-90, -60)
    m.lineTo(-90, -150)
    m.cubicTo(-90, -230, 90, -230, 90, -150)
    m.lineTo(90, -60)
    m.close()
    k = 0.85 + 0.15 * math.sin(t * 9) + 0.08 * math.sin(t * 23)
    shape(c, m, (255, int(150 * k), 50), w=6)
    c.drawCircle(0, -120, 260, radial((0, -120), 260, [(255, 160, 60, int(110 * k)), (255, 160, 60, 0)]))
    shape(c, rrect(-60, -400, 60, -300, 4), (130, 90, 70), w=6)


def _bed(c, p, t):
    shape(c, rrect(-220, -150, 220, -60, 10), colr(p, (190, 60, 70)), w=6)
    shape(c, rrect(-240, -260, -200, 0, 6), (120, 84, 54), w=6)
    shape(c, rrect(200, -190, 240, 0, 6), (120, 84, 54), w=6)
    shape(c, rrect(-200, -190, -100, -140, 20), WHITE, w=5)


def _table(c, p, t):
    shape(c, rrect(-200, -190, 200, -160, 6), colr(p, (150, 104, 64)), w=6)
    for x in (-170, 150):
        shape(c, rrect(x, -160, x + 20, 0, 4), (120, 84, 54), w=5)


def _desk(c, p, t):
    _table(c, p, t)
    shape(c, rrect(-150, -250, -40, -190, 4), (246, 238, 214), w=4)
    shape(c, rrect(40, -230, 80, -190, 4), (60, 60, 70), w=4)


def _throne(c, p, t):
    k = colr(p, (200, 50, 60))
    shape(c, rrect(-110, -500, 110, -150, 20), (220, 180, 70), w=7)
    shape(c, rrect(-80, -460, 80, -170, 14), k, w=6)
    shape(c, rrect(-130, -200, 130, -130, 10), (220, 180, 70), w=7)
    for x in (-120, 100):
        shape(c, rrect(x, -130, x + 20, 0, 4), (220, 180, 70), w=5)


def _bookshelf(c, p, t):
    shape(c, rrect(-160, -520, 160, 0, 4), (120, 84, 54), w=7)
    r = random.Random(5)
    for row in range(4):
        y = -500 + row * 125
        line(c, -150, y + 110, 150, y + 110, INK, 6)
        x = -140
        while x < 130:
            w = r.uniform(18, 32)
            k = r.choice([(180, 60, 60), (60, 100, 170), (70, 140, 80), (200, 160, 60), (120, 70, 140)])
            c.drawRect(skia.Rect.MakeLTRB(x, y + 110 - r.uniform(70, 100), x + w, y + 110), fill(k))
            x += w + 3


def _barrel(c, p, t):
    shape(c, rrect(-60, -160, 60, 0, 30), colr(p, (150, 104, 64)), w=6)
    for y in (-130, -30):
        line(c, -60, y, 60, y, INK, 5)


def _gunpowder(c, p, t):
    _barrel(c, p, t)
    text(c, "XXX", 0, -70, font("lilita", 40), INK)


def _window(c, p, t):
    shape(c, rrect(-130, -760, 130, -420, 10), (40, 50, 80) if p.get("night") else (170, 210, 236), w=8)
    line(c, 0, -760, 0, -420, (120, 84, 54), 10)
    line(c, -130, -590, 130, -590, (120, 84, 54), 10)


def _banner(c, p, t):
    k = colr(p, (180, 40, 50))
    shape(c, poly([(-80, -900), (80, -900), (80, -520), (0, -580), (-80, -520)]), k, w=6)
    shape(c, oval(0, -760, 34, 34), (230, 190, 70), w=5)


def _sign(c, p, t):
    """A picket sign on a post (its words show in the 3D look, 2026-12-19)."""
    shape(c, rrect(-12, -430, 12, 0, 4), (120, 84, 52), w=5)
    shape(c, rrect(-170, -580, 170, -380, 10), colr(p, (246, 244, 236)), w=7)


def _podium(c, p, t):
    """A speaker's podium."""
    k = colr(p, (60, 90, 170))
    shape(c, poly([(-110, 0), (110, 0), (90, -300), (-90, -300)]), k, w=7)
    shape(c, rrect(-130, -330, 130, -290, 8), shade(k, 0.8), w=6)


def _chair(c, p, t):
    """A plain chair someone can sit on (place "ride": its id; 2026-12-19)."""
    k = colr(p, (120, 84, 60))
    shape(c, rrect(-90, -330, 90, -170, 14), k, w=6)
    shape(c, rrect(-110, -190, 110, -150, 8), shade(k, 1.1), w=6)
    for x in (-100, 82):
        shape(c, rrect(x, -150, x + 18, 0, 4), shade(k, 0.8), w=5)


def _ruins(c, p, t):
    k = colr(p, (150, 140, 130))
    shape(c, poly([(-300, 0), (-300, -260), (-240, -300), (-200, -180), (-120, -240), (-120, 0)]), k, w=7)
    shape(c, poly([(60, 0), (60, -380), (120, -330), (150, -400), (220, -300), (220, 0)]), shade(k, 0.9), w=7)
    for x, s in ((-60, 40), (20, 30), (260, 34)):
        shape(c, rrect(x - s, -s, x + s, 0, 6), shade(k, 0.8), w=5)


def _cathedral(c, p, t):
    k = colr(p, (230, 224, 210))
    shape(c, rrect(-340, -300, 340, 0, 2), k, w=7)
    shape(c, rrect(-150, -460, 150, -300, 2), k, w=7)
    d = skia.Path()
    d.moveTo(-150, -460)
    d.cubicTo(-150, -700, 150, -700, 150, -460)
    d.close()
    shape(c, d, shade(k, 0.92), w=7)
    shape(c, rrect(-14, -740, 14, -640, 4), (220, 180, 70), w=5)
    for x in (-340, 260):
        shape(c, rrect(x, -520, x + 80, -300, 2), k, w=6)
    for x in range(-280, 300, 70):
        shape(c, rrect(x, -240, x + 30, -120, 14), shade(k, 0.6), outline=None)


def _church(c, p, t):
    k = colr(p, (220, 214, 200))
    shape(c, rrect(-200, -300, 200, 0, 2), k, w=7)
    shape(c, poly([(-220, -296), (0, -440), (220, -296)]), (120, 80, 70), w=7)
    shape(c, rrect(120, -520, 220, 0, 2), k, w=7)
    shape(c, poly([(110, -516), (170, -760), (230, -516)]), (120, 80, 70), w=7)
    line(c, 170, -760, 170, -820, INK, 6)
    line(c, 150, -800, 190, -800, INK, 6)


def _ship(c, p, t):
    dry = bool(p.get("dry"))                                               # on show indoors: it does not float or rock
    bob = 0.0 if dry else math.sin(t * 1.6) * 10
    c.save()
    c.translate(0, bob)
    c.rotate(0.0 if dry else math.sin(t * 1.3) * 2)
    k = colr(p, (130, 84, 50))
    h = skia.Path()
    h.moveTo(-380, -140)
    h.lineTo(380, -140)
    h.cubicTo(340, 0, 260, 20, 0, 20)
    h.cubicTo(-260, 20, -340, 0, -380, -140)
    h.close()
    shape(c, h, k, w=8)
    line(c, -360, -110, 360, -110, shade(k, 1.4), 8)
    if p.get("guns"):                                                      # two rows of gun ports (two gun decks)
        opened = bool(p.get("ports_open"))
        for row, y in enumerate((-96, -56)):
            for i in range(-4, 5):
                x = i * 62 + (14 if row else 0)
                if opened:
                    c.drawRect(skia.Rect.MakeXYWH(x - 15, y - 12, 30, 24), fill((26, 18, 14)))
                    shape(c, rrect(x - 15, y - 38, x + 15, y - 16, 3), (176, 42, 38), w=3)   # lid swung up
                    c.drawPath(oval(x, y, 7, 6), fill((70, 70, 76)))                        # the cannon's mouth
                else:
                    shape(c, rrect(x - 15, y - 12, x + 15, y + 12, 3), (176, 42, 38), w=3)
                if opened and row == 1 and p.get("flooding"):                   # the sea pours in through the lower ports
                    jet = skia.Path()
                    jet.moveTo(x - 22, y - 30 + math.sin(t * 9 + i) * 4)
                    jet.cubicTo(x - 10, y - 26, x + 4, y - 14, x + 8, y + 4)
                    jet.lineTo(x - 8, y + 4)
                    jet.cubicTo(x - 10, y - 10, x - 16, y - 20, x - 30, y - 24)
                    jet.close()
                    shape(c, jet, (80, 150, 210), outline=(40, 90, 150), w=3)
    rig = p.get("rig", "full")                                             # "none": a bare raised hull; "bare": masts, no sails
    for x, hgt in (() if rig == "none" else ((-150, 520), (120, 600))):
        line(c, x, -140, x, -140 - hgt, (110, 74, 44), 14)
        if rig == "bare":
            continue
        for i, w in enumerate((150, 120)):
            y = -140 - hgt + 60 + i * 200
            s = skia.Path()
            s.moveTo(x - w, y)
            s.cubicTo(x - w + 20, y + 80, x + w - 20, y + 80, x + w, y)
            s.lineTo(x + w - 10, y + 170)
            s.cubicTo(x + 40, y + 200, x - 40, y + 200, x - w + 10, y + 170)
            s.close()
            shape(c, s, (246, 238, 214), w=6)
    fl = skia.Path()
    fl.moveTo(120, -740)
    for i in range(6):
        fl.lineTo(120 + i * 14, -740 + math.sin(t * 6 + i) * 5)
    for i in range(5, -1, -1):
        fl.lineTo(120 + i * 14, -700 + math.sin(t * 6 + i) * 5)
    fl.close()
    if rig == "full":
        shape(c, fl, colr({"color": p.get("flag")}, (200, 50, 50)), w=4)
    c.restore()
    if p.get("dry"):                                                       # on show indoors: no sea under it
        return
    for i in range(6):                                                     # water around the hull
        x = -460 + i * 180 + (t * 60) % 180
        c.drawPath(oval(x, 20, 90, 14), fill((60, 120, 180)))


def _boat(c, p, t):
    c.save()
    c.translate(0, math.sin(t * 2) * 8)
    h = skia.Path()
    h.moveTo(-160, -70)
    h.lineTo(160, -70)
    h.cubicTo(140, 0, 80, 10, 0, 10)
    h.cubicTo(-80, 10, -140, 0, -160, -70)
    shape(c, h, colr(p, (150, 104, 64)), w=6)
    c.restore()


CROWD_CLOTHES = [(150, 62, 58), (66, 96, 150), (74, 120, 84), (128, 96, 64), (196, 150, 70), (110, 74, 120), (90, 90, 100)]
CROWD_SKIN = [(250, 214, 186), (232, 184, 140), (205, 150, 108), (160, 108, 72)]
CROWD_HAIR = [(40, 34, 40), (110, 72, 44), (234, 196, 112), (160, 160, 168), (140, 60, 40)]


def _crowd(c, p, t):
    """A crowd of little people (2026-12-01: heads, hair, hats and arms; they shift, look about, and cheer with arms up).
    Two staggered rows, the back row a little smaller and darker."""
    r = random.Random(int(p.get("x", 0.5) * 1000))
    n = int(p.get("count", 9))
    cheer = bool(p.get("cheer"))
    people = []
    for i in range(n):
        row = i % 2
        people.append((row, -340 + i * 85 + r.uniform(-16, 16), r.choice(CROWD_CLOTHES), r.choice(CROWD_SKIN), r.choice(CROWD_HAIR),
                       r.random(), r.uniform(1.6, 2.6), r.uniform(0, 6.28)))
    for row, x, k, skin, hair, hat, sp, ph in sorted(people, key=lambda q: -q[0]):
        s_ = 0.86 if row else 1.0
        dk = 0.82 if row else 1.0
        b = abs(math.sin(t * sp + ph)) * (22 if cheer else 4)
        y0 = -(16 if row else 0) - b
        c.save()
        c.translate(x, y0)
        c.scale(s_, s_)
        k_, skin_ = shade(k, dk), shade(skin, dk)
        body = poly([(-36, 0), (-30, -150), (30, -150), (36, 0)])
        shape(c, body, k_, w=5)
        up = cheer and math.sin(t * sp * 1.3 + ph) > -0.2                  # arms: up when cheering, else down at the sides
        for sd in (-1, 1):
            if up:
                line(c, sd * 26, -140, sd * 46, -230 - 10 * math.sin(t * 5 + ph + sd), INK, 17)
                line(c, sd * 26, -140, sd * 46, -230 - 10 * math.sin(t * 5 + ph + sd), k_, 10)
            else:
                line(c, sd * 30, -140, sd * 40, -66, INK, 17)
                line(c, sd * 30, -140, sd * 40, -66, k_, 10)
        hx = 3 * math.sin(t * 0.7 + ph)                                     # heads turn a little to look about
        shape(c, oval(hx, -190, 34, 38), skin_, w=5)
        shape(c, poly([(hx - 34, -196), (hx - 30, -226), (hx, -234), (hx + 30, -226), (hx + 34, -196), (hx + 20, -212), (hx - 20, -212)]),
              shade(hair, dk), w=4)
        if hat < 0.35:                                                      # a few hats and caps
            shape(c, rrect(hx - 30, -236, hx + 30, -216, 8), shade(r.choice(CROWD_CLOTHES), 0.7 * dk), w=4)
        elif hat < 0.5:
            shape(c, oval(hx, -228, 38, 12), shade((200, 190, 160), dk), w=4)
        for ex in (-11, 11):
            c.drawCircle(hx + ex + 3 * math.sin(t * 0.7 + ph), -190, 4, fill(INK))
        c.restore()


def _campfire(c, p, t):
    for a in (-30, 30):
        c.save()
        c.rotate(a)
        shape(c, rrect(-80, -16, 80, 16, 8), (110, 74, 44), w=5)
        c.restore()
    _flames(c, 0, -10, 70, t)


def _fire(c, p, t):
    s = float(p.get("size", 1.0))
    for i, dx in enumerate((-120, 0, 120)):
        _flames(c, dx * s, 0, 150 * s * (0.8 + 0.2 * (i == 1)), t + i)
    c.drawCircle(0, -150 * s, 520 * s, radial((0, -150 * s), 520 * s, [(255, 150, 60, 120), (255, 120, 40, 50), (255, 120, 40, 0)], [0, 0.5, 1]))
    for i in range(10):                                                     # embers and smoke
        u = (t * 0.5 + i / 10) % 1
        c.drawCircle(math.sin(i * 1.7 + t) * 160 * s, -200 * s - u * 600 * s, 6, fill((255, 200, 90), 255 * (1 - u)))
        c.drawCircle(math.sin(i * 2.9) * 120 * s + u * 100, -350 * s - u * 700 * s, (50 + u * 120) * s, fill((80, 70, 70), 120 * (1 - u)))


def _flames(c, x, y, size, t):
    for layer, (k, f) in enumerate((((240, 90, 40), 1.0), ((255, 160, 50), 0.7), ((255, 230, 120), 0.4))):
        fl = skia.Path()
        w = size * 0.6 * f
        h = size * 1.6 * f * (1 + 0.12 * math.sin(t * 11 + layer) + 0.08 * math.sin(t * 23))
        sway = math.sin(t * 5 + layer) * size * 0.1
        fl.moveTo(x - w, y)
        fl.cubicTo(x - w * 1.1, y - h * 0.5, x - w * 0.3 + sway, y - h * 0.7, x + sway, y - h)
        fl.cubicTo(x + w * 0.3 + sway, y - h * 0.7, x + w * 1.1, y - h * 0.5, x + w, y)
        fl.close()
        c.drawPath(fl, fill(k))


def _flag(c, p, t):
    line(c, 0, 0, 0, -520, (110, 110, 120), 10)
    fl = skia.Path()
    fl.moveTo(0, -520)
    for i in range(11):
        fl.lineTo(i * 22, -520 + math.sin(t * 5 + i * 0.6) * 12 * i / 10)
    for i in range(10, -1, -1):
        fl.lineTo(i * 22, -380 + math.sin(t * 5 + i * 0.6) * 12 * i / 10)
    fl.close()
    if p.get("saltire"):                                                   # Scotland's flag: a white X on blue
        c.drawPath(fl, fill((0, 94, 184)))
        c.save()
        c.clipPath(fl, True)
        for a, b in (((0, -520), (220, -380)), ((0, -380), (220, -520))):
            wv = lambda i: math.sin(t * 5 + i * 0.6) * 12 * i / 10
            line(c, a[0], a[1] + wv(a[0] / 22), b[0], b[1] + wv(b[0] / 22), WHITE, 26)
        c.restore()
        c.drawPath(fl, stroke(INK, 6))
        return
    shape(c, fl, colr(p, (200, 50, 50)), w=6)


def _well(c, p, t):
    shape(c, rrect(-100, -130, 100, 0, 10), (160, 150, 140), w=6)
    for x in (-90, 70):
        shape(c, rrect(x, -300, x + 20, -130, 4), (120, 84, 54), w=5)
    shape(c, poly([(-130, -290), (0, -380), (130, -290)]), (150, 90, 60), w=6)


def _fence(c, p, t):
    for x in range(-300, 320, 75):
        shape(c, rrect(x - 12, -150, x + 12, 0, 4), colr(p, (170, 130, 90)), w=5)
    for y in (-120, -50):
        shape(c, rrect(-320, y - 10, 320, y + 10, 4), colr(p, (170, 130, 90)), w=5)


def _door(c, p, t):
    shape(c, rrect(-100, -400, 100, 0, 10), colr(p, (120, 84, 54)), w=7)
    c.drawCircle(60, -200, 12, fill((220, 180, 70)))


def _lamp(c, p, t):
    line(c, 0, 0, 0, -500, INK, 12)
    k = 0.9 + 0.1 * math.sin(t * 7)
    c.drawCircle(0, -540, 200, radial((0, -540), 200, [(255, 220, 130, int(120 * k)), (255, 220, 130, 0)]))
    shape(c, rrect(-34, -580, 34, -500, 8), (255, 220, 130), w=6)


def _moon_lander(c, p, t):
    shape(c, poly([(-120, -160), (120, -160), (90, -320), (-90, -320)]), (220, 190, 80), w=6)
    shape(c, rrect(-80, -420, 80, -320, 20), (200, 200, 210), w=6)
    for s in (-1, 1):
        line(c, s * 100, -170, s * 190, 0, INK, 10)
        shape(c, oval(s * 190, 0, 30, 10), (200, 200, 210), w=4)


def _control_panel(c, p, t):
    """A spacecraft or mission-control console: switches, round gauges, a small computer display with green digits.
    "alarm": true flashes its master-alarm light and shows the program alarm code ("code", default 1202).
    "screen": true adds a monitor on top (mission control)."""
    alarm = bool(p.get("alarm"))
    on = alarm and (t * 2.6) % 1.0 < 0.55
    body = (86, 90, 100)
    if p.get("screen"):
        shape(c, rrect(-170, -700, 170, -450, 18), (60, 62, 70), w=7)
        c.drawRect(skia.Rect.MakeLTRB(-140, -670, 140, -480), fill((20, 40, 30)))
        for i in range(5):
            line(c, -120, -650 + i * 34, -50 + (i * 53) % 160, -650 + i * 34, (110, 230, 140), 9, 230)
    shape(c, poly([(-260, -430), (260, -430), (300, -250), (-300, -250)]), shade(body, 1.15), w=7)   # sloped top
    shape(c, rrect(-280, -250, 280, 0, 10), body, w=7)
    for col in range(7):                                                     # toggle switches
        x = -230 + col * 50
        c.drawCircle(x, -400, 11, fill((200, 200, 206)))
        line(c, x, -400, x + (6 if (col + int(t * 0.3)) % 3 else -6), -422, (235, 235, 240), 6)
    for x in (-180, -70):                                                    # gauges with moving needles
        c.drawCircle(x, -310, 42, fill((236, 232, 220)))
        c.drawCircle(x, -310, 42, stroke(INK, 6))
        a = math.radians(-140 + 100 * (0.5 + 0.5 * math.sin(t * (1.3 if x < -100 else 0.9) + x)))
        line(c, x, -310, x + math.cos(a) * 32, -310 + math.sin(a) * 32, (200, 40, 40), 5)
    shape(c, rrect(10, -385, 230, -275, 10), (16, 30, 22), w=6)              # the computer display
    code = str(p.get("code", "1202")) if alarm else "%02d %02d" % (int(t * 7) % 100, int(t * 3) % 60)
    if not alarm or on:
        text(c, code, 120, -312, font(size=54), rgb=(120, 255, 150) if not alarm else (255, 220, 120))
    if on:
        c.drawCircle(220, -470, 190, radial((220, -470), 190, [(255, 60, 40, 150), (255, 60, 40, 0)]))
    shape(c, rrect(160, -510, 280, -440, 12), (255, 60, 50) if on else (110, 40, 40), w=6)      # master alarm
    if alarm:
        text(c, "ALARM", 220, -462, font(size=30), rgb=WHITE if on else (180, 160, 160))
    for i in range(6):                                                       # small status lights
        if alarm:
            k = (255, 70, 60) if on and i % 2 else (90, 220, 120)
        else:
            k = (90, 220, 120) if (i + int(t * 2)) % 4 else (250, 200, 60)
        c.drawCircle(-230 + i * 60, -200, 12, fill(k))
    for i in range(3):
        shape(c, rrect(-240 + i * 170, -150, -110 + i * 170, -40, 8), shade(body, 0.85), w=5)


def _crater(c, p, t):
    """A crater in the ground: a dark bowl with a bright raised rim (the Moon, or a shell hole)."""
    w = 420
    c.drawOval(skia.Rect.MakeLTRB(-w - 10, -76, w + 10, 76), fill((0, 0, 0), 40))
    c.drawOval(skia.Rect.MakeLTRB(-w + 20, -60, w - 20, 60), linear((0, -60), (0, 60), [(110, 110, 118), (150, 150, 158)]))
    rim = skia.Path()
    rim.addOval(skia.Rect.MakeLTRB(-w, -70, w, 70))
    c.drawPath(rim, stroke((206, 206, 212), 16))
    c.drawPath(rim, stroke(INK, 6))
    c.drawOval(skia.Rect.MakeLTRB(-w + 60, -50, w - 120, 40), fill((90, 90, 98), 150))


def _boulder(c, p, t):
    """A big rock (size via "scale"). Several around a crater make a boulder field."""
    k = colr(p, (150, 148, 150))
    r = random.Random(str(p.get("x", 0.5)) + str(p.get("seed", 0)))
    pts = [(math.cos(a) * 130 * r.uniform(0.75, 1.1), -70 + math.sin(a) * 80 * r.uniform(0.75, 1.15))
           for a in [i * math.tau / 9 for i in range(9)]]
    pts = [(x, min(y, 0)) for x, y in pts]
    shape(c, poly(pts), k, w=7)
    c.drawPath(poly([(-60, -120), (20, -138), (50, -100)]), fill(shade(k, 1.25)))
    line(c, -20, -60, 40, -40, shade(k, 0.7), 5)


def _telescope_big(c, p, t):
    line(c, -60, 0, 0, -200, INK, 10)
    line(c, 60, 0, 0, -200, INK, 10)
    c.save()
    c.translate(0, -220)
    c.rotate(-35)
    shape(c, rrect(-60, -34, 260, 34, 14), (180, 140, 70), w=6)
    c.restore()


def _stall(c, p, t):
    shape(c, rrect(-200, -160, 200, 0, 4), (150, 104, 64), w=6)
    for x in (-190, 170):
        line(c, x + 10, -160, x + 10, -380, INK, 10)
    k = colr(p, (200, 60, 60))
    for i in range(5):
        shape(c, rrect(-220 + i * 88, -420, -132 + i * 88, -360, 4), k if i % 2 == 0 else WHITE, w=4)


def _bicycle(c, p, t):
    k = colr(p, (60, 60, 70))
    for dx in (-110, 110):
        c.drawCircle(dx, -90, 86, stroke(INK, 9))
        for a in range(0, 180, 30):
            r_ = math.radians(a)
            line(c, dx - math.cos(r_) * 80, -90 - math.sin(r_) * 80, dx + math.cos(r_) * 80, -90 + math.sin(r_) * 80, (120, 120, 130), 2)
    for a, b in (((-110, -90), (0, -90)), ((0, -90), (-30, -200)), ((-30, -200), (90, -200)), ((90, -200), (110, -90)), ((0, -90), (90, -200)), ((-110, -90), (-30, -200))):
        line(c, a[0], a[1], b[0], b[1], INK, 12)
        line(c, a[0], a[1], b[0], b[1], k, 7)
    shape(c, rrect(-60, -226, 0, -206, 8), (110, 74, 44), w=4)
    line(c, 90, -200, 80, -250, INK, 7)
    line(c, 60, -250, 110, -250, INK, 8)


MUSLIN, SPRUCE = (238, 228, 200), (196, 156, 104)


def _wright_flyer(c, p, t):
    """The 1903 Wright Flyer from the side, nose to the right: two stacked wings, the elevator out in front,
    twin rudders behind, two pusher propellers, skids underneath and the pilot lying flat on the lower wing.
    Switches: lit (propellers spinning), pilot (cast id, drawn lying down), dolly (on its launch trolley), broken."""
    broken = bool(p.get("broken"))
    lit = bool(p.get("lit"))
    wire = (90, 80, 70)
    # skids and the outriggers that carry the elevator
    sk = skia.Path()
    sk.moveTo(-190, -12)
    sk.lineTo(250, -12)
    sk.quadTo(320, -14, 345, -150)
    c.drawPath(sk, stroke(INK, 15))
    c.drawPath(sk, stroke(SPRUCE, 8))
    if p.get("dolly"):
        shape(c, rrect(-40, -6, 90, 14, 6), (150, 110, 70), w=5)
        for wx in (-10, 60):
            shape(c, oval(wx, 18, 15, 15), (120, 120, 130), w=4)
    for a, b in (((150, -70), (330, -190)), ((150, -420), (330, -262)), ((150, -70), (330, -262)), ((150, -420), (330, -190))):
        line(c, a[0], a[1], b[0], b[1], wire, 3)
    # elevator (two small surfaces); it droops when broken
    for k, ey in enumerate((-190, -262)):
        c.save()
        c.translate(372, ey)
        c.rotate(24 if broken and k == 0 else (-4 + 2 * math.sin(t * 2.0) if lit else -2))
        shape(c, rrect(-48, -9, 52, 9, 8), MUSLIN, w=5)
        c.restore()
    # booms to the twin rudders at the back
    for a, b in (((-200, -70), (-345, -130)), ((-200, -420), (-345, -340)), ((-200, -70), (-345, -340)), ((-200, -420), (-345, -130))):
        line(c, a[0], a[1], b[0], b[1], wire, 3)
    for dx in (-12, 12):
        shape(c, rrect(-388 + dx, -350, -352 + dx, -120, 10), shade(MUSLIN, 0.93 if dx < 0 else 1.0), w=5)
    # propellers behind the wings (pusher)
    for k, (px, py) in enumerate(((-232, -250), (-246, -238))):
        if lit:
            c.drawOval(skia.Rect.MakeLTRB(px - 16, py - 132, px + 16, py + 132), fill((200, 190, 170), 70 + 30 * k))
            for j in range(3):
                ang = t * 40 + j * 2.1 + k
                line(c, px - 10, py + math.sin(ang) * 128, px + 10, py + math.sin(ang) * 128, INK, 4, 150)
        else:
            L = 126 * (0.35 + 0.65 * abs(math.cos(0.9 + k)))
            shape(c, rrect(px - 9, py - L, px + 9, py + L, 9), SPRUCE, w=5)
    # struts between the wings
    for sx in (-180, -90, 0, 90, 140):
        line(c, sx, -78, sx, -412, INK, 12)
        line(c, sx, -78, sx, -412, SPRUCE, 6)
    for a, b in ((-180, -90), (-90, 0), (0, 90)):
        line(c, a, -78, b, -412, wire, 2)
        line(c, b, -78, a, -412, wire, 2)
    # the two wings, seen a little from below so they read as broad fabric planes, with their ribs
    for wy in (-70, -420):
        w = skia.Path()
        w.moveTo(-210, wy - 4)
        w.quadTo(-30, wy - 34, 162, wy - 12)
        w.lineTo(150, wy + 22)
        w.quadTo(-30, wy + 4, -200, wy + 30)
        w.close()
        shape(c, w, MUSLIN, w=7)
        c.save()
        c.clipPath(w, True)
        c.drawRect(skia.Rect.MakeLTRB(-220, wy + 8, 170, wy + 40), fill(shade(MUSLIN, 0.86)))
        for rx in range(-185, 160, 34):
            line(c, rx, wy - 40, rx - 6, wy + 40, shade(MUSLIN, 0.75), 3)
        c.restore()
    if broken:                                                          # a snapped strut and a torn wing edge
        line(c, 90, -78, 70, -250, INK, 9)
        line(c, 90, -412, 110, -280, INK, 9)
    # engine on the lower wing
    shape(c, rrect(-70, -140, 10, -74, 8), (120, 124, 132), w=5)
    for k in range(3):
        line(c, -60 + k * 22, -140, -60 + k * 22, -160, INK, 6)
    if lit:
        c.drawCircle(-30, -170 - (t * 60) % 40, 10 + (t * 60) % 40 * 0.3, fill((150, 150, 150), 120))
    # the pilot, lying flat with his hips in the cradle
    who = p.get("pilot")
    if who:
        from .rigs import CAST
        r = CAST.get(who)
        coat = getattr(r, "color", (110, 110, 120))
        skin = getattr(r, "skin_rgb", (247, 240, 230))
        shape(c, rrect(-28, -92, 22, -76, 8), shade(coat, 0.6), w=5)                         # legs
        shape(c, oval(50, -98, 64, 24), coat, w=6)                                          # body
        line(c, 90, -104, 150, -86, INK, 12)                                                # arm to the elevator lever
        line(c, 90, -104, 150, -86, shade(coat, 0.95), 6)
        line(c, 150, -86, 150, -140, INK, 5)
        shape(c, oval(140, -124, 30, 30), skin, w=5)                                        # head, looking ahead
        c.drawOval(skia.Rect.MakeLTRB(150, -134, 157, -120), fill(INK))
        if getattr(r, "hat", "none") == "cap":
            shape(c, poly([(112, -136), (128, -158), (160, -152), (178, -140), (110, -136)]), (120, 124, 130), w=5)
        elif getattr(r, "hair", "") not in ("bald", "none"):
            c.drawPath(poly([(112, -132), (126, -154), (158, -152), (166, -142), (112, -132)]), fill(getattr(r, "hair_rgb", INK)))
        if getattr(r, "beard", "none") == "mustache":
            line(c, 152, -110, 168, -112, getattr(r, "hair_rgb", INK), 7)


def _rail(c, p, t):
    """The Wrights' 60-foot wooden launching rail, lying on the sand."""
    shape(c, rrect(-700, -20, 700, 0, 4), (170, 124, 80), w=5)
    line(c, -700, -18, 700, -18, (150, 154, 164), 5)
    for x in range(-640, 700, 160):
        line(c, x, -20, x, 0, shade((170, 124, 80), 0.7), 3)


def _box_camera(c, p, t):
    """A big wooden plate camera on a tripod (the kind used in 1903)."""
    for dx in (-90, 0, 90):
        line(c, 0, -250, dx, 0, INK, 11)
        line(c, 0, -250, dx, 0, (150, 110, 70), 5)
    shape(c, rrect(-70, -340, 40, -244, 6), (140, 96, 60), w=6)
    shape(c, poly([(40, -326), (96, -312), (96, -272), (40, -258)]), (60, 56, 60), w=5)        # bellows
    shape(c, rrect(92, -312, 120, -272, 4), (200, 170, 90), w=5)                               # brass lens
    c.drawCircle(120, -292, 9, fill((40, 50, 70)))
    if p.get("cloth", True):
        shape(c, poly([(-70, -330), (-110, -300), (-104, -200), (-70, -244)]), (40, 36, 44), w=5)


def _shed(c, p, t):
    k = colr(p, (176, 140, 98))
    shape(c, rrect(-300, -330, 300, 0, 4), k, w=7)
    for x in range(-260, 300, 70):
        line(c, x, -326, x, -4, shade(k, 0.82), 4)
    shape(c, poly([(-330, -320), (0, -430), (330, -320)]), shade(k, 0.7), w=7)
    shape(c, rrect(-60, -210, 60, 0, 4), shade(k, 0.6), w=6)


def _chest(c, p, t):
    """A wooden chest (tea chest, treasure chest). open: 0 shut .. 1 lid right back."""
    k = colr(p, (170, 120, 70))
    shape(c, rrect(-110, -120, 110, 0, 6), k, w=6)
    line(c, -110, -60, 110, -60, shade(k, 0.7), 5)
    o = float(p.get("open", 0))
    c.save()
    c.translate(-110, -120)
    c.rotate(-110 * o)
    shape(c, rrect(0, -34, 220, 0, 6), shade(k, 1.1), w=6)
    c.restore()
    if o > 0.3 and p.get("contents", "tea") == "tea":
        c.drawOval(skia.Rect.MakeLTRB(-96, -136, 96, -104), fill((90, 70, 40)))


def _dune(c, p, t):
    """A big sand hill (Kill Devil Hill)."""
    k = colr(p, (232, 204, 150))
    d = skia.Path()
    d.moveTo(-900, 0)
    d.cubicTo(-500, -40, -260, -520, 60, -540)
    d.cubicTo(380, -520, 560, -120, 900, 0)
    d.close()
    shape(c, d, k, w=7)
    line(c, -200, -360, 200, -380, shade(k, 0.88), 6)


def _car(c, p, t):
    """A small 1950 saloon (generic): about 1.45 m tall and 3.9 m long at the people's scale. Wheels turn with the
    distance driven; the body squats back when it pulls away and dips forward when it brakes; exhaust puffs when the
    engine runs. Drawn in two layers: the dark inside (behind the people sitting in it) and the bodywork in front."""
    k = colr(p, (40, 70, 60))
    kin = p.get("_kin") or {}
    layer = p.get("_layer", "back")
    pitch = clamp(-(kin.get("a", 0.0)) / 2600.0, -1, 1) * 2.2               # degrees: nose up under acceleration
    run = bool(p.get("lit")) or abs(kin.get("v", 0.0)) > 5
    c.save()
    c.translate(0, -60)
    c.rotate(-pitch)
    c.translate(0, 60)
    bob = math.sin(t * 31) * 1.6 if run else 0.0
    c.translate(0, bob)
    roof = skia.Path()
    roof.moveTo(-330, -175)
    roof.cubicTo(-310, -330, -240, -385, -60, -388)
    roof.cubicTo(110, -388, 190, -330, 250, -175)
    roof.close()
    if layer == "back":
        c.drawPath(roof, fill((30, 32, 40)))
        shape(c, rrect(-250, -300, -170, -150, 18), (90, 60, 50), w=4)      # seat backs
        shape(c, rrect(-20, -300, 60, -150, 18), (90, 60, 50), w=4)
        c.restore()
        return
    body = skia.Path()                                                      # bodywork with the side windows cut out
    body.setFillType(skia.PathFillType.kEvenOdd)
    body.moveTo(-500, -70)
    body.cubicTo(-505, -170, -440, -205, -330, -185)
    body.cubicTo(-310, -330, -240, -385, -60, -388)
    body.cubicTo(110, -388, 190, -330, 250, -185)
    body.cubicTo(380, -200, 500, -170, 505, -70)
    body.lineTo(505, -40)
    body.lineTo(-500, -40)
    body.close()
    w_ = skia.Path()                                                       # one long side window (thin pillar drawn after)
    w_.moveTo(-300, -185)
    w_.lineTo(-280, -330)
    w_.quadTo(-240, -366, -100, -368)
    w_.lineTo(170, -360)
    w_.quadTo(210, -300, 230, -185)
    w_.close()
    body.addPath(w_)
    c.drawPath(body, fill(k))
    c.save()
    c.clipPath(body, True)
    c.drawRect(skia.Rect.MakeLTRB(-520, -150, 520, -40), fill(shade(k, 0.82)))
    line(c, -500, -150, 505, -150, shade(k, 1.3), 6)
    c.restore()
    c.drawPath(body, stroke(INK, 8))
    line(c, -95, -366, -95, -185, INK, 9)                                   # slim pillar between the seats
    line(c, -95, -366, -95, -185, shade(k, 0.9), 4)
    line(c, -95, -185, -95, -60, INK, 5)                                    # door line and handle
    line(c, 190, -185, 190, -60, INK, 5)
    line(c, 120, -170, 160, -170, (210, 210, 216), 7)
    line(c, -440, -120, -440, -60, INK, 4)                                  # boot
    shape(c, rrect(-520, -78, -470, -48, 10), (200, 200, 206), w=5)         # bumpers
    shape(c, rrect(478, -78, 528, -48, 10), (200, 200, 206), w=5)
    shape(c, oval(470, -132, 22, 26), (250, 236, 170) if run else (220, 220, 200), w=5)   # headlamp
    if p.get("lights"):
        c.drawPath(poly([(480, -150), (900, -230), (900, -20), (480, -110)]), fill((255, 240, 170), 60))
    ang = (kin.get("dx", 0.0) / 60.0)                                       # wheels roll with the distance travelled
    for wx in (-300, 300):
        c.drawCircle(wx, -40, 64, fill(INK))
        c.drawCircle(wx, -40, 30, fill((170, 170, 176)))
        for j in range(4):
            a_ = ang + j * math.pi / 2
            line(c, wx, -40, wx + math.cos(a_) * 52, -40 + math.sin(a_) * 52, (90, 90, 96), 6)
        c.drawCircle(wx, -40, 64, stroke(INK, 6))
    c.restore()
    if run:                                                                 # exhaust puffs drift back from the tailpipe
        for j in range(4):
            ph = (t * 1.6 + j / 4) % 1.0
            v = kin.get("v", 0.0)
            c.drawCircle(-520 - ph * (80 + abs(v) * 0.18), -40 - ph * 40, 14 + ph * 30, fill((210, 210, 214), 150 * (1 - ph)))


def _coronation_chair(c, p, t):
    """The Coronation Chair (oak, c. 1300): tall gabled back, arms, and an open shelf under the seat where the stone sat."""
    k = colr(p, (150, 104, 60))
    d = shade(k, 0.7)
    back = poly([(-120, -280), (-120, -470), (0, -580), (120, -470), (120, -280)])
    shape(c, back, k, w=7)
    for x in (-60, 0, 60):
        line(c, x, -300, x, -460 + abs(x) * 0.4, d, 5)
    c.drawPath(poly([(-40, -490), (0, -540), (40, -490)]), fill((214, 170, 70)))
    for x in (-150, 150):                                                    # posts with little pinnacles
        shape(c, rrect(x - 16, -470, x + 16, 0, 5), k, w=6)
        shape(c, poly([(x - 18, -470), (x, -520), (x + 18, -470)]), k, w=5)
    shape(c, rrect(-170, -300, 170, -260, 6), k, w=6)                        # seat
    shape(c, rrect(-160, -200, 160, -180, 4), d, w=5)                        # shelf rail above the stone
    shape(c, rrect(-170, -20, 170, 0, 4), d, w=5)                            # base
    for x in (-110, 110):                                                    # lion feet
        shape(c, oval(x, 8, 40, 20), (214, 170, 70), w=5)
    c.drawRect(skia.Rect.MakeLTRB(-150, -180, 150, -20), fill((50, 34, 26), 140))   # the dark space under the seat


def _altar(c, p, t):
    k = colr(p, (176, 166, 150))
    shape(c, rrect(-160, -150, 160, 0, 6), k, w=7)
    shape(c, rrect(-180, -170, 180, -140, 6), shade(k, 1.1), w=6)
    for x in (-110, 0, 110):
        line(c, x, -130, x, -10, shade(k, 0.8), 5)


# ================================================================ working machines and workshop sets (2026-11-30)
OAK = (132, 90, 54)


def _grain(c, x0, y0, x1, y1, k, seed=0, n=3):
    """A few wood-grain strokes inside a beam, so big wooden machines read as wood at close range."""
    r = random.Random(seed)
    vertical = (y1 - y0) > (x1 - x0)
    for i in range(n):
        f = (i + 0.5 + r.uniform(-0.2, 0.2)) / n
        if vertical:
            x = x0 + (x1 - x0) * f
            line(c, x, y0 + 10, x + r.uniform(-4, 4), y1 - 10, shade(k, 0.82), 3, 160)
        else:
            y = y0 + (y1 - y0) * f
            line(c, x0 + 10, y, x1 - 10, y + r.uniform(-3, 3), shade(k, 0.82), 3, 160)


def _beam(c, x0, y0, x1, y1, k=OAK, seed=0, r=5):
    shape(c, rrect(x0, y0, x1, y1, r), k, w=7)
    c.drawRect(skia.Rect.MakeLTRB(x0 + 4, y0 + 4, x0 + max(8, (x1 - x0) * 0.18), y1 - 4), fill(shade(k, 1.18), 120))   # lit edge
    _grain(c, x0, y0, x1, y1, k, seed)


def _printing_press(c, p, t):
    """Gutenberg's wooden screw press, built so it can be WORKED (machines.py): controls pull (the bar turns the screw,
    the platen comes down), bed (0 = the carriage with the type slid out to the left, 1 = under the platen), ink (the
    type is inked: black and glossy), printed (the printed page shows on the sheet), paper (a sheet lies on the type)."""
    from .machines import BAR_Y, bar_end
    pull = clamp(float(p.get("pull", 0.0)))
    bed = clamp(float(p.get("bed", 1.0)))
    ink = clamp(float(p.get("ink", 0.0)))
    printed = clamp(float(p.get("printed", 0.0)))
    k = colr(p, OAK)
    d = shade(k, 0.72)
    drop = 34 * pull                                                         # how far the platen comes down
    # far side: rails of the carriage track and a table leg out front
    shape(c, rrect(-600, -150, 250, -128, 4), d, w=6)
    _beam(c, -574, -150, -540, 0, d, 11)
    # the two big uprights (cheeks) with feet
    for i, (x0, x1) in enumerate(((-250, -196), (196, 250))):
        _beam(c, x0, -640, x1, 0, k, 3 + i)
        shape(c, rrect(x0 - 26, -34, x1 + 26, 0, 6), d, w=6)
    _beam(c, -290, -680, 290, -612, k, 7)                                     # the head
    _beam(c, -290, -470, 290, -440, d, 8)                                     # the shelf the screw passes through
    for x in (-270, 270):                                                     # wooden pegs
        c.drawCircle(x, -646, 9, fill(shade(k, 0.55)))
    # the screw: threads scroll as the bar turns it
    sx0, sx1 = -24, 24
    sy0, sy1 = -612, BAR_Y - 22 + drop * 0.6
    shape(c, rrect(sx0, sy0, sx1, sy1, 8), (176, 146, 96), w=6)
    c.save()
    c.clipRect(skia.Rect.MakeLTRB(sx0 + 3, sy0, sx1 - 3, sy1))
    ph = (pull * 3.2) % 1.0
    yy = sy0 - 40 + ph * 26
    while yy < sy1 + 30:
        line(c, sx0, yy + 12, sx1, yy, (110, 84, 50), 5)
        yy += 26
    c.restore()
    # the sleeve (hose) the bar is fixed into, and the platen hanging under it
    hy = BAR_Y + drop * 0.6
    for x in (-110, 110):
        line(c, x * 0.4, hy + 30, x, -214 + drop, (80, 80, 88), 5)
    shape(c, rrect(-46, hy - 26, 46, hy + 30, 8), shade(k, 0.9), w=6)
    shape(c, rrect(-150, -216 + drop, 150, -186 + drop, 5), (150, 150, 160), w=6)   # platen (iron-faced)
    line(c, -138, -210 + drop, 138, -210 + drop, (200, 200, 210), 3)
    # the carriage (coffin) with the forme of type, sliding on the rails
    cx = -(1 - bed) * 340
    shape(c, rrect(cx - 170, -150, cx + 170, -124, 5), shade(k, 0.85), w=6)
    tcol = mix((150, 150, 160), (24, 24, 30), ink)
    shape(c, rrect(cx - 140, -168, cx + 140, -148, 3), tcol, w=5)
    for i in range(14):                                                       # the rows of little metal letters
        x = cx - 132 + i * 19
        line(c, x, -166, x, -150, mix((120, 120, 130), (60, 60, 70), ink), 2)
    if ink > 0.5:                                                             # wet ink shine
        line(c, cx - 120, -164, cx - 40, -164, (230, 230, 240), 3, 150 * (ink - 0.5) * 2)
    if p.get("paper") or printed > 0:
        shape(c, rrect(cx - 128, -186, cx + 128, -168, 2), (250, 246, 232), w=4)
        if printed > 0:
            for i in range(9):
                line(c, cx - 112 + i * 25, -177, cx - 96 + i * 25, -177, (40, 36, 36), 3, 255 * printed)
    # the bar: turns round the screw, its end swings toward the viewer
    bx, by, near = bar_end(pull)
    by += drop * 0.6
    wbar = 14 + 6 * near
    line(c, 30, hy, bx, by, INK, wbar + 10)
    line(c, 30, hy, bx, by, (70, 48, 30), wbar)
    shape(c, oval(bx, by, 18 + 10 * near, 18 + 10 * near), (96, 64, 38), w=6)
    # ink balls hanging on the left cheek
    for j, x in enumerate((-310, -264)):
        line(c, x, -580, x, -520, (80, 60, 40), 4)
        shape(c, oval(x, -506 + j * 6, 22, 17), (60, 50, 46), w=5)


def _type_line(c, p, t):
    """Close-up of set type on a bench (2026-11-30): a row of metal letters (sorts), each letter cast BACKWARDS so it prints
    the right way round. "text" = the letters (default IN PRINCIPIO), control "ink" 0-1 blackens the faces."""
    ink = clamp(float(p.get("ink", 0.0)))
    k = colr(p, OAK)
    _beam(c, -360, -300, 360, -270, k, 51)                                    # the bench
    for x in (-330, 300):
        _beam(c, x, -270, x + 30, 0, shade(k, 0.72), 52)
    word = str(p.get("text", "IN PRINCIPIO")).upper()[:14]
    n = len(word)
    bw = min(60.0, 660.0 / max(1, n))
    x0 = -bw * n / 2
    f = font("lilita", bw * 1.35)                                             # big faces: they must read on a phone
    for i, ch in enumerate(word):
        x = x0 + i * bw
        if ch == " ":
            shape(c, rrect(x + 2, -330, x + bw - 2, -300, 3), (120, 120, 130), w=4)     # a low spacer
            continue
        shape(c, rrect(x + 2, -372, x + bw - 2, -300, 4), (150, 150, 162), w=5)         # the metal body
        line(c, x + 8, -366, x + 8, -306, (200, 200, 210), 3)
        c.save()                                                                         # the raised face, mirrored
        c.translate(x + bw / 2, -380)
        c.scale(-1, 1)
        text(c, ch, 0, 0, f, mix((206, 206, 216), (24, 24, 30), ink), INK, 5)
        c.restore()
    if ink > 0.6:
        line(c, x0 + 6, -420, x0 + bw * n * 0.6, -420, (240, 240, 250), 3, 200 * (ink - 0.6) / 0.4)




def press_page(c, x, y, w, h, u=1.0, a=255):
    """A printed Gutenberg-style page: two columns of black text and a red initial (u = how much is printed)."""
    shape(c, rrect(x - w / 2, y - h / 2, x + w / 2, y + h / 2, 4), (250, 244, 226), outline=(120, 100, 80), w=4, a=a)
    if u <= 0:
        return
    r = random.Random(42)
    col_w = (w - w * 0.22) / 2
    for ci in range(2):
        x0 = x - w / 2 + w * 0.08 + ci * (col_w + w * 0.06)
        yy = y - h / 2 + h * 0.1
        while yy < y + h / 2 - h * 0.08:
            ww = col_w * (0.75 + 0.25 * r.random())
            line(c, x0, yy, x0 + ww, yy, (34, 30, 30), max(2.0, h * 0.012), a * u)
            yy += h * 0.035
    c.drawRect(skia.Rect.MakeXYWH(x - w / 2 + w * 0.08, y - h / 2 + h * 0.07, w * 0.09, w * 0.09), fill((190, 40, 40), a * u))


def _type_case(c, p, t):
    """A slanted wooden case of metal letters (sorts) on legs: many little compartments, some with letters in them."""
    k = colr(p, OAK)
    d = shade(k, 0.72)
    for x in (-180, 160):
        _beam(c, x, -300, x + 22, 0, d, 21)
    top = poly([(-230, -300), (230, -300), (230, -430), (-230, -470)])
    shape(c, top, k, w=7)
    c.save()
    c.clipPath(top, True)
    for i in range(1, 12):
        x = -230 + i * 460 / 12
        line(c, x, -480, x, -300, d, 4)
    for j in range(1, 5):
        y0 = -300 - j * 34
        line(c, -230, y0 - 8, 230, y0 + 2, d, 4)
    r = random.Random(5)
    for i in range(12):
        for j in range(4):
            x = -230 + (i + 0.5) * 460 / 12
            y = -317 - j * 34 - (230 - x) / 460 * 6
            for _ in range(r.randint(1, 3)):
                c.drawRect(skia.Rect.MakeXYWH(x - 9 + r.uniform(-4, 4), y - 5 + r.uniform(-3, 3), 7, 9), fill((150, 150, 160)))
    c.restore()
    c.drawPath(top, stroke(INK, 7))


def _scribe_desk(c, p, t):
    """A monk's sloped writing desk with a big open book, an ink horn and a candle. "written" (0-1) fills the right page."""
    k = colr(p, OAK)
    d = shade(k, 0.72)
    c.save()
    c.scale(DESK_K, DESK_K)                                                   # chest height of a big-headed cartoon scribe
    for x in (-150, 130):
        _beam(c, x, -300, x + 20, 0, d, 31)
    shape(c, poly([(-190, -300), (190, -300), (170, -380), (-170, -420)]), k, w=7)
    pages = [poly([(-150, -322), (0, -318), (0, -398), (-140, -408)]), poly([(0, -318), (150, -322), (140, -392), (0, -398)])]
    for pg in pages:
        shape(c, pg, (248, 240, 214), w=5)
    for i in range(8):
        y = -394 + i * 9
        line(c, -132, y, -14, y + 2, (60, 50, 50), 3, 200)
    w_ = clamp(float(p.get("written", 0.0)))
    n = int(8 * w_)
    for i in range(min(8, n + 1)):
        y = -389 + i * 8.5
        part = 1.0 if i < n else (8 * w_ - n)
        if part > 0.02:
            line(c, 14, y, 14 + 114 * part, y - 1, (60, 50, 50), 3, 220)
    c.drawRect(skia.Rect.MakeXYWH(-130, -404, 16, 16), fill((190, 40, 40)))
    shape(c, poly([(160, -386), (176, -386), (186, -430), (150, -430)]), (60, 40, 30), w=4)   # ink horn
    shape(c, rrect(-200, -470, -180, -410, 4), (240, 230, 200), w=4)                           # candle
    fl = 1 + 0.08 * math.sin(t * 13)
    c.drawCircle(-190, -486, 60, radial((-190, -486), 60, [(255, 220, 130, 110), (255, 220, 130, 0)]))
    shape(c, oval(-190, -484, 7 * fl, 15 * fl), (255, 210, 90), outline=None)
    c.restore()


DESK_K = 0.48


def _lever(c, p, t):
    """A floor lever in a wooden block; "pull" 0-1 swings it from back to front."""
    from .machines import handle
    _beam(c, -80, -70, 80, 0, colr(p, OAK), 41)
    hx, hy = handle("lever", p)
    line(c, 0, -60, hx, hy, INK, 22)
    line(c, 0, -60, hx, hy, (120, 120, 130), 12)
    shape(c, oval(hx, hy, 20, 20), (190, 50, 50), w=6)
    c.drawCircle(0, -60, 14, fill(INK))


def _timber_walls(c, plaster=(226, 212, 180)):
    """Half-timbered workshop walls: plaster panels between dark oak posts, rails and braces."""
    seam = FLOOR_Y - INDOOR_DEPTH
    c.drawRect(skia.Rect.MakeLTRB(0, 0, WORLD_W, seam), linear((0, 0), (0, seam), [shade(plaster, 0.72), plaster]))
    r = random.Random(3)
    for _ in range(90):                                                       # patches in the plaster
        x, y = r.uniform(0, WORLD_W), r.uniform(0, seam)
        c.drawPath(oval(x, y, r.uniform(20, 60), r.uniform(8, 20)), fill(shade(plaster, 0.92), 90))
    beam = (88, 58, 38)
    for x in range(0, WORLD_W + 400, 400):
        shape(c, poly([(x + 26, seam - 40), (x + 56, seam - 40), (x + 374, 580), (x + 374, 540)]), beam, w=6)
        c.drawRect(skia.Rect.MakeLTRB(x - 26, 0, x + 26, seam), fill(beam))
        c.drawRect(skia.Rect.MakeLTRB(x - 26, 0, x - 14, seam), fill(shade(beam, 1.25)))
        line(c, x - 26, 0, x - 26, seam, INK, 6)
        line(c, x + 26, 0, x + 26, seam, INK, 6)
    for y in (150, 560):
        c.drawRect(skia.Rect.MakeLTRB(0, y - 22, WORLD_W, y + 22), fill(beam))
        line(c, 0, y - 22, WORLD_W, y - 22, INK, 6)
        line(c, 0, y + 22, WORLD_W, y + 22, INK, 6)


def _window_light(c, wx, wy, ww, wh, arch=False, light=(255, 236, 180)):
    """A small leaded window with daylight pouring in a shaft onto the floor (the main light of the room)."""
    beam = poly([(wx, wy + wh * 0.2), (wx + ww, wy + wh * 0.2), (wx + ww + 420, FLOOR_Y + 80), (wx + 140, FLOOR_Y + 80)])
    c.drawPath(beam, linear((wx, wy), (wx + 300, FLOOR_Y), [(*light, 64), (*light, 14)]))
    c.drawPath(oval(wx + ww / 2 + 300, FLOOR_Y + 40, 330, 70), fill(light, 40))
    if arch:
        win = poly([(wx, wy + wh)] + [(wx + ww / 2 - ww / 2 * math.cos(i * math.pi / 12), wy + ww / 2 - ww / 2 * math.sin(i * math.pi / 12))
                                      for i in range(13)] + [(wx + ww, wy + wh)])
    else:
        win = rrect(wx, wy, wx + ww, wy + wh, 6)
    c.drawPath(win, linear((0, wy), (0, wy + wh), [(214, 234, 246), (170, 200, 230)]))
    c.save()
    c.clipPath(win, True)
    for i in range(-10, 20):
        line(c, wx + i * 46, wy, wx + i * 46 + wh, wy + wh, (90, 90, 100), 3)
        line(c, wx + i * 46, wy + wh, wx + i * 46 + wh, wy, (90, 90, 100), 3)
    c.restore()
    c.drawPath(win, stroke(INK, 9))
    shape(c, rrect(wx - 20, wy + wh, wx + ww + 20, wy + wh + 24, 4), (120, 90, 60), w=6)


def _print_shop_walls(c, spec, k):
    _timber_walls(c)
    seam = FLOOR_Y - INDOOR_DEPTH
    for wx in (470, 1670):
        _window_light(c, wx, 250, 220, 240)
    for x0 in (60, 860, 1460):                                                # drying lines with fresh sheets pegged up
        line(c, x0, 650, x0 + 560, 668, (60, 50, 40), 4)
        for i in range(4):
            c.save()
            c.translate(x0 + 60 + i * 130, 656 + i * 4)
            c.rotate(-3 + 2 * (i % 2))
            press_page(c, 0, 76, 100, 140)
            c.restore()
    for x0 in (1060,):                                                        # a shelf of paper stacks
        shape(c, rrect(x0, seam - 330, x0 + 300, seam - 310, 4), (110, 76, 48), w=6)
        for j in range(5):
            shape(c, rrect(x0 + 20 + j * 56, seam - 350 - j % 2 * 14, x0 + 66 + j * 56, seam - 330, 2), (244, 236, 214), w=4)


def _scriptorium_walls(c, spec, k):
    seam = FLOOR_Y - INDOOR_DEPTH
    stone = (168, 158, 140)
    c.drawRect(skia.Rect.MakeLTRB(0, 0, WORLD_W, seam), fill(shade(stone, 0.6)))
    r = random.Random(9)
    for row, y in enumerate(range(0, seam, 90)):
        off = 0 if row % 2 else -80
        for x in range(off, WORLD_W, 160):
            c.drawPath(rrect(x + 4, y + 4, x + 156, y + 86, 10), fill(shade(stone, r.uniform(0.72, 0.95) * (0.75 + 0.25 * y / seam))))
            c.drawPath(rrect(x + 4, y + 4, x + 156, y + 86, 10), stroke(shade(stone, 0.5), 3))
    for wx in (520, 1720):
        _window_light(c, wx, 300, 180, 330, arch=True, light=(255, 226, 170))
    x = 1080                                                                  # a niche of books
    shape(c, rrect(x, seam - 520, x + 260, seam - 220, 16), shade(stone, 0.4), w=7)
    for j in range(6):
        shape(c, rrect(x + 22 + j * 38, seam - 470 + j % 2 * 12, x + 54 + j * 38, seam - 240, 3),
              [(120, 40, 40), (60, 80, 120), (110, 80, 40)][j % 3], w=4)


# ---------------------------------------------------------------- the Leaning Tower of Pisa (2026-11-30 pilot)
PISA_W = 96               # half-width of the tower drum (prop units)
PISA_STOREY = [96, 66, 66, 66, 66, 66, 66, 62]   # ground floor, six arcaded galleries, bell chamber
PISA_DRAW_K = 1.6         # the drawn lean is 1.6x the real one so 4-5.5 degrees read at phone size (noted in the script)


def pisa_storey_angles(p: dict) -> list[float]:
    """Drawn angle (degrees, + = leaning right/south) of each storey for the controls in p.
    "lean" is the real tilt in tens of degrees (0.55 = 5.5 degrees); "bend" 0-1 is the builders' correction: from the
    4th storey up each floor is set back towards upright, so the tower curves like a banana."""
    lean = float(p.get("lean", 0.0)) * 10 * PISA_DRAW_K
    bend = clamp(float(p.get("bend", 0.0)))
    return [lean - bend * 0.11 * lean * max(0, i - 2) for i in range(len(PISA_STOREY))]


def pisa_top(p: dict) -> tuple[float, float]:
    """Top of what is built, in the prop's own units (for cameras and tests)."""
    built = clamp(float(p.get("floors", 1.0))) * len(PISA_STOREY)
    angs = pisa_storey_angles(p)
    x, y = 0.0, 0.0
    for i, h in enumerate(PISA_STOREY):
        part = clamp(built - i)
        if part <= 0:
            break
        a = math.radians(angs[i])
        x += math.sin(a) * h * part
        y -= math.cos(a) * h * part
    a0 = math.radians(angs[0])                                               # the turn happens about the south foot
    return x + PISA_W * (1 - math.cos(a0)), y - PISA_W * math.sin(a0)


def _pisa_tower(c, p, t):
    """The Leaning Tower of Pisa. Controls (machines.CONTROLS): floors 0-1 (how much is built; a fractional storey shows
    courses going up; 1 = finished with its bell chamber), lean (real tilt / 10: 0.55 = 5.5 degrees), bend 0-1 (upper
    floors set back: the curve), weights 0-1 (lead ingots on the north foot), dug 0-1 (soil drawn out under the north side).
    Flags: "soil": true = cut-away of the soft ground and the shallow foundation, "scaffold": true, "cables": true."""
    marble, shadow = (238, 232, 216), (204, 196, 176)
    built = clamp(float(p.get("floors", 1.0))) * len(PISA_STOREY)
    angs = pisa_storey_angles(p)
    dug = clamp(float(p.get("dug", 0.0)))
    if p.get("soil"):                                                         # cut-away of the ground under the tower
        c.drawRect(skia.Rect.MakeLTRB(-430, 0, 430, 330), linear((0, 0), (0, 330), [(150, 112, 74), (112, 100, 94)]))
        for k, yy in enumerate((70, 140, 210, 280)):
            pth = skia.Path()
            pth.moveTo(-430, yy)
            for xx in range(-430, 440, 40):
                pth.lineTo(xx, yy + 7 * math.sin(xx / 47 + k))
            c.drawPath(pth, stroke((84, 74, 70), 4, 150))
        r = random.Random(11)
        for _ in range(60):
            c.drawCircle(r.uniform(-410, 410), r.uniform(20, 320), r.uniform(2, 5), fill((96, 80, 64), 160))
        sink = 30 * float(p.get("lean", 0.0))                                 # the south side has sunk deeper
        shape(c, poly([(-PISA_W - 24, 0), (PISA_W + 24, 0), (PISA_W + 24, 40 + sink), (-PISA_W - 24, 40 - sink * 0.4)]),
              (176, 170, 156), w=6)                                           # the shallow foundation (about 3 m)
        if dug > 0:                                                           # the soil taken out under the high side
            for j in range(int(1 + dug * 6)):
                c.drawPath(oval(-PISA_W - 6 + j * 16, 66 + (j % 2) * 10, 20, 11), fill((50, 36, 28)))
            line(c, -430, 26, -PISA_W - 6, 70, INK, 20)                        # the extraction tube, from the side
            line(c, -430, 26, -PISA_W - 6, 70, (150, 152, 160), 12)
        c.drawRect(skia.Rect.MakeLTRB(-430, 0, 430, 330), stroke(INK, 7))
    c.save()
    c.translate(PISA_W, 0)                                                    # the whole tower turns on its sunk (south) foot
    c.rotate(angs[0])
    c.translate(-PISA_W, 0)
    c.drawOval(skia.Rect.MakeLTRB(-PISA_W - 40, -14, PISA_W + 40, 18), fill(INK, 60))
    bx, by = 0.0, 0.0
    tops = 0.0
    for i, h in enumerate(PISA_STOREY):
        part = clamp(built - i)
        if part <= 0:
            break
        rel = angs[i] - angs[0]
        hh = h * part
        wid = PISA_W * (0.78 if i == 7 else 1.0)
        c.save()
        c.translate(bx, by)
        c.rotate(rel)
        shape(c, rrect(-wid, -hh, wid, 0, 3), marble, w=6)
        c.drawRect(skia.Rect.MakeLTRB(wid * 0.42, -hh + 3, wid - 3, -3), fill(shadow, 150))    # round drum: shaded side
        if part >= 0.99:
            n = 4 if i in (0, 7) else 5
            for j in range(n):                                                # arches
                ax = -wid + (j + 0.5) * 2 * wid / n
                aw = wid / n * 0.6
                top = -h + 16
                arch = skia.Path()
                arch.moveTo(ax - aw, -8)
                arch.lineTo(ax - aw, top + aw)
                arch.arcTo(skia.Rect.MakeLTRB(ax - aw, top, ax + aw, top + 2 * aw), 180, 180, False)
                arch.lineTo(ax + aw, -8)
                arch.close()
                c.drawPath(arch, fill((206, 198, 180) if i == 0 else (108, 100, 94)))
                c.drawPath(arch, stroke(INK, 3))
            shape(c, rrect(-wid - 9, -h - 5, wid + 9, -h + 5, 2), (226, 220, 204), w=5)          # gallery floor / cornice
            if i == 7:
                shape(c, oval(0, -h - 10, wid * 0.72, 16), (214, 206, 190), w=5)
        else:                                                                 # courses still going up
            for k_ in range(int(hh // 14)):
                line(c, -wid + 6, -k_ * 14 - 7, wid - 6, -k_ * 14 - 7, shadow, 2)
            shape(c, rrect(-wid * 0.4, -hh - 14, -wid * 0.1, -hh, 2), (230, 224, 210), w=3)   # a block being set
        c.restore()
        a = math.radians(rel)
        bx += math.sin(a) * hh
        by -= math.cos(a) * hh
        tops = -by
    if p.get("scaffold"):
        for xx in (-PISA_W - 36, PISA_W + 36):
            line(c, xx, 0, xx, -tops - 50, (150, 110, 70), 9)
        for yy in range(-60, -int(tops) - 40, -66):
            line(c, -PISA_W - 46, yy, PISA_W + 46, yy, (150, 110, 70), 7)
    if p.get("cables"):
        shape(c, rrect(-PISA_W - 8, -250, PISA_W + 8, -232, 4), (90, 92, 100), w=4)
    c.restore()
    if p.get("cables"):                                                       # steel cables to anchors on the north side
        line(c, -PISA_W + 20, -250, -PISA_W - 330, 0, (60, 60, 66), 5)
        line(c, -PISA_W + 60, -250, -PISA_W - 250, 0, (60, 60, 66), 4)
    w8 = clamp(float(p.get("weights", 0.0)))
    for j in range(int(round(w8 * 8))):                                       # lead ingots on the north (left) foot
        row, col = divmod(j, 4)
        x0 = -PISA_W - 160 + col * 36
        shape(c, rrect(x0, -24 - row * 24, x0 + 34, -2 - row * 24, 3), (112, 116, 128), w=4)


PROP_DRAW = {"pisa_tower": _pisa_tower, "type_line": _type_line, "type_case": _type_case, "scribe_desk": _scribe_desk, "lever": _lever, "control_panel": _control_panel, "crater": _crater, "boulder": _boulder, "car": _car, "coronation_chair": _coronation_chair, "altar": _altar, "wright_flyer": _wright_flyer, "rail": _rail, "box_camera": _box_camera, "shed": _shed, "chest": _chest, "dune": _dune,
             "bicycle": _bicycle, "castle": _castle, "house_old": _house_old, "house": _house, "cottage": _cottage, "tent": _tent, "pyramid": _pyramid,
             "temple": _temple, "tree": _tree, "pine": _pine, "palm": _palm, "factory": _factory, "wall": _wall, "tower": _tower,
             "cannon": _cannon, "wagon": _wagon, "statue": _statue, "rocket": _rocket, "plane": _plane, "train": _train,
             "lighthouse": _lighthouse, "windmill": _windmill, "bridge": _bridge, "oven": _oven, "bed": _bed, "table": _table,
             "throne": _throne, "desk": _desk, "bookshelf": _bookshelf, "barrel": _barrel, "column": _column, "window": _window,
             "banner": _banner, "ruins": _ruins, "cathedral": _cathedral, "church": _church, "ship": _ship, "crowd": _crowd,
             "campfire": _campfire, "fire": _fire, "flag": _flag, "well": _well, "fence": _fence, "gunpowder": _gunpowder,
             "door": _door, "lamp": _lamp, "printing_press": _printing_press, "boat": _boat, "moon_lander": _moon_lander,
             "telescope_big": _telescope_big, "stall": _stall, "sign": _sign, "podium": _podium, "chair": _chair}


def front_props(c, spec, t, ctx, over: bool = False):
    """The front layer of props people can sit inside (a car's bodywork over its driver); with over=True the props marked
    "front": true, drawn over everyone (a desk or counter someone stands behind, 2026-11-30)."""
    if spec.get("type") not in ("outdoor", "indoor"):
        return
    indoor = spec.get("type") == "indoor"
    moving = (ctx or {}).get("props") or {}
    for p in spec.get("props") or []:
        if (bool(p.get("front")) != over) or (not over and p["kind"] not in FRONT_LAYER):
            continue
        x, y, s_, fade = prop_pos(p, indoor)
        sw = SHADOW_W.get(p["kind"])
        if p.get("front") and sw:
            c.drawOval(skia.Rect.MakeXYWH(x - sw * s_ * 1.08, y - 16 * s_, sw * s_ * 2.16, 38 * s_), fill(INK, 78))
        y -= float(p.get("air", 0))
        rot = 0.0
        st = moving.get(p.get("id")) if p.get("id") else None
        if st is not None:
            x, y, rot = st["x"], prop_pos(p, indoor)[1] - st["air"], st["rot"]
            if st.get("set"):
                p = {**p, **st["set"]}
        p = {**p, "_kin": ((ctx or {}).get("kin") or {}).get(p.get("id"), {}), "_layer": "front"}
        c.save()
        c.translate(x, y)
        if rot:
            c.rotate(rot * (-1 if p.get("flip") else 1))
        c.scale(s_ * (-1 if p.get("flip") else 1), s_)
        PROP_DRAW[p["kind"]](c, p, t)
        c.restore()


# ================================================================ effects that happen at a moment
def _effect(c, t, e):
    t0, kind, x = e[0], e[1], e[2]
    u = t - t0
    if kind in ("gust", "ash", "sand"):
        _weather_burst(c, u, kind, x)
        return
    if u < 0 or u > 2.2:
        return
    y = FLOOR_Y - 300
    if kind == "explosion":
        k = ease_out(clamp(u / 0.4))
        a = 255 * (1 - clamp((u - 0.3) / 1.2))
        c.drawCircle(x, y, 60 + 360 * k, fill((255, 200, 80), a * 0.7))
        c.drawCircle(x, y, 40 + 240 * k, fill((255, 120, 40), a))
        for i in range(10):
            ang = i * 0.63
            c.drawCircle(x + math.cos(ang) * 500 * k, y + math.sin(ang) * 400 * k - 200 * u * u, 18, fill((90, 70, 60), a))
        for i in range(6):
            c.drawCircle(x + math.sin(i * 2) * 200, y - 200 - u * 300, 100 + u * 140, fill((110, 100, 100), 180 * clamp(1 - u / 2.2)))
    elif kind == "fireworks":
        for j, (dx, dy, k) in enumerate(((-300, -900, (255, 90, 90)), (250, -1100, (120, 200, 255)), (0, -700, (255, 230, 100)))):
            v = u - j * 0.35
            if 0 < v < 1.4:
                r = 260 * ease_out(clamp(v / 0.6))
                for i in range(14):
                    ang = i * math.tau / 14
                    c.drawCircle(x + dx + math.cos(ang) * r, FLOOR_Y + dy + math.sin(ang) * r + v * v * 60, 10, fill(k, 255 * (1 - v / 1.4)))
    elif kind == "smoke_puff" or kind == "dust":
        k = (120, 110, 110) if kind == "smoke_puff" else (200, 180, 140)
        for i in range(7):
            c.drawCircle(x + math.sin(i * 1.9) * 160 * (0.4 + u), FLOOR_Y - 60 - u * 120 - i * 20, 70 + u * 90,
                         fill(k, 200 * clamp(1 - u / 2.0)))
    elif kind == "splash":
        for i in range(12):
            ang = math.radians(200 + i * 12)
            c.drawCircle(x + math.cos(ang) * 300 * u, FLOOR_Y - 50 + math.sin(ang) * 400 * u + 500 * u * u, 16, fill((140, 200, 250), 255 * clamp(1 - u)))
    elif kind == "sparkle":
        for i in range(10):
            ang = i * 0.63
            r = 160 + 160 * u
            c.drawCircle(x + math.cos(ang) * r, y + math.sin(ang) * r, 10 * (1 - u / 2.2), fill((255, 240, 150)))


def _weather_burst(c, u, kind, x):
    """gust: a hard blast of wind with blown sand (2 s). ash: grey flakes falling (4 s). sand: a spray kicked up at x."""
    if kind == "gust":
        if not 0 <= u < 2.0:
            return
        a = 255 * min(1.0, u / 0.15, (2.0 - u) / 0.4)
        r = random.Random(7)
        for i in range(26):
            y = r.uniform(FLOOR_Y - 1100, FLOOR_Y + 60)
            x0 = (r.uniform(-400, WORLD_W) + u * 2600) % (WORLD_W + 800) - 400
            ln = r.uniform(160, 380)
            line(c, x0, y, x0 + ln, y - ln * 0.05, WHITE, r.uniform(4, 8), a * 0.55)
        for i in range(60):
            y = FLOOR_Y - r.uniform(0, 260) * min(1.0, u * 2)
            x0 = (r.uniform(-200, WORLD_W) + u * 1500 * r.uniform(0.6, 1.2)) % (WORLD_W + 400) - 200
            c.drawCircle(x0, y, r.uniform(4, 9), fill((214, 186, 130), a * 0.8))
    elif kind == "ash":
        if not 0 <= u < 4.0:
            return
        a = 255 * min(1.0, u / 0.5, (4.0 - u) / 0.6)
        r = random.Random(11)
        for i in range(90):
            x0, y0 = r.uniform(0, WORLD_W), r.uniform(-400, WORLD_H)
            y = (y0 + u * 260) % WORLD_H
            c.drawCircle(x0 + math.sin(u * 2 + i) * 30, y, r.uniform(4, 10), fill((120, 116, 118), a * 0.85))
    elif kind == "sand":
        if not 0 <= u < 1.2:
            return
        r = random.Random(5)
        for i in range(30):
            ang = math.radians(r.uniform(200, 340))
            sp = r.uniform(300, 700)
            px = x + math.cos(ang) * sp * u
            py = FLOOR_Y - 60 + math.sin(ang) * sp * u + 900 * u * u
            c.drawCircle(px, py, r.uniform(5, 10), fill((214, 186, 130), 255 * (1 - u / 1.2)))


CONFETTI = [(255, 82, 82), (255, 206, 60), (64, 196, 255), (120, 220, 110), (240, 110, 220), (255, 255, 255)]


def _confetti(c, u, W, H):
    """A shower of paper bits over the whole picture (2.8 s): some already falling at the first frame, fluttering as
    they turn edge-on, gone at the bottom."""
    rnd = random.Random(7)
    fade_ = clamp((2.8 - u) / 0.6) * clamp(u / 0.08)
    for i in range(130):
        x = rnd.uniform(-0.02, 1.02) * W
        y0 = rnd.uniform(-0.7, 0.25) * H
        speed = rnd.uniform(0.42, 0.75) * H
        y = y0 + speed * u
        if y < -40 or y > H + 40:
            continue
        x += math.sin(u * rnd.uniform(2.5, 4.5) + i) * rnd.uniform(18, 40)
        w, h = rnd.uniform(22, 38), rnd.uniform(12, 18)
        spin = u * rnd.uniform(3, 7) + i
        col = CONFETTI[rnd.randrange(len(CONFETTI))]
        c.save()
        c.translate(x, y)
        c.rotate(math.degrees(spin) * 0.5)
        c.scale(1.0, abs(math.cos(spin)) * 0.85 + 0.15)
        c.drawRect(skia.Rect.MakeXYWH(-w / 2, -h / 2, w, h), fill(col, 255 * fade_))
        c.restore()


def screen_effect(c, t, effects, W, H):
    """Effects that cover the whole picture (flash, lightning)."""
    for t0, kind, x in effects or []:
        u = t - t0
        if kind == "alarm" and 0 <= u < 3.0:                               # a master alarm: red light pulsing for 3 s
            pulse = 0.5 + 0.5 * math.cos(u * math.tau * 2.6)
            fade_ = min(1.0, (3.0 - u) / 0.5)
            c.drawRect(skia.Rect.MakeWH(W, H), radial((W / 2, H * 0.4), H * 0.8, [(255, 40, 30, 0), (255, 30, 20, int(120 * pulse * fade_))]))
            c.drawRect(skia.Rect.MakeWH(W, H), fill((255, 40, 30), 34 * pulse * fade_))
        if kind == "confetti" and 0 <= u < 2.8:                            # 2026-12-19: a win you can see in any close-up
            _confetti(c, u, W, H)
        if kind in ("flash", "lightning") and 0 <= u < 0.6:
            c.drawRect(skia.Rect.MakeWH(W, H), fill(WHITE, 230 * (1 - u / 0.6) if kind == "flash" else 200 * (u < 0.08 or 0.16 < u < 0.22)))


# ================================================================ the near layer, over the characters
def front(c, t, spec, bottom: float | None = None):
    if spec.get("type") == "atlas":
        return
    if spec.get("type") == "indoor":
        c.drawRect(skia.Rect.MakeLTRB(-200, 0, 120, WORLD_H), fill(shade(STYLES.get(spec.get("style", "room"), (120, 100, 90)), 0.35), 230))
    else:
        g = spec.get("ground", "grass")
        r = _rnd(spec, 9)
        k = shade(GROUNDS.get(g, (110, 160, 80)), 0.55)
        yb = min(WORLD_H, bottom) if bottom else WORLD_H                   # the bottom edge of the screen, in the world
        c.saveLayer(None, skia.Paint(ImageFilter=skia.ImageFilters.Blur(9.0, 9.0)))   # near the lens: out of focus
        for i in range(7):
            x = r.uniform(-100, WORLD_W + 100)
            if g in ("grass",):
                for j in range(8):
                    line(c, x + j * 14, yb + 20, x + j * 14 + math.sin(t * 0.8 + j) * 10 - 20, yb - r.uniform(120, 220), shade(k, r.uniform(0.8, 1.2)), 14, 235)
            elif g in ("cobbles", "dirt", "mud", "sand", "snow", "moon"):
                kk = shade(GROUNDS.get(g, (150, 146, 140)), r.uniform(0.72, 0.88))
                rr_ = r.uniform(70, 130)
                c.drawOval(skia.Rect.MakeXYWH(x - rr_, yb - rr_ * 0.55, rr_ * 2, rr_ * 1.3), fill(kk, 240))
                c.drawOval(skia.Rect.MakeXYWH(x - rr_ * 0.7, yb - rr_ * 0.5, rr_ * 1.0, rr_ * 0.35), fill(shade(kk, 1.3), 120))
        c.restore()
    w = spec.get("weather", "none")
    rr = _rnd(spec, 10)
    if w == "rain":
        for i in range(90):
            x0, y0 = rr.uniform(0, WORLD_W), rr.uniform(0, WORLD_H)
            y = (y0 + t * 1600) % WORLD_H
            line(c, x0 - y * 0.1, y, x0 - y * 0.1 - 16, y + 70, (200, 220, 240), 4, 160)
    elif w == "snow":
        for i in range(70):
            x0, y0 = rr.uniform(0, WORLD_W), rr.uniform(0, WORLD_H)
            y = (y0 + t * 140) % WORLD_H
            c.drawCircle(x0 + math.sin(t + i) * 30, y, rr.uniform(5, 11), fill(WHITE, 220))
    elif w in ("fog", "smoke"):
        k = (220, 224, 230) if w == "fog" else (90, 80, 80)
        for i in range(6):
            x = (rr.uniform(0, WORLD_W) + t * 40 * (1 + i % 2)) % (WORLD_W + 800) - 400
            c.drawOval(skia.Rect.MakeXYWH(x, rr.uniform(800, 2200), 900, 260), fill(k, 70))
    elif w == "embers":
        for i in range(40):
            x0, y0 = rr.uniform(0, WORLD_W), rr.uniform(0, WORLD_H)
            y = (y0 - t * 200) % WORLD_H
            c.drawCircle(x0 + math.sin(t * 2 + i) * 40, y, 5, fill((255, 190, 80), 230))


_imgs: dict = {}
BACK_SCALE = 1.25          # backgrounds are painted once per scene at this resolution, then moved by the camera


PARALLAX = 0.3            # the far layer (sky, distant town) moves this much less than the ground when the camera pans


def back_image(spec: dict, layer: str = "all") -> skia.Image:
    key = scene_key(spec) + layer
    if key not in _imgs:
        surf = skia.Surface(int(WORLD_W * BACK_SCALE), int(WORLD_H * BACK_SCALE))
        c = surf.getCanvas()
        if layer == "near":
            c.clear(skia.Color4f(0, 0, 0, 0))
        c.scale(BACK_SCALE, BACK_SCALE)
        back(c, spec, layer)
        _imgs[key] = surf.makeImageSnapshot()
        while len(_imgs) > 8:
            _imgs.pop(next(iter(_imgs)))
    return _imgs[key]


def draw_back(c, spec, cam: tuple | None = None):
    """The background. With the camera (cx, cy, zoom), an outdoor scene's far layer (sky, distant town) is shifted with
    the camera so it seems farther away than the ground. The shift is limited so the layer's edge never shows; the
    ground keeps the horizon where it is, so the two always meet."""
    smp = skia.SamplingOptions(skia.FilterMode.kLinear)
    if cam is None or spec.get("type") != "outdoor":
        c.drawImageRect(back_image(spec), skia.Rect.MakeWH(WORLD_W, WORLD_H), smp)
        return
    cx, _, z = cam
    half = 540 / max(z, 0.05)                                            # half the screen width, in world units
    dx = (cx - WORLD_W / 2) * PARALLAX
    dx = max(min(dx, cx - half), cx + half - WORLD_W) if half * 2 < WORLD_W else 0.0
    img = back_image(spec, "far")
    src = skia.Rect.MakeLTRB(0, 0, img.width(), (HORIZON + 40) * BACK_SCALE)
    c.drawImageRect(img, src, skia.Rect.MakeLTRB(dx, 0, WORLD_W + dx, HORIZON + 40), smp)
    c.drawImageRect(back_image(spec, "near"), skia.Rect.MakeWH(WORLD_W, WORLD_H), smp)


_post: dict = {}


def post(c, t, W, H):
    """Finishing touches over the whole picture: a soft vignette and a little film grain that changes every frame.
    Built once as three ready-made overlays, then simply laid on top."""
    key = (W, H)
    if key not in _post:
        import numpy as np
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        d = np.sqrt(((xx - W / 2) / (H * 0.75)) ** 2 + ((yy - H * 0.45) / (H * 0.75)) ** 2)
        vig = np.clip((d - 0.62) / 0.38, 0, 1) * 90                      # alpha of the dark edge
        imgs = []
        for seed in range(3):
            n = np.random.default_rng(seed).integers(0, 255, (H, W)).astype(np.float32)
            g_a = 14.0
            a = vig + g_a * (1 - vig / 255)                               # combined alpha
            rgb_pm = (n * g_a / 255) * (1 - vig / 255)                    # grain colour, premultiplied; vignette is black-brown
            out = np.zeros((H, W, 4), dtype=np.uint8)
            out[..., 0] = np.clip(rgb_pm + vig * 20 / 255, 0, 255)
            out[..., 1] = np.clip(rgb_pm + vig * 10 / 255, 0, 255)
            out[..., 2] = np.clip(rgb_pm, 0, 255)
            out[..., 3] = np.clip(a, 0, 255)
            imgs.append(skia.Image.fromarray(out, colorType=skia.kRGBA_8888_ColorType))
        _post[key] = imgs
        _post[("paper",) + key] = _paper(W, H)
    pt = skia.Paint()
    pt.setBlendMode(skia.BlendMode.kMultiply)
    c.drawImage(_post[("paper",) + key], 0, 0, skia.SamplingOptions(), pt)   # 2026-12-01: hand-drawn paper feel
    c.drawImage(_post[key][int(t * 30) % 3], 0, 0)


PAPER = 22                 # how strong the paper texture is (0-255 of darkening at its darkest)


def _paper(W, H) -> skia.Image:
    """A still sheet of paper: soft cloudy blotches plus short fibres, laid over the picture with multiply."""
    import numpy as np
    from PIL import Image
    rng = np.random.default_rng(11)
    acc = np.zeros((H, W), np.float32)
    for cells, w_ in ((12, 0.5), (40, 0.3), (160, 0.2)):
        small = rng.random((cells * H // W + 2, cells + 2)).astype(np.float32)
        big = np.asarray(Image.fromarray((small * 255).astype(np.uint8)).resize((W, H), Image.BICUBIC), np.float32) / 255
        acc += big * w_
    fib = Image.new("L", (W, H), 0)
    from PIL import ImageDraw
    d = ImageDraw.Draw(fib)
    for _ in range(900):
        x, y = rng.uniform(0, W), rng.uniform(0, H)
        a = rng.uniform(0, np.pi)
        ln = rng.uniform(6, 22)
        d.line([(x, y), (x + np.cos(a) * ln, y + np.sin(a) * ln)], fill=int(rng.uniform(80, 200)), width=1)
    acc = np.clip((acc - acc.min()) / (np.ptp(acc) + 1e-6) * 0.75 + np.asarray(fib, np.float32) / 255 * 0.5, 0, 1)
    v = 255 - acc * PAPER
    out = np.empty((H, W, 4), np.uint8)
    out[..., 0] = np.clip(v, 0, 255)
    out[..., 1] = np.clip(v - 2, 0, 255)                                 # a touch warm
    out[..., 2] = np.clip(v - 6, 0, 255)
    out[..., 3] = 255
    return skia.Image.fromarray(out, colorType=skia.kRGBA_8888_ColorType)


# ================================================================ screen-space scenes: map and title
def draw_map(c, t, spec, t0, t1, W, H):
    paper = (238, 222, 186)
    c.drawRect(skia.Rect.MakeWH(W, H), fill(shade(paper, 0.8)))
    shape(c, rrect(50, 190, W - 50, 1320, 18), paper, outline=(120, 90, 60), w=8)
    r = random.Random(spec.get("title", "map"))
    c.save()
    c.clipRect(skia.Rect.MakeLTRB(56, 196, W - 56, 1314))
    for _ in range(3):                                                  # a few schematic land shapes, clearly not to scale
        cx, cy = r.uniform(150, 930), r.uniform(350, 1150)
        p = skia.Path()
        n = 14
        for i in range(n + 1):
            a = i / n * math.tau
            rad = r.uniform(170, 300)
            x, y = cx + math.cos(a) * rad * 1.2, cy + math.sin(a) * rad
            p.moveTo(x, y) if i == 0 else p.lineTo(x, y)
        p.close()
        c.drawPath(p, fill((200, 214, 160), 140))
    for y in range(230, 1320, 70):
        line(c, 56, y, W - 56, y, (200, 180, 140), 2, 120)
    c.restore()
    u_all = clamp((t - t0) / max(0.5, (t1 - t0) * 0.75))
    pts = {p["name"]: (120 + p["x"] * (W - 240), 300 + p["y"] * 900) for p in spec.get("points") or []}
    route = [pts[n] for n in spec.get("route") or [] if n in pts]
    if len(route) > 1:
        segs = list(zip(route, route[1:]))
        total = sum(math.dist(a, b) for a, b in segs)
        done = total * ease_in_out(u_all)
        acc = 0.0
        head = route[0]
        for a, b in segs:
            d = math.dist(a, b)
            f = clamp((done - acc) / d) if d else 1
            if f > 0:
                e = (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
                pe = skia.Paint(Color=skia.Color(190, 50, 40), AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=10,
                                StrokeCap=skia.Paint.kRound_Cap, PathEffect=skia.DashPathEffect.Make([26, 18], 0))
                c.drawLine(a[0], a[1], e[0], e[1], pe)
                head = e
            acc += d
        shape(c, oval(head[0], head[1], 22, 22), (190, 50, 40), w=6)
    for i, (name, (x, y)) in enumerate(pts.items()):
        k = ease_back(clamp((t - t0 - 0.15 * i) / 0.3))
        if k <= 0:
            continue
        c.drawCircle(x, y, 16 * k, fill(INK))
        c.drawCircle(x, y, 8 * k, fill((250, 230, 160)))
        f = font("lilita", 44)
        lw = f.measureText(name)
        lx = min(max(x, 90 + lw / 2), W - 90 - lw / 2)
        text(c, name, lx, y - 32, f, INK, (250, 240, 214), 10)
    if spec.get("title"):
        f = font("lilita", 72)
        tw = f.measureText(spec["title"])
        if tw > W - 220:
            f = font("lilita", 72 * (W - 220) / tw)
        text(c, spec["title"], W / 2, 290, f, (120, 60, 40))
    cx, cy = W - 170, 1180                                                 # compass rose
    for a in range(4):
        c.save()
        c.translate(cx, cy)
        c.rotate(a * 90)
        shape(c, poly([(0, -80), (16, 0), (-16, 0)]), (190, 50, 40) if a == 0 else (120, 90, 60), w=4)
        c.restore()
    text(c, "N", cx, cy - 92, font("lilita", 34), INK)


def draw_title(c, t, spec, t0, t1, W, H):
    c.drawRect(skia.Rect.MakeWH(W, H), linear((0, 0), (0, H), [(44, 30, 26), (100, 60, 40)]))
    for i in range(14):
        a = math.radians(i * 360 / 14 + (t - t0) * 6)
        c.drawPath(poly([(W / 2, 760), (W / 2 + math.cos(a) * 1400, 760 + math.sin(a) * 1400),
                         (W / 2 + math.cos(a + 0.12) * 1400, 760 + math.sin(a + 0.12) * 1400)]), fill((255, 220, 160), 18))
    u = ease_back(clamp((t - t0) / 0.45), 2.2)
    f = font("lilita", 300)
    txt = str(spec.get("text", ""))
    tw = f.measureText(txt)
    if tw > W - 120:
        f = font("lilita", 300 * (W - 120) / tw)
    c.save()
    c.translate(W / 2, 820)
    c.scale(0.6 + 0.4 * u, 0.6 + 0.4 * u)
    text(c, txt, 0, 0, f, (255, 226, 140), INK, 22)
    c.restore()
    if spec.get("sub"):
        a = 255 * clamp((t - t0 - 0.35) / 0.3)
        f2 = font("lilita", 64)
        sw = f2.measureText(spec["sub"])
        if sw > W - 140:
            f2 = font("lilita", 64 * (W - 140) / sw)
        text(c, spec["sub"], W / 2, 960, f2, WHITE, INK, 12, a=a)
