"""Quiet background life (2026-12-01, second look upgrade): birds crossing the sky, chimney smoke over a town, tiny
people walking far away, flags stirring, dust floating in a room's window light and candles that flicker.

Everything here is small, slow and far from the action so it makes a scene feel alive without pulling the eye from
the story. It is drawn in world space right after the background (hscenes.live), and it is the same for the same
scene every time (seeded by the scene)."""
from __future__ import annotations

import math
import random

import skia

from .draw import INK, fill, line, oval, shade, stroke
from .scenes import FLOOR_Y, WORLD_W

TOWNS = {"city_old", "city_timber", "city_italian"}
WINDOWS = {"hall": (330, 1130), "palace": (330, 1130), "church": (330, 1130), "cabin": (980,), "workshop": (980,),
           "bakery": (980,), "office": (1060,), "room": (1060,), "lab": (1060,), "print_shop": (470, 1670),
           "scriptorium": (520, 1720)}
SCONCES = {"hall": ((530, 960), (930, 960), (1350, 900)), "palace": ((530, 960), (930, 960), (1350, 900)),
           "church": ((530, 960), (930, 960), (1350, 900))}


def _seed(spec: dict) -> int:
    from .hscenes import scene_key
    return int(scene_key(spec)[:8], 16)


def draw(c: skia.Canvas, t: float, spec: dict) -> None:
    if t is None:
        return
    kind = spec.get("type")
    if kind == "outdoor":
        _outdoor(c, t, spec)
    elif kind == "indoor":
        _indoor(c, t, spec)


# ---------------------------------------------------------------- outside
def _outdoor(c, t, spec):
    from .hscenes import HORIZON
    sky = spec.get("sky", "day")
    if sky == "space":
        return
    r = random.Random(_seed(spec))
    far = spec.get("far", "hills")
    if sky in ("day", "dawn", "dusk") and spec.get("weather", "none") in ("none", "fog"):
        _birds(c, t, r, sky)
    if far in TOWNS:
        _smoke(c, t, r, HORIZON, sky)
        if sky != "night":
            _walkers(c, t, r, HORIZON)


def _birds(c, t, r, sky):
    """Two small flocks gliding across the sky, wings flapping, every ~14 s."""
    k = (60, 60, 76) if sky == "day" else (50, 36, 40)
    for f in range(2):
        period = r.uniform(12, 18)
        y0 = r.uniform(380, 820)
        d = 1 if r.random() < 0.5 else -1
        ph = r.uniform(0, period)
        u = ((t + ph) % period) / period
        x0 = -200 + u * (WORLD_W + 400)
        if d < 0:
            x0 = WORLD_W - x0
        for i in range(r.randint(3, 5)):
            bx = x0 - d * (i * 46 + (i % 2) * 12)
            by = y0 + abs(i - 1.5) * 18 + math.sin(t * 1.3 + i) * 6
            flap = math.sin(t * 9 + i * 1.7)
            w = 15
            p = skia.Path()
            p.moveTo(bx - w, by - 6 * flap)
            p.quadTo(bx - w * 0.4, by - 8 * flap - 4, bx, by)
            p.quadTo(bx + w * 0.4, by - 8 * flap - 4, bx + w, by - 6 * flap)
            c.drawPath(p, stroke(k, 4, 200))


def _smoke(c, t, r, horizon, sky):
    """Thin smoke rising and leaning in the breeze from a few chimneys in the town."""
    k = (236, 234, 230) if sky != "night" else (110, 110, 130)
    for _ in range(3):
        x = r.uniform(150, WORLD_W - 150)
        y = horizon - r.uniform(190, 260)
        for j in range(7):
            u = ((t * 0.22 + j / 7 + x * 0.001) % 1.0)
            px = x + u * 70 + math.sin(t * 0.8 + j) * 8
            py = y - u * 260
            rad = 12 + u * 34
            c.drawPath(oval(px, py, rad, rad * 0.8), fill(k, 120 * (1 - u) * min(1.0, u * 6)))


def _walkers(c, t, r, horizon):
    """Tiny townsfolk strolling along the far street, each a coloured stick of a body with a head."""
    for _ in range(4):
        speed = r.uniform(14, 26) * (1 if r.random() < 0.5 else -1)
        x = (r.uniform(0, WORLD_W) + t * speed) % (WORLD_W + 200) - 100
        y = horizon + r.uniform(4, 24)
        s = 0.9 + (y - horizon) / 100
        body = r.choice([(150, 62, 58), (66, 96, 150), (74, 120, 84), (128, 96, 64), (110, 74, 120)])
        bob = abs(math.sin(t * 6 + x)) * 2
        c.drawPath(oval(x, y - 20 * s - bob, 7 * s, 14 * s), fill(shade(body, 0.85), 220))
        c.drawCircle(x, y - 40 * s - bob, 6 * s, fill((236, 214, 190), 220))
        step = math.sin(t * 6 + x) * 4 * s
        line(c, x - 2, y - 8 * s, x - 2 + step, y, shade(body, 0.5), 3, 200)
        line(c, x + 2, y - 8 * s, x + 2 - step, y, shade(body, 0.5), 3, 200)


# ---------------------------------------------------------------- inside
def _indoor(c, t, spec):
    style = spec.get("style", "room")
    r = random.Random(_seed(spec))
    for wx in WINDOWS.get(style, ()):                                     # dust drifting through the window light
        for i in range(14):
            x0 = wx + r.uniform(0, 320)
            y0 = r.uniform(700, FLOOR_Y - 60)
            sp = r.uniform(6, 14)
            x = x0 + math.sin(t * 0.3 + i) * 30 + ((y0 - 700) / 1100) * 240
            y = y0 - (t * sp) % 160 + 80
            a = 120 * (0.5 + 0.5 * math.sin(t * 1.1 + i * 2.3))
            c.drawCircle(x, y, r.uniform(2.5, 4.5), fill((255, 244, 210), a))
    for x, y in SCONCES.get(style, ()):                                   # candles flicker
        fl = 0.5 + 0.5 * math.sin(t * 13 + x) * math.sin(t * 7.3 + y)
        c.drawCircle(x, y - 44, 70 + 10 * fl, fill((255, 210, 120), 26 + 20 * fl))
        c.drawPath(oval(x + math.sin(t * 11 + x) * 2, y - 46 - 3 * fl, 7, 13 + 4 * fl), fill((255, 236, 150), 230))
        c.drawPath(oval(x, y - 42, 3, 6), fill(INK, 120))
