"""The reusable locations. Each one is a 1600 x 2850 "world" the camera moves around in.

Every location has three parts:
  back(c, ctx)      everything that never moves (recorded once, replayed every frame)
  live(c, t, ctx)   things that move behind the characters (dust, buses, clock hands)
  front(c, t, ctx)  dark shapes close to the camera, drawn over the characters
ctx carries the day number and the time of day ("day", "dusk", "night").
"""
from __future__ import annotations

import math
import random

import skia

from .draw import INK, WHITE, fill, font, line, linear, mix, oval, poly, radial, rrect, shade, shape, stroke, text

WORLD_W, WORLD_H, FLOOR_Y = 1600, 2850, 1800
STAGE_X0, STAGE_X1 = 300, 1300          # script x 0..1 maps onto this part of the floor


def stage_x(x: float) -> float:
    return STAGE_X0 + x * (STAGE_X1 - STAGE_X0)


def _soft(c, path, rgb, w=5, a=255):
    shape(c, path, rgb, outline=shade(rgb, 0.55), w=w, a=a)


# ================================================================ 1. inside the lost-and-found box
CARD = (201, 154, 104)


def box_back(c, ctx):
    c.drawRect(skia.Rect.MakeWH(WORLD_W, WORLD_H), linear((0, 0), (0, 600), [(196, 208, 214), (226, 226, 214)]))   # room above the box
    c.drawCircle(820, 40, 520, radial((820, 40), 520, [(255, 244, 196, 230), (255, 244, 196, 0)]))                # ceiling lamp glow
    for s in (-1, 1):                                                                                             # open flaps
        x = 800 + s * 800
        _soft(c, poly([(x, 470), (x - s * 330, 470), (x - s * 150, 90), (x + s * 60, 60)]), shade(CARD, 0.92), 7)
    c.drawRect(skia.Rect.MakeLTRB(0, 440, WORLD_W, FLOOR_Y + 4), linear((0, 440), (0, FLOOR_Y), [shade(CARD, 0.74), CARD]))
    for x in range(40, WORLD_W, 44):                                                                              # corrugation
        line(c, x, 450, x, FLOOR_Y, shade(CARD, 0.9), 4, 120)
    f = font("impact.ttf", 150)
    text(c, "LOST & FOUND", 560, 760, f, shade(CARD, 0.7), a=210, align="center")
    text(c, "BIN 13", 420, 900, font("impact.ttf", 96), shade(CARD, 0.7), a=190)
    _tally(c, ctx.get("day", 412))
    floor = poly([(190, FLOOR_Y), (1410, FLOOR_Y), (WORLD_W, 2000), (WORLD_W, WORLD_H), (0, WORLD_H), (0, 2000)])
    c.drawPath(floor, linear((0, FLOOR_Y), (0, WORLD_H), [shade(CARD, 1.12), shade(CARD, 0.82)]))
    _soft(c, poly([(0, 440), (190, 560), (190, FLOOR_Y), (0, 2000)]), shade(CARD, 0.66), 6)
    _soft(c, poly([(WORLD_W, 440), (1410, 560), (1410, FLOOR_Y), (WORLD_W, 2000)]), shade(CARD, 0.7), 6)
    line(c, 190, FLOOR_Y, 1410, FLOOR_Y, shade(CARD, 0.5), 7)
    c.drawPath(poly([(700, FLOOR_Y), (860, FLOOR_Y), (990, WORLD_H), (640, WORLD_H)]), fill((226, 196, 140), 150))  # packing tape
    c.drawRect(skia.Rect.MakeLTRB(0, 425, WORLD_W, 470), fill(shade(CARD, 1.15)))                                 # rim of the box
    line(c, 0, 470, WORLD_W, 470, shade(CARD, 0.5), 6)
    # things nobody came back for, piled against the back wall (muted so the cast stands out)
    m = lambda rgb: mix(rgb, CARD, 0.38)
    _soft(c, rrect(205, 1500, 345, 1800, 40), m((70, 150, 90)), 6)                                                # rain boot
    _soft(c, rrect(205, 1700, 460, 1806, 44), m((70, 150, 90)), 6)
    _soft(c, rrect(196, 1480, 354, 1530, 16), m((50, 120, 70)), 6)
    _soft(c, oval(520, 1740, 62, 62), m((206, 222, 80)), 6)                                                       # tennis ball
    arc = skia.Path()
    arc.moveTo(470, 1712)
    arc.quadTo(520, 1748, 572, 1716)
    c.drawPath(arc, stroke(WHITE, 6, 150))
    for i, k in enumerate(((176, 80, 90), (238, 226, 200), (176, 80, 90), (238, 226, 200))):                      # folded scarf
        _soft(c, rrect(1130, 1640 + i * 40, 1400, 1690 + i * 40, 18), m(k), 5)
    _soft(c, rrect(960, 1690, 1120, 1806, 8), m((90, 110, 170)), 6)                                               # a book
    line(c, 985, 1700, 985, 1800, m((240, 240, 230)), 6)
    cap = skia.Path()                                                                                             # baseball cap
    cap.moveTo(640, 1800)
    cap.cubicTo(640, 1690, 820, 1690, 820, 1800)
    cap.close()
    _soft(c, cap, m((230, 120, 60)), 6)
    _soft(c, rrect(800, 1776, 900, 1806, 12), m((200, 96, 44)), 5)


def _tally(c, day: int):
    rnd = random.Random(13)
    ink = shade(CARD, 0.42)
    text(c, f"DAY {day}", 1128, 610, font("comicbd.ttf", 84), ink, a=235)
    groups, rest = divmod(max(0, day), 5)
    cols, cell = 11, 46
    for g in range(groups + (1 if rest else 0)):
        n = 5 if g < groups else rest
        gx = 880 + (g % cols) * cell + rnd.uniform(-2, 2)
        gy = 650 + (g // cols) * 62 + rnd.uniform(-3, 3)
        for k in range(min(n, 4)):
            line(c, gx + k * 7, gy + rnd.uniform(-2, 2), gx + k * 7 + rnd.uniform(-2, 2), gy + 40, ink, 3.2, 215)
        if n == 5:
            line(c, gx - 5, gy + 32, gx + 27, gy + 8, ink, 3.2, 215)


def box_live(c, t, ctx):
    c.drawPath(poly([(560, 470), (1060, 470), (930, 2100), (250, 2100)]), fill((255, 240, 170), 30))               # light from the open top
    rnd = random.Random(7)
    for _ in range(26):                                                                                           # dust in the light
        bx, by, sp, ph, r = rnd.uniform(330, 980), rnd.uniform(500, 1900), rnd.uniform(8, 22), rnd.uniform(0, 6.28), rnd.uniform(3, 7)
        y = 500 + (by + t * sp) % 1450
        x = bx + math.sin(t * 0.5 + ph) * 26 - (y - 500) * 0.12
        c.drawCircle(x, y, r, fill((255, 250, 220), 120 + 80 * math.sin(t * 1.3 + ph)))


def box_front(c, t, ctx):
    dark = shade(CARD, 0.36)
    sn = skia.Path()                                                                                              # a sneaker close to the camera
    sn.moveTo(-60, 2860)
    sn.cubicTo(-60, 2500, 40, 2420, 190, 2440)
    sn.cubicTo(300, 2560, 420, 2600, 470, 2700)
    sn.cubicTo(490, 2760, 480, 2820, 470, 2860)
    sn.close()
    c.drawPath(sn, fill(dark, 242))
    for i in range(3):
        line(c, 200 + i * 60, 2500 + i * 44, 250 + i * 60, 2470 + i * 44, shade(CARD, 0.55), 12, 230)
    c.drawPath(oval(1500, 2800, 250, 190), fill(dark, 242))                                                       # ball of wool
    for i in range(4):
        a = skia.Path()
        a.moveTo(1290, 2700 + i * 40)
        a.quadTo(1480, 2610 + i * 36, 1640, 2700 + i * 30)
        c.drawPath(a, stroke(shade(CARD, 0.5), 9, 220))


# ================================================================ 2. the shelf, looking out at the bus station
SKY = {"day": [(120, 196, 240), (214, 238, 250)], "dusk": [(250, 150, 110), (255, 214, 150)], "night": [(22, 28, 66), (58, 60, 110)]}
WIN = (350, 520, 1250, 1500)


def shelf_back(c, ctx):
    tod = ctx.get("time", "day")
    c.drawRect(skia.Rect.MakeWH(WORLD_W, WORLD_H), linear((0, 0), (0, FLOOR_Y), [(70, 110, 120), (112, 150, 150)]))
    for x in range(0, WORLD_W, 200):
        line(c, x, 0, x, FLOOR_Y, (64, 102, 112), 5, 110)
    x0, y0, x1, y1 = WIN
    win = skia.Path()
    win.moveTo(x0, y1)
    win.lineTo(x0, y0 + 300)
    win.cubicTo(x0, y0 - 100, x1, y0 - 100, x1, y0 + 300)
    win.lineTo(x1, y1)
    win.close()
    c.save()
    c.clipPath(win, True)
    c.drawRect(skia.Rect.MakeLTRB(x0, y0 - 100, x1, y1), linear((0, y0), (0, y1), SKY.get(tod, SKY["day"])))
    if tod == "night":
        rnd = random.Random(3)
        for _ in range(40):
            c.drawCircle(rnd.uniform(x0, x1), rnd.uniform(y0 - 60, y1 - 400), rnd.uniform(2, 4.5), fill(WHITE, 220))
        c.drawCircle(1050, 720, 62, fill((250, 244, 214)))
    else:
        c.drawCircle(1030, 760, 80, fill((255, 240, 170) if tod == "day" else (255, 196, 120)))
        for cx_, cy_ in ((520, 700), (860, 640)):
            for dx in (-60, 0, 60):
                c.drawCircle(cx_ + dx, cy_ + abs(dx) * 0.2, 50, fill(WHITE, 215))
    city = (86, 118, 150) if tod != "night" else (30, 36, 80)
    rnd = random.Random(5)
    x = x0
    while x < x1:
        w, h = rnd.randint(80, 150), rnd.randint(180, 420)
        c.drawRect(skia.Rect.MakeLTRB(x, y1 - 150 - h, x + w, y1), fill(city))
        for wy in range(int(y1 - 130 - h), int(y1 - 180), 46):
            for wx in range(int(x + 14), int(x + w - 20), 34):
                if rnd.random() < (0.75 if tod == "night" else 0.3):
                    c.drawRect(skia.Rect.MakeXYWH(wx, wy, 16, 22), fill((255, 226, 130), 230 if tod == "night" else 120))
        x += w + 6
    c.drawRect(skia.Rect.MakeLTRB(x0, y1 - 150, x1, y1), fill((92, 96, 110)))                                    # the road
    c.restore()
    c.drawPath(win, stroke((228, 220, 200), 30))
    c.drawPath(win, stroke(INK, 6))
    line(c, 800, y0 - 50, 800, y1, (228, 220, 200), 18)
    line(c, x0, 1000, x1, 1000, (228, 220, 200), 18)
    shape(c, rrect(x0 - 50, y1 - 6, x1 + 50, y1 + 44, 10), (228, 220, 200), w=6)
    for x in (1040, 1490):                                                                                        # hanging sign
        line(c, x, 0, x, 250, INK, 7)
    shape(c, rrect(960, 240, 1570, 410, 18), (232, 92, 70), w=8)
    text(c, "LOST & FOUND", 1265, 358, font("impact.ttf", 92), WHITE)
    shape(c, oval(190, 700, 128, 128), (236, 226, 200), w=10)                                                     # station clock (hands are live)
    for k in range(12):
        a = math.radians(k * 30)
        line(c, 190 + math.sin(a) * 100, 700 - math.cos(a) * 100, 190 + math.sin(a) * 114, 700 - math.cos(a) * 114, INK, 6)
    wood = (176, 122, 78)
    c.drawRect(skia.Rect.MakeLTRB(0, FLOOR_Y, WORLD_W, WORLD_H), fill((40, 46, 64)))                              # under the shelf
    for i, (label, k) in enumerate((("HATS", (214, 150, 88)), ("KEYS", (150, 176, 120)), ("MISC", (196, 140, 170)))):
        bx = 90 + i * 500
        shape(c, rrect(bx, 2190, bx + 420, 2760, 14), shade(k, 0.72), w=7)
        shape(c, rrect(bx + 100, 2300, bx + 320, 2410, 8), (240, 232, 210), w=5)
        text(c, label, bx + 210, 2384, font("impact.ttf", 76), INK)
    c.drawRect(skia.Rect.MakeLTRB(0, FLOOR_Y - 6, WORLD_W, 1960), linear((0, FLOOR_Y), (0, 1960), [shade(wood, 1.16), wood]))
    for x in range(120, WORLD_W, 330):
        line(c, x, 1830, x + 190, 1836, shade(wood, 0.84), 5, 160)
    c.drawRect(skia.Rect.MakeLTRB(0, 1960, WORLD_W, 2070), fill(shade(wood, 0.66)))
    line(c, 0, 1960, WORLD_W, 1960, INK, 7)
    line(c, 0, 2070, WORLD_W, 2070, INK, 7)
    line(c, 0, FLOOR_Y - 6, WORLD_W, FLOOR_Y - 6, shade(wood, 0.5), 6)
    if tod == "night":
        c.drawRect(skia.Rect.MakeWH(WORLD_W, WORLD_H), fill((18, 22, 60), 90))


def shelf_live(c, t, ctx):
    x0, y0, x1, y1 = WIN
    c.save()
    c.clipRect(skia.Rect.MakeLTRB(x0 + 14, y1 - 420, x1 - 14, y1 - 6))
    cycle = 9.0
    u = (t + 2.5) % cycle / 4.2                                                                                   # a bus crosses every few seconds
    if u < 1:
        bx = x0 - 560 + u * (x1 - x0 + 700)
        by = y1 - 60 + math.sin(t * 9) * 3
        shape(c, rrect(bx, by - 250, bx + 520, by - 30, 30), (240, 96, 64), w=7)
        for i in range(4):
            shape(c, rrect(bx + 34 + i * 118, by - 220, bx + 128 + i * 118, by - 130, 10), (190, 230, 246), w=5)
        line(c, bx, by - 96, bx + 520, by - 96, WHITE, 12)
        for wx in (bx + 110, bx + 410):
            shape(c, oval(wx, by - 30, 44, 44), (50, 50, 64), w=6)
            c.drawCircle(wx, by - 30, 16, fill((200, 200, 210)))
    c.restore()
    line(c, 800, y1 - 420, 800, y1, (228, 220, 200), 18)
    m, h = t * 6 + 40, t * 0.5 + 200
    for ang, ln, w in ((h, 60, 12), (m, 92, 8)):
        a = math.radians(ang)
        line(c, 190, 700, 190 + math.sin(a) * ln, 700 - math.cos(a) * ln, INK, w)
    c.drawCircle(190, 700, 11, fill((226, 74, 62)))


def shelf_front(c, t, ctx):
    for i, x in enumerate((60, 150)):                                                                             # scarf fringe hanging from the shelf above
        sway = math.sin(t * 1.1 + i) * 14
        p = skia.Path()
        p.moveTo(x, -20)
        p.quadTo(x + sway, 300, x + sway * 1.6, 560 + i * 60)
        c.drawPath(p, stroke((120, 44, 60), 46, 235))


# ================================================================ 3. the floor under the bench
def floor_back(c, ctx):
    c.drawRect(skia.Rect.MakeWH(WORLD_W, WORLD_H), linear((0, 0), (0, FLOOR_Y), [(26, 30, 56), (58, 66, 104)]))
    c.drawRect(skia.Rect.MakeLTRB(0, 1700, WORLD_W, FLOOR_Y), fill((44, 50, 84)))                                 # skirting board
    c.drawRect(skia.Rect.MakeLTRB(0, FLOOR_Y, WORLD_W, WORLD_H), linear((0, FLOOR_Y), (0, WORLD_H), [(92, 102, 138), (56, 62, 96)]))
    for i in range(1, 7):
        y = FLOOR_Y + i * i * 30
        line(c, 0, y, WORLD_W, y, (50, 56, 90), 5, 170)
    for i in range(-6, 16):
        line(c, 800 + (i * 160 - 800) * 0.55, FLOOR_Y, i * 160 + (i * 160 - 800) * 0.9, WORLD_H, (50, 56, 90), 5, 170)
    c.drawPath(poly([(1010, FLOOR_Y), (1600, FLOOR_Y), (1600, 2400), (700, WORLD_H), (300, WORLD_H)]), fill((255, 226, 160), 40))
    wood = (104, 70, 52)
    c.drawRect(skia.Rect.MakeLTRB(-10, 250, WORLD_W + 10, 640), fill(wood))                                       # underside of the bench
    for y in (370, 510):
        line(c, 0, y, WORLD_W, y, shade(wood, 0.7), 8)
    line(c, 0, 640, WORLD_W, 640, INK, 8)
    c.drawRect(skia.Rect.MakeLTRB(0, 0, WORLD_W, 250), fill((18, 20, 40)))
    for x in (110, 1380):
        shape(c, rrect(x, 640, x + 120, FLOOR_Y + 14, 10), (70, 76, 100), w=7)
        shape(c, rrect(x - 30, FLOOR_Y - 20, x + 150, FLOOR_Y + 26, 12), (58, 62, 86), w=7)
    gum = skia.Path()                                                                                             # old chewing gum
    gum.moveTo(1010, 640)
    gum.cubicTo(1010, 720, 1080, 700, 1090, 800)
    gum.cubicTo(1100, 700, 1190, 730, 1190, 640)
    gum.close()
    shape(c, gum, (240, 130, 170), w=6)
    shape(c, oval(430, FLOOR_Y + 30, 46, 16), (236, 190, 70), w=5)                                                # a lost coin
    shape(c, oval(1230, FLOOR_Y + 60, 34, 12), (200, 60, 60), w=5)                                                # bottle cap


def floor_live(c, t, ctx):
    for i in range(2):                                                                                            # people walking past, far away
        u = ((t * 0.16 + i * 0.55) % 1.6) / 1.0
        if u < 1:
            x = -200 + u * 2000 if i == 0 else 1800 - u * 2000
            step = math.sin(t * 5 + i * 2)
            for s in (-1, 1):
                fx = x + s * 46 + step * s * 30
                c.drawRect(skia.Rect.MakeLTRB(fx - 26, 660, fx + 26, 1690), fill((20, 24, 46), 205))
                c.drawPath(rrect(fx - 34, 1668 - max(0, step * s) * 22, fx + 74 * (1 if i == 0 else -1) + (0 if i == 0 else 40),
                                 1712 - max(0, step * s) * 22, 18), fill((20, 24, 46), 205))
    bx = 900 + math.sin(t * 0.35) * 240                                                                           # a dust bunny rolling about
    for k in range(7):
        a = k * 0.9 + t * 0.8
        c.drawCircle(bx + math.cos(a) * 20, FLOOR_Y + 110 + math.sin(a) * 14, 26, fill((150, 156, 180), 120))


def floor_front(c, t, ctx):
    for x, y, r in ((120, 2760, 150), (300, 2830, 110), (1480, 2790, 170)):
        for k in range(6):
            c.drawCircle(x + math.cos(k * 1.1) * r * 0.5, y + math.sin(k * 1.7) * r * 0.3, r * 0.6, fill((30, 34, 60), 215))


# ================================================================ 4. the counter top
def counter_back(c, ctx):
    wall = (86, 132, 112)
    c.drawRect(skia.Rect.MakeWH(WORLD_W, WORLD_H), linear((0, 0), (0, FLOOR_Y), [shade(wall, 0.72), wall]))
    for x in range(0, WORLD_W, 120):
        c.drawRect(skia.Rect.MakeXYWH(x, 0, 60, FLOOR_Y), fill(shade(wall, 0.92), 150))
    wood = (150, 100, 66)
    shape(c, rrect(120, 300, 1480, 1180, 12), shade(wood, 0.6), w=8)                                              # pigeon holes with lost things
    rnd = random.Random(21)
    cols = [(226, 62, 58), (250, 196, 46), (64, 118, 204), (150, 176, 120), (232, 150, 190), (240, 240, 230)]
    for r in range(3):
        for k in range(5):
            x, y = 150 + k * 262, 330 + r * 280
            c.drawRect(skia.Rect.MakeXYWH(x, y, 240, 250), fill(shade(wood, 0.38)))
            kind = rnd.randint(0, 3)
            col_ = mix(rnd.choice(cols), wall, 0.4)
            if kind == 0:
                _soft(c, oval(x + 120, y + 190, 70, 56), col_, 5)
            elif kind == 1:
                _soft(c, rrect(x + 50, y + 110, x + 190, y + 246, 16), col_, 5)
            elif kind == 2:
                _soft(c, rrect(x + 30, y + 190, x + 210, y + 246, 20), col_, 5)
                _soft(c, rrect(x + 60, y + 150, x + 180, y + 200, 20), mix(col_, WHITE, 0.3), 5)
            c.drawRect(skia.Rect.MakeXYWH(x + 80, y - 6, 80, 30), fill((240, 232, 210)))
    shape(c, rrect(560, 1260, 1040, 1420, 14), (240, 232, 210), w=7)
    text(c, "TAKE A NUMBER", 800, 1368, font("impact.ttf", 70), INK)
    c.drawCircle(800, 1500, 700, radial((800, 1500), 700, [(255, 236, 170, 70), (255, 236, 170, 0)]))
    c.drawRect(skia.Rect.MakeLTRB(0, FLOOR_Y - 6, WORLD_W, 2200), linear((0, FLOOR_Y), (0, 2200), [shade(wood, 1.2), wood]))
    c.drawRect(skia.Rect.MakeLTRB(0, 2200, WORLD_W, WORLD_H), fill(shade(wood, 0.6)))
    line(c, 0, FLOOR_Y - 6, WORLD_W, FLOOR_Y - 6, shade(wood, 0.45), 6)
    line(c, 0, 2200, WORLD_W, 2200, INK, 8)
    for x in range(60, WORLD_W, 380):
        line(c, x, 1900 + (x % 90), x + 240, 1906 + (x % 90), shade(wood, 0.85), 5, 150)
    shape(c, rrect(140, FLOOR_Y - 26, 320, FLOOR_Y + 10, 10), (70, 76, 100), w=6)                                 # ticket spike
    line(c, 230, FLOOR_Y - 26, 230, FLOOR_Y - 330, (156, 162, 178), 7)
    for i in range(5):
        c.save()
        c.translate(230, FLOOR_Y - 60 - i * 34)
        c.rotate((i * 37) % 23 - 11)
        shape(c, rrect(-70, -14, 70, 14, 4), (246, 238, 214) if i % 2 else (255, 214, 190), w=4)
        c.restore()


def counter_live(c, t, ctx):
    ding = ctx.get("bell_t")
    press = 0.0
    if ding is not None and 0 <= t - ding < 1.2:
        press = max(0.0, 1 - (t - ding) / 0.25)
        for k in range(3):                                                                                        # rings of sound
            u = (t - ding) / 1.2 + k * 0.12
            if 0 < u < 1:
                c.drawCircle(1290, FLOOR_Y - 190, 150 + u * 300, stroke((255, 240, 170), 10, 200 * (1 - u)))
    brass = (236, 186, 70)
    shape(c, rrect(1090, FLOOR_Y - 40, 1490, FLOOR_Y + 14, 22), (70, 76, 100), w=7)                               # the service bell
    dome = skia.Path()
    dome.moveTo(1120, FLOOR_Y - 40)
    dome.cubicTo(1120, FLOOR_Y - 300, 1460, FLOOR_Y - 300, 1460, FLOOR_Y - 40)
    dome.close()
    shape(c, dome, brass, w=8)
    hl = skia.Path()
    hl.moveTo(1180, FLOOR_Y - 110)
    hl.quadTo(1200, FLOOR_Y - 210, 1280, FLOOR_Y - 228)
    c.drawPath(hl, stroke(shade(brass, 1.5), 12, 200))
    shape(c, rrect(1272, FLOOR_Y - 286 + press * 22, 1308, FLOOR_Y - 226, 10), shade(brass, 0.8), w=6)
    shape(c, oval(1290, FLOOR_Y - 290 + press * 22, 34, 20), (226, 74, 62), w=6)


def counter_front(c, t, ctx):
    c.drawPath(rrect(-80, 2500, 520, 2900, 60), fill((38, 28, 30), 240))                                          # a stapler close to the camera
    c.drawPath(rrect(-80, 2420, 440, 2540, 50), fill((60, 36, 40), 240))


LOCATIONS = {
    "box": {"name": "Inside Bin 13", "back": box_back, "live": box_live, "front": box_front,
            "about": "Inside the cardboard lost-and-found box. Home. Tally marks on the wall count the days."},
    "shelf": {"name": "The Shelf", "back": shelf_back, "live": shelf_live, "front": shelf_front,
              "about": "The edge of the shelf, looking out through the big window at the bus station. Where they watch for owners."},
    "floor": {"name": "Under the Bench", "back": floor_back, "live": floor_live, "front": floor_front,
              "about": "The dark floor under the waiting-room bench. Dangerous, dusty, full of giant feet."},
    "counter": {"name": "The Counter", "back": counter_back, "live": counter_live, "front": counter_front,
                "about": "The counter top with the brass service bell and the ticket spike. Where humans come to claim things."},
}
_pictures: dict = {}


def back_picture(location: str, ctx: dict) -> skia.Picture:
    key = (location, ctx.get("day"), ctx.get("time"))
    if key not in _pictures:
        rec = skia.PictureRecorder()
        LOCATIONS[location]["back"](rec.beginRecording(skia.Rect.MakeWH(WORLD_W, WORLD_H)), ctx)
        _pictures[key] = rec.finishRecordingAsPicture()
    return _pictures[key]
