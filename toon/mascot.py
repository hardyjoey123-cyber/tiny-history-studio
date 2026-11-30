"""Professor Hoot, the show's little owl (added 2026-11-29, Joey: "do them all").

He pops in from the left edge once per episode (script "mascot": {"line": n, "mood": ...}) to react to the biggest
moment, the way a friend watching with you would: gasp, laugh, think or wow. A face people see in every video makes the
channel easier to remember than a voice alone. Drawn from code like everything else; never talks.
"""
from __future__ import annotations

import math

import skia

from .draw import INK, WHITE, clamp, ease_back, ease_in_out, fill, font, line, oval, poly, rrect, shape, stroke, text

MOODS = ("gasp", "laugh", "think", "wow")
DUR = 2.6                     # seconds on screen
FEATHER, BELLY, BEAK, CAP = (150, 102, 64), (236, 214, 170), (246, 168, 48), (44, 40, 58)


def draw_owl(c, x: float, y: float, s: float, mood: str, t: float, a: float = 255) -> None:
    """The owl standing with his feet at (x, y), size s (1 = about 300 px tall). t = seconds since he arrived."""
    c.save()
    c.translate(x, y)
    bob = math.sin(t * 9) * 6 if mood == "laugh" else math.sin(t * 3) * 3
    c.scale(s, s * (1 + 0.03 * math.sin(t * 6)))
    c.translate(0, bob)
    tilt = {"think": -8, "laugh": 6 * math.sin(t * 12), "gasp": 0, "wow": 3}.get(mood, 0)
    c.rotate(tilt)
    # feet and body
    for fx in (-34, 34):
        shape(c, oval(fx, -6, 26, 10), BEAK, w=5, a=a)
    shape(c, oval(0, -130, 112, 128), FEATHER, w=8, a=a)
    shape(c, oval(0, -104, 72, 86), BELLY, w=0, a=a)
    for k in range(3):                                   # little belly feathers
        for j in (-1, 0, 1):
            p = skia.Path()
            cx_, cy_ = j * 30 + (15 if k % 2 else 0), -130 + k * 30
            p.moveTo(cx_ - 12, cy_)
            p.quadTo(cx_, cy_ + 12, cx_ + 12, cy_)
            c.drawPath(p, stroke((200, 170, 120), 4, a))
    # wings: one comes up to the chin when thinking, both fly up for gasp/wow
    up = {"gasp": 1.0, "wow": 0.8, "laugh": 0.35, "think": 0.0}.get(mood, 0)
    for side in (-1, 1):
        c.save()
        c.translate(side * 98, -150)
        ang = -side * (15 + 95 * up * ease_back(clamp(t / 0.35)))    # skia turns clockwise: minus swings the wing outward
        if mood == "think" and side == 1:
            ang = 150                                                  # one wing up to the chin
        c.rotate(ang)
        shape(c, oval(0, 50, 30, 66), (128, 84, 52), w=7, a=a)
        c.restore()
    # ear tufts and the professor's cap
    for side in (-1, 1):
        shape(c, poly([(side * 50, -240), (side * 96, -300), (side * 92, -228)]), FEATHER, w=7, a=a)
    shape(c, poly([(-92, -268), (0, -306), (92, -268), (0, -232)]), CAP, w=6, a=a)
    shape(c, rrect(-46, -262, 46, -232, 6), CAP, w=6, a=a)
    line(c, 80, -268, 96, -214, (250, 200, 60), 6, a)
    c.drawCircle(96, -208, 9, fill((250, 200, 60), a))
    # eyes
    blink = 1.0 if (t % 2.3) > 2.18 else 0.0
    for side in (-1, 1):
        ex, ey = side * 44, -176
        shape(c, oval(ex, ey, 40, 40), (250, 236, 200), w=6, a=a)
        if mood == "laugh" or blink:
            p = skia.Path()
            p.moveTo(ex - 24, ey + 6)
            p.quadTo(ex, ey - 22, ex + 24, ey + 6)
            c.drawPath(p, stroke(INK, 8, a))
        else:
            r = {"gasp": 9, "wow": 16, "think": 13}.get(mood, 13)
            lx = 10 if mood == "think" else 4
            ly = -10 if mood == "think" else 0
            c.drawCircle(ex + lx, ey + ly, r, fill(INK, a))
            c.drawCircle(ex + lx - r * 0.35, ey + ly - r * 0.35, r * 0.35, fill(WHITE, a))
            if mood == "wow":
                c.drawCircle(ex + lx + 6, ey + 7, 4, fill(WHITE, a))
        # brows
        by = -222 - (12 if mood in ("gasp", "wow") else 0)
        tilt_ = (-10 if mood == "think" and side < 0 else 8 * side if mood == "gasp" else 0)
        line(c, ex - 26, by + tilt_ * 0.5, ex + 26, by - tilt_ * 0.5, (96, 60, 36), 9, a)
    # beak: open for gasp / laugh / wow
    open_ = {"gasp": 1.0, "laugh": 0.7 + 0.3 * abs(math.sin(t * 12)), "wow": 0.6, "think": 0.0}.get(mood, 0)
    shape(c, poly([(-18, -150), (18, -150), (0, -122)]), BEAK, w=5, a=a)
    if open_ > 0.05:
        shape(c, poly([(-14, -126), (14, -126), (0, -126 + 26 * open_)]), (230, 130, 40), w=5, a=a)
    c.restore()
    # a symbol over his head
    sym = {"gasp": "!", "think": "?", "wow": "!!", "laugh": "HA!"}.get(mood)
    if sym and t > 0.25:
        k = ease_back(clamp((t - 0.25) / 0.3))
        f = font("lilita", 84 * s)
        rgb = (120, 200, 255) if mood == "think" else (255, 222, 70)
        c.save()
        c.translate(x + 120 * s, y - 330 * s)
        c.scale(k, k)
        text(c, sym, 0, 0, f, rgb, INK, 10, a=a)
        c.restore()


def draw_visit(c, mood: str, u: float, w: int, h: int) -> None:
    """One visit (top-left corner, clear of people and captions): slides in from the left edge, reacts, slides back out. u = seconds since the visit started."""
    if not (0 <= u < DUR):
        return
    k_in = ease_back(clamp(u / 0.35))
    k_out = ease_in_out(clamp((u - (DUR - 0.35)) / 0.35))
    s = 0.62
    x = -150 + (260 * k_in) - 260 * k_out
    y = 345                    # top-left corner, in the sky above the people and below the phone's top icons
    draw_owl(c, x, y, s, mood if mood in MOODS else "gasp", u)
