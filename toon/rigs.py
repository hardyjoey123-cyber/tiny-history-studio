"""Character rigs: every character is drawn from code, from the same numbers, in every frame.

A rig is drawn with its feet at (0, 0), facing right. The renderer moves, flips and scales it.
All the acting comes in through one `pose` dict (see stage.pose_at): expression numbers, where the
eyes look, mouth shape for speech, arm gestures, squash and stretch, lean, walk cycle.
"""
from __future__ import annotations

import math

import skia

from .draw import INK, WHITE, clamp, fill, lerp, line, oval, rrect, shade, shape, stroke

# ---------------------------------------------------------------- expressions (numbers, so they blend)
BASE = dict(open=1.0, lid=0.0, arc=0.0, pupil=1.0, bl=0.0, br=0.0, bh=0.0, smile=0.25, mopen=0.0, mwide=1.0, mround=0.0,
            teeth=0.0, blush=0.0, sweat=0.0, tears=0.0, sparkle=0.0, tilt=0.0, squash=0.0)


def _e(**kw):
    d = dict(BASE)
    d.update(kw)
    return d


EXPRESSIONS = {
    "neutral": _e(),
    "happy": _e(smile=0.9, mopen=0.22, bh=0.3),
    "excited": _e(open=1.18, pupil=1.12, smile=1.0, mopen=0.7, bh=0.7, sparkle=1.0, squash=-0.03),
    "laugh": _e(open=0.0, arc=1.0, smile=1.0, mopen=0.95, bh=0.45, teeth=1.0, squash=-0.02),
    "hopeful": _e(open=1.22, pupil=1.25, bl=-10, br=-10, bh=0.55, smile=0.6, mopen=0.15, sparkle=1.0),
    "sad": _e(open=0.85, lid=0.22, bl=-18, br=-18, smile=-0.8, bh=-0.1, tilt=4, squash=0.04),
    "heartbroken": _e(open=1.1, pupil=1.2, bl=-24, br=-24, smile=-1.0, mopen=0.18, tears=1.0, sparkle=1.0, squash=0.06, tilt=5),
    "worried": _e(open=1.05, pupil=0.85, bl=-14, br=-14, bh=0.2, smile=-0.45, mopen=0.1, sweat=0.7),
    "scared": _e(open=1.32, pupil=0.55, bl=-20, br=-20, bh=0.8, smile=-0.6, mopen=0.6, mwide=1.15, teeth=1.0, sweat=1.0),
    "angry": _e(open=0.9, lid=0.25, bl=22, br=22, bh=-0.55, smile=-0.6, mopen=0.16, teeth=1.0),
    "smug": _e(open=0.72, lid=0.45, bl=8, br=-12, bh=0.25, smile=0.75),
    "deadpan": _e(open=0.8, lid=0.5, bh=-0.35, smile=-0.05, mwide=0.7),
    "surprised": _e(open=1.32, pupil=0.75, bh=1.0, smile=0.0, mopen=0.55, mround=1.0),
    "suspicious": _e(open=0.6, lid=0.5, bl=14, br=-8, bh=-0.2, smile=-0.25, mwide=0.8),
    "thinking": _e(open=0.95, bl=-6, br=12, bh=0.3, smile=-0.1, mwide=0.6),
    "embarrassed": _e(open=0.9, blush=1.0, smile=0.35, bl=-10, br=-10, sweat=0.45, mwide=0.8),
    "determined": _e(open=0.92, lid=0.15, bl=16, br=16, bh=-0.3, smile=0.5),
    "sleepy": _e(open=0.38, lid=0.7, smile=0.0, bh=-0.4, squash=0.03),
    # added 2026-11-29 for physical acting
    "strain": _e(open=0.0, arc=0.0, bl=20, br=20, bh=-0.6, smile=-0.35, mopen=0.32, mwide=1.3, teeth=1.0, sweat=0.9, squash=0.02),
    "relieved": _e(open=0.55, lid=0.45, bl=-12, br=-12, bh=0.1, smile=0.55, mopen=0.12, squash=0.03),
    "nervous": _e(open=1.0, pupil=0.8, bl=-14, br=-14, bh=0.35, smile=-0.25, mwide=0.6, sweat=0.6),
    "awe": _e(open=1.25, pupil=1.15, bh=0.85, smile=0.15, mopen=0.38, mround=0.8, sparkle=1.0),
    # added 2026-11-29: bigger cartoon reactions for twists and reveals
    "shocked": _e(open=1.5, pupil=0.42, bl=-6, br=-6, bh=1.25, smile=-0.2, mopen=0.85, mround=0.7, sweat=1.0, squash=-0.05),
    "jaw_drop": _e(open=1.42, pupil=0.5, bh=1.15, smile=-0.1, mopen=1.65, mwide=0.85, mround=0.35, teeth=1.0, squash=-0.07),
}

# mouth shapes for speech: (open, wide, round, teeth)
VISEMES = {
    "rest": (0.0, 1.0, 0.0, 0.0), "M": (0.0, 0.9, 0.0, 0.0), "F": (0.14, 0.9, 0.0, 1.0), "O": (0.6, 0.6, 1.0, 0.0),
    "U": (0.32, 0.5, 1.0, 0.0), "E": (0.34, 1.2, 0.0, 1.0), "C": (0.22, 1.0, 0.0, 1.0), "A": (0.9, 1.0, 0.15, 0.0),
}

# ---------------------------------------------------------------- gestures
# ("p", angle, reach, wave_amount, wave_speed, phase): angle 0 = arm straight down, 90 = straight out, 180 = straight up
# ("a", anchor, dx, dy, jitter): hand goes to a spot on the body (eyes, cheek, chin, hip, chest)
_REST = ("p", 14, 0.93, 2, 0.5, 0)
GESTURES = {
    "rest": (_REST, ("p", 14, 0.93, 2, 0.5, 1.5)),
    "hips": (("a", "hip", 0, 0, 0), ("a", "hip", 0, 0, 0)),
    "point": (_REST, ("p", 98, 1.0, 1, 0.6, 0)),
    "point_up": (("a", "hip", 0, 0, 0), ("p", 168, 1.0, 1.5, 0.6, 0)),
    "point_down": (_REST, ("p", 48, 1.0, 1, 0.6, 0)),
    "shrug": (("p", 100, 0.72, 2, 1, 0), ("p", 100, 0.72, 2, 1, 0)),
    "wave": (_REST, ("p", 152, 0.95, 16, 1.8, 0)),
    "cheer": (("p", 158, 1.0, 5, 1.4, 0), ("p", 158, 1.0, 5, 1.4, 1.6)),
    "facepalm": (_REST, ("a", "eyes", 40, -46, 0)),           # hand pressed to the temple, beside the eye (never over it)
    "think": (("a", "hip", 0, 0, 0), ("a", "chin", 0, 0, 0)),
    "eat": (("a", "chin", 6, 4, 3), ("a", "chin", -6, 4, 3)),   # both hands at the mouth, chewing (2026-12-19)
    "cover_eyes": (("a", "eyes", 0, 0, 0), ("a", "eyes", 0, 0, 0)),
    "gasp": (("a", "cheek", 0, 0, 0), ("a", "cheek", 0, 0, 0)),
    "tremble": (("a", "cheek", 0, 10, 2.5), ("a", "cheek", 0, 10, 2.5)),
    "plead": (("a", "chest", 8, 0, 0), ("a", "chest", -8, 0, 0)),
    "cross": (("a", "chest", 60, 20, 0), ("a", "chest", -60, 20, 0)),
    "reach": (("p", 80, 0.8, 2, 0.8, 0), ("p", 100, 1.0, 2, 0.8, 1)),
    "flail": (("p", 135, 1.0, 16, 1.6, 0), ("p", 135, 1.0, 16, 1.6, 2.4)),
    "present": (("a", "hip", 0, 0, 0), ("p", 82, 0.92, 2, 1, 0)),
    "thumbs_up": (_REST, ("p", 112, 0.8, 2, 1, 0)),
    "droop": (("p", 4, 1.0, 1, 0.4, 0), ("p", 4, 1.0, 1, 0.4, 1)),
    # working with things (added 2026-11-28): the arms do what the narrator says
    "hammer": (("p", 70, 0.85, 2, 1, 0), ("p", 118, 0.95, 26, 1.4, 0)),       # front arm swings up and down
    "squeeze": (_REST, ("p", 64, 0.62, 2, 1.5, 0)),                            # front hand forward, squeezing
    "hold_out": (("p", 86, 0.95, 2, 1, 0), ("p", 90, 1.0, 2, 1, 0.8)),        # both arms forward: steadying, carrying
    "grab_high": (("p", 128, 1.0, 3, 1.2, 0), ("p", 134, 1.0, 3, 1.2, 1.3)),     # both arms up and forward: catching, holding on
    "toss": (("a", "hip", 0, 0, 0), ("p", 150, 0.9, 0, 0, 0)),               # front hand flicked up
    "push": (("p", 76, 1.0, 2, 1, 0), ("p", 80, 1.0, 2, 1, 0.7)),            # both arms out low and forward
    "dig": (("p", 40, 0.95, 20, 1.1, 0), ("p", 46, 1.0, 20, 1.1, 0.4)),       # both arms down working the ground
    "shade_eyes": (_REST, ("a", "eyes", 26, -52, 0)),                         # looking far away
    "sneak": (("p", 62, 0.62, 3, 1.4, 0), ("p", 74, 0.66, 3, 1.4, 1.2)),      # hands up and close, creeping
    "wipe_brow": (_REST, ("a", "eyes", 6, -66, 3)),                           # back of the hand across the forehead
    "wring": (("a", "chest", 22, 26, 3), ("a", "chest", -22, 26, 3)),         # hands twisting together: nerves
    # 2026-11-30: work at a desk or a press
    "write": (("p", 64, 0.72, 2, 0.6, 0), ("p", 58, 0.78, 3, 3.0, 0)),        # back hand steadies the page, front hand scribbles
    "dab": (("p", 66, 0.9, 10, 1.8, 0), ("p", 70, 0.95, 10, 1.8, 0)),         # both hands dab ink balls onto the type
}


HAND_SETTLED = 0.4      # a held gesture keeps only 40% of its wiggle
HAND_SETTLE_S = 1.5     # seconds a new gesture takes to settle


class Rig:
    name = "rig"
    body = (200, 80, 80)          # main colour
    skin = (200, 80, 80)          # colour around the eyes (for eyelids)
    hand = (200, 80, 80)
    height = 500                  # top of the character above the feet
    half_w = 120
    reach_w = 120                 # how far anything sticks out sideways (thumb, bells, ribs): used to space characters
    face = (0, -340)              # centre between the eyes
    eye_r, eye_gap, mouth_dy, mouth_w, mouth_h = 34, 52, 64, 38, 34
    shoulder = (115, -295)
    arm_len, hand_r = 190, 25
    hip, leg_len = (52, -72), 72  # hip None = no legs (hops instead of walking)
    chest_y, hip_y = -230, -150
    shoe = (120, 82, 56)
    scale = 1.0

    # ---- arms
    def hand_pos(self, side: int, gesture: str, t: float, calm: float = 1.0):
        """calm < 1 shrinks the gesture's own wiggle (2026-12-01: Joey found the hands moved too much)."""
        spec = GESTURES.get(gesture, GESTURES["rest"])[0 if side < 0 else 1]
        sx, sy = side * self.shoulder[0], self.shoulder[1]
        if spec[0] == "p":
            _, ang, reach, amp, hz, ph = spec
            a = math.radians(ang + amp * calm * math.sin(t * hz * 2 * math.pi + ph + (0.7 if side < 0 else 0)))
            return sx + side * math.sin(a) * self.arm_len * reach, sy + math.cos(a) * self.arm_len * reach
        _, anchor, dx, dy, jit = spec
        fx, fy = self.face
        if anchor == "eyes":
            x, y = fx + side * self.eye_gap, fy + 4
        elif anchor == "cheek":
            x, y = fx + side * (self.eye_gap + self.eye_r * 0.9), fy + self.mouth_dy * 0.75
        elif anchor == "chin":
            x, y = fx + side * 16, fy + self.mouth_dy + 40
        elif anchor == "hip":
            x, y = side * self.half_w * 0.86, self.hip_y
        else:  # chest
            x, y = side * 20, self.chest_y
        jx = math.sin(t * 31 + side) * jit * calm
        jy = math.cos(t * 27 + side * 2) * jit * calm
        return x + dx + jx, y + dy + jy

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
        e1 = (mx + px * h, my + py * h)
        e2 = (mx - px * h, my - py * h)
        ex, ey = e1 if (side * e1[0] + e1[1] * 0.35) > (side * e2[0] + e2[1] * 0.35) else e2   # elbow points out and down
        p = skia.Path()
        p.moveTo(sx, sy)
        p.quadTo(2 * ex - mx, 2 * ey - my, hx, hy)
        c.drawPath(p, stroke(INK, 14))
        shape(c, oval(hx, hy, self.hand_r, self.hand_r), self.hand, w=6)

    # ---- legs
    def _legs(self, c, pose):
        if not self.hip:
            return
        ph, amt = pose.get("walk", 0.0), pose.get("walk_amt", 0.0)
        for i, side in enumerate((-1, 1)):
            a = ph + i * math.pi
            fx = side * self.hip[0] + math.sin(a) * 30 * amt
            lift = max(0.0, math.cos(a)) * 24 * amt
            hx, hy = side * self.hip[0], self.hip[1]
            line(c, hx, hy, fx, -14 - lift, INK, 14)
            shape(c, oval(fx + 12, -15 - lift, 38, 19), self.shoe, w=6)

    # ---- face
    def _face(self, c, pose):
        e = pose["expr"]
        t = pose.get("t", 0.0)
        turn = pose.get("turn", 0.0)
        lx, ly = pose.get("look", (0.0, 0.0))
        s = 1.0
        cx = self.face[0] + turn * 20 + pose.get("face_dx", 0.0)
        cy = self.face[1] + pose.get("face_dy", 0.0)
        gap = self.eye_gap * (1 - 0.1 * turn)
        blink = pose.get("blink", 0.0)
        o = e["open"] * (1 - blink)
        ry0 = self.eye_r * 1.18
        for side in (-1, 1):
            ex = cx + side * gap
            rx = self.eye_r * (1 - 0.2 * turn if side > 0 else 1.0)
            if getattr(self, "eye_style", "big") == "dot":       # small dark eyes, the look of the history cartoons
                self._dot_eye(c, ex, cy, o, e, lx, ly, blink)
            elif o < 0.14:
                k = lerp(-0.22, 0.95, e["arc"] if blink < 0.5 else 0.0)
                p = skia.Path()
                p.moveTo(ex - rx, cy + k * ry0 * 0.25)
                p.quadTo(ex, cy - k * ry0 * 1.1, ex + rx, cy + k * ry0 * 0.25)
                c.drawPath(p, stroke(INK, 8))
            else:
                ry = ry0 * min(o, 1.35) ** 0.9
                eye = oval(ex, cy, rx, ry)
                c.save()
                c.clipPath(eye, True)
                c.drawPaint(fill(WHITE))
                pr = rx * 0.56 * e["pupil"]
                px, py = ex + lx * rx * 0.42, cy + ly * ry * 0.4
                c.drawCircle(px, py, pr, fill(INK))
                c.drawCircle(px - pr * 0.36, py - pr * 0.36, pr * 0.34, fill(WHITE))
                if e["sparkle"] > 0.3:
                    c.drawCircle(px + pr * 0.32, py + pr * 0.34, pr * 0.2 * e["sparkle"], fill(WHITE))
                if e["lid"] > 0.03:
                    yl = cy - ry + 2 * ry * e["lid"]
                    c.drawRect(skia.Rect.MakeLTRB(ex - rx - 6, cy - ry - 6, ex + rx + 6, yl), fill(shade(self.skin, 0.86)))
                    line(c, ex - rx - 4, yl, ex + rx + 4, yl, INK, 6)
                c.restore()
                c.drawPath(eye, stroke(INK, 6))
            # eyebrow
            dot = getattr(self, "eye_style", "big") == "dot"
            by = cy - ry0 - (10 if dot else 18) - e["bh"] * (12 if dot else 15)
            bw = self.eye_r * (1.05 if dot else 0.95)
            dy = math.tan(math.radians(e["bl"] if side < 0 else e["br"])) * bw
            line(c, ex - side * bw, by + dy, ex + side * bw, by - dy, getattr(self, "brow_rgb", INK), getattr(self, "brow_w", 13) if dot else 11)
            if e["blush"] > 0.05:
                c.drawOval(skia.Rect.MakeXYWH(ex + side * rx * 0.4 - 20, cy + ry0 + 4, 40, 20), fill((255, 120, 130), e["blush"] * 150))
            if e["tears"] > 0.3:
                slide = (t * 46 + side * 9) % 46
                c.drawPath(_drop(ex + side * rx * 0.5, cy + ry0 * 0.7 + slide, 9), fill((120, 190, 255), 235 * (1 - slide / 46)))
        if e["sweat"] > 0.25:
            slide = (t * 22) % 26
            sx_ = cx - gap - self.eye_r * 1.5
            shape(c, _drop(sx_, cy - ry0 * 1.5 + slide, 12), (140, 205, 255), w=4, a=255 * clamp(e["sweat"]))
        # mouth
        talk = pose.get("talk")
        env = pose.get("env", 0.0)
        if talk:
            mo, mw, mr, teeth = talk[0] * (0.45 + 0.75 * env), talk[1], talk[2], talk[3]
            sm = e["smile"] * 0.45
        else:
            mo, mw, mr, teeth, sm = e["mopen"], e["mwide"], e["mround"], e["teeth"], e["smile"]
        mx, my = cx + turn * 6, cy + self.mouth_dy
        w = self.mouth_w * mw * (1 - 0.42 * mr)
        yc = my - sm * 9
        if mo < 0.07:
            p = skia.Path()
            p.moveTo(mx - w, yc)
            p.quadTo(mx, my + sm * 26, mx + w, yc)
            c.drawPath(p, stroke(INK, 8))
            return
        h = self.mouth_h * mo * (1 + 0.3 * mr)
        if mr > 0.5:
            m = oval(mx, my + h * 0.35, w, max(h * 0.8, 7))
            top = my + h * 0.35 - max(h * 0.8, 7)
        else:
            m = skia.Path()
            m.moveTo(mx - w, yc)
            m.quadTo(mx, yc + sm * 8 - h * 0.35, mx + w, yc)
            m.quadTo(mx, yc + h * 2.0 + sm * 12, mx - w, yc)
            m.close()
            top = yc - h * 0.2
        c.save()
        c.clipPath(m, True)
        c.drawPaint(fill((112, 34, 48)))
        if mo > 0.34:
            c.drawOval(skia.Rect.MakeLTRB(mx - w * 0.62, my + h * 0.62, mx + w * 0.62, my + h * 1.6), fill((236, 110, 120)))
        if teeth > 0.5 or mo > 0.5:
            c.drawRect(skia.Rect.MakeLTRB(mx - w, top - 4, mx + w, top + max(7.0, h * 0.36)), fill(WHITE))
        c.restore()
        c.drawPath(m, stroke(INK, 6))

    # ---- whole character
    def hip_pivot(self) -> float:
        return float(self.hip[1]) if self.hip else float(self.hip_y)

    def hand_targets(self, pose: dict) -> list:
        """Where both hands go, in the upper body's own space: the gesture, the walk's arm swing, and on top of that
        any hand placed on an object (pose['hands'], blended in by pose['hands_k'])."""
        t = pose.get("t", 0.0)
        mixg = pose.get("gmix", 1.0)
        ov = pose.get("hands") or (None, None)
        ok = pose.get("hands_k", 1.0)
        sw_ph, sw_amp = pose.get("swing", (0.0, 0.0))
        age = pose.get("g_age", 9.0)                              # a gesture is lively when it starts, then settles
        calm_b = HAND_SETTLED + (1 - HAND_SETTLED) * max(0.0, 1 - age / HAND_SETTLE_S)
        out = []
        for i, side in enumerate((-1, 1)):
            ax, ay = self.hand_pos(side, pose.get("ga", "rest"), t, HAND_SETTLED)
            bx, by = self.hand_pos(side, pose.get("gb", "rest"), t, calm_b)
            hx, hy = lerp(ax, bx, mixg), lerp(ay, by, mixg)
            hy -= pose.get("env", 0.0) * 10                       # hands lift a little with the voice
            if sw_amp:                                            # arms swing against the legs while walking
                a = sw_ph + (0.0 if side > 0 else math.pi)
                hx += math.sin(a) * 24 * sw_amp
                hy -= abs(math.cos(a)) * 6 * sw_amp
            back, front = pose.get("reach", (1e9, 1e9))
            hx = min(hx, front) if hx > 0 else max(hx, -back)     # never reach into a neighbour
            tgt = ov[i] if i < len(ov) else None
            if tgt is not None:
                hx, hy = lerp(hx, tgt[0], ok), lerp(hy, tgt[1], ok)
            out.append((side, hx, hy))
        return out

    def draw(self, c: skia.Canvas, pose: dict) -> None:
        sq = pose.get("squash", 0.0) + pose["expr"]["squash"]
        c.save()
        c.rotate(pose.get("lean", 0.0) + pose["expr"]["tilt"] * 0.5)
        self._legs(c, pose)
        c.translate(0, pose.get("crouch", 0.0))                   # knees bend: everything above the hips drops
        bend = pose.get("bend", 0.0)
        if bend:                                                  # bending at the waist (forward = positive)
            hp = self.hip_pivot()
            c.translate(0, hp)
            c.rotate(bend)
            c.translate(0, -hp)
        c.scale(1 + sq * 0.7, 1 - sq)
        hands = self.hand_targets(pose)
        pose["_hands_local"] = hands
        for side, hx, hy in hands:                            # arms behind the body
            if abs(hx) >= self.half_w * 0.8 and not (pose.get("hands_front") and pose.get("hands")):
                self._arm(c, side, hx, hy)
        self._before_body(c, pose)
        self._body(c, pose)
        self._face(c, pose)
        self._after_face(c, pose)
        for side, hx, hy in hands:                            # arms in front (hand on face, chest, hip, or round an object)
            if abs(hx) < self.half_w * 0.8 or (pose.get("hands_front") and pose.get("hands")):
                self._arm(c, side, hx, hy)
        self._hold(c, pose, hands[1][1], hands[1][2])
        c.restore()

    def draw_hands(self, c: skia.Canvas, pose: dict) -> None:
        """Only the hands, drawn again on top of a held object so the fingers wrap over its edge."""
        sq = pose.get("squash", 0.0) + pose["expr"]["squash"]
        c.save()
        c.rotate(pose.get("lean", 0.0) + pose["expr"]["tilt"] * 0.5)
        c.translate(0, pose.get("crouch", 0.0))
        bend = pose.get("bend", 0.0)
        if bend:
            hp = self.hip_pivot()
            c.translate(0, hp)
            c.rotate(bend)
            c.translate(0, -hp)
        c.scale(1 + sq * 0.7, 1 - sq)
        for i, (side, hx, hy) in enumerate(pose.get("_hands_local") or self.hand_targets(pose)):
            if (pose.get("hands") or (None, None))[i] is not None:
                shape(c, oval(hx, hy, self.hand_r + 1, self.hand_r), self.hand, w=6)
                shape(c, oval(hx + side * 10, hy - 10, 7, 9), self.hand, w=4)
        c.restore()

    # ---- the same chain of moves as draw(), as numbers: upper-body space <-> world
    def _chain(self, pose: dict):
        fl = pose.get("flip", 1.0)
        sx = pose["scale"] * (1 if fl >= 0 else -1) * max(abs(fl), 0.4)
        sy = pose["scale"]
        rot = math.radians(pose.get("lean", 0.0) + pose["expr"]["tilt"] * 0.5)
        sq = pose.get("squash", 0.0) + pose["expr"]["squash"]
        return sx, sy, rot, pose.get("crouch", 0.0), math.radians(pose.get("bend", 0.0)), self.hip_pivot(), 1 + sq * 0.7, 1 - sq

    def to_world(self, pose: dict, lx: float, ly: float) -> tuple[float, float]:
        sx, sy, rot, cr, bd, hp, kx, ky = self._chain(pose)
        x, y = lx * kx, ly * ky
        y -= hp
        x, y = x * math.cos(bd) - y * math.sin(bd), x * math.sin(bd) + y * math.cos(bd)
        y += hp + cr
        x, y = x * math.cos(rot) - y * math.sin(rot), x * math.sin(rot) + y * math.cos(rot)
        return pose["x"] + x * sx, pose["y"] - pose.get("lift", 0.0) + y * sy

    def to_local(self, pose: dict, wx: float, wy: float) -> tuple[float, float]:
        sx, sy, rot, cr, bd, hp, kx, ky = self._chain(pose)
        x, y = (wx - pose["x"]) / sx, (wy - (pose["y"] - pose.get("lift", 0.0))) / sy
        x, y = x * math.cos(-rot) - y * math.sin(-rot), x * math.sin(-rot) + y * math.cos(-rot)
        y -= hp + cr
        x, y = x * math.cos(-bd) - y * math.sin(-bd), x * math.sin(-bd) + y * math.cos(-bd)
        y += hp
        return x / kx, y / ky

    def head_world(self, pose: dict) -> tuple[float, float]:
        return self.to_world(pose, self.face[0], self.face[1])

    def _dot_eye(self, c, ex, cy, o, e, lx, ly, blink):
        if o < 0.2 or e["arc"] > 0.5:
            k = 0.9 if (e["arc"] > 0.5 and blink < 0.5) else -0.1           # happy arcs, or a closed line
            p = skia.Path()
            p.moveTo(ex - 13, cy + 3)
            p.quadTo(ex, cy - k * 16, ex + 13, cy + 3)
            c.drawPath(p, stroke(INK, 7))
            return
        x, y = ex + lx * 5, cy + ly * 5
        if o > 1.15:                                                       # shocked: small pupil in a white eye
            shape(c, oval(x, y, 14, 18 * min(o, 1.4)), WHITE, w=5)
            c.drawCircle(x + lx * 3, y + ly * 3, 5.5, fill(INK))
            return
        ry = 12.5 * min(o, 1.2) * (1 - 0.55 * e["lid"])
        c.drawOval(skia.Rect.MakeLTRB(x - 7.5, y - ry, x + 7.5, y + ry), fill(INK))
        c.drawCircle(x - 2.5, y - ry * 0.45, 2.6, fill(WHITE, 220))
        if e["lid"] > 0.3:                                                 # heavy lid line (smug, sleepy, suspicious)
            line(c, x - 14, y - ry - 2, x + 14, y - ry + 1, INK, 6)

    def _before_body(self, c, pose):
        pass

    def _after_face(self, c, pose):
        pass

    def _hold(self, c, pose, hx, hy):
        pass

    def _body(self, c, pose):  # pragma: no cover - each character draws its own
        raise NotImplementedError

    def _cel(self, c, path, rgb, dx=-16, dy=-12, w=7):
        """Flat colour with one soft shadow edge on the right and bottom, then the outline."""
        c.save()
        c.clipPath(path, True)
        c.drawPaint(fill(shade(rgb, 0.8)))
        c.save()
        c.translate(dx, dy)
        c.drawPath(path, fill(rgb))
        c.restore()
        c.restore()
        c.drawPath(path, stroke(INK, w))


def _drop(x, y, r) -> skia.Path:
    p = skia.Path()
    p.moveTo(x, y - r * 1.7)
    p.cubicTo(x + r * 1.3, y, x + r, y + r, x, y + r)
    p.cubicTo(x - r, y + r, x - r * 1.3, y, x, y - r * 1.7)
    p.close()
    return p


# ================================================================ the cast
class Mitten(Rig):
    """A knitted mitten. Mitt (red) and Dex (blue) share this rig with different colours and trim."""
    height = 500
    half_w = 126
    reach_w = 180
    face = (4, -345)
    eye_r, eye_gap, mouth_dy, mouth_w, mouth_h = 35, 54, 68, 40, 36
    shoulder = (118, -292)
    arm_len, hand_r = 190, 26
    hip, leg_len = (54, -72), 72
    chest_y, hip_y = -236, -168

    def __init__(self, name, body, cuff, trim, pattern="zigzag", tag=False, shoe=(120, 82, 56), scale=1.0):
        self.name, self.body, self.skin, self.hand = name, body, body, body
        self.cuff, self.trim, self.pattern, self.tag, self.shoe, self.scale = cuff, trim, pattern, tag, shoe, scale

    def _body(self, c, pose):
        t = pose.get("t", 0.0)
        sp = pose.get("special", {})
        th = sp.get("thumb", 0.0)
        c.save()                                             # the thumb, tucked behind the body on the front side
        c.translate(112, -262)
        c.rotate(24 - th * 40 + math.sin(t * 2.2) * 2)
        thumb = oval(22, -34, 50, 86)
        self._cel(c, thumb, self.body, -8, -8)
        c.restore()
        if self.tag:                                         # Dex's lost-property tag, tied to the back of his cuff
            line(c, -112, -150, -150, -104, (236, 226, 200), 4)
            c.save()
            c.translate(-150, -104)
            c.rotate(-14 + math.sin(t * 1.7) * 6)
            shape(c, rrect(-58, 0, 6, 40, 6), (246, 238, 214), w=5)
            c.drawCircle(-4, 20, 5, fill(INK))
            line(c, -48, 14, -18, 14, shade((246, 238, 214), 0.7), 4)
            line(c, -40, 27, -18, 27, shade((246, 238, 214), 0.7), 4)
            c.restore()
        body = skia.Path()
        body.moveTo(-112, -70)
        body.cubicTo(-128, -200, -134, -300, -126, -352)
        body.cubicTo(-120, -458, -62, -496, 0, -496)
        body.cubicTo(62, -496, 120, -458, 126, -352)
        body.cubicTo(134, -300, 128, -200, 112, -70)
        body.close()
        self._cel(c, body, self.body, -18, -12)
        c.save()
        c.clipPath(body, True)
        if self.pattern == "zigzag":
            z = skia.Path()
            z.moveTo(-140, -196)
            x, up = -140, True
            while x < 140:
                x += 28
                z.lineTo(x, -214 if up else -186)
                up = not up
            c.drawPath(z, stroke(self.trim, 11))
        else:
            for y in (-212, -186):
                line(c, -140, y, 140, y, self.trim, 10)
        c.restore()
        cuff = rrect(-126, -160, 126, -64, 24)
        self._cel(c, cuff, self.cuff, -10, -8)
        for x in range(-100, 101, 25):
            line(c, x, -148, x, -78, shade(self.cuff, 0.8), 5)
        c.drawPath(cuff, stroke(INK, 7))


class Umbrella(Rig):
    """Brolly: a folded umbrella who stands on her tip and hops."""
    name = "brolly"
    body = skin = hand = (250, 196, 46)
    height = 625
    half_w = 100
    reach_w = 116
    face = (2, -350)
    eye_r, eye_gap, mouth_dy, mouth_w, mouth_h = 27, 41, 54, 30, 30
    shoulder = (90, -318)
    arm_len, hand_r = 186, 22
    hip, leg_len = None, 0
    chest_y, hip_y = -250, -200

    def _body(self, c, pose):
        t = pose.get("t", 0.0)
        tw = pose.get("special", {}).get("twitch", 0.0)
        steel = (156, 162, 178)
        shape(c, skia.Path().addPoly([skia.Point(-8, -58), skia.Point(8, -58), skia.Point(4, 0), skia.Point(-4, 0)], True), steel, w=5)
        c.save()                                             # the one bent rib
        c.translate(-72, -398)
        c.rotate(tw * 22 * math.sin(t * 34) + math.sin(t * 1.3) * 2)
        line(c, 0, 0, -74, 46, INK, 12)
        line(c, 0, 0, -74, 46, steel, 5)
        shape(c, oval(-76, 48, 9, 9), steel, w=4)
        c.restore()
        shape(c, rrect(-8, -528, 8, -456, 3), steel, w=5)     # shaft
        h = skia.Path()                                      # hooked wooden handle
        h.moveTo(0, -518)
        h.lineTo(0, -566)
        h.cubicTo(0, -626, 80, -626, 80, -566)
        c.drawPath(h, stroke(INK, 36))
        c.drawPath(h, stroke((178, 114, 66), 22))
        h2 = skia.Path()
        h2.moveTo(-5, -560)
        h2.cubicTo(-4, -606, 50, -614, 68, -588)
        c.drawPath(h2, stroke((214, 156, 100), 5))
        body = skia.Path()
        body.moveTo(-20, -56)
        body.cubicTo(-72, -150, -108, -300, -100, -424)
        body.cubicTo(-98, -456, -60, -474, 0, -474)
        body.cubicTo(60, -474, 98, -456, 100, -424)
        body.cubicTo(108, -300, 72, -150, 20, -56)
        body.close()
        self._cel(c, body, self.body, -14, -10)
        c.save()
        c.clipPath(body, True)
        for s in (-1, 1):
            f = skia.Path()
            f.moveTo(s * 58, -470)
            f.cubicTo(s * 70, -330, s * 44, -170, s * 9, -60)
            c.drawPath(f, stroke(shade(self.body, 0.78), 5))
        c.restore()
        strap = rrect(-70, -196, 70, -156, 12)
        c.save()
        c.clipPath(body, True)
        c.drawPath(strap, fill((232, 118, 62)))
        line(c, -80, -196, 80, -196, INK, 6)
        line(c, -80, -156, 80, -156, INK, 6)
        c.restore()
        shape(c, oval(26, -176, 12, 12), WHITE, w=5)
        c.drawCircle(26, -176, 3, fill(INK))


class Clock(Rig):
    """Tock: a twin-bell alarm clock whose alarm goes off when he panics."""
    name = "tock"
    body = hand = (40, 170, 158)
    skin = (252, 243, 220)
    height = 395
    half_w = 140
    reach_w = 152
    face = (0, -222)
    eye_r, eye_gap, mouth_dy, mouth_w, mouth_h = 30, 46, 76, 34, 30
    shoulder = (136, -196)
    arm_len, hand_r = 178, 24
    hip, leg_len = (60, -74), 74
    chest_y, hip_y = -120, -120
    shoe = (224, 120, 60)

    def _body(self, c, pose):
        t = pose.get("t", 0.0)
        ring = pose.get("special", {}).get("ring", 0.0)
        gold = (242, 190, 62)
        jit = math.sin(t * 150) * 13 * ring
        shape(c, oval(-140, -196, 16, 26), gold, w=5)        # wind-up key on the back
        shape(c, oval(-158, -196, 12, 18), gold, w=5)
        line(c, 0, -318, jit * 1.6, -372, INK, 9)             # hammer
        shape(c, oval(jit * 1.6, -374, 12, 12), gold, w=5)
        for s in (-1, 1):
            c.save()
            c.translate(s * 84, -316)
            c.rotate(s * 30 + jit * 0.8)
            line(c, 0, 10, 0, 30, INK, 9)
            dome = skia.Path()
            dome.moveTo(-54, 10)
            dome.cubicTo(-54, -58, 54, -58, 54, 10)
            dome.close()
            self._cel(c, dome, gold, -8, -6)
            c.restore()
            if ring > 0.15:
                for k in range(3):
                    a = math.radians(-90 + s * (38 + k * 20))
                    r0, r1 = 150 + (t * 300 + k * 13) % 26, 178 + (t * 300 + k * 13) % 26
                    line(c, s * 84 + math.cos(a) * (r0 - 110), -316 + math.sin(a) * (r0 - 110),
                         s * 84 + math.cos(a) * (r1 - 110), -316 + math.sin(a) * (r1 - 110), INK, 6, 255 * ring)
        self._cel(c, oval(0, -186, 140, 140), self.body, -16, -12)
        shape(c, oval(0, -190, 110, 110), self.skin, w=6)
        for k in range(12):
            a = math.radians(k * 30)
            r0 = 92 if k % 3 == 0 else 98
            line(c, math.sin(a) * r0, -190 - math.cos(a) * r0, math.sin(a) * 104, -190 - math.cos(a) * 104, INK, 5 if k % 3 == 0 else 3, 120)
        # the hands sit between the eyes and the mouth like a tiny moustache; they spin when he panics
        sec = math.floor(t) + min(1.0, (t % 1) * 6)
        am = math.radians(sec * 6 + ring * t * 1400)
        ah = math.radians(300 + sec * 0.5 + ring * t * 500)
        px, py = pose.get("face_dx", 0.0) + pose.get("turn", 0.0) * 14, -176 + pose.get("face_dy", 0.0)
        line(c, px, py, px + math.sin(ah) * 20, py - math.cos(ah) * 20, INK, 8)
        line(c, px, py, px + math.sin(am) * 31, py - math.cos(am) * 31, INK, 5)
        shape(c, oval(px, py, 7, 7), (226, 74, 62), w=4)


def build_cast() -> dict:
    return {
        "mitt": Mitten("mitt", body=(226, 62, 58), cuff=(247, 234, 206), trim=(247, 234, 206), pattern="zigzag"),
        "brolly": Umbrella(),
        "tock": Clock(),
        "dex": Mitten("dex", body=(64, 118, 204), cuff=(214, 220, 232), trim=(255, 206, 84), pattern="stripes", tag=True,
                      shoe=(70, 74, 92), scale=0.94),
    }


CAST = build_cast()
# caption colour for each speaker
SPEAKER_COLORS = {"mitt": (255, 120, 104), "brolly": (255, 214, 74), "tock": (92, 226, 208), "dex": (128, 178, 255)}
