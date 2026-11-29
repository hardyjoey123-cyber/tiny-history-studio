"""Small drawing helpers on top of Skia (the 2D vector library that draws every frame)."""
from __future__ import annotations

import math

import skia

INK = (38, 30, 32)            # outline colour used everywhere (warm near-black, like hand-inked cartoons)
WHITE = (255, 252, 244)
FONT_DIR = r"C:\Windows\Fonts"
_fonts: dict = {}


def col(rgb, a: float = 255) -> int:
    return skia.Color(int(rgb[0]), int(rgb[1]), int(rgb[2]), int(max(0, min(255, a))))


def mix(a, b, f: float):
    return tuple(a[i] + (b[i] - a[i]) * f for i in range(3))


def shade(rgb, f: float):
    """f < 1 darkens, f > 1 lightens."""
    if f <= 1:
        return tuple(c * f for c in rgb)
    return mix(rgb, (255, 255, 255), min(1.0, f - 1))


def fill(rgb, a: float = 255) -> skia.Paint:
    return skia.Paint(Color=col(rgb, a), AntiAlias=True, Style=skia.Paint.kFill_Style)


def stroke(rgb, w: float, a: float = 255, cap: str = "round") -> skia.Paint:
    return skia.Paint(Color=col(rgb, a), AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=w,
                      StrokeCap=skia.Paint.kRound_Cap if cap == "round" else skia.Paint.kButt_Cap,
                      StrokeJoin=skia.Paint.kRound_Join)


def shape(c: skia.Canvas, path: skia.Path, rgb, outline=INK, w: float = 7, a: float = 255) -> None:
    c.drawPath(path, fill(rgb, a))
    if outline is not None and w > 0:
        c.drawPath(path, stroke(outline, w, a))


def oval(cx, cy, rx, ry) -> skia.Path:
    p = skia.Path()
    p.addOval(skia.Rect.MakeLTRB(cx - rx, cy - ry, cx + rx, cy + ry))
    return p


def rrect(x0, y0, x1, y1, r) -> skia.Path:
    p = skia.Path()
    p.addRoundRect(skia.Rect.MakeLTRB(x0, y0, x1, y1), r, r)
    return p


def poly(pts, close: bool = True) -> skia.Path:
    p = skia.Path()
    p.moveTo(*pts[0])
    for q in pts[1:]:
        p.lineTo(*q)
    if close:
        p.close()
    return p


def line(c, x0, y0, x1, y1, rgb=INK, w=6, a=255) -> None:
    c.drawLine(x0, y0, x1, y1, stroke(rgb, w, a))


def font(name: str = "seguibl.ttf", size: float = 60) -> skia.Font:
    tf = _fonts.get(name)
    if tf is None:
        if name == "lilita":                                            # Lilita One (SIL Open Font License), in assets/fonts
            import os
            p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "fonts", "LilitaOne-Regular.ttf")
            tf = skia.Typeface.MakeFromFile(p) if os.path.exists(p) else None
            tf = tf or skia.Typeface.MakeFromFile(f"{FONT_DIR}\\seguibl.ttf") or skia.Typeface.MakeDefault()
        else:
            tf = skia.Typeface.MakeFromFile(f"{FONT_DIR}\\{name}")
            if tf is None:                                              # not on Windows (GitHub's Linux machines): use Lilita One
                import os
                p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "fonts", "LilitaOne-Regular.ttf")
                tf = skia.Typeface.MakeFromFile(p) or skia.Typeface.MakeDefault()
        _fonts[name] = tf
    f = skia.Font(tf, size)
    f.setSubpixel(True)
    return f


def text(c, s: str, x: float, y: float, f: skia.Font, rgb=WHITE, outline=None, ow: float = 0, align: str = "center",
         a: float = 255) -> float:
    """Draw a string (baseline at y). Returns its width."""
    w = f.measureText(s)
    x0 = x - w / 2 if align == "center" else (x - w if align == "right" else x)
    if outline is not None and ow > 0:
        c.drawString(s, x0, y, f, stroke(outline, ow, a))
    c.drawString(s, x0, y, f, fill(rgb, a))
    return w


def linear(p0, p1, colors, stops=None) -> skia.Paint:
    p = skia.Paint(AntiAlias=True)
    p.setShader(skia.GradientShader.MakeLinear(points=[p0, p1], colors=[col(k[:3], k[3] if len(k) > 3 else 255) for k in colors],
                                               positions=stops))
    return p


def radial(center, radius, colors, stops=None) -> skia.Paint:
    p = skia.Paint(AntiAlias=True)
    p.setShader(skia.GradientShader.MakeRadial(center=center, radius=radius,
                                               colors=[col(k[:3], k[3] if len(k) > 3 else 255) for k in colors], positions=stops))
    return p


# ---------------------------------------------------------------- easing
def clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else hi if v > hi else v


def lerp(a, b, f):
    return a + (b - a) * f


def ease_in_out(u):
    u = clamp(u)
    return u * u * (3 - 2 * u)


def ease_out(u):
    u = clamp(u)
    return 1 - (1 - u) ** 3


def ease_in(u):
    u = clamp(u)
    return u ** 3


def ease_back(u, s: float = 1.9):
    """Ease out with a small overshoot: the snap that makes cartoon poses feel alive."""
    u = clamp(u) - 1
    return 1 + u * u * ((s + 1) * u + s)


def bounce_out(u):
    u = clamp(u)
    if u < 1 / 2.75:
        return 7.5625 * u * u
    if u < 2 / 2.75:
        u -= 1.5 / 2.75
        return 7.5625 * u * u + 0.75
    if u < 2.5 / 2.75:
        u -= 2.25 / 2.75
        return 7.5625 * u * u + 0.9375
    u -= 2.625 / 2.75
    return 7.5625 * u * u + 0.984375


def wobble(t, seed: float = 0.0):
    """Smooth pseudo-random value in -1..1 (for camera drift and idle sway)."""
    return (math.sin(t * 1.3 + seed) + math.sin(t * 2.1 + seed * 2.3) * 0.5 + math.sin(t * 3.7 + seed * 0.7) * 0.25) / 1.75
