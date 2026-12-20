"""Face pictures for the blocky 3D people (2026-12-14). Same face language as the 2D show: small dark oval eyes with a
highlight, thick expressive brows, a simple mouth. Transparent PNGs that sit on the front of each block head.

FACES are the drawings; ALIASES maps every expression name the writer uses (toon/rigs.py EXPRESSIONS) to one of them.
"""
from __future__ import annotations

from pathlib import Path

import skia

S = 512
INK = skia.Color(38, 30, 32)
MOUTH = skia.Color(120, 30, 40)


def _p(color=INK, stroke: float = 0.0) -> skia.Paint:
    p = skia.Paint(AntiAlias=True, Color=color)
    if stroke:
        p.setStyle(skia.Paint.kStroke_Style)
        p.setStrokeWidth(stroke)
        p.setStrokeCap(skia.Paint.kRound_Cap)
    return p


def _eye(c, x, y, kind="dot", look=(0, 0)):
    if kind == "wide":                                          # shocked: white eye, small pupil
        c.drawOval(skia.Rect.MakeLTRB(x - 44, y - 50, x + 44, y + 50), _p(skia.ColorWHITE))
        c.drawOval(skia.Rect.MakeLTRB(x - 44, y - 50, x + 44, y + 50), _p(INK, 8))
        c.drawOval(skia.Rect.MakeLTRB(x - 14 + look[0], y - 16 + look[1], x + 14 + look[0], y + 16 + look[1]), _p())
        return
    if kind == "closed":                                        # blink
        c.drawLine(x - 30, y + 6, x + 30, y + 6, _p(INK, 12))
        return
    if kind == "happy":                                         # laughing: upside-down U
        path = skia.Path()
        path.moveTo(x - 32, y + 14)
        path.quadTo(x, y - 34, x + 32, y + 14)
        c.drawPath(path, _p(INK, 13))
        return
    rx, ry = 26, 36
    if kind == "squint":
        ry = 16
    if kind == "half":                                          # deadpan / sleepy / smug: a lid over the top half
        c.save()
        c.clipRect(skia.Rect.MakeLTRB(x - 40, y - 4, x + 40, y + 50))
        c.drawOval(skia.Rect.MakeLTRB(x - rx, y - ry, x + rx, y + ry), _p())
        c.restore()
        c.drawLine(x - 32, y - 4, x + 32, y - 4, _p(INK, 9))
        return
    c.drawOval(skia.Rect.MakeLTRB(x - rx + look[0], y - ry + look[1], x + rx + look[0], y + ry + look[1]), _p())
    c.drawCircle(x - rx * 0.3 + look[0], y - ry * 0.4 + look[1], 8, _p(skia.ColorWHITE))


def _brow(c, x, y, tilt, lift=0, side=1):
    """side = which way the inner end points. tilt > 0: inner end down (angry); tilt < 0: inner end up (worried)."""
    path = skia.Path()
    inner, outer = x + side * 46, x - side * 46
    path.moveTo(inner, y - lift + tilt)
    path.quadTo(x, y - lift - 16, outer, y - lift - tilt * 0.4)
    c.drawPath(path, _p(INK, 22))


def _mouth(c, kind):
    p = skia.Path()
    if kind == "smile":
        p.moveTo(196, 352)
        p.quadTo(256, 404, 316, 352)
        c.drawPath(p, _p(INK, 14))
    elif kind in ("grin", "laugh"):
        p.moveTo(186, 340)
        p.quadTo(256, 350, 326, 340)
        p.quadTo(256, 452 if kind == "laugh" else 440, 186, 340)
        c.drawPath(p, _p(MOUTH))
        c.drawPath(p, _p(INK, 10))
    elif kind == "o":
        c.drawOval(skia.Rect.MakeLTRB(226, 336, 286, 416), _p(MOUTH))
        c.drawOval(skia.Rect.MakeLTRB(226, 336, 286, 416), _p(INK, 10))
    elif kind == "o_small":
        c.drawOval(skia.Rect.MakeLTRB(238, 350, 274, 392), _p(MOUTH))
        c.drawOval(skia.Rect.MakeLTRB(238, 350, 274, 392), _p(INK, 9))
    elif kind == "big_o":
        c.drawOval(skia.Rect.MakeLTRB(206, 320, 306, 462), _p(MOUTH))
        c.drawOval(skia.Rect.MakeLTRB(206, 320, 306, 462), _p(INK, 11))
    elif kind == "flat":
        c.drawLine(214, 366, 298, 366, _p(INK, 14))
    elif kind == "frown":
        p.moveTo(200, 384)
        p.quadTo(256, 336, 312, 384)
        c.drawPath(p, _p(INK, 14))
    elif kind == "wobble":
        p.moveTo(200, 372)
        p.cubicTo(230, 350, 250, 390, 280, 366)
        p.quadTo(296, 356, 312, 368)
        c.drawPath(p, _p(INK, 13))
    elif kind == "side":
        p.moveTo(214, 368)
        p.quadTo(270, 380, 306, 350)
        c.drawPath(p, _p(INK, 14))
    elif kind == "smirk":
        p.moveTo(206, 366)
        p.quadTo(262, 372, 312, 340)
        c.drawPath(p, _p(INK, 14))
    elif kind == "teeth":                                       # angry / strain: a grimace with teeth
        r = skia.RRect.MakeRectXY(skia.Rect.MakeLTRB(200, 344, 312, 392), 14, 14)
        c.drawRRect(r, _p(skia.ColorWHITE))
        c.drawRRect(r, _p(INK, 9))
        c.drawLine(200, 368, 312, 368, _p(INK, 6))


FACES = {
    "neutral":     dict(eyes="dot", brows=(0, 0), mouth="smile"),
    "happy":       dict(eyes="dot", brows=(-4, 6), mouth="grin"),
    "laugh":       dict(eyes="happy", brows=(-6, 10), mouth="laugh"),
    "sad":         dict(eyes="dot", brows=(-18, 6), mouth="frown", look=(0, 8)),
    "worried":     dict(eyes="dot", brows=(-16, 14), mouth="wobble"),
    "scared":      dict(eyes="wide", brows=(-20, 26), mouth="wobble"),
    "angry":       dict(eyes="dot", brows=(22, -4), mouth="teeth"),
    "smug":        dict(eyes="half", brows=(6, 4), mouth="smirk"),
    "deadpan":     dict(eyes="half", brows=(0, -2), mouth="flat"),
    "surprised":   dict(eyes="wide", brows=(0, 34), mouth="o"),
    "shocked":     dict(eyes="wide", brows=(-6, 40), mouth="big_o"),
    "suspicious":  dict(eyes="squint", brows=(14, 0), mouth="flat", look=(14, 0)),
    "curious":     dict(eyes="dot", brows=(10, 10), mouth="side", look=(12, -4)),
    "embarrassed": dict(eyes="dot", brows=(-10, 8), mouth="wobble", blush=True, look=(0, 10)),
    "determined":  dict(eyes="dot", brows=(16, 0), mouth="flat"),
    "sleepy":      dict(eyes="half", brows=(-4, -4), mouth="o_small"),
    "excited":     dict(eyes="dot", brows=(-6, 16), mouth="grin", sparkle=True),
    "blink":       dict(eyes="closed", brows=(0, 0), mouth="smile"),
}
# 2026-12-19: a blink keeps the brows, mouth and blush (the one "blink" face flashed a neutral smile on a sad or angry
# person for a few frames, a little robotic). "blink_<face>" for every face whose eyes can close.
BLINKS = tuple(n for n, f in FACES.items() if f["eyes"] in ("dot", "squint") and n != "blink")
for _n in BLINKS:
    FACES["blink_" + _n] = dict(FACES[_n], eyes="closed", sparkle=False)
ALIASES = {"rest": "neutral", "hopeful": "happy", "relieved": "happy", "heartbroken": "sad", "nervous": "worried",
           "strain": "angry", "awe": "surprised", "jaw_drop": "shocked", "thinking": "curious", "default": "neutral"}


def face_name(expr: str | None) -> str:
    e = (expr or "neutral").strip().lower()
    e = ALIASES.get(e, e)
    return e if e in FACES else "neutral"


def draw(name: str) -> skia.Image:
    f = FACES[name]
    surf = skia.Surface(S, S)
    c = surf.getCanvas()
    c.clear(skia.ColorTRANSPARENT)
    tilt, lift = f["brows"]
    if f.get("blush"):
        for side in (-1, 1):
            c.drawOval(skia.Rect.MakeXYWH(256 + side * 120 - 40, 300, 80, 36), _p(skia.Color(240, 110, 120, 150)))
    for side in (-1, 1):
        x = 256 + side * 92
        _eye(c, x, 250, f["eyes"], look=f.get("look", (0, 0)))
        _brow(c, x, 150 if f["eyes"] == "wide" else 160, tilt, lift, side=-side)
        if f.get("sparkle"):
            c.drawCircle(x + 6, 238, 6, _p(skia.ColorWHITE))
    _mouth(c, f["mouth"])
    return surf.makeImageSnapshot()


def write_all(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for name in FACES:
        draw(name).save(str(folder / f"face_{name}.png"), skia.kPNG)
    return folder


if __name__ == "__main__":
    import sys
    print(write_all(Path(sys.argv[1])))
