"""Draws frames and renders shots to video. Every frame is drawn from the timeline alone."""
from __future__ import annotations

import re

import json
import math
import os
from pathlib import Path

import numpy as np
import skia

from . import paths, show
from .draw import INK, WHITE, clamp, ease_back, ease_in_out, ease_out, fill, font, line, linear, oval, poly, rrect, shade, shape, stroke, text, wobble
from . import atlas, hscenes, things
from .rigs import CAST, SPEAKER_COLORS
from .scenes import FLOOR_Y
from . import machines
from .stage import H, SAFE, W, camera_at, hand_at, items_at, poses_at, prop_at, shot_at, to_screen

SKIN = (244, 196, 160)
SLEEVE = (96, 112, 178)
SHOW_LOGO = show.logo()        # [show] logo = false (2026-12-14, Joey: "Hide it in the videos"): no name in the videos
SERIES_TITLE = show.name()     # [show] name in config.toml: "WEIRD LITTLE STORIES" since 2026-12-14 (was "TINY HISTORY")
LOGO_MAX_W = 820               # a longer name gets a smaller font so the scroll stays the size of the old TINY HISTORY one
SPEAKER_COLORS.setdefault("narrator", (255, 210, 90))
CAPTION_KEY_COLOR = False      # 2026-11-30 brief: captions are bold white with a dark outline (key words were yellow 11-29 to 11-30)


# ================================================================ pieces
def draw_hand(c, hs):
    """The giant human hand that comes down from the top of the frame (world coordinates)."""
    x, tip = hs["x"], hs["tip"]
    shape(c, rrect(x - 170, tip - 2200, x + 170, tip - 420, 40), SLEEVE, w=9)
    for k in range(-2, 3):
        line(c, x + k * 60, tip - 1500, x + k * 60, tip - 450, shade(SLEEVE, 0.85), 6)
    shape(c, rrect(x - 186, tip - 470, x + 186, tip - 380, 30), shade(SLEEVE, 0.8), w=9)
    palm = skia.Path()
    palm.moveTo(x - 150, tip - 400)
    palm.cubicTo(x - 175, tip - 250, x - 120, tip - 120, x - 40, tip - 90)
    palm.lineTo(x + 70, tip - 90)
    palm.cubicTo(x + 150, tip - 130, x + 170, tip - 260, x + 150, tip - 400)
    palm.close()
    shape(c, palm, SKIN, w=9)
    g = hs.get("grip", 0.0)
    for i, dx in enumerate((-120, -66)):                        # two curled fingers at the back
        shape(c, rrect(x + dx - 28, tip - 200, x + dx + 28, tip - 96 + i * 10, 28), shade(SKIN, 0.94), w=8)
    c.save()                                                    # index finger points down to the pinch
    c.translate(x - 4, tip - 210)
    c.rotate(12 - g * 6)
    shape(c, rrect(-30, -10, 30, 214, 30), SKIN, w=8)
    shape(c, rrect(-16, 176, 16, 202, 10), shade(SKIN, 1.3), outline=None)
    c.restore()
    c.save()                                                    # thumb comes in from the other side
    c.translate(x + 120, tip - 250)
    c.rotate(38 + g * 6)
    shape(c, rrect(-32, -10, 32, 210, 32), shade(SKIN, 1.04), w=8)
    c.restore()


def draw_item(c, kind, x, y, scale=1.0, rot=0.0, flip=1.0):
    c.save()
    c.translate(x, y)
    c.rotate(rot)
    c.scale(scale, scale)
    if flip != 1.0:                                                       # a spinning coin seen edge-on
        c.translate(0, -36)
        c.scale(1, flip)
        c.translate(0, 36)
    if kind == "ticket":
        shape(c, rrect(-80, -60, 80, 0, 8), (255, 214, 190), w=6)
        line(c, -50, -40, 50, -40, shade((255, 214, 190), 0.7), 5)
        text(c, "13", 0, -10, font("lilita", 34), (200, 60, 60))
    elif kind == "coin":
        shape(c, oval(0, -36, 36, 36), (240, 196, 70), w=6)
        shape(c, oval(0, -36, 22, 22), (250, 214, 100), outline=shade((240, 196, 70), 0.7), w=4)
    elif kind == "key":
        shape(c, oval(-44, -40, 30, 30), (226, 190, 80), w=6)
        c.drawCircle(-44, -40, 11, fill((60, 50, 40)))
        shape(c, rrect(-18, -50, 70, -30, 6), (226, 190, 80), w=6)
        shape(c, rrect(44, -34, 58, -10, 3), (226, 190, 80), w=5)
    elif kind == "button":
        shape(c, oval(0, -34, 34, 34), (232, 92, 70), w=6)
        for dx, dy in ((-10, -10), (10, -10), (-10, 10), (10, 10)):
            c.drawCircle(dx, -34 + dy, 5, fill(INK))
    elif kind == "envelope":
        shape(c, rrect(-90, -110, 90, 0, 8), (246, 238, 214), w=6)
        c.drawPath(poly([(-90, -110), (0, -50), (90, -110)], close=False), stroke(INK, 6))
        shape(c, oval(0, -52, 16, 16), (210, 60, 60), w=4)
    elif kind == "page":                                                  # a freshly printed page (2026-11-30)
        hscenes.press_page(c, 0, 10, 120, 165)                            # held low: the face stays clear
    elif kind == "yarn":
        shape(c, oval(0, -60, 60, 60), (232, 120, 160), w=6)
        for k in range(4):
            a = skia.Path()
            a.moveTo(-50, -90 + k * 22)
            a.quadTo(0, -60 + k * 22 - 30, 50, -90 + k * 22)
            c.drawPath(a, stroke(shade((232, 120, 160), 0.75), 5))
    c.restore()


def draw_emote(c, kind, x, y, u, z):
    """A little symbol that pops over a character's head (screen coordinates)."""
    a = 255 * min(1.0, (1 - u) * 5)
    s = z * ease_back(clamp(u * 5))
    y -= ease_out(u) * 30 * z
    if kind.startswith("pow:"):                       # a sound word stays whole inside the picture (2026-12-19: CHOMP!
        word = kind[4:]                               # was cut off at the right edge)
        half = (font("lilita", 104 if len(word) <= 6 else 80).measureText(word) * 0.62 + 56) * z
        x = min(max(x, half + 24), W - half - 24)
        y = max(y, 150 * z + 24)
    c.save()
    c.translate(x, y)
    c.scale(s, s)
    if kind.startswith("pow:"):                                   # a comic sound word in a spiky burst (2026-12-19)
        word = kind[4:]
        f = font("lilita", 104 if len(word) <= 6 else 80)
        w = f.measureText(word)
        c.rotate(-8)
        burst = skia.Path()
        n = 14
        rx, ry = w * 0.62 + 46, 92
        for i in range(n * 2):
            ang = math.pi * i / n
            k = 1.0 if i % 2 == 0 else 0.74
            px, py = math.cos(ang) * rx * k, -40 + math.sin(ang) * ry * k
            burst.moveTo(px, py) if i == 0 else burst.lineTo(px, py)
        burst.close()
        shape(c, burst, (255, 214, 64), w=9, a=a)
        text(c, word, 0, 0, f, (235, 60, 50), INK, 12, a=a)
        c.restore()
        return
    if kind == "!":
        text(c, "!", 0, 0, font("lilita", 150), (255, 220, 60), INK, 14, a=a)
    elif kind == "?":
        text(c, "?", 0, 0, font("lilita", 150), (120, 200, 255), INK, 14, a=a)
    elif kind == "...":
        for k in (-1, 0, 1):
            if u * 4 > k + 1:
                c.drawCircle(k * 34, -30, 13, fill(INK, a))
    elif kind == "heart":
        h = skia.Path()
        h.moveTo(0, -10)
        h.cubicTo(-70, -60, -40, -120, 0, -86)
        h.cubicTo(40, -120, 70, -60, 0, -10)
        shape(c, h, (240, 80, 110), w=8, a=a)
    elif kind == "anger":
        for r in range(4):
            c.save()
            c.rotate(r * 90 + 45)
            c.drawPath(poly([(10, -10), (44, -18), (18, -44)], close=False), stroke((230, 60, 60), 12, a))
            c.restore()
    elif kind == "note":
        c.drawCircle(-14, -20, 18, fill(INK, a))
        line(c, 2, -20, 2, -100, INK, 8, a)
        line(c, 2, -100, 34, -82, INK, 8, a)
    elif kind == "sparkle":
        for k, (dx, dy, r) in enumerate(((-40, -40, 26), (30, -80, 18), (40, -10, 14))):
            st = skia.Path()
            st.moveTo(dx, dy - r)
            st.quadTo(dx, dy, dx + r, dy)
            st.quadTo(dx, dy, dx, dy + r)
            st.quadTo(dx, dy, dx - r, dy)
            st.quadTo(dx, dy, dx, dy - r)
            shape(c, st, (255, 236, 120), w=4, a=a)
    elif kind == "sweat_burst":                          # three drops fly off the head (2026-11-29)
        for k, ang in enumerate((-60, -20, 25)):
            r = 50 + 60 * ease_out(u)
            dx, dy = r * math.sin(math.radians(ang)), -r * math.cos(math.radians(ang))
            d = skia.Path()
            d.moveTo(dx, dy - 22)
            d.quadTo(dx + 16, dy + 2, dx, dy + 12)
            d.quadTo(dx - 16, dy + 2, dx, dy - 22)
            shape(c, d, (140, 205, 255), w=4, a=a)
    elif kind == "steam":                                # angry puffs out of the head
        for k, side in enumerate((-1, 1)):
            for j in range(3):
                v = (u * 3 + j / 3) % 1
                c.drawCircle(side * (30 + 40 * v), -20 - 90 * v, 16 + 18 * v, fill((240, 240, 240), a * (1 - v)))
                c.drawCircle(side * (30 + 40 * v), -20 - 90 * v, 16 + 18 * v, stroke((150, 150, 160), 4, a * (1 - v)))
    elif kind == "dizzy":                                # little stars circling the head
        for k in range(3):
            ang = u * 10 + k * 2.09
            sx, sy = 70 * math.cos(ang), -30 + 22 * math.sin(ang)
            st = poly([(sx + 18 * math.cos(math.radians(90 + i * 36)) * (1 if i % 2 == 0 else 0.45),
                        sy - 18 * math.sin(math.radians(90 + i * 36)) * (1 if i % 2 == 0 else 0.45)) for i in range(10)])
            shape(c, st, (255, 222, 70), w=4, a=a)
    elif kind == "idea":                                 # a lightbulb switches on
        on = u > 0.18
        shape(c, oval(0, -70, 42, 46), (255, 236, 120) if on else (235, 235, 225), w=7, a=a)
        shape(c, rrect(-20, -28, 20, 4, 6), (170, 170, 180), w=6, a=a)
        if on:
            for k in range(7):
                ang = math.radians(-180 + k * 30)
                line(c, 62 * math.cos(ang), -70 + 62 * math.sin(ang), 84 * math.cos(ang), -70 + 84 * math.sin(ang), (255, 210, 60), 7, a)
    elif kind == "zzz":
        for k in range(3):
            text(c, "z", k * 30, -k * 40, font("lilita", 50 + k * 14), WHITE, INK, 8, a=a)
    c.restore()


def draw_logo(c, x, y, s=1.0, a=255.0):
    if not SHOW_LOGO:
        return
    c.save()
    c.translate(x, y)
    c.scale(s, s)
    c.rotate(-3)
    size = 128.0
    f = font("lilita", size)
    w = f.measureText(SERIES_TITLE)
    if w > LOGO_MAX_W:
        size = 128.0 * LOGO_MAX_W / w
        f = font("lilita", size)
        w = f.measureText(SERIES_TITLE)
    paper, roll = (244, 228, 188), (214, 188, 140)
    shape(c, rrect(-w / 2 - 50, -132, w / 2 + 50, 30, 10), paper, outline=(110, 70, 40), w=10, a=a)   # an unrolled scroll
    for s_ in (-1, 1):
        shape(c, rrect(s_ * (w / 2 + 50) - 26, -150, s_ * (w / 2 + 50) + 26, 48, 26), roll, outline=(110, 70, 40), w=9, a=a)
    text(c, SERIES_TITLE, 0, -51 + size * 0.352, f, (150, 54, 36), (90, 50, 30), 6, a=a)   # centred in the scroll
    c.restore()


HOOK_COLOR = (255, 222, 70)


def hook_lines(hook: str, maxw: float = 900) -> tuple[list[str], skia.Font]:
    """The hook words on one line if they fit big, else two balanced lines."""
    s = hook.upper().strip()
    f = font("lilita", 132)
    words = s.split()
    if f.measureText(s) <= maxw or len(words) < 2:
        lines = [s]
    else:
        best = min(range(1, len(words)), key=lambda i: abs(f.measureText(" ".join(words[:i])) - f.measureText(" ".join(words[i:]))))
        lines = [" ".join(words[:best]), " ".join(words[best:])]
    widest = max(f.measureText(x) for x in lines)
    if widest > maxw:
        f = font("lilita", 132 * maxw / widest)
    return lines, f


def draw_hook(c, hook: str, t: float, end: float) -> None:
    """Big yellow words at the top for the first seconds: the reason to keep watching."""
    a = 255 * (1 - clamp((t - (end - 0.3)) / 0.3))
    if a <= 0:
        return
    lines, f = hook_lines(hook)                     # no logo here: the opening is the action and the hook (2026-11-29)
    s = ease_back(clamp(t / 0.3), 2.6)
    y0 = 420
    c.save()
    c.translate(W / 2 - 40, y0)
    c.scale(s, s)
    c.rotate(-2 + 1.0 * wobble(t * 2, 3))
    c.translate(-(W / 2 - 40), -y0)
    step = f.getSize() * 1.02
    for i, ln in enumerate(lines):
        text(c, ln, W / 2 - 40, y0 + i * step, f, HOOK_COLOR, INK, 22, a=a)
    c.restore()


def _kw(w: str) -> str:
    return re.sub(r"[^a-z0-9]", "", w.lower())


def key_words(ln: dict, chunk: dict) -> set[int]:
    """Which words of this caption phrase are highlighted: the line's 'key' words, else numbers. At most two per phrase."""
    want = {_kw(x) for k in (ln.get("key") or []) for x in str(k).split()} - {""}
    out = []
    for i, (_, _, word) in enumerate(chunk["words"]):
        k = _kw(word)
        if (want and k in want) or (not want and re.search(r"\d", word)):
            out.append(i)
    return set(out[:2])


def caption_layout(chunk_text: str, size: float = 92) -> tuple[skia.Font, float]:
    f = font("lilita", size)
    w = f.measureText(chunk_text)
    maxw = SAFE[2] - SAFE[0] - 56
    if w > maxw:
        f = font("lilita", size * maxw / w)
        w = maxw
    return f, w


def caption_box(ln: dict, chunk: dict) -> tuple[float, float, float, float]:
    f, w = caption_layout(chunk["text"])
    cx = (SAFE[0] + SAFE[2]) / 2
    y = ln["cap_y"]
    return cx - w / 2 - 24, y - f.getSize() - 12, cx + w / 2 + 24, y + 30


def draw_caption(c, tl, t):
    for ln in tl["lines"]:
        if ln["t0"] - 0.02 <= t < ln["t1"] + 0.12:
            break
    else:
        return None
    chunk = None
    for ch in ln["chunks"]:
        if t < ch["t1"] + 0.12:
            chunk = ch
            break
    if chunk is None:
        chunk = ln["chunks"][-1]
    col_ = SPEAKER_COLORS.get(ln["who"], (255, 220, 80))
    f, w = caption_layout(chunk["text"])
    cx = (SAFE[0] + SAFE[2]) / 2
    y = ln["cap_y"]
    pop = ease_back(clamp((t - chunk["t0"]) / 0.12), 2.5)
    c.save()
    c.translate(cx, y - f.getSize() * 0.35)
    c.scale(0.86 + 0.14 * pop, 0.86 + 0.14 * pop)
    c.translate(-cx, -(y - f.getSize() * 0.35))
    x = cx - w / 2
    space = f.measureText(" ")
    keys = key_words(ln, chunk)
    for i, (a, b, word) in enumerate(chunk["words"]):
        ww = f.measureText(word)
        on = a <= t + 0.03
        if i in keys and CAPTION_KEY_COLOR:                               # key words in yellow (2026-11-29; off since 11-30)
            rgb = col_ if on else (238, 214, 120)
        else:                                                             # bold white with a dark outline (2026-11-30 brief)
            rgb = WHITE if on else (226, 220, 236)
        text(c, word, x, y, f, rgb, INK, 15, align="left", a=255 if on else 215)
        x += ww + space
    c.restore()
    return caption_box(ln, chunk)


# ================================================================ a whole frame
SEPIA = [0.393, 0.769, 0.189, 0, 0, 0.349, 0.686, 0.168, 0, 0, 0.272, 0.534, 0.131, 0, 0, 0, 0, 0, 1, 0]
IDENT = [1, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 1, 0]


def draw_frame(c: skia.Canvas, tl: dict, t: float, info: dict | None = None, overlays: bool = True) -> None:
    sh = shot_at(tl, t)
    ph = sh.get("photo")
    if ph and t >= ph["t"]:
        _draw_photo(c, tl, sh, t, ph, info, overlays)
        return
    w, d = whip_at(tl, sh, t)
    if w <= 0.001:
        _draw_world(c, tl, sh, t, info, overlays)
        return
    # whip pan (2026-12-01): the picture smears sideways out of the old shot and settles into the new one
    c.saveLayer(None, skia.Paint(ImageFilter=skia.ImageFilters.Blur(110 * w, 3 * w)))
    c.translate(W / 2, H / 2)
    c.scale(1 + 0.3 * w, 1 + 0.3 * w)
    c.translate(-W / 2 + d * 380 * w, -H / 2)
    _draw_world(c, tl, sh, t, info, overlays)
    c.restore()


WHIP_IN, WHIP_OUT = 0.22, 0.16     # seconds of smear into a whip shot, and out of the shot before it


def whip_at(tl: dict, sh: dict, t: float) -> tuple[float, int]:
    """(strength 0-1, direction) of a whip pan at time t: rising at the end of the shot before a "whip" shot, falling
    at the start of the whip shot. The picture travels right-to-left (direction -1) out, and arrives from the right."""
    if sh.get("transition") == "whip" and sh["index"] > 0 and t - sh["t0"] < WHIP_IN:
        return 1 - ease_out(clamp((t - sh["t0"]) / WHIP_IN)), 1
    shots = tl.get("shots") or []
    nxt = shots[sh["index"] + 1] if sh["index"] + 1 < len(shots) else None
    if nxt and nxt.get("transition") == "whip" and sh["t1"] - t < WHIP_OUT:
        u = 1 - clamp((sh["t1"] - t) / WHIP_OUT)
        return u * u, -1
    return 0.0, 0


def _draw_photo(c, tl, sh, t, ph, info, overlays):
    """The shutter clicks: the picture freezes, turns into an old sepia print and settles into a white border."""
    u = t - ph["t"]
    k = ease_out(clamp(u / 0.55))
    c.clear(skia.Color(34, 28, 26))
    c.save()
    c.translate(W / 2, H / 2 - 40 * k)
    c.scale(1 - 0.16 * k, 1 - 0.16 * k)
    c.rotate(-2.5 * k)
    c.translate(-W / 2, -H / 2)
    c.drawRect(skia.Rect.MakeLTRB(-40, -40, W + 40, H + 170 * k), fill((246, 240, 226)))
    a = clamp(u / 0.45)
    m = [IDENT[i] * (1 - a) + SEPIA[i] * a for i in range(20)]
    c.saveLayer(None, skia.Paint(ColorFilter=skia.ColorFilters.Matrix(m)))
    c.clipRect(skia.Rect.MakeWH(W, H))
    _draw_world(c, tl, sh, ph["t"], None, False)
    c.restore()
    if ph.get("caption"):
        text(c, ph["caption"], W / 2, H + 115, font("lilita", 64), (90, 70, 50), a=255 * clamp((u - 0.4) / 0.4))
    c.restore()
    if u < 0.3:
        c.drawRect(skia.Rect.MakeWH(W, H), fill(WHITE, 255 * (1 - u / 0.3)))
    if overlays:
        box = draw_caption(c, tl, t) if t < tl.get("end", {}).get("t0", 9e9) else None
        if t >= tl.get("end", {}).get("t0", 9e9):
            draw_end_brand(c, tl, t)
        if info is not None:
            info.update(cam=None, poses={}, shot=sh["index"], caption=box)


def _draw_world(c: skia.Canvas, tl: dict, sh: dict, t: float, info: dict | None = None, overlays: bool = True) -> None:
    spec = sh["scene"]
    c.clear(skia.Color(20, 20, 30))
    if sh.get("screen"):                                                  # map or title card: drawn straight on the screen
        u = clamp((t - sh["t0"]) / max(0.5, sh["t1"] - sh["t0"]))
        c.save()
        c.translate(W / 2, H / 2)
        c.scale(1 + 0.05 * u, 1 + 0.05 * u)                                # slow push-in so it never sits still
        c.translate(-W / 2, -H / 2)
        (hscenes.draw_map if spec["type"] == "map" else hscenes.draw_title)(c, t, spec, sh["t0"], sh["t1"], W, H)
        c.restore()
        hscenes.screen_effect(c, t, sh.get("effects"), W, H)
        hscenes.post(c, t, W, H)
        _overlays(c, tl, sh, t, info, overlays, None, {})
        return
    ctx = {"effects": sh.get("effects") or [], "t0": sh["t0"], "props": {i: prop_at(sh, i, t) for i in sh.get("props") or {}}}
    kin = {}
    for i in sh.get("props") or {}:                                        # speed and acceleration (wheels, a car squatting)
        a, b, c_ = prop_at(sh, i, t - 1 / 30), ctx["props"][i], prop_at(sh, i, t + 1 / 30)
        v = (c_["x"] - a["x"]) * 15
        kin[i] = {"v": v, "a": (c_["x"] - 2 * b["x"] + a["x"]) * 900, "dx": b["x"] - sh["props"][i]["init"]["x"]}
    ctx["kin"] = kin
    poses = poses_at(tl, sh, t)
    thing_now = things.finish(tl, sh, t, poses)                            # objects follow bodies, hands go onto objects
    machines.operate(tl, sh, t, poses, ctx)                                # hands on a machine's handle, body in the work
    cam = camera_at(tl, sh, t, poses)
    cx, cy, z = cam
    light = light_side(spec)
    c.save()
    c.translate(W / 2, H / 2)
    c.scale(z, z)
    c.translate(-cx, -cy)
    if spec.get("type") == "atlas":                                        # the map is the stage (2026-11-30)
        atlas.draw(c, t, sh)
    else:
        hscenes.draw_back(c, spec, cam)
    hscenes.live(c, t, spec, ctx)
    for p in poses.values():                                              # contact shadows
        k = 1 / (1 + p["lift"] / 160)
        sw = CAST[p["who"]].half_w * 1.9 * p["scale"] * k
        if p["y"] >= FLOOR_Y - 5:
            st = SHADOW_STRETCH.get(spec.get("sky"), 1.0) if spec.get("type") == "outdoor" else 1.0
            off = -light * sw * (st - 1) * 0.9                          # low sun: long shadows away from the light
            c.drawOval(skia.Rect.MakeXYWH(p["x"] - sw * st + off, FLOOR_Y - 18, sw * 2 * st, 40), fill(INK, 70 * k / st ** 0.5))
    held = {tid for tid, s_ in thing_now.items() if s_.get("mode") in ("carry", "grip")}
    for tid, s_ in thing_now.items():                                      # things on the floor / being pulled or dragged
        if tid not in held:
            dr = s_.get("held_by")
            things.draw(c, s_, t, poses.get(dr) if dr else None)
    its = items_at(sh, t)
    for it in its:
        if not it.get("who"):
            draw_item(c, it["kind"], it["x"], it["y"], it["pop"] * 1.5, it.get("rot", 0))
    order = sorted(poses.values(), key=lambda p: (not p.get("seated"), p["speaking"], p["x"]))   # riders first, speaker last
    front_done = False
    for p in order:
        if not p.get("seated") and not front_done:                       # car bodywork over the people inside it only
            hscenes.front_props(c, spec, t, ctx)
            front_done = True
        c.save()
        if p.get("seated"):                                               # a passenger shows only above the car's sill
            c.clipRect(skia.Rect.MakeLTRB(-1e5, -1e5, 1e5, p["y"] - 120 * p["scale"]))
        box = person_box(p)
        c.saveLayer(layer_box(p), outline_paint(z * p["scale"]))   # 2026-12-10: the layer used `box` and cut off pointing hands
        c.save()
        c.translate(p["x"], p["y"] - p["lift"])
        fl = p["flip"]
        c.scale(p["scale"] * (1 if fl >= 0 else -1) * max(abs(fl), 0.4), p["scale"])   # turns snap through the middle
        CAST[p["who"]].draw(c, p)
        c.restore()
        shade_person(c, box, light)
        c.restore()
        c.restore()
    for it in its:
        if it.get("who") in poses:
            p = poses[it["who"]]
            rig = CAST[it["who"]]
            ix = p["x"] + p["facing"] * rig.shoulder[0] * 1.3 * p["scale"]
            iy = p["y"] - p["lift"] - 150 * p["scale"]
            flip = 1.0
            if it.get("toss") is not None:                                  # flipping up and coming back down
                u = it["toss"]
                iy -= 4 * it.get("height", 520) * u * (1 - u)
                ix += p["facing"] * 30 * math.sin(u * math.pi)
                flip = max(0.08, abs(math.cos(u * math.pi * 7)))
            draw_item(c, it["kind"], ix, iy, it["pop"] * 1.3, flip=flip)
    if not front_done:
        hscenes.front_props(c, spec, t, ctx)
    hscenes.front_props(c, spec, t, ctx, over=True)
    for tid in held:                                                       # held things in front of the body,
        things.draw(c, thing_now[tid], t)
    for p in order:                                                        # and the hands round them
        if p.get("hands") and p.get("_grip_world"):
            c.save()
            c.translate(p["x"], p["y"] - p["lift"])
            fl = p["flip"]
            c.scale(p["scale"] * (1 if fl >= 0 else -1) * max(abs(fl), 0.4), p["scale"])
            CAST[p["who"]].draw_hands(c, p)
            c.restore()
    hs = hand_at(tl, sh, t)
    if hs:
        draw_hand(c, hs)
    c.restore()
    # close-up layer moves a little faster than the room (parallax)
    zf = z * 1.18
    c.save()
    c.translate(W / 2, H / 2)
    c.scale(zf, zf)
    c.translate(-(cx - (cx - 800) * 0.15), -cy)
    hscenes.front(c, t, spec, bottom=cy + H / 2 / zf)
    c.restore()
    hscenes.screen_effect(c, t, sh.get("effects"), W, H)
    time_grade(c, spec)
    mood_grade(c, tl, t)
    reveal_glow(c, tl, t)
    for ov in sh.get("overlays") or []:                                    # a paper close-up fills the screen
        if ov["kind"] == "document":
            atlas.draw_document(c, ov, t, W, H)
    hscenes.post(c, t, W, H)
    for p in poses.values():
        if p.get("emote"):
            rig = CAST[p["who"]]
            ex, ey = to_screen(cam, p["x"], p["y"] - p["lift"] - rig.height * p["scale"] - 50)
            draw_emote(c, p["emote"][0], ex + 60 * z * p["facing"], ey, p["emote"][1], z)
    _overlays(c, tl, sh, t, info, overlays, cam, poses)


# ---------------------------------------------------------------- light and colour (2026-12-01 look upgrade)
SHADE_DARK = (34, 26, 58)
RIM = (255, 238, 196)
# colour of each music mood, laid over the picture with a soft-light blend (alpha 0-255)
MOOD_TINT = {"tense": ((52, 84, 150), 70), "sad": ((104, 116, 150), 66), "mystery": ((96, 84, 156), 48),
             "epic": ((255, 186, 104), 46), "bouncy": ((255, 226, 160), 34), "warm": ((255, 210, 150), 34)}
MOOD_FADE = 0.8           # seconds to blend from one mood's colour to the next


# time of day (2026-12-01, second look upgrade): a colour over the whole picture, by sky (outside) or light (inside)
TIME_TINT = {"dawn": ((255, 190, 150), 60, skia.BlendMode.kSoftLight), "dusk": ((255, 150, 90), 84, skia.BlendMode.kSoftLight),
             "night": ((40, 60, 130), 92, skia.BlendMode.kMultiply), "storm": ((120, 130, 150), 50, skia.BlendMode.kMultiply),
             "candle": ((255, 170, 90), 70, skia.BlendMode.kSoftLight)}
SHADOW_STRETCH = {"dawn": 1.8, "dusk": 2.0}
OUTER_LINE = 2.2          # extra ink round the outside of each person, in screen pixels at 1080 wide (a thicker outer line)


def time_grade(c, spec: dict) -> None:
    key = spec.get("sky", "day") if spec.get("type") == "outdoor" else spec.get("light", "day")
    if key not in TIME_TINT:
        return
    k, a, mode = TIME_TINT[key]
    pt = fill(k, a)
    pt.setBlendMode(mode)
    c.drawRect(skia.Rect.MakeWH(W, H), pt)
    if key in ("night", "candle"):                                        # darker corners, light in the middle
        rad = skia.Paint(Shader=skia.GradientShader.MakeRadial(skia.Point(W / 2, H * 0.55), H * 0.62,
                         [skia.Color(0, 0, 0, 0), skia.Color(10, 6, 20, 150 if key == "night" else 120)], [0.45, 1.0]))
        c.drawRect(skia.Rect.MakeWH(W, H), rad)


def outline_paint(zoom: float) -> skia.Paint:
    """Layer paint for a person: the drawing, with a slightly thicker ink line round its outside edge, the way an
    artist draws the silhouette heavier than the lines inside it."""
    r_ = max(1.0, OUTER_LINE / max(zoom, 0.3))
    ink = skia.ImageFilters.ColorFilter(skia.ColorFilters.Blend(skia.Color(*INK, 255), skia.BlendMode.kSrcIn),
                                        skia.ImageFilters.Dilate(r_, r_))
    return skia.Paint(ImageFilter=skia.ImageFilters.Merge([ink, None]))


def light_side(spec: dict) -> int:
    """Which side the light comes from (+1 = right). The day sun is drawn on the right; at dusk it sets on the left."""
    return -1 if spec.get("sky") == "dusk" else 1


def person_box(p: dict) -> skia.Rect:
    rig = CAST[p["who"]]
    s_ = p["scale"]
    top = p["y"] - p["lift"] - (rig.height + 140) * s_
    return skia.Rect.MakeLTRB(p["x"] - rig.half_w * 2.4 * s_, top, p["x"] + rig.half_w * 2.4 * s_, p["y"] - p["lift"] + 40 * s_)


def layer_box(p: dict) -> skia.Rect:
    """Where a person may paint: the whole reach of a stretched arm with its hand, a held thing and the outline.
    2026-12-10 (Joey: "fix the hands getting cut off"): the layer used person_box, 187 px each side, while a
    pointing hand reaches about 230 px, so every point, wave or reach lost its hand at a straight vertical line."""
    rig = CAST[p["who"]]
    s_ = p["scale"] * max(1.0, abs(p.get("flip", 1.0)))
    sx, sy = getattr(rig, "shoulder", (rig.half_w, -rig.height * 0.5))
    reach = abs(sx) + getattr(rig, "arm_len", 150) + getattr(rig, "hand_r", 18) + 160     # + held thing, thumb, outline
    side = max(rig.half_w * 2.4, reach) * s_
    up = max(rig.height + 140, -sy + reach) * s_
    top = p["y"] - p["lift"] - up
    return skia.Rect.MakeLTRB(p["x"] - side, top, p["x"] + side, p["y"] - p["lift"] + 80 * s_)


def shade_person(c, box: skia.Rect, light: int, night: bool = False) -> None:
    """Over the character just drawn (inside its own layer): a cel-style shadow on the side away from the light and a
    thin warm rim on the lit side. kSrcATop keeps it inside the drawing, outlines included."""
    mid, half = (box.left() + box.right()) / 2, (box.right() - box.left()) / 4.8 * 1.15   # the body, not the whole box
    a, b = (mid - half, mid + half) if light > 0 else (mid + half, mid - half)   # a = the dark side
    pt = skia.Paint(Shader=skia.GradientShader.MakeLinear([skia.Point(a, 0), skia.Point(b, 0)],
                    [skia.Color(*SHADE_DARK, 96), skia.Color(*SHADE_DARK, 84), skia.Color(*SHADE_DARK, 0), skia.Color(*SHADE_DARK, 0),
                     skia.Color(*RIM, 0), skia.Color(*RIM, 64)], [0.0, 0.36, 0.44, 0.62, 0.8, 1.0]))
    pt.setBlendMode(skia.BlendMode.kSrcATop)
    c.drawRect(box, pt)


def mood_at(tl: dict, t: float) -> list[tuple[str, float]]:
    """[(mood, weight)] of the music at time t, cross-faded over MOOD_FADE seconds at each change."""
    marks = tl.get("music") or []
    cur, prev, t_change = None, None, -1e9
    for mt, m in marks:
        if mt > t:
            break
        if m != cur:
            prev, cur, t_change = cur, m, mt
    if cur is None:
        return []
    k = clamp((t - t_change) / MOOD_FADE)
    return [(cur, k)] + ([(prev, 1 - k)] if prev and k < 1 else [])


def mood_grade(c, tl: dict, t: float) -> None:
    for m, w in mood_at(tl, t):
        if m in MOOD_TINT and w > 0.01:
            k, a = MOOD_TINT[m]
            pt = fill(k, a * w)
            pt.setBlendMode(skia.BlendMode.kSoftLight)
            c.drawRect(skia.Rect.MakeWH(W, H), pt)


def reveal_glow(c, tl: dict, t: float) -> None:
    """A warm glow that blooms behind the action while a reveal line is spoken, then settles."""
    for ln in tl.get("lines") or []:
        if ln.get("tone") != "reveal":
            continue
        u = t - ln["t0"]
        if -0.15 <= u <= 2.4:
            k = clamp((u + 0.15) / 0.35) * (1 - clamp((u - 1.4) / 1.0))
            pt = skia.Paint(Shader=skia.GradientShader.MakeRadial(skia.Point(W / 2, H * 0.42), 980,
                            [skia.Color(255, 222, 150, int(120 * k)), skia.Color(255, 200, 120, int(40 * k)), skia.Color(255, 200, 120, 0)],
                            [0.0, 0.55, 1.0]))
            pt.setBlendMode(skia.BlendMode.kScreen)
            c.drawRect(skia.Rect.MakeWH(W, H), pt)


def draw_label(c, label: dict, u: float):
    """'PUDDING LANE, LONDON / 2 SEPTEMBER 1666' card near the top, for the first seconds of a shot."""
    a = 255 * min(clamp(u / 0.25), clamp((2.6 - u) / 0.4))
    if a <= 0:
        return
    f = font("lilita", 48)                          # a small tag over the action, never a card (2026-11-29: was 58/36)
    tw = f.measureText(label["text"].upper())
    if tw > 760:
        f = font("lilita", 48 * 760 / tw)
        tw = 760
    sub = (label.get("sub") or "").upper()
    sf = font("lilita", 32)
    sw = sf.measureText(sub) if sub else 0
    w = max(tw, sw) + 70
    x0 = W / 2 - 40 - w / 2
    s = ease_back(clamp(u / 0.3))
    c.save()
    c.translate(W / 2 - 40, 470)
    c.scale(s, s)
    c.translate(-(W / 2 - 40), -470)
    shape(c, rrect(x0, 410, x0 + w, 504 if sub else 466, 14), (246, 236, 206), w=6, a=a)
    text(c, label["text"].upper(), W / 2 - 40, 455, f, (120, 50, 36), a=a)
    if sub:
        text(c, sub, W / 2 - 40, 492, sf, INK, a=a)
    c.restore()


def _overlays(c, tl, sh, t, info, overlays, cam, poses):
    if info is not None:
        info.update(cam=cam, poses=poses, shot=sh["index"], caption=None)
    if not overlays:
        return
    # opening badge (or the big hook words), place label, captions, end card
    badge_end = min(2.6, tl["shots"][0]["t1"]) if len(tl["shots"]) > 1 else 2.6   # gone before the second shot
    first_screen = tl["shots"][0].get("screen")
    if tl.get("hook") and not first_screen and t < max(badge_end, 2.2):
        draw_hook(c, tl["hook"], t, max(badge_end, 2.2))
    elif tl.get("legacy_badge") and t < badge_end and not (sh["index"] == 0 and sh["scene"].get("type") == "title"):
        a = 255 * (1 - clamp((t - (badge_end - 0.4)) / 0.4))      # old episodes only: logo + episode name over the opening
        s = ease_back(clamp(t / 0.35))
        draw_logo(c, W / 2 - 40, 300, 0.55 * s, a)
        sub = f"EPISODE {tl.get('number', 1)}  ·  {tl.get('title', '').upper()}"
        sf = font("lilita", 38)
        if sf.measureText(sub) > 820:
            sf = font("lilita", 38 * 820 / sf.measureText(sub))
        text(c, sub, W / 2 - 40, 362, sf, WHITE, INK, 9, a=a * clamp((t - 0.2) / 0.3))
    elif sh["index"] == 0 and sh["scene"].get("type") == "title":
        draw_logo(c, W / 2 - 40, 330, 0.55 * ease_back(clamp(t / 0.35)), 255 * (1 - clamp((t - sh["t1"] + 0.4) / 0.4)))
    if sh.get("label") and not sh.get("screen"):
        lt = sh["t0"]
        if sh["index"] == 0 and tl.get("hook") and not first_screen:      # date and place come in as the hook words leave
            lt = max(badge_end, 2.2) - 0.2
        if t >= lt:
            draw_label(c, sh["label"], t - lt)
    for ov in sh.get("overlays") or []:
        if ov["kind"] == "compare" and ov["t"] <= t < ov["t"] + ov["dur"]:
            draw_compare(c, ov, t - ov["t"])
        elif ov["kind"] == "callout":
            atlas.draw_callout(c, ov, t, W, H)
        elif ov["kind"] == "versus" and ov["t"] <= t < ov["t"] + ov["dur"]:
            draw_versus(c, ov, t - ov["t"])
    g = tl.get("guess")
    if g:
        g0 = max(g["t"], max(badge_end, 2.2) if tl.get("hook") and not first_screen else 0.0)   # never over the hook words
        if g0 <= t < g0 + g["dur"]:
            draw_guess(c, g["text"], t - g0, g["dur"])
    an = tl.get("answer")
    if an and an["t"] <= t < an["t"] + an["dur"]:
        draw_guess(c, "HERE'S THE ANSWER", t - an["t"], an["dur"], answer=True)
    mv = tl.get("mascot")
    if mv:
        from .mascot import draw_visit
        draw_visit(c, mv["mood"], t - mv["t"], W, H)
    end = tl.get("end", {})
    box = None
    if t < end.get("t0", 9e9):
        box = draw_caption(c, tl, t)
    elif tl.get("legacy_end_card"):
        _old_end_card(c, tl, t, end)
    else:
        draw_end_brand(c, tl, t)
    # cuts are hard by default; a shot may ask for a dip to black or a white flash
    tr = sh.get("transition", "cut")
    if sh["index"] > 0 and tr == "fade":
        fade = 1 - clamp((t - sh["t0"]) / 0.22)
        if fade > 0:
            c.drawRect(skia.Rect.MakeWH(W, H), fill((10, 10, 20), 255 * fade))
    elif sh["index"] > 0 and tr == "flash":
        f_ = 1 - clamp((t - sh["t0"]) / 0.18)
        if f_ > 0:
            c.drawRect(skia.Rect.MakeWH(W, H), fill(WHITE, 235 * f_))
    if info is not None:
        info.update(caption=box)


def draw_guess(c, q: str, u: float, dur: float, answer: bool = False) -> None:
    """The quiz moment (2026-11-29): 'GUESS!' + the question with a ticking clock, later 'HERE'S THE ANSWER'.
    Asking viewers to guess keeps them to the end and gets them commenting their guess."""
    a = 255 * min(1.0, u / 0.15, max(0.0, (dur - u) / 0.3))
    if a <= 0:
        return
    k = ease_back(clamp(u / 0.3), 2.4)
    y = 640
    f = font("lilita", 62)
    if f.measureText(q) > 700:
        f = font("lilita", 62 * 700 / f.measureText(q))
    w = f.measureText(q) + (180 if not answer else 80)
    cx = W / 2 - 40
    c.save()
    c.translate(cx, y)
    c.scale(k, k)
    c.rotate(-2 + wobble(u * 3, 7))
    fill_rgb = (120, 220, 130) if answer else (255, 222, 70)
    shape(c, rrect(-w / 2, -62, w / 2, 26, 22), fill_rgb, w=8, a=a)
    if answer:
        text(c, q, 0, 0, f, INK, a=a)
    else:
        text(c, q, -40, 0, f, INK, a=a)
        # a little clock whose hand ticks round
        ox, oy = w / 2 - 70, -18
        shape(c, oval(ox, oy, 34, 34), WHITE, w=6, a=a)
        ang = math.radians(int(u * 4) * 45 - 90)
        line(c, ox, oy, ox + 22 * math.cos(ang), oy + 22 * math.sin(ang), INK, 6, a)
        # the "GUESS!" sticker
        c.save()
        c.translate(-w / 2 + 20, -70)
        c.rotate(-10)
        shape(c, rrect(-10, -44, 170, 6, 14), (230, 70, 70), w=6, a=a)
        text(c, "GUESS!", 80, -6, font("lilita", 44), WHITE, a=a)
        c.restore()
    c.restore()


def draw_end_brand(c, tl, t):
    """The ending: no card. The final action keeps playing with a small logo and one line over the top."""
    end = tl["end"]
    u = clamp((t - end["t0"]) / 0.35)
    if u <= 0:
        return
    k = ease_back(u)
    draw_logo(c, W / 2 - 40, 250, 0.5 * k, 255 * u)
    f = font("lilita", 54)
    s_ = end.get("text", "FOLLOW FOR MORE")
    w = f.measureText(s_) + 60
    c.save()
    c.translate(W / 2 - 40, 340)
    c.scale(k, k)
    shape(c, rrect(-w / 2, -50, w / 2, 18, 30), (255, 222, 70), w=7, a=255 * u)
    text(c, s_, 0, 0, f, INK, a=255 * u)
    c.restore()


def draw_compare(c, ov, u):
    """Two bars that grow side by side: the story's number next to something everyone knows."""
    a = 255 * min(1.0, u / 0.25, (ov["dur"] - u) / 0.35)
    if a <= 0:
        return
    x0, y0, x1 = 110, 330, 930
    vmax = max(ov["a"]["value"], ov["b"]["value"])
    shape(c, rrect(x0 - 30, y0 - 70, x1 + 30, y0 + 300, 30), (40, 34, 44), outline=None, a=a * 0.82)
    for i, side in enumerate(("a", "b")):
        v = ov[side]
        y = y0 + i * 150
        grow = ease_out(clamp((u - 0.15 - i * 0.45) / 0.7))
        wbar = (x1 - x0) * v["value"] / vmax * grow
        col_ = HOOK_COLOR if i == 0 else (236, 236, 240)
        text(c, v["label"].upper(), x0, y, font("lilita", 48), WHITE, align="left", a=a)
        if wbar > 4:
            shape(c, rrect(x0, y + 22, x0 + wbar, y + 86, 14), col_, w=6, a=a)
        num = f"{round(v['value'] * grow):,} {ov.get('unit', '')}".strip()
        text(c, num, min(x1 - 10, x0 + wbar + 16) if wbar < x1 - x0 - 230 else x0 + wbar - 16, y + 72,
             font("lilita", 46), INK if wbar >= x1 - x0 - 230 else WHITE, align="left" if wbar < x1 - x0 - 230 else "right", a=a)


VERSUS_COLORS = {"a": (236, 236, 240), "b": (255, 222, 70)}


def _versus_icon(c, kind, x, y, s, u):
    """Small drawn icons for the versus panels (screen coordinates, standing on y)."""
    c.save()
    c.translate(x, y)
    c.scale(s, s)
    if kind == "quill":
        shape(c, poly([(-10, 0), (10, 0), (60, -160), (30, -170)]), (246, 240, 226), w=6)
        line(c, -2, 0, 44, -150, (180, 170, 150), 4)
        c.rotate(0)
    elif kind == "press":
        for x0 in (-90, 60):
            shape(c, rrect(x0, -220, x0 + 30, 0, 4), (132, 90, 54), w=6)
        shape(c, rrect(-110, -240, 110, -210, 4), (132, 90, 54), w=6)
        shape(c, rrect(-12, -210, 12, -120 + 20 * u, 4), (176, 146, 96), w=5)
        shape(c, rrect(-60, -120 + 20 * u, 60, -104 + 20 * u, 3), (150, 150, 160), w=5)
        shape(c, rrect(-90, -70, 90, -56, 3), (100, 70, 44), w=5)
    elif kind == "person":
        shape(c, oval(0, -150, 40, 46), (246, 240, 230), w=6)
        shape(c, rrect(-40, -104, 40, 0, 20), (120, 90, 140), w=6)
    elif kind == "clock":
        shape(c, oval(0, -70, 66, 66), WHITE, w=6)
        line(c, 0, -70, 0, -116, INK, 6)
        line(c, 0, -70, 40 * math.cos(u * 12), -70 + 40 * math.sin(u * 12), INK, 6)
    elif kind in ("coin", "page", "book", "ship"):
        pass
    c.restore()


def _stack_item(c, kind, x, y, s):
    """One unit counted in a versus panel."""
    if kind == "page":
        hscenes.press_page(c, x, y - 40 * s, 60 * s, 80 * s)
    elif kind == "coin":
        shape(c, oval(x, y - 16 * s, 22 * s, 16 * s), (240, 196, 70), w=4)
    else:                                                                    # a book seen from the side: spine out
        cols = [(150, 46, 46), (60, 80, 130), (120, 84, 40), (70, 110, 70)]
        k = cols[int(abs(x * 7 + y * 3)) % 4]
        shape(c, rrect(x - 34 * s, y - 22 * s, x + 34 * s, y, 4 * s), k, w=4)
        line(c, x - 26 * s, y - 11 * s, x + 26 * s, y - 11 * s, (230, 200, 120), 3)


def draw_versus(c, ov, u):
    """Side-by-side comparison (2026-11-30 brief): two panels, A and B, each with its icon and a pile that counts up to its
    number, so the difference can be SEEN with the sound off. a/b = {"label", "count", "icon", "unit", "item"}."""
    dur = ov["dur"]
    a = 255 * min(1.0, u / 0.25, max(0.0, (dur - u) / 0.35))
    if a <= 0:
        return
    top, bot = 300, 1180
    c.drawRect(skia.Rect.MakeLTRB(0, 0, W, H), fill((20, 16, 24), 120 * a / 255))
    if ov.get("title"):
        f = font("lilita", 66)
        text(c, ov["title"].upper(), W / 2 - 40, top - 30, f, WHITE, INK, 12, a=a)
    vmax = max(1.0, max(float(ov["a"]["count"]), float(ov["b"]["count"])))
    for i, side in enumerate(("a", "b")):
        v = ov[side]
        x0 = 70 + i * 450
        x1 = x0 + 420
        slide = ease_back(clamp((u - i * 0.2) / 0.4), 1.4)
        dx = (1 - slide) * (-500 if i == 0 else 500)
        c.save()
        c.translate(dx, 0)
        shape(c, rrect(x0, top, x1, bot, 30), (250, 242, 222) if i == 0 else (255, 246, 208), outline=INK, w=8, a=a)
        lab = v["label"].upper()
        f = font("lilita", 54)
        if f.measureText(lab) > 380:
            f = font("lilita", 54 * 380 / f.measureText(lab))
        text(c, lab, (x0 + x1) / 2, top + 84, f, INK, a=a)
        grow = ease_out(clamp((u - 0.5 - i * 0.35) / 1.4))
        n_show = float(v["count"]) * grow
        _versus_icon(c, v.get("icon", "book"), (x0 + x1) / 2, top + 380, 0.9, u)
        # the pile: one item per unit up to 60, then each drawn item stands for several
        item = v.get("item", "book")
        per = max(1.0, vmax / 40.0)
        units = int(math.ceil(n_show / per - 1e-6)) if n_show > 0 else 0
        cols, s_ = 5, 0.95
        for j in range(units):
            r_, c_ = divmod(j, cols)
            _stack_item(c, item, x0 + 70 + c_ * 70, bot - 150 - r_ * 30, s_)
        num = f"{int(round(n_show)):,}"
        text(c, num, (x0 + x1) / 2, bot - 60, font("lilita", 84), (200, 60, 40) if i == 1 else INK, a=a)
        if v.get("unit"):
            text(c, v["unit"], (x0 + x1) / 2, bot - 14, font("lilita", 36), INK, a=a)
        c.restore()
    vs = ease_back(clamp((u - 0.35) / 0.3), 2.2)
    if vs > 0:
        c.save()
        c.translate(W / 2 - 40 + 15, (top + bot) / 2 - 140)
        c.scale(vs, vs)
        shape(c, oval(0, 0, 58, 58), (230, 70, 70), w=8, a=a)
        text(c, "VS", 0, 20, font("lilita", 56), WHITE, a=a)
        c.restore()


def _old_end_card(c, tl, t, end):
    u = clamp((t - end["t0"]) / 0.35)
    c.drawRect(skia.Rect.MakeWH(W, H), fill((40, 26, 20), 200 * u))
    k = ease_back(u)
    c.save()
    c.translate(W / 2 - 40, 960)
    c.scale(k, k)
    shape(c, rrect(-420, -330, 420, 260, 30), (244, 228, 188), outline=(110, 70, 40), w=10, a=255 * u)
    c.restore()
    draw_logo(c, W / 2 - 40, 790, 0.9 * k, 255 * u)
    f = font("lilita", 84)
    tw = f.measureText(end["text"])
    if tw > 760:
        f = font("lilita", 84 * 760 / tw)
    text(c, end["text"], W / 2 - 40, 1010, f, (150, 54, 36), a=255 * clamp((t - end["t0"] - 0.25) / 0.3))


def render_frame(tl: dict, t: float, scale: float = 1.0, info: dict | None = None, overlays: bool = True) -> np.ndarray:
    w, h = int(round(W * scale)), int(round(H * scale))
    a = np.zeros((h, w, 4), dtype=np.uint8)
    surf = skia.Surface(a, colorType=skia.kBGRA_8888_ColorType)
    c = surf.getCanvas()
    c.scale(scale, scale)
    draw_frame(c, tl, t, info, overlays)
    return a


def save_png(a: np.ndarray, path: Path, size: tuple | None = None, quality: int = 90) -> None:
    from PIL import Image
    img = Image.fromarray(a[..., [2, 1, 0]])
    if size:
        img = img.resize(size, Image.LANCZOS)
    path.parent.mkdir(parents=True, exist_ok=True)
    if str(path).lower().endswith(".jpg"):
        img.save(path, quality=quality)
    else:
        img.save(path)


# ================================================================ shots -> video
def frame_ranges(tl: dict, fps: int) -> list[tuple[int, int]]:
    total = int(round(tl["duration"] * fps))
    starts = [0] + [int(round(sh["t0"] * fps)) for sh in tl["shots"][1:]]
    ends = starts[1:] + [total]
    return list(zip(starts, ends))


def render_shot(tl_path: str, index: int, out_path: str, scale: float, fps: int, step: int = 1) -> dict:
    """Draws one shot and encodes it (no sound). Runs in its own process."""
    if os.environ.get("TOON_LOW_PRIORITY") == "1":
        _lower_priority()
    tl = json.loads(Path(tl_path).read_text(encoding="utf-8"))
    f0, f1 = frame_ranges(tl, fps)[index]
    w, h = int(round(W * scale)), int(round(H * scale))
    out = Path(out_path)
    tmp = out.with_suffix(".part.mp4")
    cmd = [paths.ffmpeg(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{w}x{h}", "-r", str(fps // step),
           "-i", "-", "-c:v", "libx264", "-preset", "medium" if scale >= 1 else "veryfast", "-crf", "18" if scale >= 1 else "26",
           "-pix_fmt", "yuv420p", "-threads", "2", str(tmp)]
    import subprocess
    p = subprocess.Popen([str(x) for x in cmd], stdin=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=paths.NO_WINDOW)
    n = 0
    stats = {"frames": 0, "std_min": 999.0, "diff_max": 0.0}
    prev = None
    try:
        for fi in range(f0, f1, step):
            a = render_frame(tl, fi / fps, scale)
            p.stdin.write(a.tobytes())
            n += 1
            if n % 5 == 1 and (fi - f0) * step >= 9:            # skip the fade-in frames at the start of a shot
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
    stats["frames"] = n
    return stats


def _lower_priority() -> None:
    try:
        import ctypes
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x00004000)  # below normal
    except Exception:
        pass
