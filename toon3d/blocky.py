"""Blocky 3D look (2026-12-14, Joey: "i want to change to a 3D animation style like roblock" -> "Blender 3D, automatic").

Runs INSIDE Blender:  blender -b --factory-startup -P toon3d/blocky.py -- plan.json
Builds our own blocky characters (no Roblox assets, names or logos) and a small town, animates the plan, renders PNG
frames. Everything is made from code, like the 2D show.

This first version renders the test clip "The Line That Led Nowhere" (plan["story"] == "line-test"): it proves the
look, the moves and the render speed before the studio's writer is switched over to 3D.
"""
from __future__ import annotations

import json
import math
import os
import random
import sys
from pathlib import Path

import bmesh
import bpy

# ------------------------------------------------------------------ materials
MATS: dict = {}


def lin(c) -> tuple:
    """'#rrggbb' -> linear RGBA (Blender works in linear light)."""
    if isinstance(c, str):
        c = tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))

    def f(v):
        v /= 255.0
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return (f(c[0]), f(c[1]), f(c[2]), 1.0)


def _bsdf(m):
    return next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


def material(color: str, rough: float = 0.55, spec: float = 0.3):
    """Smooth plastic, like toy bricks."""
    key = (color, rough, spec)
    if key in MATS:
        return MATS[key]
    m = bpy.data.materials.new(f"plastic_{color}_{rough}")
    m.use_nodes = True
    b = _bsdf(m)
    b.inputs["Base Color"].default_value = lin(color)
    b.inputs["Roughness"].default_value = rough
    for name in ("Specular IOR Level", "Specular"):
        if name in b.inputs:
            b.inputs[name].default_value = spec
            break
    MATS[key] = m
    return m


def darker(color: str, k: float = 0.8) -> str:
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02X%02X%02X" % (int(r * k), int(g * k), int(b * k))


def tile_material(base: str, line: str, scale: float = 0.5, vertical: bool = False, offset: float = 0.0, brick=None):
    """A plaza of square tiles (Blender's brick texture with no offset); vertical = on a wall facing the camera."""
    m = bpy.data.materials.new(f"tiles_{base}")
    m.use_nodes = True
    nt = m.node_tree
    b = _bsdf(m)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    br = nt.nodes.new("ShaderNodeTexBrick")
    if vertical:
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Rotation"].default_value = (-math.pi / 2, 0, 0)
        nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
        nt.links.new(mp.outputs["Vector"], br.inputs["Vector"])
    else:
        nt.links.new(tc.outputs["Object"], br.inputs["Vector"])   # tiles measured in world units, not stretched
    br.offset = offset
    br.inputs["Color1"].default_value = lin(base)
    br.inputs["Color2"].default_value = lin(base)
    br.inputs["Mortar"].default_value = lin(line)
    br.inputs["Scale"].default_value = scale
    br.inputs["Mortar Size"].default_value = 0.012
    br.inputs["Brick Width"].default_value = (brick or (2.0 if offset else 1.0, 1.0))[0]
    br.inputs["Row Height"].default_value = (brick or (1.0, 1.0))[1]
    nt.links.new(br.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.8
    return m


def image_material(path: str):
    m = bpy.data.materials.new(os.path.basename(path))
    m.use_nodes = True
    nt = m.node_tree
    b = _bsdf(m)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(path)
    tex.interpolation = "Cubic"
    nt.links.new(tex.outputs["Color"], b.inputs["Base Color"])
    nt.links.new(tex.outputs["Alpha"], b.inputs["Alpha"])
    b.inputs["Roughness"].default_value = 0.6
    for attr, val in (("surface_render_method", "DITHERED"), ("blend_method", "HASHED")):
        try:
            setattr(m, attr, val)
        except (AttributeError, TypeError):
            pass
    return m


# ------------------------------------------------------------------ shapes
def link(ob):
    bpy.context.scene.collection.objects.link(ob)
    return ob


def empty(name, loc=(0, 0, 0), parent=None):
    ob = link(bpy.data.objects.new(name, None))
    ob.empty_display_size = 0.3
    ob.parent = parent
    ob.location = loc
    return ob


def box(name, size, loc, color, parent=None, bevel=0.06, rough=0.55, mat=None, soft=False):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= size[0]
        v.co.y *= size[1]
        v.co.z *= size[2]
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = True
    mesh.materials.append(mat or material(color, rough))
    ob = link(bpy.data.objects.new(name, mesh))
    ob.parent = parent
    ob.location = loc
    if bevel:
        mod = ob.modifiers.new("bevel", "BEVEL")
        mod.width = bevel
        mod.segments = 5 if soft else 3
        mod.limit_method = "NONE"
        try:
            mod.harden_normals = not soft          # soft: rounded toy edges that catch the light smoothly
        except AttributeError:
            pass
    return ob


def wedge(name, w, d, h, loc, color, parent=None):
    """A roof: a triangular prism along x."""
    mesh = bpy.data.meshes.new(name)
    x, y = w / 2, d / 2
    verts = [(-x, -y, 0), (x, -y, 0), (x, y, 0), (-x, y, 0), (-x, 0, h), (x, 0, h)]
    faces = [(0, 1, 5, 4), (2, 3, 4, 5), (0, 4, 3), (1, 2, 5), (0, 3, 2, 1)]
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    mesh.materials.append(material(color, 0.6))
    ob = link(bpy.data.objects.new(name, mesh))
    ob.parent = parent
    ob.location = loc
    mod = ob.modifiers.new("bevel", "BEVEL")
    mod.width = 0.08
    mod.segments = 2
    return ob


def ball(name, r, loc, color, parent=None):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=3, radius=r)
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = True
    mesh.materials.append(material(color, 0.6))
    ob = link(bpy.data.objects.new(name, mesh))
    ob.parent = parent
    ob.location = loc
    return ob


def plane(name, w, h, loc, mat, parent=None, rot=(math.pi / 2, 0, 0)):
    mesh = bpy.data.meshes.new(name)
    x, y = w / 2, h / 2
    mesh.from_pydata([(-x, -y, 0), (x, -y, 0), (x, y, 0), (-x, y, 0)], [], [(0, 1, 2, 3)])
    uv = mesh.uv_layers.new()
    for i, co in enumerate([(0, 0), (1, 0), (1, 1), (0, 1)]):
        uv.data[i].uv = co
    mesh.materials.append(mat)
    ob = link(bpy.data.objects.new(name, mesh))
    ob.parent = parent
    ob.location = loc
    ob.rotation_euler = rot
    return ob


# ------------------------------------------------------------------ people
FACE_DIR = ""
FACE_MATS: dict = {}
EXPRESSIONS = ("neutral", "happy", "laugh", "sad", "worried", "scared", "angry", "smug", "deadpan", "surprised", "shocked",
               "suspicious", "curious", "embarrassed", "determined", "sleepy", "excited", "blink")   # = toon3d/faces.py FACES
EXPRESSIONS += tuple("blink_" + n for n in ("neutral", "happy", "sad", "worried", "angry", "suspicious", "curious",
                                            "embarrassed", "determined", "excited"))   # = faces.BLINKS (2026-12-19)


def face_mat(expr: str):
    if expr not in FACE_MATS:
        FACE_MATS[expr] = image_material(os.path.join(FACE_DIR, f"face_{expr}.png"))
    return FACE_MATS[expr]


TW, TD = 1.8, 0.92          # a person's torso width and depth (2.0 x 1.0 until 2026-12-16)


class Person:
    """A blocky person about 5.2 units tall. Front = -Y before turning. Joints: waist (bend), neck, shoulders, hips."""

    def __init__(self, name, x, y, facing=0.0, skin="#F1C27D", shirt="#3B82F6", pants="#334155", hair="#4B2E1E",
                 shoes="#2A2A2A", hat=None, long_hair=False, hair_style="short"):
        self.name = name
        self.root = empty(name, (x, y, 0))
        self.root.rotation_euler.z = math.radians(facing)
        self.pelvis = empty(name + "_pelvis", (0, 0, 2.0), self.root)
        self.waist = empty(name + "_waist", (0, 0, 0), self.pelvis)
        box(name + "_torso", (TW, TD, 2), (0, 0, 1), shirt, self.waist, 0.3, soft=True)          # slimmer since 2026-12-16
        box(name + "_belt", (TW, TD + 0.02, 0.26), (0, 0, 0.13), pants, self.waist, 0.12, soft=True)
        self.neck = empty(name + "_neck", (0, 0, 2.0), self.waist)
        box(name + "_neckpiece", (0.62, 0.6, 0.3), (0, 0, 0.1), skin, self.neck, 0.12, soft=True)
        box(name + "_head", (1.32, 1.22, 1.22), (0, 0, 0.68), skin, self.neck, 0.42, soft=True)
        self.faces = {}
        for ex in EXPRESSIONS:
            self.faces[ex] = plane(f"{name}_face_{ex}", 1.04, 1.04, (0, -0.618, 0.64), face_mat(ex), self.neck)
        if long_hair and hair_style == "short":
            hair_style = "long"
        if hair_style not in ("bald", "none"):
            if hair_style == "wig":
                hair = "#F3F4F6"
            box(name + "_hair", (1.4, 1.3, 0.38), (0, 0.03, 1.22), hair, self.neck, 0.17, soft=True)
            box(name + "_hairback", (1.4, 0.42, 0.95), (0, 0.46, 0.86), hair, self.neck, 0.17, soft=True)
        if hair_style in ("long", "wig"):
            box(name + "_hairlong", (1.44, 0.5, 1.45), (0, 0.43, 0.35), hair, self.neck, 0.2, soft=True)
        if hair_style in ("curly", "wig"):
            for k, (hx, hy) in enumerate(((-0.45, -0.3), (0.0, -0.35), (0.45, -0.3), (-0.5, 0.2), (0.5, 0.2), (0.0, 0.3))):
                box(f"{name}_curl{k}", (0.55, 0.55, 0.45), (hx, hy, 1.4), hair, self.neck, 0.22, soft=True)
        elif hair_style == "bun":
            box(name + "_bun", (0.7, 0.62, 0.62), (0, 0.55, 1.42), hair, self.neck, 0.3, soft=True)
        elif hair_style == "braids":
            for sx in (-0.72, 0.72):
                box(f"{name}_braid{sx}", (0.3, 0.3, 1.3), (sx, 0.15, 0.25), hair, self.neck, 0.13, soft=True)
        if hat == "cap":
            box(name + "_cap", (1.44, 1.34, 0.44), (0, 0.02, 1.38), "#DC2626", self.neck, 0.18, soft=True)
            box(name + "_capbrim", (1.2, 0.62, 0.12), (0, -0.8, 1.2), "#DC2626", self.neck, 0.05, soft=True)
        self.arms, self.legs = [], []
        for side in (-1, 1):
            sh = empty(f"{name}_shoulder{side}", ((TW / 2 + 0.42) * side, 0, 1.9), self.waist)
            box(f"{name}_arm{side}", (0.8, 0.8, 1.55), (0, 0, -0.72), shirt, sh, 0.3, soft=True)
            box(f"{name}_hand{side}", (0.74, 0.74, 0.5), (0, 0, -1.72), skin, sh, 0.28, soft=True)
            self.arms.append(sh)
            hp = empty(f"{name}_hip{side}", (0.45 * side, 0, 0), self.pelvis)
            box(f"{name}_leg{side}", (0.84, 0.84, 1.75), (0, 0, -0.86), pants, hp, 0.28, soft=True)
            box(f"{name}_shoe{side}", (0.88, 1.08, 0.36), (0, -0.08, -1.82), shoes, hp, 0.16, soft=True)
            self.legs.append(hp)
        self.expr = None
        self.set_face("neutral", 1)

    # every value is keyframed on the frame it is set (the driver below walks frame by frame)
    def key(self, f, ob, path):
        ob.keyframe_insert(path, frame=f)

    def set_face(self, expr, f):
        if expr == self.expr:
            return
        for ex, ob in self.faces.items():
            ob.hide_render = ex != expr
            ob.hide_viewport = ex != expr
            ob.keyframe_insert("hide_render", frame=f)
            ob.keyframe_insert("hide_viewport", frame=f)
        self.expr = expr

    def pose(self, f, x=None, y=None, facing=None, bob=0.0, bend=0.0, arms=(0.0, 0.0), legs=(0.0, 0.0), head_turn=0.0,
             head_nod=0.0, arm_out=(0.0, 0.0), scale=None):
        r = self.root
        if x is not None:
            r.location.x = x
        if y is not None:
            r.location.y = y
        if facing is not None:
            r.rotation_euler.z = math.radians(facing)
        self.key(f, r, "location")
        self.key(f, r, "rotation_euler")
        if scale is not None:
            r.scale = (scale, scale, scale)
            self.key(f, r, "scale")
        self.pelvis.location.z = 2.0 + bob
        self.key(f, self.pelvis, "location")
        self.waist.rotation_euler.x = math.radians(bend)            # + = bend forward
        self.key(f, self.waist, "rotation_euler")
        self.neck.rotation_euler = (math.radians(head_nod), 0, math.radians(head_turn))
        self.key(f, self.neck, "rotation_euler")
        for sh, a, o in zip(self.arms, arms, arm_out):
            sh.rotation_euler = (math.radians(-a), math.radians(o * (1 if sh is self.arms[0] else -1)), 0)   # + = swing forward
            self.key(f, sh, "rotation_euler")
        for hp, a in zip(self.legs, legs):
            hp.rotation_euler.x = math.radians(-a)
            self.key(f, hp, "rotation_euler")


# ------------------------------------------------------------------ the town (2026-12-14 v2, Joey: "more stuff in the background")
BUILDING_COLORS = ["#F59E0B", "#EF4444", "#3B82F6", "#10B981", "#A855F7", "#F97316", "#14B8A6", "#EAB308", "#EC4899", "#F1F5F9"]
ROOFS = ["#7C2D12", "#1E3A8A", "#374151", "#991B1B", "#065F46"]
CAR_COLORS = ["#DC2626", "#2563EB", "#FACC15", "#F8FAFC", "#16A34A", "#111827", "#F97316"]


def house(name, x, y, rot, rnd, w=8.0, d=7.0, h=None, color=None, shop=None):
    """A building facing -Y (before turning): windows with frames, a door with a step, maybe a shop front with a sign
    board and a striped awning, flower boxes, a chimney."""
    h = h or rnd.choice([7.0, 8.0, 10.0, 12.0, 14.0])
    root = empty(name, (x, y, 0))
    root.rotation_euler.z = math.radians(rot)
    c = color or rnd.choice(BUILDING_COLORS)
    box(name + "_body", (w, d, h), (0, 0, h / 2), c, root, 0.14)
    box(name + "_base", (w + 0.2, d + 0.2, 0.7), (0, 0, 0.35), "#E5E7EB", root, 0.08)
    if rnd.random() < 0.6:
        wedge(name + "_roof", w + 0.6, d + 0.8, rnd.choice([2.4, 3.0, 3.6]), (0, 0, h), rnd.choice(ROOFS), root)
        if rnd.random() < 0.6:
            box(name + "_chimney", (0.9, 0.9, 2.2), (w * 0.28, d * 0.15, h + 2.0), "#7F1D1D", root, 0.08)
    else:
        box(name + "_ledge", (w + 0.4, d + 0.4, 0.45), (0, 0, h + 0.2), "#E5E7EB", root, 0.08)
    front = -d / 2
    shop = rnd.random() < 0.5 if shop is None else shop
    box(name + "_door", (1.7, 0.3, 3.1), (-w * 0.28 if shop else 0, front - 0.05, 1.55 + 0.3), "#5B3A1E", root, 0.06)
    box(name + "_knob", (0.2, 0.2, 0.2), ((-w * 0.28 if shop else 0) + 0.55, front - 0.25, 1.7), "#FCD34D", root, 0.06)
    box(name + "_step", (2.4, 0.9, 0.3), (-w * 0.28 if shop else 0, front - 0.45, 0.15), "#D1D5DB", root, 0.05)
    if shop:
        box(name + "_shopwin", (w * 0.42, 0.25, 2.4), (w * 0.18, front - 0.05, 1.9), "#BFE3F5", root, 0.05, rough=0.12)
        box(name + "_shopframe", (w * 0.46, 0.2, 2.7), (w * 0.18, front + 0.02, 1.9), "#FFFFFF", root, 0.05)
        box(name + "_sign", (w * 0.7, 0.3, 1.0), (0, front - 0.12, 4.0), rnd.choice(["#1F2937", "#7C2D12", "#FFFFFF", "#1E3A8A"]), root, 0.08)
        box(name + "_signtxt", (w * 0.5, 0.1, 0.4), (0, front - 0.3, 4.0), rnd.choice(["#FDE68A", "#F87171", "#60A5FA", "#34D399"]), root, 0.05)
        stripes = 7
        a, b = rnd.choice([("#EF4444", "#FFFFFF"), ("#22C55E", "#FFFFFF"), ("#3B82F6", "#FFFFFF"), ("#F59E0B", "#FFFFFF")])
        for k in range(stripes):
            sx = -w * 0.4 + (k + 0.5) * w * 0.8 / stripes
            box(f"{name}_awn{k}", (w * 0.8 / stripes, 1.6, 0.22), (sx, front - 0.8, 3.25), a if k % 2 == 0 else b, root, 0.03)
    floors = range(1 if not shop else 2, int((h - 1) // 3) + 1)
    for fl in floors:
        wz = fl * 3.0 + 1.2 if shop else fl * 3.0 + 0.6
        if wz > h - 1.2:
            continue
        for wx in (-w * 0.3, w * 0.3) if w < 9 else (-w * 0.33, 0, w * 0.33):
            if not shop and fl == 1 and abs(wx) < 1.5:
                continue
            box(f"{name}_wf{fl}_{wx:.1f}", (1.8, 0.2, 2.0), (wx, front + 0.02, wz), "#FFFFFF", root, 0.04)
            box(f"{name}_wg{fl}_{wx:.1f}", (1.45, 0.25, 1.65), (wx, front - 0.05, wz), "#A5D8F3", root, 0.04, rough=0.12)
            if rnd.random() < 0.35:
                box(f"{name}_fb{fl}_{wx:.1f}", (1.8, 0.5, 0.35), (wx, front - 0.35, wz - 1.05), "#7C4A21", root, 0.05)
                for q in range(3):
                    box(f"{name}_fl{fl}_{wx:.1f}_{q}", (0.38, 0.38, 0.38), (wx - 0.55 + q * 0.55, front - 0.35, wz - 0.75),
                        rnd.choice(["#F43F5E", "#FACC15", "#A855F7", "#FB923C"]), root, 0.12, soft=True)
    if rnd.random() < 0.7:
        for side in (-1, 1):
            bush(f"{name}_bush{side}", (side * (w / 2 - 0.9), front - 1.0), rnd, parent=root, small=True)
    return root


def bush(name, xy, rnd, parent=None, small=False):
    r = empty(name, (xy[0], xy[1], 0), parent)
    k = 0.7 if small else 1.0
    g = rnd.choice(["#2F9E44", "#37B24D", "#40C057", "#2B8A3E"])
    box(name + "_a", (1.6 * k, 1.4 * k, 1.2 * k), (0, 0, 0.6 * k), g, r, 0.5 * k, soft=True)
    box(name + "_b", (1.1 * k, 1.0 * k, 0.9 * k), (0.5 * k, 0.1, 1.15 * k), g, r, 0.4 * k, soft=True)
    return r


def tree(name, x, y, rnd, kind="round", s=1.0):
    t = empty(name, (x, y, 0))
    t.scale = (s, s, s)
    box(name + "_trunk", (0.9, 0.9, 4), (0, 0, 2), "#7C4A21", t, 0.12)
    if kind == "pine":
        for k, (w_, z) in enumerate(((4.6, 4.4), (3.4, 6.2), (2.2, 7.8))):
            box(f"{name}_p{k}", (w_, w_, 2.0), (0, 0, z), "#1F7A3A", t, 0.35, soft=True)
    else:
        g = rnd.choice(["#2F9E44", "#37B24D", "#40C057"])
        box(name + "_leaves", (4.4, 4.4, 3.6), (0, 0, 5.4), g, t, 0.9, soft=True)
        box(name + "_top", (3.0, 3.0, 2.2), (0.3, -0.2, 7.6), g, t, 0.7, soft=True)
        box(name + "_side", (2.2, 2.2, 2.0), (-1.9, 0.4, 5.0), g, t, 0.6, soft=True)
    return t


def car(name, x, y, rot, color):
    r = empty(name, (x, y, 0))
    r.rotation_euler.z = math.radians(rot)
    box(name + "_body", (5.6, 2.6, 1.3), (0, 0, 1.15), color, r, 0.35, soft=True)
    box(name + "_cab", (3.0, 2.3, 1.2), (-0.3, 0, 2.3), color, r, 0.35, soft=True)
    box(name + "_glass", (3.04, 2.34, 0.75), (-0.3, 0, 2.35), "#9FD3F0", r, 0.2, rough=0.1)
    for wx in (-1.8, 1.8):
        for wy in (-1.25, 1.25):
            box(f"{name}_wheel{wx}{wy}", (1.15, 0.5, 1.15), (wx, wy, 0.58), "#1F2937", r, 0.4, soft=True)
    box(name + "_light1", (0.15, 0.6, 0.35), (2.82, -0.75, 1.35), "#FEF3C7", r, 0.05)
    box(name + "_light2", (0.15, 0.6, 0.35), (2.82, 0.75, 1.35), "#FEF3C7", r, 0.05)
    return r


def bench(name, x, y, rot):
    r = empty(name, (x, y, 0))
    r.rotation_euler.z = math.radians(rot)
    for k in range(3):
        box(f"{name}_slat{k}", (3.6, 0.35, 0.18), (0, -0.4 + k * 0.4, 1.0), "#B45309", r, 0.05)
    box(name + "_back", (3.6, 0.18, 0.9), (0, 0.55, 1.6), "#B45309", r, 0.05)
    for lx in (-1.5, 1.5):
        box(f"{name}_leg{lx}", (0.2, 1.2, 1.0), (lx, 0, 0.5), "#374151", r, 0.04)
    return r


def street_bits(rnd):
    """Things along the pavement: hydrants, bins, a mailbox, flower beds, a market stall, balloons."""
    hy = empty("hydrant", (-13.5, -3.6, 0))
    box("hydrant_body", (0.7, 0.7, 1.2), (0, 0, 0.6), "#DC2626", hy, 0.2, soft=True)
    box("hydrant_top", (0.5, 0.5, 0.35), (0, 0, 1.35), "#DC2626", hy, 0.15, soft=True)
    for i, (x, y) in enumerate([(-6.5, 16.5), (12.5, -3.4), (24, 15)]):
        b = empty(f"bin{i}", (x, y, 0))
        box(f"bin{i}_body", (1.0, 1.0, 1.4), (0, 0, 0.7), "#15803D", b, 0.12)
        box(f"bin{i}_lid", (1.15, 1.15, 0.18), (0, 0, 1.45), "#166534", b, 0.06)
    mb = empty("mailbox", (16.5, -3.3, 0))
    box("mailbox_post", (0.25, 0.25, 1.5), (0, 0, 0.75), "#374151", mb, 0.04)
    box("mailbox_box", (0.8, 1.2, 0.8), (0, 0, 1.8), "#2563EB", mb, 0.25, soft=True)
    for i, x in enumerate((-17, 17)):                                        # flower beds at the plaza corners
        fb = empty(f"bed{i}", (x, 13, 0))
        box(f"bed{i}_edge", (5, 3, 0.6), (0, 0, 0.3), "#9CA3AF", fb, 0.1)
        box(f"bed{i}_soil", (4.6, 2.6, 0.62), (0, 0, 0.32), "#5B3A1E", fb, 0.05)
        for q in range(10):
            box(f"bed{i}_f{q}", (0.5, 0.5, 0.5), (-1.9 + (q % 5) * 0.95, -0.6 + (q // 5) * 1.2, 0.85),
                rnd.choice(["#F43F5E", "#FACC15", "#A855F7", "#FB923C", "#F8FAFC"]), fb, 0.16, soft=True)
    st = empty("stall", (21, 4, 0))                                             # a market stall with fruit
    st.rotation_euler.z = math.radians(-90)
    box("stall_table", (4.6, 2.2, 1.4), (0, 0, 0.7), "#92400E", st, 0.1)
    for k in range(6):
        box(f"stall_fruit{k}", (0.55, 0.55, 0.55), (-1.8 + k * 0.72, 0, 1.7), rnd.choice(["#EF4444", "#F97316", "#FACC15", "#84CC16"]), st, 0.2, soft=True)
    for px in (-2.1, 2.1):
        box(f"stall_pole{px}", (0.18, 0.18, 3.6), (px, 0.8, 1.8), "#F8FAFC", st, 0.03)
    for k in range(6):
        box(f"stall_roof{k}", (4.8 / 6, 3.0, 0.2), (-2.4 + (k + 0.5) * 0.8, 0.2, 3.7), "#EF4444" if k % 2 else "#FFFFFF", st, 0.03)
    bl = empty("balloons", (-21, 6, 0))                                         # a bunch of balloons on a post
    box("balloons_post", (0.12, 0.12, 4.5), (0, 0, 2.25), "#E5E7EB", bl, 0.02)
    for k, (bx, bz, c) in enumerate([(0, 5.3, "#EF4444"), (0.7, 4.9, "#FACC15"), (-0.6, 5.0, "#3B82F6"), (0.2, 5.9, "#22C55E")]):
        ball(f"balloon{k}", 0.55, (bx, 0, bz), c, bl)


def far_away(rnd, sky="day", skyline=True, hills=True):
    """Depth behind the town: a pale skyline, rolling hills, clouds."""
    for i in range(16 if skyline else 0):                                       # skyline (lighter = further away)
        x = -110 + i * 15 + rnd.uniform(-3, 3)
        h = rnd.uniform(14, 40)
        box(f"sky{i}", (rnd.uniform(8, 13), 8, h), (x, rnd.uniform(95, 115), h / 2), rnd.choice(["#A7C4E5", "#B8D0EA", "#9DB8D9", "#C3D6EC"]), bevel=0.3)
    for i in range(7 if hills else 0):                                          # hills
        r = rnd.uniform(28, 46)
        hl = ball(f"hill{i}", r, (-150 + i * 50 + rnd.uniform(-10, 10), rnd.uniform(150, 175), -r * 0.55), rnd.choice(["#7CC47F", "#86C98A", "#6FB873"]))
        hl.scale = (1.4, 1.0, 0.75)
    for i in range(9):                                                          # puffy clouds
        cl = empty(f"cloud{i}", (-90 + i * 23 + rnd.uniform(-6, 6), rnd.uniform(70, 120), rnd.uniform(34, 58)))
        for k in range(rnd.randint(3, 5)):
            sz = rnd.uniform(4, 7)
            box(f"cloud{i}_{k}", (sz * 1.4, sz, sz * 0.8), (k * 3.2 - 6, rnd.uniform(-1, 1), rnd.uniform(-0.6, 1.2)), "#FFFFFF", cl, sz * 0.38, soft=True)


def town(seed=3):
    rnd = random.Random(seed)
    ground = box("ground", (500, 500, 1), (0, 0, -0.5), "#6BBF59", bevel=0, rough=0.9)
    ground.modifiers.clear()
    box("plaza", (48, 30, 0.3), (0, 8, 0.0), "#B8B1A2", bevel=0.05, mat=tile_material("#C9C2B2", "#9A9384", 0.25))
    box("pavement", (90, 5, 0.32), (0, -4.6, 0.0), "#D1D5DB", bevel=0.05, mat=tile_material("#D6D3CC", "#ABA69C", 0.5))
    box("curb", (90, 0.5, 0.45), (0, -7.2, 0.0), "#E5E7EB", bevel=0.05)
    box("road", (90, 10, 0.1), (0, -12.5, 0.0), "#4B5563", bevel=0, rough=0.85)
    for k in range(18):                                                          # dashed middle line
        box(f"dash{k}", (2.4, 0.3, 0.12), (-42 + k * 5, -12.5, 0.02), "#FDE68A", bevel=0)
    for k in range(6):                                                           # zebra crossing
        box(f"zebra{k}", (0.9, 8.6, 0.12), (-26 + k * 1.6, -12.5, 0.03), "#F8FAFC", bevel=0)
    box("pavement_far", (90, 4, 0.32), (0, -19.5, 0.0), "#D1D5DB", bevel=0.05)
    # buildings: a row behind the plaza, the sides, and a second taller row behind
    for i in range(6):
        house(f"back{i}", -22.5 + i * 9, 27, 0, rnd, w=8.6)
    for i in range(4):
        house(f"left{i}", -30, 19 - i * 9.4, 90, rnd, w=8.6)
        house(f"right{i}", 30, 19 - i * 9.4, -90, rnd, w=8.6)
    for i in range(7):
        house(f"row2_{i}", -33 + i * 11, 42, 0, rnd, w=10, h=rnd.choice([15.0, 18.0, 21.0]), shop=False)
    for i in range(5):                                                           # across the road (seen in wide shots)
        house(f"front{i}", -30 + i * 15, -26, 180, rnd, w=10)
    # trees, lamps, benches, cars
    for i, (x, y) in enumerate([(-22, -3), (22, -3), (-23, 18), (23, 18), (-38, -2), (38, -2), (-45, 30), (45, 30), (-12, 21), (12, 21)]):
        tree(f"tree{i}", x, y, rnd, "pine" if i in (6, 7) else "round", s=rnd.uniform(0.9, 1.15))
    for i, (x, y) in enumerate([(-10, -3.8), (10, -3.8), (-10, 16), (10, 16), (-30, -3.8), (30, -3.8)]):
        lp = empty(f"lamp{i}", (x, y, 0))
        box(f"lamp{i}_pole", (0.35, 0.35, 6), (0, 0, 3), "#1F2937", lp, 0.05)
        box(f"lamp{i}_arm", (0.25, 1.2, 0.25), (0, -0.4, 6.0), "#1F2937", lp, 0.05)
        box(f"lamp{i}_light", (0.9, 0.9, 0.7), (0, -0.9, 5.7), "#FFF3B0", lp, 0.2)
    for i, (x, y, r) in enumerate([(-16, 16, 0), (16, 16, 0), (-6, -4.2, 180), (6, -4.2, 180)]):
        bench(f"bench{i}", x, y, r)
    for i, x in enumerate((-34, -18, 3, 20, 36)):
        car(f"car{i}", x + rnd.uniform(-1, 1), -9.6 if i % 2 == 0 else -15.4, 0 if i % 2 == 0 else 180, CAR_COLORS[i % len(CAR_COLORS)])
    fountain = empty("fountain", (0, 12, 0))
    box("fountain_base", (7, 7, 1.0), (0, 0, 0.5), "#9CA3AF", fountain, 0.25, soft=True)
    box("fountain_water", (6.2, 6.2, 0.2), (0, 0, 0.95), "#60A5FA", fountain, 0.1, rough=0.1)
    box("fountain_mid", (1.4, 1.4, 3.0), (0, 0, 2.0), "#9CA3AF", fountain, 0.25, soft=True)
    box("fountain_bowl", (3.0, 3.0, 0.5), (0, 0, 3.4), "#9CA3AF", fountain, 0.2, soft=True)
    box("fountain_spout", (0.6, 0.6, 0.9), (0, 0, 4.0), "#93C5FD", fountain, 0.25, soft=True)
    street_bits(rnd)
    far_away(rnd)


def background_people(end, seed=21, fps=30):
    """A few people strolling across the far side of the plaza and the pavement, so the town feels alive."""
    rnd = random.Random(seed)
    routes = [((-26, 22), (26, 22)), ((26, 19.5), (-26, 19.5)), ((-40, -5.2), (40, -5.2)), ((40, -4.0), (-40, -4.0))]
    for i, (a, b) in enumerate(routes):
        shirt, pants = PALETTE[(i * 3 + 1) % len(PALETTE)]
        facing = 90 if b[0] > a[0] else -90
        p = Person(f"bg{i}", a[0], a[1], facing=facing, shirt=shirt, pants=pants, skin=rnd.choice(SKINS),
                   hair=rnd.choice(HAIRS), long_hair=rnd.random() < 0.4)
        p.set_face(rnd.choice(["neutral", "happy"]), 1)
        start = rnd.uniform(0, 0.5)
        x0 = a[0] + (b[0] - a[0]) * start
        walk(p, 1, end, x0, b[0], a[1], b[1], facing, speed_k=1.0)


def sky_and_light():
    sc = bpy.context.scene
    world = bpy.data.worlds.new("sky")
    sc.world = world
    world.use_nodes = True
    nt = world.node_tree
    bg = next(n for n in nt.nodes if n.type == "BACKGROUND")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = lin("#CFEFFF")
    ramp.color_ramp.elements[1].position = 0.45
    ramp.color_ramp.elements[1].color = lin("#4FA8F0")
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 1.0
    sun = bpy.data.lights.new("sun", "SUN")
    sun.energy = 3.2
    sun.angle = math.radians(6)
    s = link(bpy.data.objects.new("sun", sun))
    s.rotation_euler = (math.radians(50), math.radians(8), math.radians(-35))
    fill = bpy.data.lights.new("fill", "SUN")
    fill.energy = 0.6
    fill.angle = math.radians(30)
    try:
        fill.use_shadow = False
    except AttributeError:
        pass
    f = link(bpy.data.objects.new("fill", fill))
    f.rotation_euler = (math.radians(60), 0, math.radians(150))


def camera(name, lens=35):
    cam = bpy.data.cameras.new(name)
    cam.lens = lens
    cam.clip_end = 500
    ob = link(bpy.data.objects.new(name, cam))
    tgt = empty(name + "_target")
    con = ob.constraints.new("TRACK_TO")
    con.target = tgt
    con.track_axis = "TRACK_NEGATIVE_Z"
    con.up_axis = "UP_Y"
    return ob, tgt


def cam_move(cam, tgt, f0, f1, p0, p1, t0, t1):
    """Camera glides from p0 to p1 looking from t0 to t1 between frames f0 and f1 (eased)."""
    for f, p, t in ((f0, p0, t0), (f1, p1, t1)):
        cam.location = p
        cam.keyframe_insert("location", frame=f)
        tgt.location = t
        tgt.keyframe_insert("location", frame=f)


def cut(scene, f, cam):
    m = scene.timeline_markers.new(f"cut{f}", frame=f)
    m.camera = cam


# ------------------------------------------------------------------ the test story: "The Line That Led Nowhere"
PALETTE = [("#3B82F6", "#1E3A8A"), ("#EF4444", "#374151"), ("#10B981", "#1F2937"), ("#F59E0B", "#4B5563"),
           ("#A855F7", "#312E81"), ("#EC4899", "#334155"), ("#14B8A6", "#0F172A"), ("#F97316", "#3F3F46"),
           ("#FFFFFF", "#1D4ED8"), ("#84CC16", "#422006")]
SKINS = ["#F1C27D", "#E0AC69", "#C68642", "#8D5524", "#FFDBAC", "#F5D0A9"]
HAIRS = ["#2B1B12", "#4B2E1E", "#A0522D", "#E3B35A", "#111111", "#7B3F00"]


def walk(p, f0, f1, x0, x1, y0, y1, facing, speed_k=1.0):
    """Walk in a straight line between two frames: legs and arms swing, the body bobs."""
    n = max(1, f1 - f0)
    dist = math.hypot(x1 - x0, y1 - y0)
    for f in range(f0, f1 + 1):
        u = (f - f0) / n
        e = u * u * (3 - 2 * u) if dist < 3 else u                   # short moves ease in and out
        ph = (e * dist) / 2.6 * math.pi * speed_k
        sw = 32 * math.sin(ph) * min(1, u * 6, (1 - u) * 6 + 0.25)
        p.pose(f, x0 + (x1 - x0) * e, y0 + (y1 - y0) * e, facing, bob=0.12 * abs(math.sin(ph)), bend=4,
               arms=(-sw * 0.9, sw * 0.9), legs=(sw, -sw))


def idle(p, f0, f1, facing=None, seed=0, look=0.0, bend=0.0):
    rnd = random.Random(seed)
    turn_every = rnd.randint(40, 80)
    for f in range(f0, f1 + 1, 6):
        t = f / 30.0
        tt = look + (18 * math.sin((f + seed * 13) / turn_every * math.pi) if look == 0 else 0)
        p.pose(f, facing=facing, bob=0.03 * math.sin(t * 2.2 + seed), bend=bend + 1.5 * math.sin(t * 1.3 + seed),
               arms=(2 * math.sin(t * 2 + seed), 2 * math.sin(t * 2 + seed + 1)), head_turn=tt)


def line_test(plan):
    sc = bpy.context.scene
    fps = plan["fps"]
    F = lambda s: int(round(s * fps)) + 1
    L = plan["lines"]                                   # [{"t0", "t1"}] narration lines, seconds
    end = F(plan["seconds"])
    town()
    sky_and_light()
    background_people(end)
    # 1. Gus walks into the plaza and bends down to tie his shoe
    gus = Person("gus", -7, 2, facing=90, shirt="#F59E0B", pants="#1E40AF", hat="cap", hair="#4B2E1E")
    stop = F(L[0]["t0"] + 1.3)
    walk(gus, 1, stop, -7, 0, 2, 2, 90)
    tie0, tie1 = stop + 4, F(L[3]["t0"]) - 4
    for f in range(stop, tie0 + 1):
        u = (f - stop) / max(1, tie0 - stop)
        gus.pose(f, 0, 2, 90, bend=78 * u, arms=(80 * u, 80 * u), head_nod=10 * u)
    for f in range(tie0, tie1 + 1, 3):                     # fiddling with the laces
        w = math.sin(f * 0.9) * 8
        gus.pose(f, 0, 2, 90, bend=78, arms=(84 + w, 84 - w), head_nod=10)
    # 2. a woman stops behind him, then a man behind her
    ana = Person("ana", -16, 2, facing=90, shirt="#EC4899", pants="#334155", hair="#A0522D", long_hair=True, skin="#C68642")
    a0, a1 = F(L[1]["t0"] - 0.2), F(L[1]["t0"] + 1.2)
    ana.pose(1, -16, 2, 90)
    walk(ana, a0, a1, -16, -3.2, 2, 2, 90)
    ana.set_face("curious", a1)
    idle(ana, a1 + 1, end, 90, seed=2, look=0)
    bo = Person("bo", -20, 2, facing=90, shirt="#10B981", pants="#1F2937", hair="#111111", skin="#8D5524")
    b0, b1 = F(L[1]["t0"] + 1.0), F(L[1]["t1"])
    bo.pose(1, -20, 2, 90)
    walk(bo, b0, b1, -20, -6.4, 2, 2, 90)
    bo.set_face("curious", b1)
    idle(bo, b1 + 1, end, 90, seed=5)
    # 3. by noon the line wraps all the way around the plaza: the crowd pops in at the cut
    crowd_cut = F(L[2]["t0"])
    path = [(-9.6, 2), (-14, 2), (-18, 2), (-18, -2), (-18, -6), (-14, -8), (-8, -8), (-2, -8), (4, -8), (10, -8),
            (16, -8), (19, -4), (19, 0), (19, 4), (19, 8), (19, 12), (16, 16), (12, 18), (8, 20), (4, 20), (0, 20),
            (-4, 20), (-8, 20), (-12, 20), (-16, 18), (-20, 14), (-22, 10), (-26, 8), (-30, 6), (-34, 4)]
    rnd = random.Random(11)
    prev = (-6.4, 2)
    for i, (x, y) in enumerate(path):
        face = math.degrees(math.atan2(prev[1] - y, prev[0] - x)) - 90     # look toward the person in front
        prev = (x, y)
        shirt, pants = PALETTE[i % len(PALETTE)]
        p = Person(f"q{i}", x, y, facing=face, shirt=shirt, pants=pants, skin=rnd.choice(SKINS), hair=rnd.choice(HAIRS),
                   long_hair=rnd.random() < 0.35, hat="cap" if rnd.random() < 0.15 else None)
        p.pose(1, scale=0.0)
        p.pose(crowd_cut - 1, scale=0.0)
        p.pose(crowd_cut, scale=1.0)
        idle(p, crowd_cut, end, face, seed=i + 7)
    # 4. Gus stands up, turns around... and sees the line
    up0 = F(L[3]["t0"]) - 3
    up1 = up0 + 8
    for f in range(up0, up1 + 1):
        u = (f - up0) / (up1 - up0)
        gus.pose(f, 0, 2, 90 - 150 * u, bend=78 * (1 - u), arms=(84 * (1 - u), 84 * (1 - u)), head_nod=10 * (1 - u))
    gus.set_face("surprised", up1)
    for f in range(up1, end + 1, 2):
        k = min(1.0, (f - up1) / 6)
        gus.pose(f, 0, 2, -60, bob=0.05 * k, bend=-6 * k, arms=(8 * k, 8 * k), arm_out=(28 * k, 28 * k), head_nod=-8 * k)
    # cameras: medium on Gus -> two shot with the newcomers -> crane up over the whole town -> close on Gus's face
    c1, t1 = camera("cam1", 32)
    cam_move(c1, t1, 1, F(L[1]["t0"]), (-1.5, -8.5, 3.9), (0.5, -7.2, 3.3), (-3, 2, 2.6), (0, 2, 1.8))
    cut(sc, 1, c1)
    c2, t2 = camera("cam2", 30)
    cam_move(c2, t2, F(L[1]["t0"]), crowd_cut, (0.4, -16, 5), (-0.2, -18.5, 6), (-0.9, 2, 2.4), (-1.4, 2, 2.6))
    cut(sc, F(L[1]["t0"]), c2)
    c3, t3 = camera("cam3", 26)
    cam_move(c3, t3, crowd_cut, up0 - 1, (6, -30, 14), (4, -42, 38), (0, 2, 2), (-2, 6, 0))
    cut(sc, crowd_cut, c3)
    c4, t4 = camera("cam4", 45)
    cam_move(c4, t4, up0, end, (-6.2, -9.0, 4.8), (-5.2, -7.8, 4.6), (-0.6, 2, 4.0), (-0.6, 2, 4.2))
    cut(sc, up0, c4)
    sc.camera = c1
    return end


# ------------------------------------------------------------------ channel picture and banner (2026-12-14)
def brand(plan):
    """Stills for the channel: plan["shot"] = "avatar" (one friendly blocky face, square) or "banner" (2560x1440: the
    town with a few odd things going on at the sides, the middle kept clear for the name)."""
    sc = bpy.context.scene
    town()
    sky_and_light()
    if plan["shot"] == "avatar":
        p = Person("hero", 0, 2, facing=0, shirt="#F59E0B", pants="#1E40AF", hat="cap", hair="#4B2E1E")
        p.set_face("curious", 1)
        p.pose(1, 0, 2, -12, arms=(0, 70), arm_out=(10, 30), head_turn=8, head_nod=-4)
        c, t = camera("cam_avatar", 50)
        c.location, t.location = (-0.9, -5.4, 5.1), (0, 2, 4.35)
    else:
        rnd = random.Random(4)
        spots = [(-15, 2, 20, "surprised"), (-11.5, 3.5, -10, "worried"), (-8, 1.5, 35, "happy"),
                 (8, 1.5, -35, "curious"), (11.5, 3.5, 15, "surprised"), (15.5, 2, -20, "float")]
        for i, (x, y, face, ex) in enumerate(spots):
            shirt, pants = PALETTE[(i * 3) % len(PALETTE)]
            p = Person(f"b{i}", x, y, facing=face, shirt=shirt, pants=pants, skin=SKINS[i % len(SKINS)],
                       hair=HAIRS[(i + 2) % len(HAIRS)], long_hair=i % 2 == 1, hat="cap" if i == 0 else None)
            if ex == "float":                                   # the weird thing: one of them just floats up
                p.set_face("surprised", 1)
                p.pose(1, bob=1.7, arms=(150, 150), arm_out=(25, 25), legs=(25, -15), head_nod=-10)
                continue
            p.set_face(ex, 1)
            up = ex in ("surprised", "happy")
            p.pose(1, arms=(40 if up else 10, 120 if up else 15), arm_out=(30 if up else 5, 20 if up else 5),
                   head_nod=-6 if up else 4)
        c, t = camera("cam_banner", 30)
        c.location, t.location = (0, -30, 5.2), (0, 4, 4.6)
    sc.camera = c
    sc.frame_set(1)
    return 1


# ================================================================== SHOT MODE (2026-12-14): one studio shot in 3D
# The studio (toon/scene3d.py) samples its normal 2D timeline frame by frame and sends this script a plan:
#   {"story": "shot", "set": scene spec, "seed", "people": {who: look}, "frames": {"1": {...}, ...}, "props": [...]}
# This builds the place, the people and their held things, then a frame handler moves everything per frame.

GLOWS: dict = {}


def glow(color: str, strength: float = 3.0):
    key = (color, strength)
    if key not in GLOWS:
        m = bpy.data.materials.new(f"glow_{color}_{strength}")
        m.use_nodes = True
        b = _bsdf(m)
        b.inputs["Base Color"].default_value = lin(color)
        for name in ("Emission Color", "Emission"):
            if name in b.inputs:
                b.inputs[name].default_value = lin(color)
                break
        if "Emission Strength" in b.inputs:
            b.inputs["Emission Strength"].default_value = strength
        GLOWS[key] = m
    return GLOWS[key]


def cyl(name, r, h, loc, color, parent=None, verts=20, r2=None, mat=None, rot=None):
    """A smooth upright cylinder (or a cone when r2 differs) standing on loc."""
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=verts, radius1=r, radius2=r if r2 is None else r2, depth=h)
    bmesh.ops.translate(bm, vec=(0, 0, h / 2), verts=bm.verts)
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = len(p.vertices) == 4
    mesh.materials.append(mat or material(color, 0.55))
    ob = link(bpy.data.objects.new(name, mesh))
    ob.parent = parent
    ob.location = loc
    if rot:
        ob.rotation_euler = rot
    return ob


# ------------------------------------------------------------------ colours of skies and places
SKY3D = {   # bottom colour, top colour, sun energy, sun height (deg), sun colour, fill energy, world light
    "day":   ("#BEE6FF", "#4FA8F0", 3.2, 50, "#FFF4E0", 0.6, 1.0),
    "dawn":  ("#FFD6B8", "#7EA4DE", 2.4, 14, "#FFB27A", 0.7, 0.9),
    "dusk":  ("#FFB07A", "#5A4796", 2.2, 9, "#FF8A4C", 0.7, 0.8),
    "night": ("#2A3F7A", "#0A1030", 1.1, 40, "#AFC2FF", 0.9, 0.9),
    "storm": ("#A0A8B2", "#4B5563", 0.9, 45, "#E5E7EB", 0.8, 0.9),
    "space": ("#0B1026", "#02030A", 3.4, 30, "#FFFFFF", 0.3, 0.25),
}
GROUND3D = {"grass": "#6BBF59", "sand": "#EED9A4", "snow": "#F4F7FB", "dirt": "#A47551", "cobbles": "#A8A29E",
            "deck": "#B07A4A", "moon": "#B8B8BC", "ice": "#CDE8F5", "mud": "#7A5536"}
WALLS3D = {   # wall colour, trim colour, floor default, tall room?
    "room": ("#F6D7A7", "#FFFFFF", "wood", False), "office": ("#E5E7EB", "#9CA3AF", "carpet", False),
    "lab": ("#F1F5F9", "#60A5FA", "tile", False), "bakery": ("#FDE68A", "#B45309", "tile", False),
    "workshop": ("#C08A5A", "#7C4A21", "wood", False), "print_shop": ("#C08A5A", "#7C4A21", "wood", False),
    "cabin": ("#A0673A", "#6B3F1D", "wood", False), "cell": ("#9CA3AF", "#6B7280", "stone", False),
    "palace": ("#E8C9A0", "#C9A227", "stone", True), "hall": ("#D6C3A5", "#8B6B4A", "stone", True),
    "church": ("#E7E1D3", "#A8A29E", "stone", True), "abbey": ("#D9D2C3", "#8B8378", "stone", True),
    "scriptorium": ("#D9C7A5", "#7C5A3A", "wood", True), "spacecraft": ("#D1D5DB", "#3B82F6", "metal", False),
}
FLOOR3D = {"wood": ("#C68B59", "#9A6A40", 0.42), "stone": ("#B5ADA0", "#8A8276", 0.32), "tile": ("#E2DDD5", "#B8B1A6", 0.45),
           "carpet": ("#7B8798", "#6E7A8B", 0.2), "metal": ("#9CA3AF", "#6B7280", 0.5)}


def sky3d(kind="day", indoor=False, candle=False):
    bot, top, sun_e, sun_h, sun_c, fill_e, world = SKY3D.get(kind, SKY3D["day"])
    sc = bpy.context.scene
    w = bpy.data.worlds.new("sky")
    sc.world = w
    w.use_nodes = True
    nt = w.node_tree
    bg = next(n for n in nt.nodes if n.type == "BACKGROUND")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = lin(bot)
    ramp.color_ramp.elements[1].position = 0.45
    ramp.color_ramp.elements[1].color = lin(top)
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    if kind in ("space", "night") and not indoor:          # stars: tiny bright cells of a Voronoi pattern
        vor = nt.nodes.new("ShaderNodeTexVoronoi")
        vor.inputs["Scale"].default_value = 260.0
        sr = nt.nodes.new("ShaderNodeValToRGB")
        sr.color_ramp.elements[0].position = 0.0
        sr.color_ramp.elements[0].color = (1, 1, 1, 1)
        sr.color_ramp.elements[1].position = 0.045 if kind == "space" else 0.03
        sr.color_ramp.elements[1].color = (0, 0, 0, 1)
        add = nt.nodes.new("ShaderNodeMixRGB")
        add.blend_type = "ADD"
        add.inputs["Fac"].default_value = 1.0
        nt.links.new(tc.outputs["Generated"], vor.inputs["Vector"])
        nt.links.new(vor.outputs["Distance"], sr.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], add.inputs[1])
        nt.links.new(sr.outputs["Color"], add.inputs[2])
        nt.links.new(add.outputs["Color"], bg.inputs["Color"])
    else:
        nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = world * (0.6 if indoor else 1.0)
    sun = bpy.data.lights.new("sun", "SUN")
    sun.energy = sun_e * (0.8 if indoor else 1.0)
    sun.color = lin(sun_c)[:3]
    sun.angle = math.radians(6)
    s = link(bpy.data.objects.new("sun", sun))
    s.rotation_euler = (math.radians(90 - sun_h), math.radians(8), math.radians(-35))
    fill = bpy.data.lights.new("fill", "SUN")
    fill.energy = fill_e
    fill.angle = math.radians(30)
    try:
        fill.use_shadow = False
    except AttributeError:
        pass
    f = link(bpy.data.objects.new("fill", fill))
    f.rotation_euler = (math.radians(60), 0, math.radians(150))
    if indoor:                                            # a big soft ceiling light so rooms are bright and toy-like
        a = bpy.data.lights.new("ceiling", "AREA")
        a.shape = "RECTANGLE"
        a.size, a.size_y = 26, 40
        a.energy = 9000 if not candle else 3500
        a.color = lin("#FFE2B8" if candle else "#FFF6EA")[:3]
        ob = link(bpy.data.objects.new("ceiling", a))
        ob.location = (0, -12, 13.2)


# ------------------------------------------------------------------ outdoor places
def ground_plane(color, mat=None):
    g = box("ground", (700, 700, 1), (0, 0, -0.5), color, bevel=0, rough=0.9, mat=mat)
    g.modifiers.clear()
    return g


def town_set(rnd, sky="day", ground=None, old=False):
    """A colourful town square behind the stage line (people stand around y = 0, the camera is at -y)."""
    ground_plane(GROUND3D.get(ground or "grass"))
    paving = tile_material("#C9C2B2", "#9A9384", 0.3) if ground in (None, "cobbles", "grass") else None
    box("plaza", (110, 75, 0.3), (0, -22, 0.0), GROUND3D.get(ground or "cobbles", "#C9C2B2"), bevel=0.05, mat=paving)
    box("street", (140, 8, 0.32), (0, 19.5, 0.0), "#4B5563", bevel=0, rough=0.85)
    for k in range(24):
        box(f"dash{k}", (2.4, 0.3, 0.34), (-66 + k * 5.6, 19.5, 0.0), "#FDE68A", bevel=0)
    box("pave_back", (140, 4.5, 0.4), (0, 25.6, 0.0), "#D1D5DB", bevel=0.05, mat=tile_material("#D6D3CC", "#ABA69C", 0.5))
    x = -66.0
    i = 0
    while x < 66:                                                  # the main row of buildings
        w = rnd.choice([8.0, 9.0, 10.0, 11.0])
        house(f"row{i}", x + w / 2, 31.5, 0, rnd, w=w - 0.3, h=rnd.choice([8.0, 10.0, 12.0, 14.0, 16.0]))
        x += w
        i += 1
    for j in range(9):
        house(f"row2_{j}", -64 + j * 16 + rnd.uniform(-2, 2), 48, 0, rnd, w=14, h=rnd.choice([18.0, 22.0, 26.0]), shop=False)
    # the square itself: trees, lamps, benches, a fountain or a stall, flower beds
    spots = [-26, -19, -12, -5, 5, 12, 19, 26]
    rnd.shuffle(spots)
    things = ["tree", "lamp", "bench", "tree", "beds", "lamp", "bin", "tree"]
    for sx, what in zip(spots, things):
        y = rnd.uniform(9, 13)
        if what == "tree":
            tree(f"sqtree{sx}", sx, y, rnd, s=rnd.uniform(0.9, 1.15))
        elif what == "lamp":
            street_lamp(f"sqlamp{sx}", sx, y - 2, lit=sky in ("night", "dusk", "storm"))
        elif what == "bench":
            bench(f"sqbench{sx}", sx, y, 0)
        elif what == "beds":
            flower_bed(f"sqbed{sx}", sx, y, rnd)
        else:
            trash_bin(f"sqbin{sx}", sx, y - 1)
    if rnd.random() < 0.5:
        fountain3d("fountain", rnd.choice([-9, 9]), 14)
    else:
        market_stall("stall", rnd.choice([-10, 10]), 13, rnd)
    for k in range(5):                                             # parked cars on the far side of the street
        car(f"pcar{k}", -48 + k * 23 + rnd.uniform(-3, 3), 22.3, 0, rnd.choice(CAR_COLORS))
    far_away(rnd, sky)


def countryside_set(rnd, sky="day", ground=None, far="hills"):
    ground_plane(GROUND3D.get(ground or "grass"))
    box("path", (7, 120, 0.05), (rnd.choice([-14, 14]), 30, 0.0), "#C8A97E", bevel=0)
    n = 34 if far == "forest" else 16
    for i in range(n):
        x = rnd.uniform(-60, 60)
        y = rnd.uniform(9, 70) if far == "forest" else rnd.uniform(10, 60)
        if abs(x) < 6 and y < 14:
            continue
        tree(f"ctree{i}", x, y, rnd, "pine" if (far == "forest" and rnd.random() < 0.6) or rnd.random() < 0.25 else "round",
             s=rnd.uniform(0.85, 1.3))
    for i in range(14):
        bush(f"cbush{i}", (rnd.uniform(-40, 40), rnd.uniform(6, 22)), rnd)
    for i in range(30):
        box(f"flower{i}", (0.45, 0.45, 0.45), (rnd.uniform(-30, 30), rnd.uniform(-12, 8), 0.25),
            rnd.choice(["#F43F5E", "#FACC15", "#A855F7", "#FB923C", "#F8FAFC"]), bevel=0.15, soft=True)
    for k in range(16):                                            # a wooden fence
        fx = -30 + k * 4
        box(f"fpost{k}", (0.35, 0.35, 1.8), (fx, 16, 0.9), "#9A6A40", bevel=0.06)
        box(f"frail{k}", (4.0, 0.2, 0.3), (fx + 2, 16, 1.3), "#B07A4A", bevel=0.05)
    for i in range(3):
        house(f"farm{i}", rnd.uniform(-45, 45), rnd.uniform(45, 70), rnd.uniform(-20, 20), rnd, w=9, h=7, shop=False)
    for i, y in enumerate((11, 14, 19, 26, 34, 44, 56)):
        tree(f"btree{i}", band_x(rnd, y, 4), y, rnd, "pine" if far == "forest" and i % 2 else "round", s=rnd.uniform(0.9, 1.25))
    for i, y in enumerate((7, 9, 12)):
        bush(f"bbush{i}", (band_x(rnd, y, 3), y), rnd)
    barn = empty("barn", (band_x(rnd, 38, 6), 38, 0))
    box("barn_body", (10, 8, 7), (0, 0, 3.5), "#C0392B", barn, 0.15)
    wedge("barn_roof", 10.8, 8.8, 3.5, (0, 0, 7), "#7F1D1D", barn).rotation_euler = (0, 0, math.pi / 2)
    box("barn_door", (3.4, 0.3, 4.4), (0, -4.05, 2.2), "#F8FAFC", barn, 0.05)
    if far == "mountains":
        for i in range(6):
            mx = -150 + i * 60 + rnd.uniform(-15, 15)
            h = rnd.uniform(60, 95)
            cyl(f"mount{i}", h * 0.75, h, (mx, rnd.uniform(170, 200), 0), "#7C8794", verts=7, r2=0.01)
            cyl(f"snow{i}", h * 0.75 * 0.28, h * 0.28, (mx, rnd.uniform(170, 200), h * 0.72), "#F8FAFC", verts=7, r2=0.01)
    far_away(rnd, sky, skyline=False)


def beach_set(rnd, sky="day", ground=None):
    ground_plane(GROUND3D.get(ground or "sand"))
    water = box("sea", (900, 600, 1), (0, 312, -0.45), "#2E9BD6", bevel=0, rough=0.08)
    water.modifiers.clear()
    box("wet", (900, 3, 0.05), (0, 12, 0.0), "#D9C08A", bevel=0)
    for i in range(7):
        px = rnd.choice([-1, 1]) * rnd.uniform(10, 45)
        palm(f"palm{i}", px, rnd.uniform(2, 9), rnd)
    for i in range(4):
        umbrella(f"umb{i}", rnd.uniform(-35, 35), rnd.uniform(3, 9), rnd)
    pier_x = rnd.choice([-18, 18])
    for k in range(14):
        box(f"plank{k}", (4.5, 2.0, 0.25), (pier_x, 12 + k * 2.1, 0.6), "#A47148", bevel=0.05)
        if k % 3 == 0:
            for sx in (-2, 2):
                box(f"pile{k}{sx}", (0.4, 0.4, 2.0), (pier_x + sx, 12 + k * 2.1, -0.4), "#7C5530", bevel=0.05)
    boat3d("farboat", band_x(rnd, 60, 6), rnd.uniform(55, 80), rnd, sail=True)
    for i, y in enumerate((5, 8)):
        umbrella(f"bumb{i}", band_x(rnd, y, 5), y, rnd)
    castle = empty("sandcastle", (band_x(rnd, 4, 4), 4, 0))
    for k, (cx_, h_) in enumerate(((-0.8, 1.2), (0.8, 1.2), (0, 1.8))):
        box(f"sandcastle{k}", (0.9, 0.9, h_), (cx_, 0, h_ / 2), "#E2C285", castle, 0.15, soft=True)
    ball("beachball", 0.7, (band_x(rnd, 3, 3), 3, 0.7), "#F43F5E")
    tower = empty("lifeguard", (band_x(rnd, 14, 7), 14, 0))
    for lx in (-1.2, 1.2):
        box(f"lg_leg{lx}", (0.3, 0.3, 4), (lx, 0, 2), "#F8FAFC", tower, 0.05)
    box("lg_seat", (3.0, 2.4, 0.4), (0, 0, 4.1), "#F8FAFC", tower, 0.08)
    box("lg_back", (3.0, 0.3, 1.6), (0, 1.1, 5), "#DC2626", tower, 0.08)
    far_away(rnd, sky, skyline=False, hills=False)


def desert_set(rnd, sky="day", ground=None):
    ground_plane(GROUND3D.get(ground or "sand"))
    for i in range(9):
        r = rnd.uniform(9, 20)
        d = ball(f"dune{i}", r, (rnd.uniform(-90, 90), rnd.uniform(25, 120), -r * 0.62), "#E9CF95")
        d.scale = (1.8, 1.0, 0.7)
    for i in range(8):
        cactus(f"cactus{i}", rnd.choice([-1, 1]) * rnd.uniform(8, 40), rnd.uniform(6, 30), rnd)
    for i, y in enumerate((8, 12, 17, 23, 31)):
        cactus(f"bcactus{i}", band_x(rnd, y, 4), y, rnd)
    for i, y in enumerate((30, 42, 55, 70)):
        r = rnd.uniform(10, 16)
        d = ball(f"bdune{i}", r, (band_x(rnd, y, 0), y + r * 0.4, -r * 0.6), rnd.choice(["#E9CF95", "#E2C285", "#F0D9A6"]))
        d.scale = (2.0, 1.0, 0.6)
    for i in range(6):
        box(f"brock{i}", (rnd.uniform(1, 2.2), rnd.uniform(1, 2), rnd.uniform(0.6, 1.2)), (band_x(rnd, rnd.uniform(5, 18), 3), rnd.uniform(5, 18), 0.4),
            "#B8865B", bevel=0.4, soft=True)
    skull = empty("bones", (band_x(rnd, 10, 5), 10, 0))
    box("bones_skull", (1.0, 1.1, 0.8), (0, 0, 0.4), "#F5F5F4", skull, 0.3, soft=True)
    for i in range(10):
        box(f"rock{i}", (rnd.uniform(1, 2.5), rnd.uniform(1, 2), rnd.uniform(0.6, 1.4)), (rnd.uniform(-40, 40), rnd.uniform(4, 30), 0.4),
            "#B8865B", bevel=0.4, soft=True)
    for i in range(7):
        h = rnd.uniform(18, 34)
        mx, my, mw = -150 + i * 50 + rnd.uniform(-10, 10), rnd.uniform(150, 190), rnd.uniform(22, 40)
        box(f"mesa{i}", (mw, 16, h), (mx, my, h / 2), "#D98A5A", bevel=1.2)
        box(f"mesatop{i}", (mw * 0.8, 14, h * 0.3), (mx, my, h + h * 0.15 - 0.5), "#E3A274", bevel=1.0)
        box(f"mesastripe{i}", (mw + 0.2, 16.2, 1.5), (mx, my, h * 0.45), "#C9764A", bevel=0.3)
    far_away(rnd, sky, skyline=False, hills=False)


def moon_set(rnd):
    ground_plane("#B8B8BC")
    for i in range(14):
        r = rnd.uniform(2, 6)
        cx, cy = rnd.uniform(-40, 40), rnd.uniform(4, 60)
        cyl(f"craterrim{i}", r, 0.5, (cx, cy, 0), "#A3A3A8", verts=24)
        cyl(f"craterhole{i}", r * 0.78, 0.52, (cx, cy, 0.01), "#8E8E94", verts=24)
    for i in range(10):
        box(f"mrock{i}", (rnd.uniform(1, 2.5),) * 2 + (rnd.uniform(0.6, 1.4),), (rnd.uniform(-40, 40), rnd.uniform(3, 40), 0.3),
            "#9CA3AF", bevel=0.4, soft=True)
    earth = ball("earth", 14, (40, 260, 70), "#2F80ED")
    for i in range(5):
        ball(f"land{i}", 5, (40 + rnd.uniform(-8, 8), 252, 70 + rnd.uniform(-8, 8)), "#3BAA5C").scale = (1.3, 0.4, 0.9)


# ------------------------------------------------------------------ indoor rooms
def room_set(rnd, style="room", floor=None, light="day"):
    wall, trim, floor_def, tall = WALLS3D.get(style, WALLS3D["room"])
    fl = FLOOR3D.get(floor or floor_def, FLOOR3D["wood"])
    H_ = 24.0 if tall else 17.0
    BACK = 9.5
    if (floor or floor_def) == "wood":
        fmat = tile_material(fl[0], fl[1], 0.35, offset=0.5, brick=(4.0, 0.5))
    else:
        fmat = tile_material(fl[0], fl[1], fl[2])
    box("floor", (40, 90, 0.4), (0, -35, -0.2), fl[0], bevel=0, mat=fmat)
    stone = style in ("cell", "palace", "hall", "church", "abbey", "cabin")
    wmat = tile_material(wall, darker(wall, 0.82), 0.22, vertical=True, offset=0.5) if stone else None
    box("backwall", (40, 0.6, H_), (0, BACK + 0.3, H_ / 2), wall, bevel=0, mat=wmat)
    for side in (-1, 1):
        box(f"sidewall{side}", (0.6, 90, H_), (side * 18, -35, H_ / 2), wall, bevel=0, mat=wmat)
    ceil = box("ceiling", (40, 90, 0.4), (0, -35, H_ + 0.2), "#F3E6D3" if not stone else wall, bevel=0,
               mat=glow("#F3E6D3" if not stone else wall, 0.35))            # a warm, softly lit ceiling (it looked like sky)
    box("crown", (40, 0.6, 0.6), (0, BACK - 0.2, H_ - 0.3), trim, bevel=0.08)
    ceil.visible_shadow = False                  # sunlight still falls into the room (bright, toy-like, people cast shadows)
    for side in (-1, 1):
        bpy.data.objects[f"sidewall{side}"].visible_shadow = False
    box("skirting", (40, 0.3, 0.7), (0, BACK - 0.05, 0.35), trim, bevel=0.05)
    if not stone and style != "spacecraft":                     # a darker lower wall and a rail: rooms read as rooms
        box("wainscot", (40, 0.25, 3.6), (0, BACK - 0.02, 1.8), darker(wall, 0.78), bevel=0.02)
        box("rail", (40, 0.4, 0.3), (0, BACK - 0.1, 3.7), trim, bevel=0.05)
    for k, lx in enumerate((-8, 8)):
        box(f"ceilinglight{k}", (5, 3, 0.3), (lx, -4, H_ - 0.1), "#FFFFFF", bevel=0.05, mat=glow("#FFF8E7", 3.0 if light != "day" else 1.5))
    sky_c = "#9ED8FF" if light == "day" else ("#1E2A55" if light == "night" else "#3A2A40")
    if style == "spacecraft":
        for k, wx in enumerate((-9, 9)):
            cyl(f"porthole{k}", 2.2, 0.4, (wx, BACK - 0.05, 7), "#94A3B8", rot=(math.pi / 2, 0, 0))
            cyl(f"portglass{k}", 1.8, 0.45, (wx, BACK - 0.1, 7), "#050816", rot=(math.pi / 2, 0, 0), mat=glow("#0B1340", 0.6))
        for k in range(6):
            box(f"panel{k}", (4.5, 1.2, 2.4), (-12 + k * 4.8, BACK - 0.7, 2.0), "#475569", bevel=0.15)
            for q in range(4):
                box(f"btn{k}{q}", (0.5, 0.2, 0.35), (-13.5 + k * 4.8 + q * 1.0, BACK - 1.35, 2.4),
                    rnd.choice(["#22C55E", "#EF4444", "#FACC15", "#38BDF8"]), bevel=0.05, mat=glow(rnd.choice(["#22C55E", "#EF4444", "#FACC15", "#38BDF8"]), 2.0))
    else:
        nwin = 3 if tall else 2
        for k in range(nwin):
            wx = (-10, 10)[k] if nwin == 2 else (-12, 0, 12)[k]
            wz = 6.0 if not tall else 9.0
            wh = 5.0 if not tall else 9.0
            box(f"winframe{k}", (5.2, 0.4, wh + 0.4), (wx, BACK - 0.05, wz), "#FFFFFF" if not stone else trim, bevel=0.06)
            box(f"winglass{k}", (4.6, 0.45, wh - 0.2), (wx, BACK - 0.1, wz), sky_c, bevel=0.02, mat=glow(sky_c, 0.8 if light == "day" else 0.3))
            box(f"winbar{k}", (0.2, 0.5, wh - 0.2), (wx, BACK - 0.15, wz), "#FFFFFF" if not stone else trim, bevel=0.02)
            if style == "cell":
                for q in range(4):
                    box(f"bars{k}{q}", (0.18, 0.6, wh), (wx - 1.8 + q * 1.2, BACK - 0.25, wz), "#374151", bevel=0.03)
    furnish(style, rnd, BACK, H_, light)
    if style in ("room", "office", "lab", "bakery", "workshop", "print_shop", "cabin"):
        office = style in ("office", "lab")                 # the board fills the middle of an office wall
        clock("clock", rnd.choice([-6.4, 6.4]) if office else rnd.choice([-4.5, 4.5]), BACK - 0.1,
              12.0 if office else 10.0 if style != "cabin" else 9.0)
        for k in range(2):
            px = rnd.choice([-15.5, -10.5, 10.5, 15.5]) if office else rnd.choice([-15.5, -2.5, 2.5, 15.5])
            box(f"poster{k}", (2.6, 0.15, 3.4), (px, BACK - 0.08, 7.0 + rnd.uniform(-0.5, 0.5)),
                rnd.choice(["#F87171", "#60A5FA", "#34D399", "#FBBF24", "#C084FC"]), bevel=0.04)
            box(f"posterart{k}", (1.6, 0.2, 1.4), (px, BACK - 0.12, 7.4), "#FFFFFF", bevel=0.04)


def furnish(style, rnd, BACK, H_, light):
    """Furniture against the back wall so every room reads at a glance."""
    if style in ("room", "cabin"):
        sofa("sofa", rnd.choice([-6, 6]), BACK - 2.2, rnd.choice(["#3B82F6", "#EF4444", "#10B981", "#A855F7"]))
        box("rug", (14, 9, 0.08), (0, 1, 0.04), rnd.choice(["#F59E0B", "#EC4899", "#14B8A6"]), bevel=0.04)
        for k, px in enumerate((-13, 13)):
            box(f"frame{k}", (3.2, 0.25, 2.4), (px, BACK - 0.05, 7.5), "#7C4A21", bevel=0.06)
            box(f"pic{k}", (2.6, 0.3, 1.8), (px, BACK - 0.1, 7.5), rnd.choice(["#60A5FA", "#F472B6", "#34D399", "#FBBF24"]), bevel=0.02)
        bookshelf3d("shelf", rnd.choice([-14, 14]), BACK - 1.0, rnd)
        floor_lamp("lamp", rnd.choice([-3, 3]) * 3, BACK - 1.5, lit=light != "day")
        plant("plant", rnd.choice([-15.5, 15.5]), BACK - 1.5)
        if style == "cabin":
            box("hearth", (6, 2, 6), (0, BACK - 1, 3), "#78716C", bevel=0.2)
            box("fire", (3, 1, 1.6), (0, BACK - 2.1, 1.2), "#F97316", bevel=0.3, mat=glow("#FB923C", 6.0))
    elif style in ("office", "lab"):
        for k, px in enumerate((-11, 0, 11)):
            desk3d(f"desk{k}", px, BACK - 3.0, computer=style == "office", lab=style == "lab", rnd=rnd)
        plant("plant1", -15.5, BACK - 1.5)
        plant("plant2", 15.5, BACK - 1.5)
        box("board", (8, 0.3, 4), (0, BACK - 0.05, 9), "#FFFFFF" if style == "office" else "#1F2937", bevel=0.08)
        if style == "office":
            office_bits(rnd, BACK)
    elif style == "bakery":
        box("counter", (22, 2.6, 3.0), (0, BACK - 3.5, 1.5), "#B45309", bevel=0.15)
        box("countertop", (22.4, 3.0, 0.3), (0, BACK - 3.5, 3.1), "#FEF3C7", bevel=0.08)
        for k in range(9):
            ball(f"bun{k}", 0.6, (-9 + k * 2.2, BACK - 3.5, 3.6), rnd.choice(["#D97706", "#F59E0B", "#B45309"])).scale = (1.3, 1, 0.8)
        for k in range(3):
            box(f"shelfb{k}", (20, 1.2, 0.3), (0, BACK - 0.7, 5 + k * 2.4), "#7C4A21", bevel=0.05)
        box("menu", (7, 0.3, 3), (0, BACK - 0.05, 11), "#1F2937", bevel=0.08)
    elif style in ("workshop", "print_shop"):
        box("bench", (14, 3, 3), (-4, BACK - 2.5, 1.5), "#8B5A2B", bevel=0.1)
        for k in range(5):
            box(f"tool{k}", (0.4, 0.3, 2.2), (-10 + k * 2.5, BACK - 0.1, 7), "#6B7280", bevel=0.05)
        for k in range(3):
            barrel3d(f"barrel{k}", 9 + k * 2.6, BACK - 2.0)
    elif style in ("palace", "hall", "church", "abbey", "scriptorium"):
        for k, px in enumerate((-13, -6, 6, 13)):
            cyl(f"col{k}", 1.1, H_, (px, BACK - 2, 0), "#E7E5E4", verts=16)
        box("carpet", (6, 40, 0.08), (0, -10, 0.04), "#B91C1C", bevel=0.03)
        for k, px in enumerate((-9.5, 9.5)):
            box(f"banner{k}", (3, 0.2, 8), (px, BACK - 0.1, H_ - 6), "#7C3AED" if k else "#DC2626", bevel=0.05)
        if style == "palace":
            box("throne", (4, 3, 7), (0, BACK - 2, 3.5), "#C9A227", bevel=0.3)
            box("throneseat", (4.2, 3.4, 1), (0, BACK - 2.5, 2.2), "#B91C1C", bevel=0.2)
    elif style == "cell":
        box("cot", (8, 3, 1.4), (-8, BACK - 2, 0.7), "#6B7280", bevel=0.1)
        box("bucket", (1.2, 1.2, 1.2), (10, BACK - 1.6, 0.6), "#78716C", bevel=0.2)


def clock(name, x, y, z):
    c = empty(name, (x, y, z))
    cyl(name + "_rim", 1.2, 0.3, (0, 0, 0), "#1F2937", c, verts=24, rot=(math.pi / 2, 0, 0))
    cyl(name + "_face", 1.0, 0.32, (0, -0.02, 0), "#FFFFFF", c, verts=24, rot=(math.pi / 2, 0, 0))
    # the face stands out to y -0.34 (cylinders grow toward the camera here), so the hands go in front of it
    # (2026-12-19: at -0.2 they were buried inside the face and the clock was an empty ring)
    box(name + "_hand1", (0.14, 0.1, 0.8), (0, -0.4, 0.35), "#111827", c, 0.02)
    box(name + "_hand2", (0.6, 0.1, 0.14), (0.25, -0.4, 0), "#111827", c, 0.02)
    cyl(name + "_pin", 0.12, 0.12, (0, -0.36, 0), "#DC2626", c, verts=12, rot=(math.pi / 2, 0, 0))
    for k in range(12):
        a = k * math.pi / 6
        box(f"{name}_tick{k}", (0.08, 0.08, 0.18 if k % 3 else 0.28), (math.sin(a) * 0.82, -0.37, math.cos(a) * 0.82),
            "#374151", c, 0.01).rotation_euler.y = a
    return c


def office_bits(rnd, BACK):
    """Office things where the tall picture sees them (2026-12-19: 'more stuff in the background'; the white board on a
    white wall was invisible and the walls looked bare)."""
    side = rnd.choice([-1, 1])
    cab = empty("cabinet", (6.2 * side, BACK - 1.1, 0))                       # a filing cabinet with three drawers
    box("cabinet_body", (2.4, 1.8, 4.2), (0, 0, 2.1), "#9CA3AF", cab, 0.1, soft=True)
    for k in range(3):
        box(f"cabinet_drawer{k}", (2.0, 0.12, 1.1), (0, -0.92, 0.75 + k * 1.3), "#D1D5DB", cab, 0.05)
        box(f"cabinet_pull{k}", (0.7, 0.2, 0.16), (0, -1.0, 1.05 + k * 1.3), "#4B5563", cab, 0.04)
    for k in range(5):                                                       # binders on a wall shelf above it
        box(f"binder{k}", (0.45, 1.0, 1.5), (6.2 * side - 1.0 + k * 0.5, BACK - 0.6, 7.2),
            ["#EF4444", "#3B82F6", "#FACC15", "#10B981", "#A855F7"][k], bevel=0.04)
    box("bindershelf", (3.2, 1.2, 0.2), (6.2 * side, BACK - 0.6, 6.35), "#7C4A21", bevel=0.04)
    cool = empty("cooler", (-6.4 * side, BACK - 1.3, 0))                       # a water cooler
    box("cooler_stand", (1.5, 1.4, 3.2), (0, 0, 1.6), "#F3F4F6", cool, 0.15, soft=True)
    box("cooler_tap", (0.3, 0.3, 0.3), (0.3, -0.75, 2.5), "#2563EB", cool, 0.05)
    cyl("cooler_bottle", 0.62, 1.9, (0, 0, 3.2), "#7DD3FC", cool, verts=20, mat=glow("#7DD3FC", 0.25))
    box("board_frame", (8.4, 0.25, 4.4), (0, BACK - 0.02, 9), "#6B7280", bevel=0.08)
    for k, (w_, col) in enumerate(((5.0, "#2563EB"), (3.6, "#DC2626"), (4.4, "#16A34A"))):   # writing on the board
        box(f"board_line{k}", (w_, 0.12, 0.22), (-3.2 + w_ / 2 + 0.3, BACK - 0.3, 10.2 - k * 0.9), col, bevel=0.03)
    for k, h in enumerate((0.8, 1.4, 2.1)):                                    # a little bar chart going up
        box(f"board_bar{k}", (0.45, 0.12, h), (1.9 + k * 0.7, BACK - 0.3, 7.6 + h / 2), "#F59E0B", bevel=0.03)


def band_x(rnd, y, margin=3.0):
    """An x the camera can see at depth y behind the stage (the picture is tall and narrow)."""
    half = 4 + 0.3 * y
    x = rnd.uniform(-half, half)
    if abs(x) < margin:
        x = math.copysign(margin + abs(x), x if x else 1)
    return x


# ------------------------------------------------------------------ props (things the writer can place)
def street_lamp(name, x, y, lit=False):
    lp = empty(name, (x, y, 0))
    cyl(name + "_pole", 0.18, 6.2, (0, 0, 0), "#1F2937", lp, verts=12)
    box(name + "_head", (0.9, 0.9, 0.8), (0, 0, 6.4), "#1F2937", lp, 0.15)
    box(name + "_light", (0.7, 0.7, 0.5), (0, 0, 6.0), "#FFF3B0", lp, 0.1, mat=glow("#FFE9A8", 6.0 if lit else 1.2))
    return lp


def floor_lamp(name, x, y, lit=False):
    lp = empty(name, (x, y, 0))
    cyl(name + "_pole", 0.12, 4.8, (0, 0, 0), "#374151", lp, verts=10)
    cyl(name + "_shade", 1.0, 1.2, (0, 0, 4.6), "#FDE68A", lp, r2=0.6, mat=glow("#FDE68A", 4.0 if lit else 0.8))
    cyl(name + "_foot", 0.7, 0.15, (0, 0, 0), "#374151", lp, verts=16)
    return lp


def trash_bin(name, x, y):
    b = empty(name, (x, y, 0))
    box(name + "_body", (1.0, 1.0, 1.4), (0, 0, 0.7), "#15803D", b, 0.12)
    box(name + "_lid", (1.15, 1.15, 0.18), (0, 0, 1.45), "#166534", b, 0.06)
    return b


def flower_bed(name, x, y, rnd):
    fb = empty(name, (x, y, 0))
    box(name + "_edge", (5, 3, 0.6), (0, 0, 0.3), "#9CA3AF", fb, 0.1)
    box(name + "_soil", (4.6, 2.6, 0.62), (0, 0, 0.32), "#5B3A1E", fb, 0.05)
    for q in range(10):
        box(f"{name}_f{q}", (0.5, 0.5, 0.5), (-1.9 + (q % 5) * 0.95, -0.6 + (q // 5) * 1.2, 0.85),
            rnd.choice(["#F43F5E", "#FACC15", "#A855F7", "#FB923C", "#F8FAFC"]), fb, 0.16, soft=True)
    return fb


def fountain3d(name, x, y):
    f = empty(name, (x, y, 0))
    cyl(name + "_base", 3.6, 1.0, (0, 0, 0), "#9CA3AF", f, verts=24)
    cyl(name + "_water", 3.2, 0.1, (0, 0, 0.9), "#60A5FA", f, verts=24, mat=material("#60A5FA", 0.08))
    cyl(name + "_mid", 0.7, 3.0, (0, 0, 0.9), "#9CA3AF", f, verts=16)
    cyl(name + "_bowl", 1.6, 0.5, (0, 0, 3.4), "#9CA3AF", f, verts=24)
    cyl(name + "_spout", 0.35, 1.0, (0, 0, 3.8), "#93C5FD", f, verts=12, mat=material("#93C5FD", 0.1))
    return f


def market_stall(name, x, y, rnd):
    st = empty(name, (x, y, 0))
    box(name + "_table", (4.6, 2.2, 1.4), (0, 0, 0.7), "#92400E", st, 0.1)
    for k in range(6):
        box(f"{name}_fruit{k}", (0.55, 0.55, 0.55), (-1.8 + k * 0.72, 0, 1.7), rnd.choice(["#EF4444", "#F97316", "#FACC15", "#84CC16"]), st, 0.2, soft=True)
    for px in (-2.1, 2.1):
        box(f"{name}_pole{px}", (0.18, 0.18, 3.6), (px, 0.8, 1.8), "#F8FAFC", st, 0.03)
    for k in range(6):
        box(f"{name}_roof{k}", (0.8, 3.0, 0.2), (-2.4 + (k + 0.5) * 0.8, 0.2, 3.7), "#EF4444" if k % 2 else "#FFFFFF", st, 0.03)
    return st


def palm(name, x, y, rnd):
    p = empty(name, (x, y, 0))
    for k in range(6):
        box(f"{name}_t{k}", (0.8, 0.8, 1.3), (k * 0.12, 0, 0.65 + k * 1.2), "#9A6A40", p, 0.2, soft=True)
    for k in range(6):
        a = k / 6 * math.tau
        leaf = box(f"{name}_leaf{k}", (4.2, 1.1, 0.25), (math.cos(a) * 2 + 0.7, math.sin(a) * 2, 7.6), "#2F9E44", p, 0.2, soft=True)
        leaf.rotation_euler = (0, math.radians(18), a)
    return p


def umbrella(name, x, y, rnd):
    u = empty(name, (x, y, 0))
    cyl(name + "_pole", 0.1, 4.2, (0, 0, 0), "#F8FAFC", u, verts=8)
    cyl(name + "_top", 2.8, 1.1, (0, 0, 3.8), rnd.choice(["#EF4444", "#3B82F6", "#FACC15", "#EC4899"]), u, verts=8, r2=0.1)
    box(name + "_towel", (2.2, 4.2, 0.08), (2.5, 0, 0.04), rnd.choice(["#F472B6", "#60A5FA", "#FBBF24"]), u, 0.03)
    return u


def cactus(name, x, y, rnd):
    c = empty(name, (x, y, 0))
    h = rnd.uniform(3, 5.5)
    box(name + "_trunk", (1.1, 1.1, h), (0, 0, h / 2), "#4D9A3A", c, 0.45, soft=True)
    for side in (-1, 1):
        if rnd.random() < 0.8:
            box(f"{name}_arm{side}", (1.4, 0.8, 0.8), (side * 0.9, 0, h * 0.5), "#4D9A3A", c, 0.35, soft=True)
            box(f"{name}_up{side}", (0.8, 0.8, 1.8), (side * 1.4, 0, h * 0.5 + 0.9), "#4D9A3A", c, 0.35, soft=True)
    return c


def boat3d(name, x, y, rnd, sail=False, color=None):
    b = empty(name, (x, y, 0))
    box(name + "_hull", (7, 2.6, 1.6), (0, 0, 0.5), color or rnd.choice(["#DC2626", "#F8FAFC", "#2563EB"]), b, 0.5, soft=True)
    box(name + "_deck", (6.2, 2.0, 0.2), (0, 0, 1.35), "#B07A4A", b, 0.05)
    if sail:
        box(name + "_mast", (0.25, 0.25, 7), (0, 0, 4.8), "#7C4A21", b, 0.05)
        wedge(name + "_sail", 0.2, 4.0, 5.5, (0.5, 0, 2.2), "#F8FAFC", b).rotation_euler = (0, 0, math.pi / 2)
    return b


def sofa(name, x, y, color):
    s = empty(name, (x, y, 0))
    box(name + "_seat", (8, 3, 1.4), (0, 0, 1.1), color, s, 0.4, soft=True)
    box(name + "_back", (8, 1.0, 2.8), (0, 1.2, 2.2), color, s, 0.4, soft=True)
    for side in (-1, 1):
        box(f"{name}_arm{side}", (1.0, 3, 2.2), (side * 4.2, 0, 1.6), color, s, 0.4, soft=True)
    return s


def bookshelf3d(name, x, y, rnd):
    b = empty(name, (x, y, 0))
    box(name + "_case", (4, 1.6, 9), (0, 0, 4.5), "#7C4A21", b, 0.1)
    for r in range(4):
        z = 1.2 + r * 2.1
        bx = -1.6
        while bx < 1.5:
            w = rnd.uniform(0.25, 0.5)
            hh = rnd.uniform(1.1, 1.6)
            box(f"{name}_b{r}_{bx:.2f}", (w, 1.0, hh), (bx + w / 2, -0.4, z + hh / 2), rnd.choice(["#DC2626", "#2563EB", "#16A34A", "#F59E0B", "#7C3AED", "#F8FAFC"]), b, 0.04)
            bx += w + 0.05
    return b


def plant(name, x, y):
    p = empty(name, (x, y, 0))
    cyl(name + "_pot", 0.9, 1.4, (0, 0, 0), "#C2410C", p, r2=1.1)
    for k, (dx, dz) in enumerate(((0, 2.4), (0.6, 2.0), (-0.6, 2.1), (0.1, 3.0))):
        box(f"{name}_leaf{k}", (1.2, 1.2, 1.2), (dx, 0, dz), "#2F9E44", p, 0.45, soft=True)
    return p


def desk3d(name, x, y, computer=False, lab=False, rnd=None):
    d = empty(name, (x, y, 0))
    box(name + "_top", (7, 3.2, 0.35), (0, 0, 2.9), "#E5E7EB" if lab else "#B07A4A", d, 0.08)
    for lx in (-3.2, 3.2):
        box(f"{name}_leg{lx}", (0.3, 2.8, 2.8), (lx, 0, 1.4), "#6B7280", d, 0.05)
    if computer:
        box(name + "_screen", (3.0, 0.25, 2.0), (0, 0.6, 4.4), "#111827", d, 0.1)
        box(name + "_glow", (2.6, 0.3, 1.6), (0, 0.5, 4.4), "#38BDF8", d, 0.05, mat=glow("#7DD3FC", 1.5))
        box(name + "_stand", (0.4, 0.4, 0.8), (0, 0.7, 3.4), "#374151", d, 0.05)
        box(name + "_keys", (2.4, 0.9, 0.12), (0, -0.6, 3.1), "#374151", d, 0.04)
    if lab:
        for k, c in enumerate(("#22C55E", "#EC4899", "#38BDF8")):
            cyl(f"{name}_flask{k}", 0.4, 1.0, (-2 + k * 2, 0, 3.05), c, d, verts=12, mat=glow(c, 1.2))
    return d


def barrel3d(name, x, y, color="#8B5A2B"):
    b = empty(name, (x, y, 0))
    cyl(name + "_body", 1.0, 2.4, (0, 0, 0), color, b, verts=16)
    for z in (0.4, 2.0):
        cyl(f"{name}_hoop{z}", 1.04, 0.18, (0, 0, z), "#4B5563", b, verts=16)
    return b


def table3d(name, x, y, color="#B07A4A"):
    d = empty(name, (x, y, 0))
    box(name + "_top", (6, 3.4, 0.35), (0, 0, 2.6), color, d, 0.1)
    for lx in (-2.6, 2.6):
        for ly in (-1.3, 1.3):
            box(f"{name}_leg{lx}{ly}", (0.35, 0.35, 2.5), (lx, ly, 1.25), "#7C4A21", d, 0.05)
    return d


def bed3d(name, x, y, color="#60A5FA"):
    d = empty(name, (x, y, 0))
    box(name + "_frame", (5.2, 9, 1.4), (0, 0, 0.7), "#7C4A21", d, 0.15)
    box(name + "_mattress", (5, 8.6, 0.8), (0, 0, 1.75), "#F8FAFC", d, 0.3, soft=True)
    box(name + "_blanket", (5.1, 5.5, 0.4), (0, -1.5, 2.1), color, d, 0.15, soft=True)
    box(name + "_pillow", (3.4, 1.6, 0.6), (0, 3.4, 2.4), "#FFFFFF", d, 0.25, soft=True)
    box(name + "_head", (5.4, 0.5, 3.6), (0, 4.5, 1.8), "#7C4A21", d, 0.15)
    return d


def door3d(name, x, y, color="#7C4A21"):
    d = empty(name, (x, y, 0))
    box(name + "_frame", (3.6, 0.5, 6.4), (0, 0, 3.2), "#E5E7EB", d, 0.06)
    box(name + "_door", (3.0, 0.6, 6.0), (0, -0.05, 3.0), color, d, 0.08)
    box(name + "_knob", (0.3, 0.3, 0.3), (1.0, -0.4, 3.0), "#FCD34D", d, 0.1)
    return d


def chest3d(name, x, y, color="#92400E"):
    d = empty(name, (x, y, 0))
    box(name + "_box", (3.2, 2.0, 1.8), (0, 0, 0.9), color, d, 0.15)
    box(name + "_lid", (3.3, 2.1, 0.7), (0, 0, 2.1), color, d, 0.25, soft=True)
    box(name + "_lock", (0.5, 0.2, 0.6), (0, -1.1, 1.7), "#FCD34D", d, 0.08)
    return d


def tent3d(name, x, y, color="#F59E0B"):
    d = empty(name, (x, y, 0))
    wedge(name + "_cloth", 7, 6, 5, (0, 0, 0), color, d).rotation_euler = (0, 0, math.pi / 2)
    box(name + "_door", (0.2, 2.0, 2.6), (-3.0, 0, 1.3), "#7C2D12", d, 0.04)
    return d


def statue3d(name, x, y, color="#D6D3D1"):
    d = empty(name, (x, y, 0))
    box(name + "_plinth", (3, 3, 2), (0, 0, 1), "#A8A29E", d, 0.1)
    box(name + "_body", (1.6, 1.0, 2.4), (0, 0, 3.4), color, d, 0.3, soft=True)
    box(name + "_head", (1.1, 1.0, 1.0), (0, 0, 5.2), color, d, 0.3, soft=True)
    box(name + "_arm", (0.6, 0.6, 2.2), (1.1, 0, 4.4), color, d, 0.25, soft=True).rotation_euler = (0, math.radians(-30), 0)
    return d


def crate3d(name, x, y, color="#B07A4A", size=2.2):
    d = empty(name, (x, y, 0))
    box(name + "_box", (size, size, size), (0, 0, size / 2), color, d, 0.12)
    for z in (0.2, size - 0.2):
        box(f"{name}_band{z}", (size + 0.05, size + 0.05, 0.25), (0, 0, z), "#7C4A21", d, 0.04)
    return d


def campfire3d(name, x, y):
    d = empty(name, (x, y, 0))
    for k in range(5):
        a = k / 5 * math.tau
        box(f"{name}_stone{k}", (0.8, 0.8, 0.6), (math.cos(a) * 1.3, math.sin(a) * 1.3, 0.3), "#78716C", d, 0.3, soft=True)
    for k in range(3):
        box(f"{name}_log{k}", (2.4, 0.4, 0.4), (0, 0, 0.3), "#7C4A21", d, 0.15).rotation_euler = (0, 0, k * 1.05)
    box(name + "_flame", (1.2, 1.2, 1.8), (0, 0, 1.2), "#F97316", d, 0.5, soft=True, mat=glow("#FB923C", 8.0))
    box(name + "_flame2", (0.7, 0.7, 1.2), (0.1, 0, 2.1), "#FACC15", d, 0.3, soft=True, mat=glow("#FDE047", 8.0))
    return d


def generic_prop(name, x, y, color="#B07A4A", size=2.2):
    return crate3d(name, x, y, color, size)


def car_prop(name, x, y, color=None, rnd=None):
    return car(name, x, y, 0, color or "#DC2626")


FONT_FILE = Path(__file__).resolve().parent.parent / "assets" / "fonts" / "LilitaOne-Regular.ttf"


def words3d(name, text, width, loc, color, parent=None):
    """Raised capitals standing up and facing the camera, sized to fit `width` (2026-12-19: signs with words)."""
    lines = str(text).split("\n")
    cu = bpy.data.curves.new(name, "FONT")
    cu.body = str(text)
    try:
        cu.font = bpy.data.fonts.load(str(FONT_FILE), check_existing=True)
    except (RuntimeError, OSError):
        pass
    cu.align_x, cu.align_y = "CENTER", "CENTER"
    cu.size = min(1.5, width / max(1.0, 0.56 * max(len(x) for x in lines)))
    cu.space_line = 0.9
    cu.extrude = 0.06
    cu.materials.append(material(color, 0.5))
    ob = link(bpy.data.objects.new(name, cu))
    ob.parent = parent
    ob.location = loc
    ob.rotation_euler = (math.pi / 2, 0, 0)
    return ob


def sign3d(name, x, y, text, color="#F8FAFC"):
    d = empty(name, (x, y, 0))
    box(name + "_post", (0.3, 0.3, 5.4), (0, 0.15, 2.7), "#7C4A21", d, 0.05)
    box(name + "_board", (5.4, 0.25, 3.0), (0, 0, 6.1), color, d, 0.12)
    if text:
        words3d(name + "_words", text, 4.6, (0, -0.2, 6.1), "#DC2626" if color != "#DC2626" else "#FFFFFF", d)
    return d


def podium3d(name, x, y, text, color="#3B5BA9"):
    d = empty(name, (x, y, 0))
    box(name + "_body", (3.4, 2.2, 3.4), (0, 0, 1.7), color, d, 0.15)
    box(name + "_top", (3.9, 2.6, 0.35), (0, 0.1, 3.55), "#E5E7EB", d, 0.08).rotation_euler = (math.radians(-12), 0, 0)
    if text:
        words3d(name + "_words", text, 2.9, (0, -1.15, 1.9), "#FDE68A", d)
    return d


def chair3d(name, x, y, color="#7C5A3C", throne=False):
    """A chair whose seat top is at hip height (1.85), so a seated person (pelvis 1.9, legs forward) sits on it.
    throne: tall gold back and arms (2026-12-19: the throne was a solid box nobody could sit on)."""
    d = empty(name, (x, y, 0))
    trim = "#D4A72C" if throne else color
    box(name + "_seat", (2.5, 2.3, 0.3), (0, 0, 1.7), color, d, 0.1, soft=True)
    back_h = 5.0 if throne else 2.7
    box(name + "_back", (2.5, 0.35, back_h), (0, 1.0, 1.85 + back_h / 2), trim, d, 0.12, soft=True)
    for lx in (-1.05, 1.05):
        for ly in (-0.95, 0.95):
            box(f"{name}_leg{lx}{ly}", (0.28, 0.28, 1.6), (lx, ly, 0.8), trim if throne else "#4B3424", d, 0.05)
    if throne:
        for lx in (-1.35, 1.35):
            box(f"{name}_arm{lx}", (0.35, 2.2, 0.35), (lx, 0, 2.6), trim, d, 0.1)
        box(name + "_cushion", (2.2, 2.0, 0.2), (0, -0.05, 1.95), "#B91C1C", d, 0.08, soft=True)
    return d


def build_prop(i, pr, rnd):
    """One scene prop from the writer's list (x 0-1 across the stage, depth near/far/front). Unknown kinds become crates."""
    kind = pr.get("kind", "box")
    x = pr.get("x3", 0.0)
    y = pr.get("y3", 4.0)
    col = pr.get("color3")
    name = f"prop{i}_{kind}"
    fn = {
        "tree": lambda: tree(name, x, y, rnd), "pine": lambda: tree(name, x, y, rnd, "pine"), "palm": lambda: palm(name, x, y, rnd),
        "house": lambda: house(name, x, y + 6, 0, rnd, w=8, h=8), "house_old": lambda: house(name, x, y + 6, 0, rnd, w=8, h=9),
        "cottage": lambda: house(name, x, y + 6, 0, rnd, w=8, h=6, shop=False), "shed": lambda: house(name, x, y + 4, 0, rnd, w=6, h=5, shop=False),
        "tent": lambda: tent3d(name, x, y, col or "#F59E0B"), "table": lambda: table3d(name, x, y, col or "#B07A4A"),
        "desk": lambda: desk3d(name, x, y, computer=y > 0),   # a desk in front of people: no monitors over their faces
        "bed": lambda: bed3d(name, x, y, col or "#60A5FA"),
        "door": lambda: door3d(name, x, y, col or "#7C4A21"), "lamp": lambda: street_lamp(name, x, y, lit=True),
        "car": lambda: car(name, x, y, 0, col or "#DC2626"), "bench": lambda: bench(name, x, y, 0),
        "stall": lambda: market_stall(name, x, y, rnd), "fence": lambda: [box(f"{name}_{k}", (0.3, 0.3, 1.8), (x - 4 + k * 2, y, 0.9), "#9A6A40", bevel=0.05) for k in range(5)] and box(name + "_rail", (8.4, 0.2, 0.3), (x, y, 1.3), "#B07A4A", bevel=0.05),
        "boulder": lambda: box(name, (3, 2.6, 2.2), (x, y, 1.0), "#9CA3AF", bevel=0.8, soft=True),
        "barrel": lambda: barrel3d(name, x, y), "chest": lambda: chest3d(name, x, y, col or "#92400E"),
        "bookshelf": lambda: bookshelf3d(name, x, y, rnd), "statue": lambda: statue3d(name, x, y),
        "campfire": lambda: campfire3d(name, x, y), "fire": lambda: campfire3d(name, x, y),
        "boat": lambda: boat3d(name, x, y, rnd, color=col), "ship": lambda: boat3d(name, x, y, rnd, sail=True, color=col),
        "column": lambda: cyl(name, 1.0, 12, (x, y, 0), "#E7E5E4", verts=16), "well": lambda: cyl(name, 1.8, 2.2, (x, y, 0), "#A8A29E", verts=16),
        "window": lambda: box(name, (5, 0.4, 5), (x, 9.0, 6), "#9ED8FF", bevel=0.05, mat=glow("#9ED8FF", 0.8)),
        "dune": lambda: ball(name, 8, (x, y + 10, -5), "#E9CF95"), "crater": lambda: cyl(name, 3, 0.5, (x, y, 0), "#A3A3A8"),
        "throne": lambda: chair3d(name, x, y, col or "#B91C1C", throne=True),
        "chair": lambda: chair3d(name, x, y, col or "#7C5A3C"),
        "oven": lambda: box(name, (4, 3, 4), (x, y, 2), "#78716C", bevel=0.2),
        "flag": lambda: [cyl(name + "_pole", 0.12, 8, (x, y, 0), "#E5E7EB"), box(name + "_cloth", (3, 0.1, 2), (x + 1.6, y, 7), col or "#DC2626", bevel=0.03)],
        "banner": lambda: box(name, (3, 0.2, 7), (x, 9.2, 9), col or "#DC2626", bevel=0.05),
        "sign": lambda: sign3d(name, x, y, pr.get("text"), col or "#F8FAFC"),
        "podium": lambda: podium3d(name, x, y, pr.get("text"), col or "#3B5BA9"),
    }.get(kind)
    ob = fn() if fn else generic_prop(name, x, y, col or "#B07A4A")
    if isinstance(ob, list):
        ob = ob[0] if ob else None
    if ob is not None and hasattr(ob, "scale"):
        s = float(pr.get("scale", 1.0) or 1.0)
        ob.scale = (s, s, s)
        if pr.get("flip"):
            ob.rotation_euler.z += math.pi
    return ob


def build_set(spec, rnd):
    typ = spec.get("type", "outdoor")
    if typ == "indoor":
        st = spec.get("style", "room")
        lt = spec.get("light", "day")
        sky3d("night" if lt == "night" else "day", indoor=True, candle=lt == "candle")
        room_set(rnd, st, spec.get("floor"), lt)
        return
    sky = spec.get("sky", "day")
    far = spec.get("far", "none")
    ground = spec.get("ground")
    sky3d(sky)
    if ground == "moon" or far == "earth" or sky == "space":
        moon_set(rnd)
    elif far == "sea" or ground == "deck":
        beach_set(rnd, sky, ground)
    elif far == "desert" or (ground == "sand" and far in ("none", "desert")):
        desert_set(rnd, sky, ground)
    elif far in ("hills", "mountains", "forest") or (far == "none" and ground in ("grass", "dirt", "mud", "snow")):
        countryside_set(rnd, sky, ground, far)
    else:
        town_set(rnd, sky, ground, old=far in ("city_old", "city_timber", "city_italian"))


# ------------------------------------------------------------------ people dressed from the cast list
class Toon(Person):
    """A blocky person dressed from the studio's cast entry (colours already turned into hex by the studio)."""

    def __init__(self, name, look):
        self.look = look
        super().__init__(name, 0, 0, 0, skin=look["skin"], shirt=look["shirt"], pants=look["pants"], hair=look["hair_color"],
                         shoes=look.get("shoes", "#2A2A2A"), hat=None, long_hair=False, hair_style=look.get("hair", "short"))
        neck, waist = self.neck, self.waist
        acc, hair = look["accent"], look["hair_color"]
        b = look.get("beard", "none")
        if b == "beard":
            box(name + "_beard", (1.36, 0.5, 0.75), (0, -0.42, 0.3), hair, neck, 0.2, soft=True)
        elif b == "mustache":
            box(name + "_stache", (0.62, 0.16, 0.16), (0, -0.66, 0.5), hair, neck, 0.06, soft=True)
        elif b == "goatee":
            box(name + "_goatee", (0.4, 0.25, 0.4), (0, -0.62, 0.18), hair, neck, 0.1, soft=True)
        put_hat(name, look.get("hat", "none"), acc, neck, 1.32)
        put_outfit(name, look.get("outfit", "tunic"), look, waist, TW, TD, 2.0)
        # things in the hands: one copy per hand, shown by the frame handler
        self.held = {}
        for item in look.get("items") or []:
            for side_i, sh in enumerate(self.arms):
                ob = held_item(f"{name}_{item}_{side_i}", item, sh, getattr(self, "reach", 1.9))
                ob.hide_render = True
                for ch in ob.children_recursive:
                    ch.hide_render = True
                self.held[(item, side_i)] = ob
            self.held[(item, 2)] = mouth_item(name, item, self, 1.04)


def put_hat(name, hat, acc, neck, H, kx=1.0, ky=1.0):
    """A hat on any head. H = top of the head above the neck pivot; kx, ky = head width/depth over a person's."""
    if hat in ("cap", "kepi"):
        box(name + "_cap", (1.44 * kx, 1.34 * ky, 0.44), (0, 0.02, H + 0.06), acc, neck, 0.18, soft=True)
        box(name + "_capbrim", (1.2 * kx, 0.62, 0.12), (0, -0.8 * ky, H - 0.12), acc, neck, 0.05, soft=True)
    elif hat in ("tophat", "bobby"):
        box(name + "_hatbrim", (1.9 * kx, 1.8 * ky, 0.14), (0, 0, H + 0.0), "#111827", neck, 0.06, soft=True)
        box(name + "_hattop", (1.3 * kx, 1.25 * ky, 1.5 if hat == "tophat" else 1.1), (0, 0, H + 0.8),
            "#111827" if hat == "tophat" else "#1E3A8A", neck, 0.2 if hat == "tophat" else 0.5, soft=True)
    elif hat in ("wide", "cowboy"):
        c = acc if hat == "wide" else "#92400E"
        box(name + "_hatbrim", (2.6 * kx, 2.4 * ky, 0.14), (0, 0, H + 0.0), c, neck, 0.07, soft=True)
        box(name + "_hattop", (1.4 * kx, 1.3 * ky, 0.75), (0, 0, H + 0.4), c, neck, 0.3, soft=True)
    elif hat == "crown":
        box(name + "_crown", (1.46 * kx, 1.36 * ky, 0.45), (0, 0, H + 0.18), "#FACC15", neck, 0.06, mat=glow("#FACC15", 0.4))
        for k in range(4):
            box(f"{name}_point{k}", (0.25, 0.25, 0.35), ((-0.55 + k * 0.37) * kx, -0.6 * ky, H + 0.55), "#FACC15", neck, 0.05)
    elif hat in ("hardhat", "helmet", "roman", "space"):
        c = {"hardhat": "#FACC15", "helmet": "#6B7280", "roman": "#A16207", "space": "#E5E7EB"}[hat]
        box(name + "_helmet", (1.5 * kx, 1.42 * ky, 0.7), (0, 0.02, H + 0.12), c, neck, 0.34, soft=True)
        if hat == "roman":
            box(name + "_crest", (0.25, 1.4 * ky, 0.5), (0, 0, H + 0.6), "#DC2626", neck, 0.1, soft=True)
    elif hat in ("baker", "nightcap", "fez", "turban", "headscarf", "hood", "bonnet", "laurel", "pharaoh", "tricorn", "bicorne"):
        c = {"baker": "#FFFFFF", "nightcap": acc, "fez": "#B91C1C", "turban": "#F8FAFC", "headscarf": acc, "hood": acc,
             "bonnet": acc, "laurel": "#4D9A3A", "pharaoh": "#2563EB", "tricorn": "#111827", "bicorne": "#111827"}[hat]
        hgt = {"baker": 1.1, "nightcap": 0.9, "fez": 0.6}.get(hat, 0.45)
        box(name + "_hat", (1.46 * kx, 1.36 * ky, hgt), (0, 0.02, H + hgt / 2 - 0.05), c, neck, 0.25, soft=True)
        if hat in ("hood", "headscarf", "pharaoh"):
            box(name + "_hatback", (1.5 * kx, 0.5, 1.3), (0, 0.45 * ky, H - 0.62), c, neck, 0.2, soft=True)


def put_outfit(name, out, look, waist, tw, td, th):
    """Clothes on any torso (tw x td x th, standing on the waist pivot)."""
    fy = -td / 2 - 0.03
    if out in ("dress", "robe", "nightgown", "toga"):
        box(name + "_skirt", (tw * 1.1, td * 1.3, 1.6 if out == "dress" else 2.0), (0, 0, -0.75 if out == "dress" else -0.95),
            look["shirt"], waist, 0.35, soft=True)
    elif out == "coat":
        box(name + "_coattail", (tw + 0.06, td + 0.06, 0.9), (0, 0, -0.3), look["shirt"], waist, 0.25, soft=True)
    elif out == "suit":
        box(name + "_shirtfront", (tw * 0.25, 0.06, th * 0.275), (0, fy + 0.03, th * 0.84), "#F8FAFC", waist, 0.04)
        box(name + "_tie", (0.2, 0.1, th * 0.425), (0, fy, th * 0.725), look["accent"], waist, 0.05, soft=True)
    elif out == "apron":
        box(name + "_apron", (tw * 0.7, 0.1, th * 0.95), (0, fy, th * 0.325), "#F8FAFC", waist, 0.08)
    elif out == "overalls":
        box(name + "_bib", (tw * 0.6, 0.1, th * 0.45), (0, fy, th * 0.25), look["pants"], waist, 0.08)
        for sx in (-0.25, 0.25):
            box(f"{name}_strap{sx}", (0.22, 0.1, th * 0.6), (sx * tw, fy, th * 0.65), look["pants"], waist, 0.04)
    elif out in ("uniform", "armor"):
        box(name + "_belt2", (tw + 0.04, td + 0.06, 0.3), (0, 0, th * 0.2), "#111827", waist, 0.06)
        for k in range(3):
            box(f"{name}_button{k}", (0.16, 0.08, 0.16), (0, fy, th * (0.4 + 0.2 * k)), "#FACC15", waist, 0.04)


# ------------------------------------------------------------------ animals (2026-12-16, Joey: "brain rot ideas")
# Cartoon animals that stand and act like people (a shrimp mayor, a goose boss). Same joints as a person, so the shot
# handler moves them the same way. Our own blocky designs, not any game's or meme's characters.
SPECIES = {
    "cat": dict(body="#F59E0B", belly="#FDE7C4", paw="#FDE7C4", feet="#FDE7C4", hip=1.3, torso=(1.6, 1.1, 1.6),
                head=(1.5, 1.25, 1.25), arm=(0.6, 1.25), leg=0.64, foot=(0.7, 0.85, 0.26)),
    "dog": dict(body="#B7793E", belly="#F1D6B0", paw="#F1D6B0", feet="#F1D6B0", hip=1.35, torso=(1.65, 1.15, 1.65),
                head=(1.45, 1.3, 1.25), arm=(0.62, 1.3), leg=0.66, foot=(0.72, 0.9, 0.26)),
    "goose": dict(body="#F8FAFC", belly="#F8FAFC", wings=True, wing_c="#E5E7EB", leg_c="#F97316", feet="#F97316", hip=1.4,
                  torso=(1.75, 1.6, 1.7), neck=1.0, neck_w=0.55, head=(0.98, 1.0, 0.95), arm=(0.6, 1.4), leg=0.28,
                  foot=(0.9, 1.15, 0.16), beak="#F97316"),
    "duck": dict(body="#FDE047", belly="#FEF08A", wings=True, wing_c="#FACC15", leg_c="#F97316", feet="#F97316", hip=1.2,
                 torso=(1.7, 1.55, 1.6), neck=0.35, neck_w=0.6, head=(1.15, 1.1, 1.05), arm=(0.6, 1.3), leg=0.3,
                 foot=(0.95, 1.15, 0.16), beak="#F97316"),
    "frog": dict(body="#4ADE80", belly="#BBF7D0", paw="#4ADE80", feet="#22C55E", hip=1.15, torso=(1.9, 1.3, 1.45), neck=0.0,
                 head=(2.1, 1.45, 1.15), arm=(0.62, 1.2), leg=0.78, foot=(1.25, 1.3, 0.18)),
    "shrimp": dict(body="#FB7C5A", belly="#FDBA9A", paw="#F25F3A", feet="#F25F3A", hip=1.3, torso=(1.45, 1.2, 1.75),
                   head=(1.35, 1.25, 1.2), arm=(0.36, 1.35), leg=0.34, foot=(0.42, 0.6, 0.2)),
    "pigeon": dict(body="#9CA3AF", belly="#CBD5E1", wings=True, wing_c="#6B7280", leg_c="#F472B6", feet="#F472B6", hip=1.15,
                   torso=(1.6, 1.5, 1.6), neck=0.3, neck_w=0.75, neck_c="#5B8A7D", head=(1.05, 1.05, 1.0), arm=(0.6, 1.25),
                   leg=0.26, foot=(0.8, 1.0, 0.15), beak="#374151"),
    "hamster": dict(body="#E9B872", belly="#FFF1DC", paw="#F9A8D4", feet="#F9A8D4", hip=0.9, torso=(2.0, 1.6, 1.8), neck=0.0,
                    head=(1.6, 1.4, 1.35), arm=(0.48, 0.95), leg=0.55, foot=(0.62, 0.8, 0.22)),
    "raccoon": dict(body="#8A8F98", belly="#D1D5DB", paw="#374151", feet="#374151", hip=1.3, torso=(1.6, 1.15, 1.6),
                    head=(1.5, 1.3, 1.25), arm=(0.58, 1.25), leg=0.62, foot=(0.68, 0.85, 0.26)),
    "chicken": dict(body="#FFFFFF", belly="#FFFFFF", wings=True, wing_c="#F1F5F9", leg_c="#FACC15", feet="#FACC15", hip=1.3,
                    torso=(1.6, 1.5, 1.6), neck=0.25, neck_w=0.7, head=(1.0, 1.0, 1.0), arm=(0.58, 1.25), leg=0.26,
                    foot=(0.85, 1.05, 0.15), beak="#FACC15"),
    "cow": dict(body="#F8FAFC", belly="#F8FAFC", paw="#374151", feet="#374151", hip=1.5, torso=(1.9, 1.3, 1.8),
                head=(1.5, 1.3, 1.3), arm=(0.66, 1.35), leg=0.7, foot=(0.76, 0.9, 0.3)),
    "shark": dict(body="#64748B", belly="#F1F5F9", wings=True, wing_c="#56657A", leg_c="#64748B", feet="#56657A", hip=1.3,
                  torso=(1.8, 1.4, 1.9), neck=0.0, head=(1.65, 1.6, 1.4), arm=(0.62, 1.2), leg=0.66, foot=(0.72, 0.9, 0.26)),
}
ANIMALS = tuple(SPECIES)                                        # = toon/people.py ANIMALS


class Critter:
    """A blocky cartoon animal dressed from the studio's cast entry (look["animal"] = its kind)."""

    def __init__(self, name, look):
        kind = look.get("animal") if look.get("animal") in SPECIES else "cat"
        sp = SPECIES[kind]
        self.name, self.look, self.kind = name, look, kind
        body, belly = sp["body"], sp.get("belly", sp["body"])
        tw, td, th = sp["torso"]
        hw, hd, hh = sp["head"]
        hip, nk = sp["hip"], sp.get("neck", 0.08)
        self.hip_h = hip
        self.root = empty(name, (0, 0, 0))
        self.pelvis = empty(name + "_pelvis", (0, 0, hip), self.root)
        self.waist = empty(name + "_waist", (0, 0, 0), self.pelvis)
        box(name + "_torso", (tw, td, th), (0, 0, th / 2), body, self.waist, 0.34 * min(tw, td), soft=True)
        if belly != body:
            box(name + "_belly", (tw * 0.62, 0.1, th * 0.7), (0, -td / 2 + 0.02, th * 0.45), belly, self.waist, 0.04, soft=True)
        self.neck = empty(name + "_neck", (0, 0, th + nk), self.waist)
        if nk > 0.2:
            nw = sp.get("neck_w", 0.55)
            box(name + "_neckpiece", (nw, nw, nk + 0.45), (0, 0, -nk / 2), sp.get("neck_c", body), self.neck, 0.2, soft=True)
        box(name + "_head", (hw, hd, hh), (0, 0, hh / 2 + 0.02), body, self.neck, 0.34 * min(hw, hd, hh), soft=True)
        fs = 0.8 * min(hw, hh)
        fo = 0.05 if kind == "raccoon" else 0.008                    # the raccoon's face sits in front of its mask
        self.faces = {ex: plane(f"{name}_face_{ex}", fs, fs, (0, -hd / 2 - fo, hh / 2 + 0.06), face_mat(ex), self.neck)
                      for ex in EXPRESSIONS}
        for ex, ob in self.faces.items():
            ob.hide_render = ex != "neutral"
        aw, al = sp["arm"]
        lw = sp["leg"]
        fw, fd, fh = sp["foot"]
        self.arms, self.legs = [], []
        for side in (-1, 1):
            sh = empty(f"{name}_shoulder{side}", ((tw / 2 + aw / 2 - 0.04) * side, 0, th - aw * 0.55), self.waist)
            if sp.get("wings"):
                box(f"{name}_wing{side}", (0.26, aw * 1.5, al), (0, 0.12, -al / 2 + 0.15), sp.get("wing_c", body), sh, 0.12, soft=True)
            else:
                box(f"{name}_arm{side}", (aw, aw, al), (0, 0, -al / 2 + 0.1), body, sh, 0.3 * aw, soft=True)
                box(f"{name}_paw{side}", (aw * 0.98, aw * 0.98, aw * 0.6), (0, 0, -al + 0.05), sp.get("paw", body), sh, 0.3 * aw, soft=True)
            self.arms.append(sh)
            hp = empty(f"{name}_hip{side}", (tw * 0.26 * side, 0, 0), self.pelvis)
            ll = hip - fh
            box(f"{name}_leg{side}", (lw, lw, ll + 0.2), (0, 0, -ll / 2 + 0.1), sp.get("leg_c", body), hp, 0.3 * lw, soft=True)
            box(f"{name}_foot{side}", (fw, fd, fh), (0, -fd * 0.18, -hip + fh / 2), sp.get("feet", body), hp, 0.3 * fh, soft=True)
            self.legs.append(hp)
        self.reach = al + 0.15
        n, ne, wa, fy = name, self.neck, self.waist, -hd / 2
        if sp.get("beak"):
            bk = wedge(n + "_beak", hw * 0.5, hh * 0.34, 0.6, (0, fy - 0.02, hh * 0.34), sp["beak"], ne)
            bk.rotation_euler.x = math.pi / 2
            box(n + "_tail", (tw * 0.5, 0.7, 0.35), (0, td / 2 + 0.15, 0.35), sp.get("wing_c", body), wa, 0.12, soft=True).rotation_euler.x = -0.5
        if kind in ("cat", "raccoon"):
            for sx in (-1, 1):
                e = wedge(f"{n}_ear{sx}", 0.24, 0.58, 0.55, (sx * hw * 0.3, 0.05, hh - 0.05), body, ne)
                e.rotation_euler.z = math.pi / 2
            if kind == "cat":
                for sx in (-1, 1):
                    for k in (-1, 1):
                        w = box(f"{n}_whisker{sx}{k}", (0.6, 0.03, 0.03), (sx * hw * 0.48, fy - 0.03, hh * 0.32 + k * 0.08), "#3F3F46", ne, 0)
                        w.rotation_euler.y = sx * k * 0.15
            for k in range(4 if kind == "raccoon" else 3):
                c = ("#374151" if k % 2 else body) if kind == "raccoon" else body
                box(f"{n}_tail{k}", (0.42, 0.42, 0.45), (0, td / 2 + 0.2 + 0.28 * k, 0.25 + 0.32 * k), c, wa, 0.16, soft=True)
            if kind == "raccoon":
                box(n + "_mask", (hw + 0.03, 0.06, hh * 0.3), (0, fy - 0.005, hh * 0.64), "#1F2937", ne, 0.02)
        elif kind == "dog":
            box(n + "_snout", (hw * 0.55, 0.55, hh * 0.34), (0, fy - 0.22, hh * 0.3), "#F1D6B0", ne, 0.14, soft=True)
            box(n + "_nose", (0.3, 0.2, 0.2), (0, fy - 0.5, hh * 0.42), "#1F2937", ne, 0.08, soft=True)
            for sx in (-1, 1):
                box(f"{n}_ear{sx}", (0.32, 0.55, 0.85), (sx * (hw / 2 + 0.1), 0.05, hh * 0.55), "#7C4A21", ne, 0.12, soft=True)
            box(n + "_tail", (0.3, 0.3, 0.9), (0, td / 2 + 0.25, 0.55), body, wa, 0.12, soft=True).rotation_euler.x = -0.7
        elif kind == "frog":
            for sx in (-1, 1):
                ball(f"{n}_eyebump{sx}", 0.4, (sx * hw * 0.27, fy + 0.35, hh - 0.02), body, ne)
        elif kind == "shrimp":
            for k in range(3):
                box(f"{n}_band{k}", (tw + 0.02, td + 0.02, 0.07), (0, 0, th * (0.3 + 0.25 * k)), "#E4573A", wa, 0.03)
            for k, rx in enumerate((-0.35, 0.0, 0.35)):
                fan = box(f"{n}_fan{k}", (0.5, 0.95, 0.14), (rx, td / 2 + 0.45, 0.25), "#F25F3A", wa, 0.06, soft=True)
                fan.rotation_euler = (-0.35, 0, rx * 0.9)
            for sx in (-1, 1):
                ant = box(f"{n}_antenna{sx}", (0.07, 0.07, 2.6), (sx * 0.3, fy + 0.15, hh + 1.1), "#E4573A", ne, 0.02)
                ant.rotation_euler = (0.45, sx * 0.3, 0)
                for k in range(2):
                    box(f"{n}_leglet{sx}{k}", (0.16, 0.16, 0.55), (sx * 0.38, -td / 2 - 0.05, th * (0.2 + 0.2 * k)), "#F25F3A", wa, 0.05)
        elif kind == "hamster":
            for sx in (-1, 1):
                ball(f"{n}_ear{sx}", 0.3, (sx * hw * 0.36, 0.05, hh + 0.05), "#F4C7A0", ne)
                ball(f"{n}_cheek{sx}", 0.24, (sx * hw * 0.36, fy + 0.1, hh * 0.26), "#F4C29A", ne)
        elif kind == "chicken":
            for k, cx in enumerate((-0.22, 0.0, 0.22)):
                box(f"{n}_comb{k}", (0.22, 0.42, 0.34 + 0.1 * (k == 1)), (cx, -0.1, hh + 0.12), "#EF4444", ne, 0.09, soft=True)
            box(n + "_wattle", (0.22, 0.14, 0.3), (0, fy - 0.12, hh * 0.08), "#EF4444", ne, 0.07, soft=True)
        elif kind == "cow":
            box(n + "_snout", (hw * 0.7, 0.4, hh * 0.38), (0, fy - 0.12, hh * 0.24), "#F9A8D4", ne, 0.14, soft=True)
            for sx in (-1, 1):
                box(f"{n}_horn{sx}", (0.18, 0.18, 0.42), (sx * hw * 0.3, 0.0, hh + 0.15), "#FEF3C7", ne, 0.06, soft=True)
                box(f"{n}_ear{sx}", (0.55, 0.3, 0.25), (sx * (hw / 2 + 0.2), 0.0, hh * 0.72), body, ne, 0.1, soft=True)
            for k, (sx, sz) in enumerate(((-0.4, 0.5), (0.45, 1.2), (0.1, 1.45), (-0.5, 1.3))):
                box(f"{n}_spot{k}", (0.55, td + 0.04, 0.45), (sx, 0.05, sz), "#1F2937", wa, 0.12, soft=True)
            box(n + "_tail", (0.14, 0.14, 1.0), (0, td / 2 + 0.1, 0.6), body, wa, 0.04).rotation_euler.x = -0.3
        elif kind == "shark":
            fin = wedge(n + "_fin", 0.22, 1.0, 1.0, (0, td / 2 - 0.1, th * 0.62), "#56657A", wa)
            fin.rotation_euler.x = -0.25
            box(n + "_tailfin", (0.22, 0.9, 1.1), (0, td / 2 + 0.45, 0.2), "#56657A", wa, 0.08).rotation_euler.x = -0.5
            box(n + "_teeth", (hw * 0.5, 0.05, 0.1), (0, fy - 0.012, hh * 0.22), "#FFFFFF", ne, 0.02)
        put_hat(name, look.get("hat", "none"), look["accent"], self.neck, hh + 0.02, hw / 1.32, hd / 1.22)
        put_outfit(name, look.get("outfit", "none"), look, self.waist, tw, td, th)
        self.wobblers = [w for w in (wobbler(bpy.data.objects.get(n + part), end, gain)
                                     for part, end, gain in WOBBLY.get(kind, ())) if w]
        self.held = {}
        for item in look.get("items") or []:
            for side_i, sh in enumerate(self.arms):
                ob = held_item(f"{name}_{item}_{side_i}", item, sh, self.reach)
                ob.hide_render = True
                for ch in ob.children_recursive:
                    ch.hide_render = True
                self.held[(item, side_i)] = ob
            self.held[(item, 2)] = mouth_item(name, item, self, fs)



WOBBLY = {"shrimp": (("_antenna-1", -1, 1.0), ("_antenna1", -1, 1.0)),
          "dog": (("_ear-1", 1, 0.8), ("_ear1", 1, 0.8), ("_tail", -1, 1.3)),
          "cow": (("_tail", -1, 1.2),)}      # part, which end it hangs from (-1 bottom, 1 top of its length), how loose


def wobbler(ob, end, gain):
    """Puts a pivot at one end of a long part so it can swing from where it is attached: (pivot, rest angles, gain)."""
    if ob is None or ob.type != "MESH":
        return None
    from mathutils import Vector
    half = max(abs(v.co.z) for v in ob.data.vertices)
    piv = empty(ob.name + "_pivot", (0, 0, 0), ob.parent)
    piv.location = Vector(ob.location) + ob.rotation_euler.to_matrix() @ Vector((0, 0, end * half))
    piv.rotation_euler = ob.rotation_euler.copy()
    ob.parent = piv
    ob.location = (0, 0, -end * half)
    ob.rotation_euler = (0, 0, 0)
    return piv, tuple(piv.rotation_euler), gain


def held_item(name, kind, shoulder, reach=1.9):
    """A small thing in a hand (a person's hand centre is 1.72 below the shoulder)."""
    root = empty(name, (0, -0.15, -reach), shoulder)
    c = {"sword": "#CBD5E1", "torch": "#7C4A21", "book": "#B91C1C", "cup": "#F8FAFC", "bucket": "#9CA3AF", "flag": "#DC2626",
         "scroll": "#FEF3C7", "letter": "#FFFFFF", "map": "#FDE68A", "bulb": "#FDE047", "key": "#FACC15"}.get(kind, "#F59E0B")
    if kind in ("sword", "spear", "pointer", "torch", "flag", "telescope", "quill", "pickaxe", "hammer", "wrench", "lantern", "candle"):
        long = {"spear": 4.0, "flag": 3.2, "pointer": 2.4, "sword": 2.6}.get(kind, 1.8)
        box(name + "_stick", (0.2, 0.2, long), (0, -long / 2 + 0.6, 0), "#7C4A21" if kind not in ("sword", "wrench", "pointer") else c,
            root, 0.05).rotation_euler = (math.pi / 2, 0, 0)
        if kind in ("hammer", "pickaxe"):
            box(name + "_head", (0.9 if kind == "hammer" else 1.6, 0.5, 0.4), (0, -1.5, 0), "#6B7280", root, 0.08)
        if kind == "torch":
            box(name + "_flame", (0.5, 0.5, 0.8), (0, -1.5, 0.3), "#F97316", root, 0.2, soft=True, mat=glow("#FB923C", 8.0))
        if kind == "flag":
            box(name + "_cloth", (0.08, 1.4, 1.0), (0, -2.4, 0.6), c, root, 0.03)
    elif kind == "bulb":
        ball(name + "_glass", 0.45, (0, -0.4, 0.4), c, root).active_material = glow("#FDE047", 4.0)
    elif kind in ("cup", "bucket", "candle"):
        cyl(name + "_cup", 0.35 if kind == "cup" else 0.6, 0.6 if kind == "cup" else 0.9, (0, -0.2, 0.0), c, root, verts=12)
    elif kind == "phone":                                           # a phone with a lit screen (2026-12-19)
        box(name + "_thing", (0.7, 0.14, 1.3), (0, -0.35, 0.25), "#1F2937", root, 0.1)
        for side in (-1, 1):
            box(f"{name}_screen{side}", (0.56, 0.03, 1.08), (0, -0.35 + side * 0.08, 0.27), "#60A5FA", root, 0.04,
                mat=glow("#60A5FA", 1.2))
    elif kind == "badge":                                           # an ID badge: red band, photo, name lines
        box(name + "_thing", (0.95, 0.1, 1.25), (0, -0.35, 0.25), "#FAFAFA", root, 0.05)
        for side in (-1, 1):
            yy = -0.35 + side * 0.06
            box(f"{name}_band{side}", (0.95, 0.03, 0.28), (0, yy, 0.74), "#DC2626", root, 0.02)
            box(f"{name}_photo{side}", (0.32, 0.03, 0.4), (-0.22, yy, 0.3), "#F1C27D", root, 0.02)
            box(f"{name}_name{side}", (0.36, 0.03, 0.08), (0.2, yy, 0.38), "#374151", root, 0.01)
            box(f"{name}_name2{side}", (0.75, 0.03, 0.08), (0, yy, -0.12), "#374151", root, 0.01)
    elif kind == "letter":           # a page with a blue header and lines of writing: reads against white bodies (2026-12-19)
        box(name + "_thing", (1.15, 0.14, 1.45), (0, -0.35, 0.25), "#FFF4D6", root, 0.04)
        for side in (-1, 1):
            yy = -0.35 + side * 0.08
            box(f"{name}_head{side}", (1.0, 0.03, 0.26), (0, yy, 0.78), "#2563EB", root, 0.01)
            for k in range(3):
                box(f"{name}_line{side}{k}", (0.8 - 0.15 * (k == 2), 0.03, 0.09), (-0.05 * (k == 2), yy, 0.42 - k * 0.27),
                    "#374151", root, 0.01)
    else:                                                           # book, map, scroll, cheese, a box...
        box(name + "_thing", (0.9, 0.3, 1.1) if kind in ("book", "map") else (0.7, 0.7, 0.7), (0, -0.35, 0.2), c, root, 0.08)
    return root


# ------------------------------------------------------------------ the shot itself
def shot_scene(plan):
    rnd = random.Random(plan.get("seed", 1))
    build_set(plan["set"], rnd)
    for i, pr in enumerate(plan["set"].get("props3d") or []):
        ob = build_prop(i, pr, rnd)
        if ob is not None and pr.get("id"):
            MOVERS[pr["id"]] = (ob, pr.get("y3", 4.0))
    people = {who: (Critter(who, look) if look.get("animal") else Toon(who, look)) for who, look in plan["people"].items()}
    cam, tgt = camera("cam", 40)
    cam.data.sensor_fit = "VERTICAL"
    cam.data.sensor_height = 36
    cam.data.clip_start = 0.3
    cam.data.clip_end = 900
    bpy.context.scene.camera = cam
    walkers = background_walkers(plan, rnd) if plan["set"].get("type") != "indoor" else []
    frames = plan["frames"]
    faces_on = {who: None for who in people}
    held_on = {}

    def apply(scene, *args):
        f = scene.frame_current
        d = frames.get(str(f))
        if d is None:
            return
        s = float(getattr(scene, "frame_subframe", 0.0) or 0.0)
        if s > 1e-6:                     # motion blur asks for in-between moments (2026-12-19): blend this frame and the next
            d = between(d, frames.get(str(f + 1)), s)
        cx, cy, cz, tx, ty, tz, lens = d["cam"]
        cam.location = (cx, cy, cz)
        tgt.location = (tx, ty, tz)
        cam.data.lens = lens
        for who, p in people.items():
            v = d["p"].get(who)
            if v is None:
                p.root.location.x = -500
                continue
            (x, y, z, rot, sc_, bob, bend, lean, l0, l1, a0f, a0o, a1f, a1o, hturn, hnod, face, item, near) = v[:19]
            wf, ws = (v[19], v[20]) if len(v) > 20 else (0.0, 0.0)
            for piv, base, gain in getattr(p, "wobblers", ()):            # loose parts lag and bounce (2026-12-17)
                piv.rotation_euler = (base[0] + math.radians(wf * gain), base[1] + math.radians(ws * gain), base[2])
            r = p.root
            r.location = (x, y, z)
            r.rotation_euler = (0, math.radians(lean), math.radians(rot))
            sq = v[21] if len(v) > 21 else 0.0                              # squash and stretch (2026-12-19)
            r.scale = (sc_ * (1 + sq * 0.5), sc_ * (1 + sq * 0.5), sc_ * (1 - sq))
            p.pelvis.location.z = getattr(p, "hip_h", 2.0) + bob
            p.waist.rotation_euler.x = math.radians(bend)
            p.neck.rotation_euler = (math.radians(hnod), 0, math.radians(hturn))
            for sh, a, o, sgn in ((p.arms[0], a0f, a0o, 1), (p.arms[1], a1f, a1o, -1)):
                sh.rotation_euler = (math.radians(-a), math.radians(o * sgn), 0)
            p.legs[0].rotation_euler.x = math.radians(-l0)
            p.legs[1].rotation_euler.x = math.radians(-l1)
            if faces_on[who] != face:
                for ex, ob in p.faces.items():
                    ob.hide_render = ex != face
                faces_on[who] = face
            for (kind_, side_i), ob in p.held.items():      # cards and pages face the camera, whatever the arm does
                if side_i < 2 and kind_ in UPRIGHT and want_side(item, near, kind_, side_i):   # (a badge held out lay flat)
                    ob.rotation_euler.x = math.radians((a0f, a1f)[side_i] * 0.85)
                elif side_i == 2 and want_side(item, near, kind_, 2):          # being eaten: shrinks bite by bite
                    eat = v[22] if len(v) > 22 else 0.0
                    bite = abs(math.sin(eat * math.pi * 4))                     # four chomps
                    k = MOUTH_SCALE * max(0.18, 1.0 - 0.85 * eat) * (1.0 - 0.12 * bite)
                    ob.scale = (k, k, k)
                    ob.rotation_euler.y = math.radians(10 * math.sin(eat * math.pi * 6))
            want = (item, near) if item else None
            if held_on.get(who) != want:
                for key, ob in p.held.items():
                    vis = want is not None and key == want
                    ob.hide_render = not vis
                    for ch in ob.children_recursive:
                        ch.hide_render = not vis
                held_on[who] = want
        for pid, (x, z, rot) in (d.get("m") or {}).items():
            if pid in MOVERS:
                ob, y0 = MOVERS[pid]
                ob.location = (x, y0, z)
                ob.rotation_euler.y = math.radians(rot)
        for wk in walkers:
            wk(f)

    for ob in bpy.data.objects:                  # no keyframes in a shot: the handler alone moves things (keys would win)
        ob.animation_data_clear()
    bpy.app.handlers.frame_change_pre.append(apply)
    n = int(plan["n_frames"])
    apply(bpy.context.scene)
    return n


MOVERS: dict = {}


UPRIGHT = {"badge", "phone", "letter", "map", "scroll", "book"}
MOUTH_SCALE = 0.78


def mouth_item(name, item, who, face_size):
    """The thing being eaten, in front of the mouth (2026-12-19). It hangs from the neck, so it follows the head."""
    fx, fy, fz = who.faces["neutral"].location
    ob = held_item(f"{name}_{item}_2", item, who.neck, 0.0)
    ob.location = (0.0, fy - 0.3, fz - face_size * 0.45 - 0.25 * MOUTH_SCALE)    # in front of a beak or snout too
    ob.scale = (MOUTH_SCALE,) * 3
    ob.hide_render = True
    for ch in ob.children_recursive:
        ch.hide_render = True
    return ob


def want_side(item, near, kind, side_i) -> bool:
    return item == kind and near == side_i


def _mix(a, b, s):
    return a + (b - a) * s


def _mix_deg(a, b, s):
    return a + ((b - a + 180.0) % 360.0 - 180.0) * s                   # the short way round


def between(d, d2, s):
    """The pose at a moment between two frames, for motion blur. A camera cut between them is never blended: the moment
    belongs to the nearer frame. Faces, held things and who is on screen come from the nearer frame too."""
    if d2 is None or d2.get("cut"):
        return d if s < 0.5 or d2 is None else d2
    near = d if s < 0.5 else d2
    out = {"cam": [_mix(a, b, s) for a, b in zip(d["cam"], d2["cam"])], "p": {}, "m": dict(near.get("m") or {})}
    for who, v in (near.get("p") or {}).items():
        a, b = d["p"].get(who), d2["p"].get(who)
        if a is None or b is None or len(a) != len(b):
            out["p"][who] = v
            continue
        num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)
        w = [_mix(x, y, s) if num(x) and num(y) else n for x, y, n in zip(a, b, v)]
        w[3] = _mix_deg(a[3], b[3], s)
        w[16], w[17], w[18] = v[16], v[17], v[18]
        out["p"][who] = w
    for pid, a in (d.get("m") or {}).items():
        b = (d2.get("m") or {}).get(pid)
        if b is not None:
            out["m"][pid] = [_mix(a[0], b[0], s), _mix(a[1], b[1], s), _mix(a[2], b[2], s)]
    return out


def background_walkers(plan, rnd):
    """A few people strolling far behind the stage so places feel alive (outdoors only)."""
    fps = plan.get("fps", 30)
    out = []
    for i in range(int(plan.get("walkers", 3))):
        shirt, pants = PALETTE[(i * 3 + plan.get("seed", 1)) % len(PALETTE)]
        y = rnd.uniform(15, 17.5)
        d = rnd.choice([-1, 1])
        x0 = rnd.uniform(-30, 30)
        sp = rnd.uniform(2.2, 3.0)                                  # units per second
        p = Person(f"walker{i}", x0, y, facing=90 * d, shirt=shirt, pants=pants, skin=rnd.choice(SKINS),
                   hair=rnd.choice(HAIRS), long_hair=rnd.random() < 0.4)
        p.set_face(rnd.choice(["neutral", "happy"]), 1)

        times = plan.get("times") or []

        def step(f, p=p, x0=x0, d=d, sp=sp, y=y, times=times):
            t = times[f - 1] if 0 < f <= len(times) else f / fps * plan.get("step", 1)   # episode time: parts join up
            x = x0 + d * sp * t
            x = (x + 60) % 120 - 60
            ph = t * sp / 2.6 * math.pi * 2
            sw = 30 * math.sin(ph)
            p.root.location = (x, y, 0)
            p.root.rotation_euler.z = math.radians(90 * d)
            p.pelvis.location.z = 2.0 + 0.1 * abs(math.sin(ph))
            p.arms[0].rotation_euler.x = math.radians(sw * 0.9)
            p.arms[1].rotation_euler.x = math.radians(-sw * 0.9)
            p.legs[0].rotation_euler.x = math.radians(-sw)
            p.legs[1].rotation_euler.x = math.radians(sw)
        out.append(step)
    return out


# ------------------------------------------------------------------ render
def setup_render(plan, end):
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = plan.get("frame_start", 1), min(end, plan.get("frame_end", end))
    sc.render.fps = plan["fps"]
    sc.render.resolution_x, sc.render.resolution_y = plan.get("size", (1080, 1920))
    sc.render.resolution_percentage = int(plan.get("percent", 100))
    sc.render.image_settings.file_format = "PNG"
    sc.render.filepath = os.path.join(plan["out"], "f_")
    if plan.get("engine") == "CYCLES":                      # CPU path tracing: works on any computer, no graphics chip needed
        sc.render.engine = "CYCLES"
        cy = sc.cycles
        cy.device = "CPU"
        cy.samples = int(plan.get("samples", 16))
        cy.use_denoising = True
        for attr, val in (("use_adaptive_sampling", True), ("max_bounces", 3), ("diffuse_bounces", 2), ("glossy_bounces", 1),
                          ("transmission_bounces", 2), ("transparent_max_bounces", 4), ("caustics_reflective", False),
                          ("caustics_refractive", False)):
            try:
                setattr(cy, attr, val)
            except (AttributeError, TypeError):
                pass
        sc.render.threads_mode = "AUTO"
    else:
        for engine in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"):
            try:
                sc.render.engine = engine
                break
            except TypeError:
                continue
    ee = sc.eevee
    for attr, val in (("taa_render_samples", int(plan.get("samples", 32))), ("use_shadows", True), ("use_gtao", True),
                      ("shadow_ray_count", 2), ("shadow_step_count", 8), ("use_raytracing", False)):
        try:
            setattr(ee, attr, val)
        except (AttributeError, TypeError):
            pass
    if plan.get("motion_blur", 0.5):           # moving things smear a little, like a film camera (2026-12-19: "stop motion")
        sc.render.use_motion_blur = True
        sc.render.motion_blur_shutter = float(plan.get("motion_blur", 0.5))
    vs = sc.view_settings
    try:
        vs.view_transform = "Standard"
        vs.look = "None"
    except TypeError:
        pass
    vs.exposure = float(plan.get("exposure", 0.0))


def main():
    global FACE_DIR
    plan = json.load(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8"))
    FACE_DIR = plan["faces"]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    story = plan.get("story")
    end = brand(plan) if story == "brand" else shot_scene(plan) if story == "shot" else line_test(plan)
    setup_render(plan, end)
    if plan.get("save_blend"):
        bpy.ops.wm.save_as_mainfile(filepath=plan["save_blend"])
    if plan.get("story") == "brand":
        bpy.context.scene.render.filepath = plan["file"]
        bpy.ops.render.render(write_still=True)
        return
    if plan.get("stills"):                                  # a few single frames to check the look quickly
        sc = bpy.context.scene
        marks = sorted(sc.timeline_markers, key=lambda m: m.frame)
        for f in plan["stills"]:
            sc.frame_set(f)
            cams = [m.camera for m in marks if m.frame <= f and m.camera]
            if cams:
                sc.camera = cams[-1]
            sc.render.filepath = os.path.join(plan["out"], f"still_{f:04d}.png")
            bpy.ops.render.render(write_still=True)
        return
    bpy.ops.render.render(animation=True)


if __name__ == "__main__":
    main()
