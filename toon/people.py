"""Historical people: one cartoon body, dressed from a short costume description.

Every episode's script lists its cast, for example
  "baker": {"name": "Thomas Farriner", "skin": "light", "hair": "short", "hair_color": "brown",
            "hat": "baker", "outfit": "apron", "color": "white", "accent": "brown", "prop": "none"}
and set_cast() turns that into rigs the renderer can draw. The same description always gives the same person.
"""
from __future__ import annotations

import hashlib
import json
import math
import random

import skia

from . import rigs
from .draw import INK, WHITE, fill, line, mix, oval, poly, rrect, shade, shape, stroke
from .rigs import Rig


def clamp_(v, lo=0.0, hi=1.0):
    return lo if v < lo else hi if v > hi else v

SKINS = {"light": (250, 214, 186), "fair": (255, 224, 200), "tan": (232, 184, 140), "medium": (205, 150, 108),
         "olive": (196, 156, 112), "brown": (160, 108, 72), "dark": (110, 70, 48)}
HAIR_COLORS = {"black": (40, 34, 40), "brown": (110, 72, 44), "blonde": (234, 196, 112), "red": (190, 84, 44),
               "grey": (160, 160, 168), "white": (236, 236, 240), "auburn": (140, 60, 40)}
COLORS = {"red": (204, 58, 52), "blue": (60, 104, 186), "green": (64, 140, 84), "yellow": (240, 196, 60), "purple": (120, 72, 160),
          "brown": (130, 86, 54), "black": (52, 48, 60), "white": (240, 236, 226), "grey": (140, 142, 150), "orange": (230, 122, 50),
          "navy": (40, 56, 110), "maroon": (128, 36, 48), "gold": (226, 178, 60), "teal": (40, 150, 140), "pink": (230, 130, 160),
          "tan": (206, 172, 120), "olive": (110, 120, 60), "silver": (190, 196, 206), "cream": (246, 236, 208)}
HAIRS = ["short", "long", "curly", "bun", "braids", "bald", "none", "wig"]
BEARDS = ["none", "beard", "mustache", "goatee", "stubble"]
HATS = ["none", "crown", "tricorn", "tophat", "wide", "helmet", "roman", "cap", "turban", "headscarf", "laurel", "hardhat",
        "space", "pharaoh", "bicorne", "baker", "cowboy", "kepi", "fez", "hood", "bonnet", "nightcap", "bobby"]
OUTFITS = ["tunic", "robe", "coat", "dress", "uniform", "armor", "suit", "toga", "spacesuit", "apron", "overalls", "nightgown"]
PROPS = ["none", "bulb", "wrench", "sword", "flag", "scroll", "torch", "spear", "lantern", "quill", "telescope", "book", "bucket", "hammer", "shield",
         "map", "candle", "letter", "pickaxe", "cup", "cheese", "pointer", "phone", "badge"]   # last 2: 2026-12-19
SIZES = {"child": 0.74, "small": 0.88, "normal": 1.0, "tall": 1.08}
# 2026-12-16 (Joey: "brain rot ideas"): a cast member can be a cartoon animal that stands and acts like a person.
# Drawn only by the 3D look (toon3d/blocky.py SPECIES); the 2D look still draws a person.
ANIMALS = ["cat", "dog", "goose", "duck", "frog", "shrimp", "pigeon", "hamster", "raccoon", "chicken", "cow", "shark"]
# 2026-12-01 (second look upgrade): faces that are not all the same. Left out, each is picked from the person's id,
# so the same person always looks the same and two people in a scene rarely match.
AGES = ["young", "adult", "old"]
NOSES = ["button", "round", "long", "pointed"]
FACES = ["round", "oval", "long", "square"]
FACE_W = {"round": 1.07, "oval": 1.0, "long": 0.93, "square": 1.04}


def validate_person(pid: str, p: dict) -> list[str]:
    errs = []
    if not isinstance(p, dict):
        return [f"cast {pid}: must be an object"]
    checks = [("skin", SKINS), ("hair", HAIRS), ("hair_color", HAIR_COLORS), ("beard", BEARDS), ("hat", HATS), ("outfit", OUTFITS),
              ("color", COLORS), ("accent", COLORS), ("prop", PROPS), ("size", SIZES), ("age", AGES), ("nose", NOSES),
              ("face", FACES), ("animal", ANIMALS)]
    for k, allowed in checks:
        if k in p and p[k] not in allowed:
            errs.append(f"cast {pid}: {k} must be one of {sorted(allowed)}")
    if not p.get("name"):
        errs.append(f"cast {pid}: needs a 'name' (who they are, e.g. 'Samuel Pepys' or 'a Roman soldier')")
    return errs


class Person(Rig):
    height = 482
    half_w = 78
    reach_w = 112
    face = (10, -350)
    eye_r, eye_gap, mouth_dy, mouth_w, mouth_h = 21, 32, 46, 20, 20
    shoulder = (60, -232)
    arm_len, hand_r = 150, 17
    hip, leg_len = (30, -78), 64
    chest_y, hip_y = -196, -120
    HEAD = (4, -352, 92)

    eye_style = "dot"
    eye_r, eye_gap, mouth_dy, mouth_w, mouth_h = 20, 31, 48, 25, 27

    def __init__(self, pid: str, spec: dict):
        self.pid = pid
        self.spec = spec
        self.name = spec.get("name", pid)
        # the history-cartoon look: pale faces, with only a hint of the person's skin tone
        tone = SKINS.get(spec.get("skin", "light"), SKINS["light"])
        warm = tuple(min(255, v * 1.5 + 30) for v in tone)                   # keep the hue, lose the darkness
        self.skin_rgb = mix((247, 244, 239), warm, 0.46)                       # 2026-12-01: a little more of the real tone
        self.skin = self.skin_rgb
        self.hand = self.skin_rgb
        self.hair = spec.get("hair", "short")
        self.hair_rgb = HAIR_COLORS.get(spec.get("hair_color", "brown"), HAIR_COLORS["brown"])
        self.beard = spec.get("beard", "none")
        self.hat = spec.get("hat", "none")
        self.outfit = spec.get("outfit", "tunic")
        self.color = COLORS.get(spec.get("color", "blue"), COLORS["blue"])
        self.body = self.color
        self.accent = COLORS.get(spec.get("accent", "gold"), COLORS["gold"])
        self.prop = spec.get("prop", "none")
        self.scale = SIZES.get(spec.get("size", "normal"), 1.0)
        self.shoe = shade(self.color, 0.45) if self.outfit not in ("spacesuit",) else (230, 230, 236)
        if self.outfit == "armor":
            self.hand = (170, 176, 188)
        if self.outfit == "spacesuit":
            self.hand = (236, 236, 240)
        self.brow_rgb = mix(INK, self.hair_rgb, 0.25) if self.hair not in ("bald", "none") else INK
        self.bare = self.outfit in ("toga", "tunic", "armor")
        r = random.Random(int(hashlib.sha1(pid.encode()).hexdigest()[:8], 16))
        dflt_age = "old" if spec.get("hair_color") in ("grey", "white") else ("young" if spec.get("size") == "child" else "adult")
        self.age = spec.get("age", dflt_age)
        self.nose = spec.get("nose", r.choice(NOSES))
        self.face_shape = spec.get("face", r.choice(FACES))
        self.face_w = FACE_W.get(self.face_shape, 1.0)
        self.brow_w = r.choice((10, 12, 13, 15)) if self.age != "young" else 10
        self.cheeks = r.random() < 0.4 or self.age == "young"

    # ---------------------------------------------------------------- solid, outlined arms and legs
    def _arm(self, c, side, hx, hy):
        sx, sy = side * self.shoulder[0], self.shoulder[1]
        dx, dy = hx - sx, hy - sy
        d = math.hypot(dx, dy) or 1.0
        L = self.arm_len
        if d > L * 0.985:
            k = L * 0.985 / d
            dx, dy, d = dx * k, dy * k, L * 0.985
            hx, hy = sx + dx, sy + dy
        mx, my = sx + dx / 2, sy + dy / 2
        h = math.sqrt(max(0.0, (L / 2) ** 2 - (d / 2) ** 2))
        px, py = -dy / d, dx / d
        e1, e2 = (mx + px * h, my + py * h), (mx - px * h, my - py * h)
        ex, ey = e1 if (side * e1[0] + e1[1] * 0.35) > (side * e2[0] + e2[1] * 0.35) else e2
        p = skia.Path()
        p.moveTo(sx, sy)
        p.quadTo(2 * ex - mx, 2 * ey - my, hx, hy)
        sleeve = self.skin_rgb if self.bare else ((236, 236, 240) if self.outfit == "spacesuit" else shade(self.color, 0.95))
        c.drawPath(p, stroke(INK, 31))
        c.drawPath(p, stroke(sleeve, 21))
        if not self.bare and self.outfit != "spacesuit":                  # cuff
            c.drawCircle(hx - dx / d * 14, hy - dy / d * 14, 12, fill(shade(sleeve, 0.85)))
        shape(c, oval(hx, hy, self.hand_r + 1, self.hand_r), self.hand, w=6)
        shape(c, oval(hx + side * 10, hy - 10, 7, 9), self.hand, w=4)   # thumb

    def feet(self, pose):
        """Each foot as (x, lift) in the body's own space: planted feet from the walk cycle when moving
        (pose['feet']), otherwise standing with the stance width the action asks for."""
        if pose.get("feet"):
            return pose["feet"]
        wide = pose.get("stance", 0.0)
        fd = pose.get("feet_dx", 0.0)                                   # a weight shift moves the hips, not the feet
        return [(-self.hip[0] - wide * 0.8 + fd, 0.0), (self.hip[0] + wide + fd, 0.0)]

    def _legs(self, c, pose):
        if pose.get("seated"):                                          # sitting: the legs are under the seat
            return
        long_ = self.outfit in ("robe", "dress", "toga", "nightgown")
        leg = self.skin_rgb if self.outfit in ("toga", "tunic", "armor") else shade(self.color, 0.5)
        sandal = self.outfit in ("toga", "tunic", "armor")
        crouch = pose.get("crouch", 0.0)
        L1 = L2 = 34.0                                                  # thigh and shin: the knee bends forward
        for i, side in enumerate((-1, 1)):
            fx, lift = self.feet(pose)[i]
            fy = -16 - lift
            hx_, hy_ = side * self.hip[0] * 0.8, self.hip[1] + crouch
            dx, dy = fx - hx_, fy - hy_
            d = max(1e-3, math.hypot(dx, dy))
            if d > (L1 + L2) * 0.995:                                    # can't reach: the foot comes up to the leg
                k = (L1 + L2) * 0.995 / d
                fx, fy = hx_ + dx * k, hy_ + dy * k
                dx, dy, d = fx - hx_, fy - hy_, (L1 + L2) * 0.995
            a_ = (L1 * L1 - L2 * L2 + d * d) / (2 * d)
            h = math.sqrt(max(0.0, L1 * L1 - a_ * a_))
            mx, my = hx_ + dx * a_ / d, hy_ + dy * a_ / d
            kx1, ky1 = mx - dy / d * h, my + dx / d * h
            kx2, ky2 = mx + dy / d * h, my - dx / d * h
            kx, ky = (kx1, ky1) if kx1 > kx2 else (kx2, ky2)             # knees point the way the person faces
            if not long_:
                p = skia.Path()
                p.moveTo(hx_, hy_)
                p.lineTo(kx, ky)
                p.lineTo(fx, fy)
                c.drawPath(p, stroke(INK, 27))
                c.drawPath(p, stroke(leg, 18))
            elif crouch > 8:                                             # a long skirt bunches when the knees bend
                pass
            toe = 0.0 if lift < 2 else clamp_((lift - 2) / 30) * 14      # a lifted foot tips its toe down
            if sandal:
                shape(c, oval(fx + 10, fy + 3, 30, 13), (150, 104, 64), w=5)
                for k in range(2):
                    line(c, fx - 8, fy - 10 - k * 16, fx + 8, fy - 14 - k * 16, (120, 80, 48), 5)
            else:
                c.save()
                c.translate(fx, fy)
                c.rotate(toe)
                shape(c, rrect(-24, -18, 36, 14, 14), (60, 46, 40) if self.outfit != "spacesuit" else (220, 220, 226), w=5)
                c.restore()

    @staticmethod
    def _drag(pose) -> tuple[float, float]:
        """Follow-through in the body's own space: (angle, bounce). The body is mirrored when facing left."""
        a, b = pose.get("drag") or (0.0, 0.0)
        return a * (1.0 if pose.get("flip", 1.0) >= 0 else -1.0), b

    def _head_path(self, hx, hy, r) -> skia.Path:
        """Egg-shaped head, fuller at the jaw. Its width depends on the face shape (round, oval, long, square)."""
        p = skia.Path()
        fw = getattr(self, "face_w", 1.0)
        jaw = 0.62 if getattr(self, "face_shape", "oval") != "square" else 0.8
        top, bot = hy - r * 1.04 * (1.04 if fw < 0.96 else 1.0), hy + r * 1.0 * (1.05 if fw < 0.96 else 1.0)
        p.moveTo(hx, top)
        p.cubicTo(hx + r * 0.62 * fw, top, hx + r * 0.96 * fw, hy - r * 0.48, hx + r * 0.98 * fw, hy + r * 0.08)
        p.cubicTo(hx + r * 1.0 * fw, hy + r * 0.66, hx + r * jaw * fw, bot, hx, bot)
        p.cubicTo(hx - r * jaw * fw, bot, hx - r * 1.0 * fw, hy + r * 0.66, hx - r * 0.98 * fw, hy + r * 0.08)
        p.cubicTo(hx - r * 0.96 * fw, hy - r * 0.48, hx - r * 0.62 * fw, top, hx, top)
        p.close()
        return p

    # ---------------------------------------------------------------- hair behind the body
    def _before_body(self, c, pose):
        hx, hy, r = self.HEAD
        h = self.hair_rgb
        ang, _ = self._drag(pose)
        c.save()
        c.translate(hx, hy - 30)
        c.rotate(-ang * 0.8)                                            # hanging hair trails the other way to a hat
        c.translate(-hx, -(hy - 30))
        if self.hair == "long":
            shape(c, rrect(hx - r - 8, hy - 40, hx + r - 20, hy + 150, 60), h, w=6)
        elif self.hair in ("curly", "wig"):
            for dx, dy, rr in ((-86, 10, 44), (-80, 70, 40), (-70, 120, 36), (-40, 140, 34), (60, 60, 38), (40, 120, 34)):
                shape(c, oval(hx + dx, hy + dy, rr, rr), h, w=5)
        elif self.hair == "braids":
            for dx in (-70, 50):
                for k in range(4):
                    shape(c, oval(hx + dx, hy + 70 + k * 34, 18, 20), h, w=4)
        if self.hat == "pharaoh":
            shape(c, poly([(hx - 96, hy - 30), (hx + 70, hy - 30), (hx + 92, hy + 130), (hx - 120, hy + 130)]), (60, 90, 170), w=6)
            for k in range(5):
                line(c, hx - 100 - k * 4, hy - 4 + k * 28, hx + 76 + k * 4, hy - 4 + k * 28, (236, 196, 70), 9)
        if self.hat in ("headscarf", "hood"):
            col = self.accent if self.hat == "headscarf" else shade(self.color, 0.85)
            shape(c, rrect(hx - r - 18, hy - r - 16, hx + r - 10, hy + 120, 70), col, w=6)
        c.restore()

    # ---------------------------------------------------------------- clothes and head
    def _body(self, c, pose):
        col, acc = self.color, self.accent
        o = self.outfit
        long_ = o in ("robe", "dress", "toga", "nightgown")
        hem = -26 if long_ else (-58 if o == "coat" else -74)
        flare = 100 if o in ("dress", "nightgown") else (92 if long_ else (84 if o == "coat" else 76))
        ang, _ = self._drag(pose)
        sway = ang * (1.4 if long_ or o == "coat" else 0.5)              # the hem trails a little, then settles
        torso = skia.Path()
        torso.moveTo(-54, -262)
        torso.cubicTo(-70, -250, -74 + sway * 0.3, -200, -flare + sway, hem)
        torso.lineTo(flare + sway, hem)
        torso.cubicTo(74 + sway * 0.3, -200, 70, -250, 54, -262)
        torso.close()
        base = (238, 238, 242) if o == "spacesuit" else ((168, 174, 186) if o == "armor" else (WHITE if o == "toga" else col))
        if o in ("apron", "overalls"):
            base = col
        self._cel(c, torso, base, -10, -8, 6)
        c.save()
        c.clipPath(torso, True)
        if o == "coat":
            line(c, 0, -250, 0, hem, shade(col, 0.7), 6)
            for y in range(-236, int(hem), 34):
                c.drawCircle(12, y, 5, fill(acc))
            c.drawPath(poly([(-30, -262), (0, -200), (30, -262)]), fill(shade(col, 1.25)))
        elif o == "uniform":
            c.drawRect(skia.Rect.MakeLTRB(-90, -140, 90, -118), fill(shade(acc, 0.8)))
            for y in range(-246, -150, 26):
                c.drawCircle(0, y, 5, fill(acc))
            line(c, -50, -258, 46, -150, WHITE, 8)
        elif o == "armor":
            for y in (-220, -180, -140, -100):
                line(c, -90, y, 90, y, shade(base, 0.7), 5)
            c.drawCircle(0, -214, 16, fill(acc))
        elif o == "suit":
            c.drawPath(poly([(-26, -262), (0, -190), (26, -262)]), fill(WHITE))
            c.drawPath(poly([(-6, -250), (6, -250), (10, -180), (0, -166), (-10, -180)]), fill(acc))
        elif o == "toga":
            c.drawPath(poly([(-90, -270), (-50, -280), (90, -60), (50, -40)]), fill(acc))
        elif o == "spacesuit":
            shape(c, rrect(-34, -230, 34, -170, 8), shade(base, 0.85), w=4)
            for i, k in enumerate(((220, 60, 60), (60, 120, 220), (240, 200, 60))):
                c.drawCircle(-18 + i * 18, -200, 7, fill(k))
        elif o == "apron":
            shape(c, rrect(-50, -214, 50, hem + 4, 10), acc if acc != col else WHITE, w=5)
            line(c, -50, -214, -40, -258, acc, 6)
            line(c, 50, -214, 40, -258, acc, 6)
        elif o == "overalls":
            shape(c, rrect(-52, -206, 52, hem + 4, 8), acc, w=5)
            c.drawCircle(-34, -196, 6, fill(INK))
            c.drawCircle(34, -196, 6, fill(INK))
        elif o == "tunic":
            c.drawRect(skia.Rect.MakeLTRB(-90, -128, 90, -112), fill(acc))
        elif o in ("robe", "dress"):
            c.drawRect(skia.Rect.MakeLTRB(-110, hem - 26, 110, hem), fill(acc))
            line(c, 0, -262, 0, -200, acc, 8) if o == "robe" else None
        elif o == "nightgown":
            for y in range(-230, -40, 40):
                c.drawCircle(-20, y, 4, fill(shade(base, 0.85)))
        c.restore()
        if o == "uniform":                                      # epaulettes
            for s in (-1, 1):
                shape(c, rrect(s * 60 - 24, -270, s * 60 + 24, -252, 9), acc, w=4)
        # neck and head
        hx, hy, r = self.HEAD
        shape(c, rrect(-20, -276, 24, -248, 8), shade(self.skin_rgb, 0.92), w=5)
        if self.hat != "space":
            shape(c, oval(hx - 74, hy + 10, 16, 22), shade(self.skin_rgb, 0.95), w=5)       # ear (back of the head)
        self._cel(c, self._head_path(hx, hy, r), self.skin_rgb, -10, -8, 7)

    # ---------------------------------------------------------------- nose, cheeks and lines (2026-12-01)
    def _face(self, c, pose):
        super()._face(c, pose)
        if self.hat == "space":
            return
        turn = pose.get("turn", 0.0)
        cx = self.face[0] + turn * 20 + pose.get("face_dx", 0.0)
        cy = self.face[1] + pose.get("face_dy", 0.0)
        nk = shade(self.skin_rgb, 0.72)
        nx, ny = cx + 4 + turn * 10, cy + self.mouth_dy * 0.5
        if self.nose == "button":
            c.drawPath(oval(nx, ny, 8, 6), fill(shade(self.skin_rgb, 0.86)))
            arc = skia.Path()
            arc.moveTo(nx - 7, ny + 3)
            arc.quadTo(nx, ny + 8, nx + 7, ny + 3)
            c.drawPath(arc, stroke(nk, 3.5))
        elif self.nose == "round":
            shape(c, oval(nx + 2, ny, 13, 11), shade(self.skin_rgb, 0.93), outline=nk, w=3.5)
        elif self.nose == "long":
            pth = skia.Path()
            pth.moveTo(nx - 2, ny - 22)
            pth.quadTo(nx + 6, ny - 4, nx + 12, ny + 4)
            pth.quadTo(nx + 4, ny + 10, nx - 4, ny + 6)
            c.drawPath(pth, stroke(nk, 3.5))
        else:                                                               # pointed
            pth = skia.Path()
            pth.moveTo(nx - 3, ny - 16)
            pth.lineTo(nx + 14, ny + 5)
            pth.lineTo(nx - 2, ny + 6)
            c.drawPath(pth, stroke(nk, 3.5))
        if self.cheeks:
            for side in (-1, 1):
                c.drawPath(oval(cx + side * (self.eye_gap + 10), cy + 26, 14, 8), fill((240, 140, 130), 60))
        if self.age == "old":                                               # crow's feet and forehead lines
            for side in (-1, 1):
                ex = cx + side * (self.eye_gap + 18)
                for k in (-1, 1):
                    line(c, ex, cy + k * 4, ex + side * 12, cy + k * 9, nk, 3, 200)
            for j, w_ in enumerate((34, 26)):
                y_ = cy - 64 - j * 11
                arc = skia.Path()
                arc.moveTo(cx - w_, y_ + 3)
                arc.quadTo(cx, y_ - 4, cx + w_, y_ + 3)
                c.drawPath(arc, stroke(nk, 3, 170))

    # ---------------------------------------------------------------- hair, beard and hat over the face
    def _after_face(self, c, pose):
        hx, hy, r = self.HEAD
        h = self.hair_rgb
        head = self._head_path(hx, hy, r + 3)
        if self.beard in ("beard", "goatee", "stubble"):
            fx, fy = self.face[0], self.face[1] + self.mouth_dy
            b = skia.Path()
            if self.beard == "beard":
                b.moveTo(hx - 80, hy + 6)
                b.cubicTo(hx - 70, hy + 120, hx + 80, hy + 120, hx + 88, hy + 6)
                b.lineTo(hx + 60, hy + 20)
                b.cubicTo(fx + 30, fy + 26, fx - 30, fy + 26, hx - 50, hy + 20)
                b.close()
            elif self.beard == "goatee":
                b.addOval(skia.Rect.MakeLTRB(fx - 18, fy + 14, fx + 22, fy + 52))
            else:
                b.addOval(skia.Rect.MakeLTRB(hx - 70, hy + 30, hx + 76, hy + 92))
            if self.beard == "stubble":                                 # a peppering of short dark dots on the jaw
                c.save()
                c.clipPath(head, True)
                c.clipPath(b, True)
                rr = random.Random(7)
                for _ in range(46):
                    c.drawCircle(hx + rr.uniform(-76, 80), hy + rr.uniform(30, 96), 2.2, fill(mix(INK, h, 0.4), 150))
                c.restore()
            else:
                shape(c, b, h, w=5)
        if self.beard in ("mustache", "beard"):
            fx, fy = self.face[0], self.face[1] + self.mouth_dy - 14
            m = skia.Path()
            m.moveTo(fx, fy)
            m.cubicTo(fx - 18, fy - 12, fx - 36, fy - 4, fx - 40, fy + 8)
            m.cubicTo(fx - 22, fy + 2, fx - 8, fy + 6, fx, fy + 2)
            m.cubicTo(fx + 8, fy + 6, fx + 22, fy + 2, fx + 40, fy + 8)
            m.cubicTo(fx + 36, fy - 4, fx + 18, fy - 12, fx, fy)
            shape(c, m, shade(h, 0.9), w=4)
        hat = self.hat
        if self.hair in ("short", "long", "bun", "braids", "curly", "wig") and hat not in ("space", "helmet", "roman", "turban", "headscarf",
                                                                                          "pharaoh", "hood", "hardhat", "bonnet"):
            c.save()
            c.clipPath(head, True)
            fr = skia.Path()
            fr.moveTo(hx - r - 10, hy - 10)
            fr.cubicTo(hx - r, hy - r - 30, hx + r, hy - r - 40, hx + r + 10, hy - 26)
            fr.cubicTo(hx + 40, hy - 56, hx + 10, hy - 44, hx - 20, hy - 60)
            fr.cubicTo(hx - 50, hy - 44, hx - 70, hy - 30, hx - r - 10, hy - 10)
            fr.close()
            c.drawPath(fr, fill(h))
            c.restore()
            c.drawPath(fr, stroke(INK, 5))
            if self.hair in ("curly", "wig"):
                for dx, dy in ((-78, -40), (-90, 6), (82, -40), (90, 4)):
                    shape(c, oval(hx + dx, hy + dy, 26, 26), h, w=4)
            if self.hair == "bun":
                shape(c, oval(hx - 40, hy - r - 10, 30, 28), h, w=5)
        elif self.hair == "bald":
            c.save()
            c.clipPath(head, True)
            c.drawRect(skia.Rect.MakeLTRB(hx - r - 10, hy - 30, hx - r + 26, hy + 30), fill(h))
            c.restore()
        top = hy - r
        a, k = self.accent, self.color
        ang, bob = self._drag(pose)
        loose = {"tophat": 1.0, "wide": 0.8, "cowboy": 0.8, "tricorn": 0.8, "bicorne": 0.8, "baker": 1.1, "nightcap": 1.2,
                 "fez": 0.9, "crown": 0.6, "cap": 0.5, "kepi": 0.5, "bobby": 0.6, "bonnet": 0.5}.get(hat, 0.0)
        c.save()
        if loose:
            c.translate(hx, top + 22)
            c.rotate(ang * loose)
            c.translate(-hx, -(top + 22) + min(0.0, bob) * loose)
        if hat == "crown":
            cr = poly([(hx - 62, top + 26), (hx - 66, top - 34), (hx - 34, top - 6), (hx, top - 46), (hx + 34, top - 6), (hx + 66, top - 34), (hx + 62, top + 26)])
            shape(c, cr, (236, 186, 60), w=6)
            for dx in (-34, 0, 34):
                c.drawCircle(hx + dx, top + 10, 7, fill((200, 40, 60)))
        elif hat == "tricorn" or hat == "bicorne":
            col = (44, 40, 52)
            if hat == "tricorn":
                shape(c, poly([(hx - 110, top + 26), (hx, top - 52), (hx + 110, top + 26), (hx, top + 4)]), col, w=6)
                line(c, hx - 100, top + 22, hx + 100, top + 22, a, 6)
            else:
                b = skia.Path()
                b.moveTo(hx - 130, top + 20)
                b.cubicTo(hx - 60, top - 80, hx + 60, top - 80, hx + 130, top + 20)
                b.cubicTo(hx + 40, top - 6, hx - 40, top - 6, hx - 130, top + 20)
                shape(c, b, col, w=6)
                c.drawCircle(hx + 40, top - 14, 12, fill((220, 60, 60)))
        elif hat == "tophat":
            shape(c, rrect(hx - 64, top - 120, hx + 64, top + 10, 10), (44, 40, 52), w=6)
            shape(c, rrect(hx - 104, top + 2, hx + 104, top + 26, 12), (44, 40, 52), w=6)
            c.drawRect(skia.Rect.MakeLTRB(hx - 62, top - 26, hx + 62, top - 8), fill(a))
        elif hat == "wide" or hat == "cowboy":
            col = (44, 40, 52) if hat == "wide" else (150, 104, 60)
            shape(c, oval(hx, top + 18, 136, 24), col, w=6)
            shape(c, rrect(hx - 64, top - 64, hx + 64, top + 20, 26 if hat == "cowboy" else 8), col, w=6)
            c.drawRect(skia.Rect.MakeLTRB(hx - 62, top - 4, hx + 62, top + 14), fill(a))
        elif hat in ("helmet", "roman", "hardhat"):
            col = {"helmet": (150, 156, 168), "roman": (200, 160, 70), "hardhat": (244, 200, 40)}[hat]
            d = skia.Path()
            d.moveTo(hx - r - 8, hy - 6)
            d.cubicTo(hx - r - 8, top - 50, hx + r + 8, top - 50, hx + r + 8, hy - 6)
            d.close()
            shape(c, d, col, w=6)
            shape(c, rrect(hx - r - 22, hy - 16, hx + r + 22, hy + 2, 9), shade(col, 0.85), w=5)
            if hat == "roman":
                cr = skia.Path()
                cr.moveTo(hx - 70, top - 26)
                cr.cubicTo(hx - 40, top - 110, hx + 60, top - 110, hx + 90, top - 20)
                cr.lineTo(hx + 60, top - 10)
                cr.cubicTo(hx + 30, top - 66, hx - 20, top - 66, hx - 40, top - 16)
                cr.close()
                shape(c, cr, (200, 50, 50), w=5)
        elif hat == "cap" or hat == "kepi":
            col = k if hat == "kepi" else shade(k, 0.8)
            shape(c, rrect(hx - r + 4, top - 10, hx + r - 4, top + 34, 18), col, w=6)
            shape(c, oval(hx + 70, top + 30, 50, 12), shade(col, 0.7), w=5)
        elif hat == "bobby":                                   # British police custodian helmet (added 2026-11-29)
            col = (30, 34, 58)
            d = skia.Path()
            d.moveTo(hx - r + 2, top + 30)
            d.cubicTo(hx - r + 6, top - 70, hx - 30, top - 118, hx + 4, top - 120)
            d.cubicTo(hx + 38, top - 118, hx + r - 6, top - 70, hx + r - 2, top + 30)
            d.close()
            shape(c, d, col, w=6)
            shape(c, oval(hx + 4, top - 122, 14, 10), col, w=5)
            shape(c, rrect(hx - r - 6, top + 20, hx + r + 6, top + 38, 9), shade(col, 0.8), w=5)
            star = poly([(hx + 4 + 22 * math.cos(math.radians(90 + i * 36)) * (1 if i % 2 == 0 else 0.45),
                          top - 40 - 22 * math.sin(math.radians(90 + i * 36)) * (1 if i % 2 == 0 else 0.45)) for i in range(10)])
            shape(c, star, (214, 214, 220), w=3)
        elif hat == "turban":
            for i in range(3):
                shape(c, oval(hx, top + 10 - i * 22, r + 6 - i * 14, 30), a if i % 2 == 0 else shade(a, 0.85), w=5)
        elif hat == "headscarf" or hat == "hood":
            col = a if hat == "headscarf" else shade(k, 0.85)
            arc = skia.Path()
            arc.moveTo(hx - r - 14, hy + 20)
            arc.cubicTo(hx - r - 14, top - 40, hx + r + 4, top - 40, hx + r + 4, hy - 30)
            arc.lineTo(hx + r - 26, hy - 30)
            arc.cubicTo(hx + 40, top + 6, hx - 60, top + 6, hx - r + 18, hy + 20)
            arc.close()
            shape(c, arc, col, w=6)
        elif hat == "laurel":
            for i in range(9):
                ang = math.radians(200 + i * 17)
                x_, y_ = hx + math.cos(ang) * (r + 2), hy + math.sin(ang) * (r + 2)
                c.save()
                c.translate(x_, y_)
                c.rotate(math.degrees(ang) + 90)
                shape(c, oval(0, 0, 9, 18), (90, 150, 70), w=3)
                c.restore()
        elif hat == "pharaoh":
            band = skia.Path()
            band.moveTo(hx - r - 6, hy - 10)
            band.cubicTo(hx - r - 6, top - 30, hx + r + 6, top - 30, hx + r + 6, hy - 10)
            band.lineTo(hx + r - 16, hy - 20)
            band.cubicTo(hx + 50, top + 20, hx - 50, top + 20, hx - r + 16, hy - 20)
            band.close()
            shape(c, band, (60, 90, 170), w=6)
            c.drawCircle(hx + 20, top + 6, 10, fill((236, 196, 70)))
        elif hat == "baker" or hat == "nightcap":
            if hat == "baker":
                shape(c, rrect(hx - 60, top - 20, hx + 60, top + 22, 10), WHITE, w=5)
                for dx in (-36, 0, 36):
                    shape(c, oval(hx + dx, top - 36, 34, 32), WHITE, w=5)
            else:                                                       # a floppy nightcap drooping down the back
                nc = skia.Path()
                nc.moveTo(hx - r * 0.95, top + 46)
                nc.cubicTo(hx - r * 0.9, top - 30, hx + r * 0.6, top - 40, hx + r * 0.95, top + 40)
                nc.cubicTo(hx + 20, top - 10, hx - 90, top - 20, hx - 150, top + 70)
                nc.cubicTo(hx - 130, top + 20, hx - 110, top + 30, hx - r * 0.95, top + 46)
                nc.close()
                shape(c, nc, a, w=6)
                shape(c, rrect(hx - r * 0.98, top + 28, hx + r * 0.98, top + 52, 12), WHITE, w=5)
                shape(c, oval(hx - 152, top + 76, 15, 15), WHITE, w=4)
        elif hat == "fez":
            shape(c, poly([(hx - 44, top + 20), (hx - 36, top - 46), (hx + 36, top - 46), (hx + 44, top + 20)]), (190, 40, 50), w=6)
            line(c, hx, top - 46, hx + 40, top - 6, INK, 4)
        elif hat == "bonnet":
            b = skia.Path()
            b.moveTo(hx - r - 10, hy + 30)
            b.cubicTo(hx - r - 30, top - 60, hx + r + 40, top - 60, hx + r + 30, hy - 10)
            b.lineTo(hx + r - 4, hy - 10)
            b.cubicTo(hx + 50, top + 10, hx - 60, top + 10, hx - r + 12, hy + 30)
            b.close()
            shape(c, b, a, w=6)
        elif hat == "space":
            c.drawCircle(hx, hy, r + 30, fill((200, 230, 255), 70))
            c.drawCircle(hx, hy, r + 30, stroke(INK, 6))
            hl = skia.Path()
            hl.moveTo(hx - 60, hy - 80)
            hl.quadTo(hx - 30, hy - 110, hx + 10, hy - 112)
            c.drawPath(hl, stroke(WHITE, 10, 200))
        c.restore()

    # ---------------------------------------------------------------- something in the hand
    def _hold(self, c, pose, x, y):
        p = pose.get("hold") if pose.get("hold") is not None else self.prop       # 'hold' in a beat changes what is held
        if p == "none":
            return
        if p == "bulb":                                                           # camera shutter bulb on its rubber tube
            sq = 1 + 0.25 * math.sin(pose.get("t", 0.0) * 30) if pose.get("gb") == "squeeze" else 1
            tube = skia.Path()
            tube.moveTo(x, y + 14)
            tube.cubicTo(x - 30, y + 90, x + 70, y + 120, x + 140, y + 60)
            c.drawPath(tube, stroke(INK, 7))
            shape(c, oval(x, y, 20 / sq, 24 * sq), (40, 40, 44), w=4)
            return
        if p == "wrench":
            line(c, x, y + 50, x, y - 70, (150, 156, 168), 10)
            shape(c, oval(x, y - 80, 18, 18), (150, 156, 168), w=4)
            return
        t = pose.get("t", 0.0)
        a = self.accent
        if p == "pointer":                                                        # a long map pointer along the arm (2026-11-30)
            sx, sy = self.shoulder
            dx, dy = x - sx, y - sy
            n = math.hypot(dx, dy) or 1.0
            dx, dy = dx / n, dy / n
            line(c, x - dx * 26, y - dy * 26, x + dx * 250, y + dy * 250, INK, 13)
            line(c, x - dx * 26, y - dy * 26, x + dx * 250, y + dy * 250, (150, 104, 62), 7)
            c.drawCircle(x + dx * 252, y + dy * 252, 9, fill((226, 196, 120)))
            return
        if p in ("sword", "spear"):
            if p == "sword":
                shape(c, poly([(x - 8, y - 14), (x + 8, y - 14), (x + 5, y - 170), (x, y - 190), (x - 5, y - 170)]), (210, 214, 224), w=5)
                shape(c, rrect(x - 30, y - 20, x + 30, y - 8, 4), (200, 160, 70), w=4)
            else:
                line(c, x, y + 120, x, y - 200, (130, 90, 56), 9)
                shape(c, poly([(x - 14, y - 196), (x, y - 250), (x + 14, y - 196)]), (200, 204, 214), w=4)
        elif p == "flag":
            line(c, x, y + 100, x, y - 230, (130, 90, 56), 8)
            fl = skia.Path()
            fl.moveTo(x, y - 226)
            for i in range(9):
                fl.lineTo(x + i * 16, y - 226 + math.sin(t * 6 + i * 0.7) * 7)
            for i in range(8, -1, -1):
                fl.lineTo(x + i * 16, y - 150 + math.sin(t * 6 + i * 0.7) * 7)
            fl.close()
            shape(c, fl, a, w=5)
        elif p == "phone":                                   # a phone with a lit screen (2026-12-19)
            shape(c, rrect(x - 22, y - 62, x + 22, y + 8, 8), (30, 34, 44), w=4)
            c.drawRRect(rrect(x - 16, y - 54, x + 16, y - 2, 4), fill((96, 165, 250)))
        elif p == "badge":                                   # an ID badge: photo, name bar, clip
            shape(c, rrect(x - 30, y - 60, x + 30, y + 6, 6), (250, 250, 250), w=4)
            c.drawRRect(rrect(x - 30, y - 60, x + 30, y - 44, 6), fill((220, 38, 38)))
            c.drawRect(skia.Rect.MakeLTRB(x - 20, y - 38, x - 2, y - 14), fill((241, 194, 125)))
            line(c, x + 4, y - 30, x + 22, y - 30, (55, 65, 81), 4)
            line(c, x - 20, y - 6, x + 22, y - 6, (55, 65, 81), 4)
        elif p in ("scroll", "map", "letter"):
            if p == "letter":
                shape(c, rrect(x - 34, y - 46, x + 34, y + 2, 4), (246, 238, 214), w=4)
                c.drawPath(poly([(x - 34, y - 46), (x, y - 20), (x + 34, y - 46)], close=False), stroke(INK, 4))
            else:
                shape(c, rrect(x - 40, y - 70, x + 40, y + 10, 4), (240, 226, 190), w=4)
                for yy in (y - 50, y - 34, y - 18):
                    line(c, x - 26, yy, x + 26, yy, (170, 150, 110), 4)
                shape(c, rrect(x - 46, y - 78, x + 46, y - 64, 7), (220, 200, 160), w=4)
        elif p in ("torch", "candle"):
            if p == "torch":
                line(c, x, y + 60, x + 10, y - 60, (110, 74, 44), 12)
                fx, fy = x + 12, y - 70
            else:
                shape(c, rrect(x - 8, y - 50, x + 8, y + 4, 3), (246, 238, 214), w=4)
                fx, fy = x, y - 56
            k = 1 + 0.18 * math.sin(t * 17) + 0.1 * math.sin(t * 29)
            c.drawCircle(fx, fy - 10, 60 * k, fill((255, 200, 90), 50))
            flame = skia.Path()
            flame.moveTo(fx - 16 * k, fy)
            flame.cubicTo(fx - 20 * k, fy - 30 * k, fx, fy - 40 * k, fx + 2, fy - 56 * k)
            flame.cubicTo(fx + 20 * k, fy - 30 * k, fx + 16 * k, fy - 10, fx + 14 * k, fy)
            flame.close()
            shape(c, flame, (255, 170, 60), outline=(220, 90, 40), w=4)
        elif p == "lantern":
            line(c, x, y, x, y + 26, INK, 4)
            c.drawCircle(x, y + 60, 50, fill((255, 220, 120), 60))
            shape(c, rrect(x - 22, y + 26, x + 22, y + 86, 6), (255, 220, 130), w=5)
        elif p == "quill":
            q = skia.Path()
            q.moveTo(x, y + 10)
            q.cubicTo(x + 10, y - 40, x + 40, y - 80, x + 60, y - 110)
            q.cubicTo(x + 30, y - 70, x + 20, y - 40, x, y + 10)
            shape(c, q, WHITE, w=4)
        elif p == "telescope":
            c.save()
            c.translate(x, y)
            c.rotate(-30)
            shape(c, rrect(-20, -14, 130, 14, 6), (180, 140, 70), w=5)
            shape(c, rrect(100, -18, 140, 18, 6), (150, 110, 50), w=5)
            c.restore()
        elif p == "book":
            shape(c, rrect(x - 36, y - 50, x + 36, y + 4, 4), a, w=5)
            line(c, x - 30, y - 4, x + 30, y - 4, WHITE, 5)
        elif p == "bucket":
            shape(c, poly([(x - 30, y + 20), (x + 30, y + 20), (x + 24, y + 80), (x - 24, y + 80)]), (150, 120, 80), w=5)
            c.drawPath(oval(x, y + 22, 30, 8), fill((90, 160, 220)))
            arc = skia.Path()
            arc.moveTo(x - 30, y + 20)
            arc.quadTo(x, y - 20, x + 30, y + 20)
            c.drawPath(arc, stroke(INK, 4))
        elif p in ("hammer", "pickaxe"):
            line(c, x, y + 40, x, y - 90, (130, 90, 56), 9)
            if p == "hammer":
                shape(c, rrect(x - 30, y - 110, x + 30, y - 80, 4), (150, 156, 168), w=5)
            else:
                pk = skia.Path()
                pk.moveTo(x - 60, y - 70)
                pk.quadTo(x, y - 120, x + 60, y - 70)
                c.drawPath(pk, stroke(INK, 16))
                c.drawPath(pk, stroke((170, 176, 188), 9))
        elif p == "shield":
            shape(c, oval(x + 6, y - 20, 56, 64), a, w=6)
            shape(c, oval(x + 6, y - 20, 16, 16), (220, 220, 230), w=4)
        elif p == "cup":
            shape(c, rrect(x - 18, y - 40, x + 18, y + 4, 6), (220, 220, 230), w=4)
        elif p == "cheese":                                             # a big wheel of hard cheese
            shape(c, oval(x, y - 10, 58, 22), (246, 220, 140), w=5)
            shape(c, rrect(x - 58, y - 46, x + 58, y - 10, 6), (232, 196, 110), w=5)
            shape(c, oval(x, y - 46, 58, 22), (250, 228, 160), w=5)


_cast_key = None


def set_cast(spec: dict | None) -> None:
    """Replace the drawable cast with the people of this episode (cheap to call often)."""
    global _cast_key
    key = hashlib.sha1(json.dumps(spec or {}, sort_keys=True).encode()).hexdigest()
    if key == _cast_key:
        return
    rigs.CAST.clear()
    for pid, p in (spec or {}).items():
        rigs.CAST[pid] = Person(pid, p)
    _cast_key = key
