"""Reference sheets for TINY HISTORY, drawn by the same code as the episodes: people, scenes and one combined sheet."""
from __future__ import annotations

import numpy as np
import skia

from . import hscenes, paths, people, rigs
from .draw import INK, font, text
from .render import save_png
from .rigs import EXPRESSIONS

BG = (238, 228, 210)
SAMPLE_CAST = {
    "roman": {"name": "Roman legionary", "skin": "olive", "hair": "short", "hair_color": "black", "hat": "roman", "outfit": "armor", "color": "maroon", "accent": "gold", "prop": "spear"},
    "pharaoh": {"name": "Egyptian ruler", "skin": "brown", "hair": "none", "hat": "pharaoh", "outfit": "toga", "color": "white", "accent": "blue", "beard": "goatee"},
    "queen": {"name": "Tudor queen", "skin": "fair", "hair": "long", "hair_color": "red", "hat": "crown", "outfit": "dress", "color": "purple", "accent": "gold", "prop": "scroll"},
    "pepys": {"name": "17th-century gentleman", "skin": "light", "hair": "wig", "hair_color": "brown", "outfit": "coat", "color": "navy", "accent": "gold", "prop": "cheese"},
    "general": {"name": "Napoleonic general", "skin": "light", "hair": "short", "hair_color": "black", "hat": "bicorne", "outfit": "uniform", "color": "navy", "accent": "gold", "prop": "telescope"},
    "inventor": {"name": "Victorian inventor", "skin": "light", "hair": "short", "hair_color": "grey", "beard": "beard", "hat": "tophat", "outfit": "suit", "color": "black", "accent": "red", "prop": "book"},
    "explorer": {"name": "Medieval traveller", "skin": "dark", "hair": "short", "hair_color": "black", "hat": "turban", "outfit": "robe", "color": "gold", "accent": "white", "prop": "map"},
    "astronaut": {"name": "Apollo astronaut", "skin": "medium", "hair": "short", "hair_color": "brown", "hat": "space", "outfit": "spacesuit", "color": "white", "accent": "red", "prop": "flag"},
}
SAMPLE_SCENES = [
    {"type": "outdoor", "sky": "day", "far": "hills", "ground": "grass", "props": [{"kind": "temple", "x": 0.6, "depth": "far"}, {"kind": "tree", "x": 0.1}]},
    {"type": "outdoor", "sky": "night", "far": "city_old", "ground": "cobbles", "glow": "fire", "weather": "embers",
     "props": [{"kind": "house_old", "x": 0.2, "lit": True}, {"kind": "fire", "x": 0.2}]},
    {"type": "outdoor", "sky": "dusk", "far": "desert", "ground": "sand", "props": [{"kind": "pyramid", "x": 0.5, "depth": "far"}]},
    {"type": "indoor", "style": "palace", "floor": "carpet", "props": [{"kind": "throne", "x": 0.5}, {"kind": "banner", "x": 0.2}, {"kind": "banner", "x": 0.8}]},
]


def _surface(w, h):
    a = np.zeros((h, w, 4), dtype=np.uint8)
    s = skia.Surface(a, colorType=skia.kBGRA_8888_ColorType)
    c = s.getCanvas()
    c.clear(skia.Color(*BG))
    return a, c


def people_sheet(c, y0=0):
    people.set_cast(SAMPLE_CAST)
    exprs = ["determined", "smug", "happy", "worried", "suspicious", "surprised", "thinking", "excited"]
    gests = ["rest", "hips", "present", "rest", "cross", "point", "think", "wave"]
    for i, (pid, rig) in enumerate(rigs.CAST.items()):
        x = 150 + i * 290
        c.save()
        c.translate(x, y0 + 640)
        c.scale(1.05, 1.05)
        rig.draw(c, {"expr": EXPRESSIONS[exprs[i]], "ga": gests[i], "gb": gests[i], "gmix": 1, "t": 0.4, "look": (0.3, 0), "turn": 0.3, "special": {}})
        c.restore()
        text(c, SAMPLE_CAST[pid]["name"], x, y0 + 720, font("lilita", 30), INK)


def scene_thumbs(c, y0=0):
    for i, spec in enumerate(SAMPLE_SCENES):
        img = hscenes.back_image(spec)
        dst = skia.Rect.MakeXYWH(30 + i * 590, y0, 560, 700)
        src = skia.Rect.MakeXYWH(0, 700 * hscenes.BACK_SCALE, hscenes.WORLD_W * hscenes.BACK_SCALE, 1400 * hscenes.BACK_SCALE)
        c.drawImageRect(img, src, dst, skia.SamplingOptions(skia.FilterMode.kLinear))


def all_sheets() -> None:
    d = paths.SERIES / "reference"
    d.mkdir(parents=True, exist_ok=True)
    a, c = _surface(2400, 1700)
    text(c, "TINY HISTORY — style reference", 1200, 90, font("lilita", 80), INK)
    people_sheet(c, 60)
    scene_thumbs(c, 900)
    save_png(a, d / "reference.png")
    a, c = _surface(2400, 800)
    people_sheet(c, 0)
    save_png(a, d / "people.png")
    a, c = _surface(2400, 760)
    scene_thumbs(c, 30)
    save_png(a, d / "scenes.png")
