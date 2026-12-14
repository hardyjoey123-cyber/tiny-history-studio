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


def tile_material(base: str, line: str, scale: float = 0.5):
    """A plaza of square tiles (Blender's brick texture with no offset)."""
    m = bpy.data.materials.new(f"tiles_{base}")
    m.use_nodes = True
    nt = m.node_tree
    b = _bsdf(m)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    br = nt.nodes.new("ShaderNodeTexBrick")
    nt.links.new(tc.outputs["Object"], br.inputs["Vector"])       # tiles measured in world units, not stretched
    br.offset = 0.0
    br.inputs["Color1"].default_value = lin(base)
    br.inputs["Color2"].default_value = lin(base)
    br.inputs["Mortar"].default_value = lin(line)
    br.inputs["Scale"].default_value = scale
    br.inputs["Mortar Size"].default_value = 0.012
    br.inputs["Brick Width"].default_value = 1.0
    br.inputs["Row Height"].default_value = 1.0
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
EXPRESSIONS = ("neutral", "happy", "surprised", "worried", "curious")


def face_mat(expr: str):
    if expr not in FACE_MATS:
        FACE_MATS[expr] = image_material(os.path.join(FACE_DIR, f"face_{expr}.png"))
    return FACE_MATS[expr]


class Person:
    """A blocky person about 5.2 units tall. Front = -Y before turning. Joints: waist (bend), neck, shoulders, hips."""

    def __init__(self, name, x, y, facing=0.0, skin="#F1C27D", shirt="#3B82F6", pants="#334155", hair="#4B2E1E",
                 shoes="#2A2A2A", hat=None, long_hair=False):
        self.name = name
        self.root = empty(name, (x, y, 0))
        self.root.rotation_euler.z = math.radians(facing)
        self.pelvis = empty(name + "_pelvis", (0, 0, 2.0), self.root)
        self.waist = empty(name + "_waist", (0, 0, 0), self.pelvis)
        box(name + "_torso", (2, 1, 2), (0, 0, 1), shirt, self.waist, 0.3, soft=True)
        box(name + "_belt", (2.0, 1.02, 0.26), (0, 0, 0.13), pants, self.waist, 0.12, soft=True)
        self.neck = empty(name + "_neck", (0, 0, 2.0), self.waist)
        box(name + "_neckpiece", (0.62, 0.6, 0.3), (0, 0, 0.1), skin, self.neck, 0.12, soft=True)
        box(name + "_head", (1.32, 1.22, 1.22), (0, 0, 0.68), skin, self.neck, 0.42, soft=True)
        self.faces = {}
        for ex in EXPRESSIONS:
            self.faces[ex] = plane(f"{name}_face_{ex}", 1.04, 1.04, (0, -0.618, 0.64), face_mat(ex), self.neck)
        box(name + "_hair", (1.4, 1.3, 0.38), (0, 0.03, 1.22), hair, self.neck, 0.17, soft=True)
        box(name + "_hairback", (1.4, 0.42, 0.95), (0, 0.46, 0.86), hair, self.neck, 0.17, soft=True)
        if long_hair:
            box(name + "_hairlong", (1.44, 0.5, 1.45), (0, 0.43, 0.35), hair, self.neck, 0.2, soft=True)
        if hat == "cap":
            box(name + "_cap", (1.44, 1.34, 0.44), (0, 0.02, 1.38), "#DC2626", self.neck, 0.18, soft=True)
            box(name + "_capbrim", (1.2, 0.62, 0.12), (0, -0.8, 1.2), "#DC2626", self.neck, 0.05, soft=True)
        self.arms, self.legs = [], []
        for side in (-1, 1):
            sh = empty(f"{name}_shoulder{side}", (1.5 * side, 0, 1.9), self.waist)
            box(f"{name}_arm{side}", (0.94, 0.94, 1.55), (0, 0, -0.72), shirt, sh, 0.32, soft=True)
            box(f"{name}_hand{side}", (0.86, 0.86, 0.52), (0, 0, -1.72), skin, sh, 0.3, soft=True)
            self.arms.append(sh)
            hp = empty(f"{name}_hip{side}", (0.5 * side, 0, 0), self.pelvis)
            box(f"{name}_leg{side}", (0.96, 0.96, 1.75), (0, 0, -0.86), pants, hp, 0.3, soft=True)
            box(f"{name}_shoe{side}", (0.98, 1.16, 0.36), (0, -0.08, -1.82), shoes, hp, 0.16, soft=True)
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


def far_away(rnd, sky="day"):
    """Depth behind the town: a pale skyline, rolling hills, clouds."""
    for i in range(16):                                                         # skyline (lighter = further away)
        x = -110 + i * 15 + rnd.uniform(-3, 3)
        h = rnd.uniform(14, 40)
        box(f"sky{i}", (rnd.uniform(8, 13), 8, h), (x, rnd.uniform(95, 115), h / 2), rnd.choice(["#A7C4E5", "#B8D0EA", "#9DB8D9", "#C3D6EC"]), bevel=0.3)
    for i in range(7):                                                          # hills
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
    end = brand(plan) if plan.get("story") == "brand" else line_test(plan)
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
