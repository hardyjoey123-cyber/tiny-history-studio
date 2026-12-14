"""Face pictures for the blocky 3D people (2026-12-14). Same face language as the 2D show: small dark oval eyes with a
highlight, thick expressive brows, a simple mouth. Transparent PNGs that sit on the front of each block head."""
from __future__ import annotations

from pathlib import Path

import skia

S = 512
INK = skia.Color(38, 30, 32)


def _p(color=INK, stroke: float = 0.0) -> skia.Paint:
    p = skia.Paint(AntiAlias=True, Color=color)
    if stroke:
        p.setStyle(skia.Paint.kStroke_Style)
        p.setStrokeWidth(stroke)
        p.setStrokeCap(skia.Paint.kRound_Cap)
    return p


def _eye(c, x, y, rx=26, ry=36, look=(0, 0), wide=False):
    if wide:                                                    # shocked: white eye, small pupil
        c.drawOval(skia.Rect.MakeLTRB(x - 44, y - 50, x + 44, y + 50), _p(skia.ColorWHITE))
        c.drawOval(skia.Rect.MakeLTRB(x - 44, y - 50, x + 44, y + 50), _p(INK, 8))
        c.drawOval(skia.Rect.MakeLTRB(x - 14, y - 16, x + 14, y + 16), _p())
        return
    c.drawOval(skia.Rect.MakeLTRB(x - rx + look[0], y - ry + look[1], x + rx + look[0], y + ry + look[1]), _p())
    c.drawCircle(x - rx * 0.3 + look[0], y - ry * 0.4 + look[1], 8, _p(skia.ColorWHITE))


def _brow(c, x, y, tilt, lift=0):
    path = skia.Path()
    path.moveTo(x - 46, y - lift + tilt)
    path.quadTo(x, y - lift - 16, x + 46, y - lift - tilt)
    c.drawPath(path, _p(INK, 22))


def _mouth(c, kind):
    if kind == "smile":
        path = skia.Path()
        path.moveTo(196, 352)
        path.quadTo(256, 404, 316, 352)
        c.drawPath(path, _p(INK, 14))
    elif kind == "grin":
        path = skia.Path()
        path.moveTo(186, 340)
        path.quadTo(256, 350, 326, 340)
        path.quadTo(256, 440, 186, 340)
        c.drawPath(path, _p(skia.Color(120, 30, 40)))
        c.drawPath(path, _p(INK, 10))
    elif kind == "o":
        c.drawOval(skia.Rect.MakeLTRB(226, 336, 286, 416), _p(skia.Color(120, 30, 40)))
        c.drawOval(skia.Rect.MakeLTRB(226, 336, 286, 416), _p(INK, 10))
    elif kind == "flat":
        c.drawLine(214, 366, 298, 366, _p(INK, 14))
    elif kind == "wobble":
        path = skia.Path()
        path.moveTo(200, 372)
        path.cubicTo(230, 350, 250, 390, 280, 366)
        path.quadTo(296, 356, 312, 368)
        c.drawPath(path, _p(INK, 13))
    elif kind == "side":
        path = skia.Path()
        path.moveTo(214, 368)
        path.quadTo(270, 380, 306, 350)
        c.drawPath(path, _p(INK, 14))


FACES = {
    "neutral":   dict(brows=(0, 0), mouth="smile"),
    "happy":     dict(brows=(-4, 6), mouth="grin"),
    "surprised": dict(brows=(0, 34), mouth="o", wide=True),
    "worried":   dict(brows=(-16, 14), mouth="wobble"),
    "curious":   dict(brows=(10, 10), mouth="side", look=(12, -4)),
}


def draw(name: str) -> skia.Image:
    f = FACES[name]
    surf = skia.Surface(S, S)
    c = surf.getCanvas()
    c.clear(skia.ColorTRANSPARENT)
    tilt, lift = f["brows"]
    for side in (-1, 1):
        x = 256 + side * 92
        _eye(c, x, 250, look=f.get("look", (0, 0)), wide=f.get("wide", False))
        _brow(c, x, 160 if not f.get("wide") else 150, tilt * side, lift)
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
