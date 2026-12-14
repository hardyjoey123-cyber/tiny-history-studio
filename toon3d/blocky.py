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


def box(name, size, loc, color, parent=None, bevel=0.06, rough=0.55, mat=None):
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
        mod.segments = 3
        mod.limit_method = "NONE"
        try:
            mod.harden_normals = True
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
        box(name + "_torso", (2, 1, 2), (0, 0, 1), shirt, self.waist, 0.1)
        box(name + "_belt", (2.04, 1.04, 0.25), (0, 0, 0.12), pants, self.waist, 0.05)
        self.neck = empty(name + "_neck", (0, 0, 2.0), self.waist)
        box(name + "_head", (1.3, 1.2, 1.2), (0, 0, 0.66), skin, self.neck, 0.26)
        self.faces = {}
        for ex in EXPRESSIONS:
            self.faces[ex] = plane(f"{name}_face_{ex}", 1.06, 1.06, (0, -0.612, 0.64), face_mat(ex), self.neck)
        box(name + "_hair", (1.38, 1.28, 0.36), (0, 0.02, 1.2), hair, self.neck, 0.12)
        box(name + "_hairback", (1.38, 0.4, 0.9), (0, 0.46, 0.86), hair, self.neck, 0.12)
        if long_hair:
            box(name + "_hairlong", (1.42, 0.5, 1.4), (0, 0.42, 0.35), hair, self.neck, 0.15)
        if hat == "cap":
            box(name + "_cap", (1.4, 1.3, 0.42), (0, 0.02, 1.36), "#DC2626", self.neck, 0.12)
            box(name + "_capbrim", (1.2, 0.6, 0.12), (0, -0.78, 1.2), "#DC2626", self.neck, 0.05)
        self.arms, self.legs = [], []
        for side in (-1, 1):
            sh = empty(f"{name}_shoulder{side}", (1.5 * side, 0, 1.92), self.waist)
            box(f"{name}_arm{side}", (0.96, 0.96, 1.55), (0, 0, -0.72), shirt, sh, 0.1)
            box(f"{name}_hand{side}", (0.9, 0.9, 0.5), (0, 0, -1.72), skin, sh, 0.14)
            self.arms.append(sh)
            hp = empty(f"{name}_hip{side}", (0.5 * side, 0, 0), self.pelvis)
            box(f"{name}_leg{side}", (0.98, 0.98, 1.75), (0, 0, -0.86), pants, hp, 0.08)
            box(f"{name}_shoe{side}", (1.0, 1.15, 0.36), (0, -0.07, -1.82), shoes, hp, 0.1)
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


# ------------------------------------------------------------------ the town
def town(seed=3):
    rnd = random.Random(seed)
    ground = box("ground", (400, 400, 1), (0, 0, -0.5), "#6BBF59", bevel=0, rough=0.9)
    ground.modifiers.clear()
    box("plaza", (48, 34, 0.3), (0, 6, 0.0), "#B8B1A2", bevel=0.05, mat=tile_material("#BDB6A6", "#8F887A", 0.25))
    colors = ["#F59E0B", "#EF4444", "#3B82F6", "#10B981", "#A855F7", "#F97316", "#14B8A6", "#EAB308"]
    roofs = ["#7C2D12", "#1E3A8A", "#374151", "#991B1B"]
    # a row of shops behind the plaza and along both sides
    spots = [(-18 + i * 9, 30, 0) for i in range(5)] + [(-30, 22 - i * 10, 90) for i in range(4)] + [(30, 22 - i * 10, -90) for i in range(4)]
    for i, (x, y, rot) in enumerate(spots):
        w, d, h = 8, 7, rnd.choice([7, 8, 10, 12])
        root = empty(f"house{i}", (x, y, 0))
        root.rotation_euler.z = math.radians(rot)
        c = colors[i % len(colors)]
        box(f"house{i}_body", (w, d, h), (0, 0, h / 2), c, root, 0.12)
        wedge(f"house{i}_roof", w + 0.6, d + 0.8, 3, (0, 0, h), roofs[i % len(roofs)], root)
        box(f"house{i}_door", (1.8, 0.3, 3.2), (0, -d / 2 - 0.05, 1.6), "#5B3A1E", root, 0.06)
        for wx in (-2.6, 2.6):
            for wz in range(4, int(h) - 1, 3):
                box(f"house{i}_win{wx}_{wz}", (1.6, 0.25, 1.8), (wx, -d / 2 - 0.05, wz), "#BFE3F5", root, 0.05, rough=0.15)
        box(f"house{i}_awning", (w * 0.8, 1.4, 0.25), (0, -d / 2 - 0.6, 3.7), "#FFFFFF" if i % 2 else "#FDE68A", root, 0.05)
    for i, (x, y) in enumerate([(-22, -6), (22, -6), (-22, 16), (22, 16), (-8, -14), (12, -16), (-40, -10), (40, 4)]):
        t = empty(f"tree{i}", (x, y, 0))
        box(f"tree{i}_trunk", (1.0, 1.0, 4), (0, 0, 2), "#7C4A21", t, 0.1)
        box(f"tree{i}_leaves", (4.2, 4.2, 3.6), (0, 0, 5.4), "#2F9E44", t, 0.5)
        box(f"tree{i}_top", (2.8, 2.8, 2.0), (0, 0, 7.6), "#37B24D", t, 0.4)
    for i, (x, y) in enumerate([(-10, -2), (10, -2), (-10, 14), (10, 14)]):
        lp = empty(f"lamp{i}", (x, y, 0))
        box(f"lamp{i}_pole", (0.35, 0.35, 6), (0, 0, 3), "#1F2937", lp, 0.05)
        box(f"lamp{i}_light", (0.9, 0.9, 0.9), (0, 0, 6.3), "#FFF3B0", lp, 0.2)
    fountain = empty("fountain", (0, 10, 0))
    box("fountain_base", (7, 7, 1.0), (0, 0, 0.5), "#9CA3AF", fountain, 0.2)
    box("fountain_water", (6.2, 6.2, 0.2), (0, 0, 0.95), "#60A5FA", fountain, 0.1, rough=0.1)
    box("fountain_mid", (1.4, 1.4, 3.0), (0, 0, 2.0), "#9CA3AF", fountain, 0.2)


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
    cam_move(c2, t2, F(L[1]["t0"]), crowd_cut, (0, -14, 5), (-1, -16.5, 6), (-2.2, 2, 2.4), (-2.8, 2, 2.6))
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
