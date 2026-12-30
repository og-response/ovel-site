"""The room of the film: a desk, a monitor, a bed nobody sleeps in, one night.

blender -b --factory-startup -P film/room/room.py -- OUT FRAMES [--percent 50] [--samples 32] [--step 1]
FRAMES is `in`, `out`, `end`, `all` or numbers such as 0,60,120. A frame that is
there already is left alone. Metres, z up, the camera looks towards +y.
"""
import math
import os
import random
import sys
import time

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector, noise

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import path

RED = (0.60, 0.018, 0.035)


# ── Tools ────────────────────────────────────────────────────────────────────

def keep(o, *mats, smooth=True):
    bpy.context.scene.collection.objects.link(o)
    for m in mats:
        o.data.materials.append(m)
    if smooth and o.type == "MESH":
        o.data.shade_smooth()
    return o


def mesh(name, verts, faces, *mats, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], [tuple(f) for f in faces])
    me.validate()
    return keep(bpy.data.objects.new(name, me), *mats, smooth=smooth)


def modify(o, kind, **values):
    m = o.modifiers.new(kind, kind)
    for k, v in values.items():
        setattr(m, k, v)
    return o


def box(name, size, at, m, edge=0.004, turn=0.0, steps=3):
    x, y, z = (s / 2 for s in size)
    v = [(a * x, b * y, c * z) for a in (-1, 1) for b in (-1, 1) for c in (-1, 1)]
    o = mesh(name, v, [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)], m)
    o.matrix_world = Matrix.Translation(at) @ Matrix.Rotation(turn, 4, "Z")
    if edge:
        modify(o, "BEVEL", width=edge, segments=steps, harden_normals=True)
    return o


def slab(name, w, h, r, depth, m, n=12):
    """A plate in the xz plane with round corners, its face at y = 0 and its body behind."""
    ring = []
    for cx, cz, a in ((w / 2 - r, h / 2 - r, 0), (r - w / 2, h / 2 - r, 90), (r - w / 2, r - h / 2, 180), (w / 2 - r, r - h / 2, 270)):
        ring += [(cx + r * math.cos(math.radians(a + 90 * k / n)), cz + r * math.sin(math.radians(a + 90 * k / n))) for k in range(n + 1)]
    k = len(ring)
    v = [(x, 0, z) for x, z in ring] + [(x, depth, z) for x, z in ring]
    f = [tuple(range(k)), tuple(range(2 * k - 1, k - 1, -1))] + [(i, i + k, (i + 1) % k + k, (i + 1) % k) for i in range(k)]
    return mesh(name, v, f, m)


def lathe(name, profile, m, at, n=72):
    v = [(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n), z) for r, z in profile for i in range(n)]
    f = [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(len(profile) - 1) for i in range(n)]
    o = mesh(name, v, f, m)
    o.location = at
    return o


def tube(name, points, r, m, closed=False):
    c = bpy.data.curves.new(name, "CURVE")
    c.dimensions, c.bevel_depth, c.bevel_resolution, c.resolution_u = "3D", r, 6, 16
    s = c.splines.new("BEZIER")
    s.bezier_points.add(len(points) - 1)
    for p, q in zip(s.bezier_points, points):
        p.co, p.handle_left_type, p.handle_right_type = q, "AUTO", "AUTO"
    s.use_cyclic_u = closed
    return keep(bpy.data.objects.new(name, c), m, smooth=False)


class Mat:
    """A material and shorthand for its nodes."""

    def __init__(s, name, color=(0.5, 0.5, 0.5), rough=0.5, metal=0.0, **more):
        s.m = bpy.data.materials.new(name)
        s.m.use_nodes = True
        s.t = s.m.node_tree
        s.b = s.t.nodes["Principled BSDF"]
        s.set(Base_Color=(*color, 1), Roughness=rough, Metallic=metal, **more)

    def set(s, **values):
        for k, v in values.items():
            s.b.inputs[k.replace("_", " ")].default_value = v
        return s

    def node(s, kind, **values):
        n = s.t.nodes.new(kind)
        for k, v in values.items():
            if hasattr(n, k):
                setattr(n, k, v)
            else:
                n.inputs[k.replace("_", " ")].default_value = v
        return n

    def link(s, a, b):
        s.t.links.new(a, b)

    def noise(s, scale, detail=4.0, stretch=(1, 1, 1), rough=0.55):
        at = s.node("ShaderNodeTexCoord")
        to = s.node("ShaderNodeMapping", Scale=stretch)
        n = s.node("ShaderNodeTexNoise", Scale=scale, Detail=detail, Roughness=rough)
        s.link(at.outputs["Object"], to.inputs["Vector"])
        s.link(to.outputs[0], n.inputs["Vector"])
        return n.outputs[0]

    def ramp(s, source, *stops):
        r = s.node("ShaderNodeValToRGB")
        while len(r.color_ramp.elements) < len(stops):
            r.color_ramp.elements.new(0.5)
        for e, (at, c) in zip(r.color_ramp.elements, stops):
            e.position, e.color = at, (*c, 1) if len(c) == 3 else c
        s.link(source, r.inputs[0])
        return r.outputs[0]

    def bump(s, source, strength, distance=0.002):
        n = s.node("ShaderNodeBump", Strength=strength, Distance=distance)
        s.link(source, n.inputs["Height"])
        s.link(n.outputs[0], s.b.inputs["Normal"])
        return s

    def uneven(s, scale, lo, hi):
        s.link(s.ramp(s.noise(scale), (0.35, (lo,) * 3), (0.65, (hi,) * 3)), s.b.inputs["Roughness"])
        return s


def wood(name, dark, light, scale=9.0, rough=(0.32, 0.5), along="x"):
    w = Mat(name)
    grain = w.noise(scale, 8.0, (0.09, 1, 1) if along == "x" else (1, 0.09, 1), 0.62)
    w.link(w.ramp(grain, (0.32, dark), (0.5, tuple((a + b) / 2 for a, b in zip(dark, light))), (0.68, light)), w.b.inputs["Base Color"])
    w.uneven(scale * 2, *rough)
    w.bump(grain, 0.12, 0.001)
    return w.m


def cloth(name, color, weave=900.0, sheen=0.25):
    c = Mat(name, color, 0.92, Sheen_Weight=sheen, Sheen_Roughness=0.4)
    soft = c.noise(5.0, 3.0)
    dim = tuple(v * 0.86 for v in color)
    c.link(c.ramp(soft, (0.3, dim), (0.7, color)), c.b.inputs["Base Color"])
    c.bump(c.noise(weave, 2.0), 0.25, 0.0006)
    return c.m


# ── Things ───────────────────────────────────────────────────────────────────

def shell(m):
    wall = Mat("wall", (0.46, 0.45, 0.43), 0.9)
    wall.bump(wall.noise(60, 5.0), 0.16, 0.0015)
    mesh("wall", [(-5, 0, 0), (6, 0, 0), (6, 0, 3), (-5, 0, 3)], [(0, 1, 2, 3)], wall.m, smooth=False)
    mesh("side", [(3.1, 0, 0), (3.1, -7, 0), (3.1, -7, 3), (3.1, 0, 3)], [(0, 1, 2, 3)], wall.m, smooth=False)
    box("skirting", (11, 0.016, 0.10), (0.5, -0.008, 0.05), m["white"], 0.004)
    oak = wood("oak", (0.055, 0.026, 0.012), (0.16, 0.085, 0.042), 5.0, (0.34, 0.52), "y")
    rng = random.Random(4)
    for i in range(46):
        x = -3.0 + i * 0.14
        y = -rng.random() * 1.6
        while y > -7.0:
            long = 1.3 + rng.random() * 0.8
            plank = box("plank", (0.138, long - 0.002, 0.02), (x, y - long / 2 + 1.6, -0.01), oak, 0.0012, steps=2)
            plank.data.transform(Matrix.Translation((rng.random() * 40, rng.random() * 40, 0)))
            plank.location.x -= plank.data.vertices[0].co.x + 0.069
            plank.location.y -= plank.data.vertices[0].co.y + (long - 0.002) / 2
            y -= long
    rug = box("rug", (2.3, 1.5, 0.014), (0.35, -1.95, 0.007), cloth("rug", (0.23, 0.20, 0.18), 260, 0.4), 0.006)
    rug.rotation_euler.z = 0.03


def desk(m):
    walnut = wood("walnut", (0.050, 0.020, 0.009), (0.19, 0.088, 0.040), 7.0, (0.25, 0.42))
    box("top", (1.84, 0.76, 0.034), (-0.10, -0.42, 0.723), walnut, 0.005)
    for x in (-0.94, 0.74):
        for y in (-0.12, -0.74):
            box("leg", (0.035, 0.035, 0.706), (x, y, 0.353), m["black"], 0.003)
        box("rail", (0.03, 0.62, 0.03), (x, -0.43, 0.68), m["black"], 0.003)
    box("drawer", (0.42, 0.60, 0.13), (0.48, -0.44, 0.64), walnut, 0.004)
    box("pull", (0.12, 0.012, 0.012), (0.48, -0.747, 0.645), m["steel"], 0.003)
    box("mat", (0.86, 0.33, 0.003), (-0.10, -0.60, 0.7415), cloth("felt", (0.035, 0.036, 0.040), 700), 0.001)


def monitor(m):
    x, y, z = path.SCREEN
    w, h = path.SCREEN_W, path.SCREEN_H
    back = slab("case", w + 0.018, h + 0.018, 0.012, 0.022, m["steel"])
    back.location = (x, y + 0.0035, z)
    modify(back, "BEVEL", width=0.003, segments=3)
    glass = slab("glass", w + 0.016, h + 0.016, 0.011, 0.002, Mat("glass", (0.002, 0.002, 0.0022), 0.07, Specular_IOR_Level=0.22).m)
    glass.location = (x, y + 0.0015, z)
    box("neck", (0.10, 0.012, 0.34), (x, y + 0.055, z - 0.17), m["steel"], 0.004)
    box("foot", (0.24, 0.19, 0.008), (x, y + 0.03, 0.744), m["steel"], 0.0035)

    glow = Mat("glow")
    glow.t.nodes.remove(glow.b)
    out = glow.t.nodes["Material Output"]
    light, dark = (glow.node("ShaderNodeTexImage", image=bpy.data.images.load(os.path.join(HERE, "..", "pictures", n))) for n in ("glow-light.png", "glow-dark.png"))
    turn = glow.node("ShaderNodeMix", data_type="RGBA")
    turn.name = "turn"
    shine = glow.node("ShaderNodeEmission")
    shine.name = "shine"
    clear = glow.node("ShaderNodeBsdfTransparent")
    side = glow.node("ShaderNodeNewGeometry")
    pick = glow.node("ShaderNodeMixShader")
    glow.link(light.outputs[0], turn.inputs[6])
    glow.link(dark.outputs[0], turn.inputs[7])
    glow.link(turn.outputs[2], shine.inputs["Color"])
    glow.link(side.outputs["Backfacing"], pick.inputs[0])
    glow.link(shine.outputs[0], pick.inputs[1])
    glow.link(clear.outputs[0], pick.inputs[2])
    glow.link(pick.outputs[0], out.inputs["Surface"])
    a, b = w / 2, h / 2
    me = bpy.data.meshes.new("picture")
    me.from_pydata([(x - a, y, z - b), (x + a, y, z - b), (x + a, y, z + b), (x - a, y, z + b)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new()
    for loop, c in zip(uv.data, ((0, 0), (1, 0), (1, 1), (0, 1))):
        loop.uv = c
    o = keep(bpy.data.objects.new("picture", me), glow.m, smooth=False)
    o.visible_camera = False
    return glow.t.nodes


def keyboard(m):
    box("keys", (0.30, 0.112, 0.010), (-0.11, -0.615, 0.749), m["steel"], 0.004)
    cap = m["cream"]
    rows = [[1.0] * 13 + [1.5], [1.5] + [1.0] * 12 + [1.0], [1.8] + [1.0] * 11 + [1.7], [2.3] + [1.0] * 10 + [2.2], [1.2, 1.2, 1.2, 5.6, 1.2, 1.2, 1.4, 1.5]]
    for j, row in enumerate(rows):
        unit = 0.288 / sum(row)
        x = -0.11 - 0.144
        for i, w in enumerate(row):
            red = j == 0 and i == 0
            box("cap", (w * unit - 0.0025, 0.0172, 0.007), (x + w * unit / 2, -0.572 - j * 0.0203, 0.757), m["red"] if red else cap, 0.0022, steps=3)
            x += w * unit
    ball = bpy.data.meshes.new("mouse")
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=32, radius=1)
    for v in bm.verts:
        s = lambda c, p: math.copysign(abs(c) ** p, c)
        v.co = (s(v.co.x, 0.8) * 0.029, s(v.co.y, 0.85) * 0.054, max(0.0, s(v.co.z, 0.8)) * 0.030)
    bm.to_mesh(ball)
    o = keep(bpy.data.objects.new("mouse", ball), m["cream"])
    o.location, o.rotation_euler.z = (0.175, -0.605, 0.743), -0.12


def lamp(m):
    x, y = -0.76, -0.30
    lathe("base", [(0, 0), (0.078, 0), (0.082, 0.004), (0.080, 0.014), (0.03, 0.019), (0.0, 0.019)], m["red"], (x, y, 0.74))
    tube("arm", [(x, y, 0.755), (x - 0.02, y, 1.00), (x + 0.02, y - 0.01, 1.16), (x + 0.12, y - 0.03, 1.215)], 0.0062, m["brass"])
    shade = lathe("shade", [(0.012, 0.075), (0.030, 0.072), (0.052, 0.045), (0.080, 0.0), (0.0795, -0.0005), (0.050, 0.043), (0.028, 0.068)], m["red"], (0, 0, 0))
    shade.matrix_world = Matrix.Translation((x + 0.14, y - 0.035, 1.150)) @ Matrix.Rotation(0.16, 4, "Y") @ Matrix.Rotation(-0.10, 4, "X")
    bulb = Mat("bulb", (0.9, 0.85, 0.75), 0.3, Emission_Color=(1, 0.60, 0.27, 1), Emission_Strength=0.0)
    b = lathe("bulb", [(0, -0.024), (0.013, -0.021), (0.022, -0.009), (0.024, 0.002), (0.019, 0.017), (0.011, 0.032), (0.011, 0.05)], bulb.m, (0, 0, 0))
    b.matrix_world = shade.matrix_world @ Matrix.Translation((0, 0, 0.016))
    d = bpy.data.lights.new("lamp", "SPOT")
    d.color, d.spot_size, d.spot_blend, d.shadow_soft_size = (1.0, 0.62, 0.30), math.radians(150), 0.6, 0.022
    s = bpy.data.objects.new("lamp", d)
    bpy.context.scene.collection.objects.link(s)
    s.matrix_world = shade.matrix_world @ Matrix.Translation((0, 0, -0.010))
    tube("cord", [(x, y + 0.08, 0.744), (x - 0.03, y + 0.18, 0.744), (x + 0.05, y + 0.27, 0.742), (x + 0.06, -0.012, 0.60), (x + 0.02, -0.012, 0.2)], 0.0025, m["black"])
    return d, bulb.b


def mug(at, m, turn, coffee):
    p = [(0, 0.004), (0.033, 0.004), (0.037, 0.0), (0.040, 0.004), (0.0415, 0.02), (0.0415, 0.090), (0.0400, 0.0925), (0.0382, 0.090), (0.0380, 0.02), (0.034, 0.010), (0, 0.009)]
    body = lathe("mug", p, m, (0, 0, 0))
    grip = tube("grip", [(0.039, 0, 0.075), (0.060, 0, 0.072), (0.068, 0, 0.048), (0.058, 0, 0.026), (0.0395, 0, 0.020)], 0.0052, m)
    drink = lathe("coffee", [(0, 0), (0.0379, 0)], coffee, (0, 0, 0.074 if coffee.name == "coffee" else 0.014))
    base = bpy.data.objects.new("mug base", None)
    bpy.context.scene.collection.objects.link(base)
    for o in (body, grip, drink):
        o.parent = base
    base.matrix_world = Matrix.Translation(at) @ Matrix.Rotation(turn, 4, "Z")
    return [body, grip, drink]


def mugs(m):
    coffee = Mat("coffee", (0.018, 0.007, 0.003), 0.08).m
    dregs = Mat("dregs", (0.03, 0.012, 0.006), 0.4).m
    first = mug((0.34, -0.50, 0.741), m["cream"], -0.6, coffee)
    more = [
        mug((0.45, -0.38, 0.741), m["red"], 0.5, dregs),
        mug((0.31, -0.33, 0.741), m["blue"], 2.4, dregs),
        mug((0.545, -0.52, 0.741), m["cream"], -0.2, coffee),
        mug((0.45, -0.38, 0.8335), m["cream"], 2.9, dregs),
    ]
    return first, more


def books(m):
    rng = random.Random(11)
    inks = [(0.42, 0.40, 0.36), (0.10, 0.16, 0.20), RED, (0.50, 0.33, 0.12), (0.06, 0.06, 0.07), (0.20, 0.26, 0.19), (0.55, 0.52, 0.47)]
    covers = [cloth("cover", c, 500, 0.05) for c in inks]
    shelf = wood("shelf", (0.050, 0.020, 0.009), (0.19, 0.088, 0.040), 7.0)
    box("shelf", (1.06, 0.20, 0.026), (-0.50, -0.10, 1.52), shelf, 0.003)
    x = -0.98
    while x < -0.44:
        w, h, d = 0.018 + rng.random() * 0.026, 0.17 + rng.random() * 0.07, 0.12 + rng.random() * 0.03
        o = box("book", (w, d, h), (x + w / 2, -0.03 - d / 2, 1.533 + h / 2), rng.choice(covers), 0.0025)
        x += w + 0.0015
    o = box("leaning", (0.026, 0.13, 0.20), (-0.405, -0.10, 1.631), covers[3], 0.0025)
    o.rotation_euler.y = -0.20
    for i, (w, c) in enumerate(((0.21, 4), (0.195, 6), (0.18, 2))):
        box("pile", (w, 0.145, 0.026), (-0.56 + 0.004 * i, -0.60, 0.755 + 0.0265 * i), covers[c], 0.003, 0.10 - 0.13 * i)
    pot = lathe("small pot", [(0, 0), (0.042, 0), (0.052, 0.075), (0.049, 0.076), (0.045, 0.066), (0, 0.064)], m["cream"], (-0.14, -0.10, 1.533))
    leaf = Mat("ivy", (0.045, 0.115, 0.030), 0.42, Subsurface_Weight=0.1).m
    for i in range(26):
        a, r = rng.random() * 6.28, rng.random()
        hang = rng.random() < 0.55
        p = Vector((-0.14 + math.cos(a) * 0.03, -0.10 + math.sin(a) * 0.03, 1.60))
        q = p + (Vector((math.cos(a) * 0.06, -0.05 - 0.03 * r, -0.10 - 0.18 * r)) if hang else Vector((math.cos(a) * 0.07, math.sin(a) * 0.06, 0.02 + 0.06 * r)))
        blade(p, q, 0.030 + 0.012 * r, leaf, 0.35 if hang else 0.2, rng)


def blade(p, q, wide, m, bend, rng, n=10):
    """A leaf from `p` to `q`, folded along its middle and bent."""
    along = q - p
    side = along.cross(Vector((rng.random() - 0.5, -1, 0.3 * rng.random()))).normalized()
    up = side.cross(along).normalized()
    v, f = [], []
    for i in range(n + 1):
        u = i / n
        mid = p + along * u + up * (math.sin(u * math.pi) * along.length * bend)
        w = wide * math.sin(math.pi * min(1, u * 1.02 + 0.02) ** 0.75) * 0.5
        v += [mid - side * w + up * w * 0.35, mid, mid + side * w + up * w * 0.35]
        if i:
            k = 3 * i
            f += [(k - 3, k - 2, k + 1, k), (k - 2, k - 1, k + 2, k + 1)]
    return modify(modify(mesh("leaf", v, f, m), "SUBSURF", levels=1, render_levels=2), "SOLIDIFY", thickness=0.0008)


def plant(m):
    x, y = 0.985, -0.30
    lathe("pot", [(0, 0), (0.105, 0), (0.125, 0.02), (0.140, 0.23), (0.136, 0.236), (0.128, 0.225), (0.126, 0.20), (0, 0.195)], m["clay"], (x, y, 0))
    lathe("earth", [(0, 0.004), (0.126, 0)], Mat("earth", (0.012, 0.008, 0.005), 0.95).m, (x, y, 0.20))
    rng = random.Random(7)
    leaf = Mat("leaf", rough=0.36)
    band = leaf.noise(26, 3.0, (1, 1, 2.6))
    leaf.link(leaf.ramp(band, (0.36, (0.010, 0.040, 0.016)), (0.62, (0.060, 0.150, 0.050))), leaf.b.inputs["Base Color"])
    for i in range(17):
        a = i * 2.4 + rng.random() * 0.4
        r = 0.02 + 0.055 * rng.random()
        h = 0.40 + 0.36 * rng.random()
        lean = 0.05 + 0.13 * rng.random()
        p = Vector((x + r * math.cos(a), y + r * math.sin(a), 0.19))
        q = p + Vector((math.cos(a) * lean, math.sin(a) * lean * 0.7, h))
        v, f, turn = [], [], rng.random() * 3.1
        for k in range(15):
            u = k / 14
            c = p.lerp(q, u) + Vector((math.cos(a), math.sin(a), 0)) * (u * u * lean * 0.5)
            w = 0.030 * (1 - 0.35 * abs(u - 0.4)) * (1 - max(0, u - 0.72) / 0.29) ** 0.7 + 0.0008
            t = turn + u * 0.9
            s, g = Vector((math.cos(t), math.sin(t), 0)), Vector((-math.sin(t), math.cos(t), 0))
            v += [c - s * w + g * w * 0.4, c, c + s * w + g * w * 0.4]
            if k:
                j = 3 * k
                f += [(j - 3, j - 2, j + 1, j), (j - 2, j - 1, j + 2, j + 1)]
        modify(modify(mesh("blade", v, f, leaf.m), "SOLIDIFY", thickness=0.0022), "SUBSURF", levels=1, render_levels=2)


def clock(m):
    x, z = 0.56, 1.63
    face = lathe("face", [(0, 0), (0.128, 0)], Mat("face", (0.62, 0.60, 0.55), 0.6).m, (0, 0, 0))
    face.matrix_world = Matrix.Translation((x, -0.030, z)) @ Matrix.Rotation(math.pi / 2, 4, "X")
    ring = lathe("rim", [(0.126, -0.03), (0.138, -0.03), (0.140, 0.0), (0.138, 0.012), (0.130, 0.013), (0.127, 0.0)], m["black"], (0, 0, 0))
    ring.matrix_world = face.matrix_world
    for i in range(12):
        a = math.pi / 6 * i
        long = 0.024 if i % 3 == 0 else 0.012
        o = box("mark", (0.005 if i % 3 == 0 else 0.003, 0.002, long), (0, 0, 0), m["black"], 0)
        o.matrix_world = Matrix.Translation((x, -0.0315, z)) @ Matrix.Rotation(a, 4, "Y") @ Matrix.Translation((0, 0, 0.116 - long / 2))
    hands = []
    for long, wide, y, ink in ((0.068, 0.0085, -0.034, "black"), (0.102, 0.0055, -0.037, "black")):
        o = box("hand", (wide, 0.002, long), (0, 0, 0), m[ink], 0.0006)
        o.data.transform(Matrix.Translation((0, 0, long / 2 - 0.014)))
        o.location = (x, y, z)
        hands.append(o)
    pin = lathe("pin", [(0, 0.012), (0.006, 0.011), (0.007, 0)], m["red"], (0, 0, 0))
    pin.matrix_world = face.matrix_world
    return hands


def settle(o, frames, **cloth_values):
    """Let a mesh fall as cloth and keep how it lies."""
    c = o.modifiers.new("cloth", "CLOTH")
    for k, v in cloth_values.items():
        target = c.collision_settings if k.startswith("c_") else c.settings
        setattr(target, k[2:] if k.startswith("c_") else k, v)
    c.point_cache.frame_start, c.point_cache.frame_end = 1, frames
    sc = bpy.context.scene
    for f in range(1, frames + 1):
        sc.frame_set(f)
    me = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    o.modifiers.clear()
    o.data = me
    return o


def bed(m, cache):
    x0, x1, y0, y1 = 1.30, 2.75, -2.10, -0.06
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    linen = cloth("linen", (0.62, 0.60, 0.57), 800, 0.3)
    down = cloth("down", (0.66, 0.64, 0.61), 800, 0.3)
    throw = cloth("throw", (0.33, 0.012, 0.024), 420, 0.5)
    ash = wood("ash", (0.10, 0.050, 0.024), (0.27, 0.155, 0.080), 7.0)
    box("headboard", (x1 - x0 + 0.10, 0.045, 0.62), (cx, -0.030, 0.66), ash, 0.012)
    box("frame", (x1 - x0 + 0.06, y1 - y0 + 0.02, 0.16), (cx, cy, 0.24), ash, 0.01)
    for x in (x0 + 0.06, x1 - 0.06):
        box("bed leg", (0.05, 0.05, 0.17), (x, y0 + 0.08, 0.085), ash, 0.006)
    mattress = box("mattress", (x1 - x0, y1 - y0, 0.22), (cx, cy, 0.42), linen, 0.05, steps=6)

    stored = np.load(cache) if os.path.exists(cache) else {}
    parts = {}

    def soft(name, make, frames, mats, **values):
        if name + "_v" in stored:
            o = mesh(name, stored[name + "_v"], [f[f >= 0] for f in stored[name + "_f"]], mats)
        else:
            o = settle(make(), frames, **values)
            o.data.transform(o.matrix_world)
            o.matrix_world = Matrix()
        me = o.data
        parts[name + "_v"] = np.array([v.co for v in me.vertices], dtype=np.float32)
        parts[name + "_f"] = np.array([list(p.vertices) + [-1] * (4 - len(p.vertices)) for p in me.polygons], dtype=np.int32)
        me.shade_smooth()
        return o

    def pillow(at, turn, tilt, w=0.66, h=0.42, seed=0):
        def make():
            nx, ny = 44, 30
            v, f = [], []
            for s in (1, -1):
                for j in range(ny + 1):
                    for i in range(nx + 1):
                        u, k = i / nx * 2 - 1, j / ny * 2 - 1
                        edge = i in (0, nx) or j in (0, ny)
                        z = 0 if edge else s * 0.012 * (1 + 0.4 * noise.noise((u * 3, k * 3, seed + s)))
                        v.append((u * w / 2, k * h / 2, z))
                n0 = 0 if s == 1 else (nx + 1) * (ny + 1)
                for j in range(ny):
                    for i in range(nx):
                        a = n0 + j * (nx + 1) + i
                        q = (a, a + 1, a + nx + 2, a + nx + 1)
                        f.append(q if s == 1 else q[::-1])
            o = mesh("pillow", v, f, linen)
            bm = bmesh.new()
            bm.from_mesh(o.data)
            bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
            bm.to_mesh(o.data)
            bm.free()
            o.matrix_world = Matrix.Translation(at) @ Matrix.Rotation(turn, 4, "Z") @ Matrix.Rotation(tilt, 4, "X")
            return o
        return make

    grip = [mattress, bpy.data.objects["headboard"], bpy.data.objects["frame"]]
    for o in grip:
        modify(o, "COLLISION")
        o.collision.thickness_outer = 0.006
        o.collision.cloth_friction = 12
    puff = dict(quality=8, mass=0.25, tension_stiffness=18, compression_stiffness=18, shear_stiffness=6, bending_stiffness=0.4,
                use_pressure=True, uniform_pressure_force=5.5, air_damping=2.0, c_distance_min=0.004, c_collision_quality=3)
    for i, x in enumerate((cx - 0.355, cx + 0.355)):
        p = soft(f"pillow{i}", pillow((x, y1 - 0.27, 0.70), 0.05 - 0.13 * i, 0.42, seed=i * 9), 70, linen, **puff)
        modify(p, "SUBSURF", levels=1, render_levels=1)
        modify(p, "COLLISION")

    def sheet(w, d, at, n, seed, wave):
        def make():
            nx, ny = n, round(n * d / w)
            v = [((i / nx - 0.5) * w, (j / ny - 0.5) * d, wave * noise.noise((i / nx * 5, j / ny * 5, seed))) for j in range(ny + 1) for i in range(nx + 1)]
            f = [(j * (nx + 1) + i, j * (nx + 1) + i + 1, (j + 1) * (nx + 1) + i + 1, (j + 1) * (nx + 1) + i) for j in range(ny) for i in range(nx)]
            o = mesh("sheet", v, f, down)
            o.location = at
            return o
        return make

    fall = dict(quality=7, tension_stiffness=12, compression_stiffness=12, shear_stiffness=5, bending_stiffness=2.5, air_damping=1.0, c_distance_min=0.008, c_collision_quality=3)
    d = soft("duvet", sheet(2.12, 1.66, (cx, y0 + 0.74, 0.68), 120, 3, 0.16), 90, down, mass=0.5, **fall)
    modify(d, "SOLIDIFY", thickness=0.035, offset=1.0)
    modify(d, "SUBSURF", levels=1, render_levels=2)
    if "throw_v" not in stored:
        modify(d, "COLLISION")
        d.collision.thickness_outer = 0.006
        d.collision.cloth_friction = 12
    t = soft("throw", sheet(2.06, 0.62, (cx + 0.03, y0 + 0.62, 0.80), 120, 8, 0.06), 80, throw, mass=0.35, **fall)
    modify(t, "SOLIDIFY", thickness=0.007, offset=1.0)
    modify(t, "SUBSURF", levels=1, render_levels=1)
    if not stored:
        os.makedirs(os.path.dirname(cache), exist_ok=True)
        np.savez_compressed(cache, **parts)


# ── Light through a window behind the camera ─────────────────────────────────

def stencil(name, alpha, wide, tall):
    """A screen parallel to the back wall that lets the sun through where `alpha` is 1."""
    h, w = alpha.shape
    img = bpy.data.images.new(name, w, h, alpha=False, float_buffer=False, is_data=True)
    px = np.ones((h, w, 4), np.float32)
    px[..., :3] = alpha[::-1, :, None]
    img.pixels.foreach_set(px.ravel())
    img.pack()
    m = Mat(name, (0, 0, 0), 1.0)
    tex = m.node("ShaderNodeTexImage", image=img, extension="CLIP")
    clear, pick = m.node("ShaderNodeBsdfTransparent"), m.node("ShaderNodeMixShader")
    m.link(tex.outputs[0], pick.inputs[0])
    m.link(m.b.outputs[0], pick.inputs[1])
    m.link(clear.outputs[0], pick.inputs[2])
    m.link(pick.outputs[0], m.t.nodes["Material Output"].inputs["Surface"])
    me = bpy.data.meshes.new(name)
    s = 9.0
    me.from_pydata([(-s, 0, -s), (s, 0, -s), (s, 0, s), (-s, 0, s)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new()
    for loop, (a, b) in zip(uv.data, ((-1, -1), (1, -1), (1, 1), (-1, 1))):
        loop.uv = (0.5 + a * s / wide, 0.5 + b * s / tall)
    o = keep(bpy.data.objects.new(name, me), m.m, smooth=False)
    o.visible_camera = o.visible_glossy = o.visible_diffuse = False
    return o


def blinds(n=1600):
    a = np.zeros((n, n), np.float32)
    y, x = np.mgrid[0:n, 0:n] / n
    a[(np.mod(y * 19, 1.0) < 0.56) & (x > 0.03) & (x < 0.97) & (y > 0.02) & (y < 0.98)] = 1
    a[abs(x - 0.5) < 0.022] = 0
    a[abs(y - 0.5) < 0.014] = 0
    return a


def letters(text, font, h):
    """A line of text as a picture `h` pixels high."""
    c = bpy.data.curves.new("name", "FONT")
    c.body, c.size = text, 1.0
    c.font = bpy.data.fonts.load(os.path.join(HERE, "..", "..", font))
    o = bpy.data.objects.new("name", c)
    bpy.context.scene.collection.objects.link(o)
    bpy.context.view_layer.update()
    me = o.to_mesh()
    pts = np.array([v.co[:2] for v in me.vertices])
    tris = []
    me.calc_loop_triangles()
    for t in me.loop_triangles:
        tris.append([pts[i] for i in t.vertices])
    lo, hi = pts.min(0), pts.max(0)
    pad = 0.06
    size = hi - lo + 2 * pad
    k = h / size[1]
    w = round(size[0] * k)
    out = np.zeros((h, w), np.float32)
    yy, xx = np.mgrid[0:h, 0:w] + 0.5
    for tri in tris:
        q = [((p[0] - lo[0] + pad) * k, (hi[1] + pad - p[1]) * k) for p in tri]
        ax, bx = max(0, int(min(p[0] for p in q))), min(w, int(max(p[0] for p in q)) + 2)
        ay, by = max(0, int(min(p[1] for p in q))), min(h, int(max(p[1] for p in q)) + 2)
        X, Y = xx[ay:by, ax:bx], yy[ay:by, ax:bx]
        e = [(q[(i + 1) % 3][0] - q[i][0]) * (Y - q[i][1]) - (q[(i + 1) % 3][1] - q[i][1]) * (X - q[i][0]) for i in range(3)]
        out[ay:by, ax:bx][((e[0] >= 0) & (e[1] >= 0) & (e[2] >= 0)) | ((e[0] <= 0) & (e[1] <= 0) & (e[2] <= 0))] = 1
    bpy.data.objects.remove(o)
    return out


def morning(k=500):
    """The name, what it is and where it lives, above a window with blinds: metres of the back wall, 2.3 wide and 1.7 high."""
    a = np.zeros((round(1.7 * k), round(2.3 * k)), np.float32)
    for text, font, top, tall in (("OVEL", "film/fonts/Inter-ExtraBold.ttf", 0.0, 0.52), ("UI framework for Blood", "fonts/Inter-Regular.ttf", 0.575, 0.096), ("og-response.github.io/ovel-site", "fonts/Inter-Regular.ttf", 0.715, 0.088)):
        line = letters(text, font, round(tall * k))
        x, y = (a.shape[1] - line.shape[1]) // 2, round(top * k)
        a[y:y + line.shape[0], x:x + line.shape[1]] = line
    y, x = np.mgrid[0:round(0.86 * k), 0:round(1.72 * k)] / k
    pane = (np.mod(y, 0.082) < 0.047) & (y > 0.082) & (abs(x - 0.86) > 0.018)
    a[-pane.shape[0]:, round(0.36 * k):round(0.36 * k) + pane.shape[1]] = pane
    return a


GOBO_Y = -4.6


class Room:
    def __init__(s, cache):
        sc = bpy.context.scene
        for o in list(bpy.data.objects):
            bpy.data.objects.remove(o)
        m = {
            "white": Mat("white", (0.62, 0.61, 0.59), 0.45).m,
            "black": Mat("black", (0.012, 0.012, 0.013), 0.42).uneven(30, 0.36, 0.5).m,
            "steel": Mat("steel", (0.55, 0.55, 0.56), 0.34, 1.0).uneven(60, 0.28, 0.4).m,
            "brass": Mat("brass", (0.72, 0.47, 0.20), 0.26, 1.0).m,
            "cream": Mat("cream", (0.60, 0.57, 0.51), 0.32, Coat_Weight=0.25, Coat_Roughness=0.12).m,
            "red": Mat("red", RED, 0.30, Coat_Weight=0.5, Coat_Roughness=0.10).m,
            "blue": Mat("blue", (0.045, 0.085, 0.13), 0.30, Coat_Weight=0.4, Coat_Roughness=0.12).m,
            "clay": Mat("clay", (0.30, 0.115, 0.060), 0.8).uneven(40, 0.7, 0.9).m,
        }
        shell(m)
        desk(m)
        s.glow = monitor(m)
        keyboard(m)
        s.lamp, s.bulb = lamp(m)
        s.first, s.more = mugs(m)
        books(m)
        plant(m)
        s.hands = clock(m)
        bed(m, cache)

        s.blinds = stencil("blinds", blinds(), 1.9, 1.75)
        s.name = stencil("name", morning(2000), 2.3, 1.7)
        d = bpy.data.lights.new("sun", "SUN")
        s.sun = bpy.data.objects.new("sun", d)
        sc.collection.objects.link(s.sun)
        s.fill = bpy.data.lights.new("fill", "AREA")
        s.fill.shape, s.fill.size, s.fill.size_y = "RECTANGLE", 3.5, 2.2
        f = bpy.data.objects.new("fill", s.fill)
        sc.collection.objects.link(f)
        f.location = (-3.4, -2.6, 1.9)
        f.rotation_euler = (Vector((0.8, -0.4, 0.8)) - f.location).to_track_quat("-Z", "Y").to_euler()

        sc.world = bpy.data.worlds.new("world")
        sc.world.use_nodes = True
        s.air = sc.world.node_tree.nodes["Background"]
        c = bpy.data.cameras.new("camera")
        c.lens, c.sensor_width, c.clip_start = path.LENS, path.SENSOR, 0.02
        c.dof.use_dof = True
        s.cam = bpy.data.objects.new("camera", c)
        sc.collection.objects.link(s.cam)
        sc.camera = s.cam

    def look(s, t, frame):
        pos, right, up, back = path.axes(t)
        s.cam.matrix_world = Matrix.Translation(pos) @ Matrix([right, up, back]).transposed().to_4x4()
        s.cam.data.dof.focus_distance = max(0.2, (Vector(pos) - Vector(path.SCREEN)).dot(Vector(back)))
        s.cam.data.dof.aperture_fstop = 5.6 if t < path.CUT_DARK else 7.1
        s.cam.rotation_mode = "QUATERNION"
        for k in ("location", "rotation_quaternion"):
            s.cam.keyframe_insert(k, frame=frame)
        s.cam.data.dof.keyframe_insert("focus_distance", frame=frame)

    def hour(s, t):
        """The time on the wall: just after eleven, then a night in two seconds, then twenty to seven."""
        late = path.bezier((t - path.NIGHT) / (path.DAWN - path.NIGHT), 0.35, 0.0, 0.6, 1.0)
        return 23.2 + 7.47 * late + t / 3600.0

    def tick(s, t, frame):
        h = s.hour(t)
        for o, a in zip(s.hands, (h / 12, h)):
            o.rotation_euler.y = 2 * math.pi * a
            o.keyframe_insert("rotation_euler", frame=frame)

    def light(s, t):
        """Everything that shines at `t`."""
        on = 1.0 - path.clamp01((t - path.LAMP_OFF) / 0.10) if t < path.CUT_DESK else 0.0
        s.lamp.energy = 95.0 * on
        s.lamp.color = path.mix((1.0, 0.30, 0.08), (1.0, 0.62, 0.30), on)
        s.bulb.inputs["Emission Strength"].default_value = 60.0 * on

        turn = path.clamp01((t - path.DARK) / 0.55)
        s.glow["turn"].inputs[0].default_value = turn
        s.glow["shine"].inputs["Strength"].default_value = path.lerp(16.0, 26.0, turn)

        dawn = 1.0 if t >= path.CUT_DESK else path.bezier((t - 10.4) / (12.1 - 10.4), 0.4, 0.0, 0.7, 1.0)
        night = path.bezier((t - path.NIGHT) / 1.6, 0.4, 0.0, 0.7, 1.0) if t < path.CUT_DESK else 1.0
        sky = path.mix((0.040, 0.066, 0.130), (0.25, 0.27, 0.40), dawn)
        s.air.inputs[0].default_value = (*sky, 1)
        s.air.inputs[1].default_value = path.lerp(0.9, 0.62 if t >= path.CUT_END else 0.5, dawn)
        s.fill.color = path.mix((0.30, 0.48, 1.0), (1.0, 0.66, 0.46), dawn)
        s.fill.energy = path.lerp(16.0, 46.0 if t >= path.CUT_END else 60.0, dawn)

        end = t >= path.CUT_END
        s.blinds.hide_render, s.name.hide_render = end, not end
        sun = s.sun.data
        if end:
            slide = 1.0 - path.bezier((t - path.CUT_END + 0.35) / 1.7, 0.1, 0.75, 0.3, 1.0)
            target, gobo = Vector((2.02 + 0.10 * slide, 0, 1.03 + 0.42 * slide)), s.name
            way = Vector((0.50, 1.0, -0.22 - 0.05 * slide))
            sun.color, sun.energy, sun.angle = (1.0, 0.47, 0.15), 13.0, math.radians(0.10)
        elif dawn > 0.0:
            target, gobo = Vector((path.lerp(2.5, 1.55, dawn), 0, path.lerp(2.05, 1.32, dawn))), s.blinds
            way = Vector((0.55, 1.0, -0.16))
            sun.color, sun.energy, sun.angle = path.mix((1.0, 0.22, 0.08), (1.0, 0.52, 0.24), dawn), 8.0 * dawn, math.radians(0.5)
        else:
            target, gobo = Vector((path.lerp(0.60, 2.4, night), 0, path.lerp(1.70, 1.25, night))), s.blinds
            way = Vector((0.55, 1.0, -0.34))
            sun.color, sun.energy, sun.angle = (0.36, 0.55, 1.0), path.lerp(1.5, 2.6, path.clamp01((t - path.LAMP_OFF) / 0.6)) * (1.0 - night * 0.96) * (1.0 - path.bezier((t - 9.9) / 0.5, 0.4, 0.0, 0.6, 1.0)), math.radians(0.6)
        s.sun.rotation_euler = way.to_track_quat("-Z", "Y").to_euler()
        gobo.location = target + way * (GOBO_Y / way.y)

    def show(s, t):
        for things, at in zip(s.more, path.MUGS):
            for o in things:
                o.hide_render = t < at


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    opt = lambda k, d: type(d)(args[args.index(k) + 1]) if k in args else d
    out, which = os.path.abspath(args[0]), args[1]
    os.makedirs(out, exist_ok=True)
    if which == "all":
        frames = list(path.frames())
    elif which in [n for n, _, _ in path.SHOTS]:
        frames = [f for n, a, b in path.SHOTS if n == which for f in range(round(a * path.FPS), round(b * path.FPS))]
    else:
        frames = [int(v) for v in which.split(",")]
    frames = frames[::opt("--step", 1)]

    sc = bpy.context.scene
    room = Room(opt("--cache", os.path.join(out, "cloth.npz")))
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "OPTIX"
    prefs.get_devices()
    for d in prefs.devices:
        d.use = d.type == "OPTIX"
    r = sc.render
    r.engine, r.fps = "CYCLES", path.FPS
    r.resolution_x, r.resolution_y, r.resolution_percentage = 1920, 1080, opt("--percent", 100)
    r.use_motion_blur, r.motion_blur_shutter, r.motion_blur_position = True, 0.5, "CENTER"
    r.use_persistent_data = True
    r.image_settings.file_format, r.image_settings.color_mode, r.image_settings.color_depth = "PNG", "RGB", "16"
    c = sc.cycles
    c.device, c.samples, c.use_adaptive_sampling, c.adaptive_threshold = "GPU", opt("--samples", 96), True, 0.015
    c.use_denoising, c.denoiser, c.denoising_use_gpu = True, "OPENIMAGEDENOISE", True
    c.max_bounces, c.diffuse_bounces, c.glossy_bounces, c.transparent_max_bounces = 8, 4, 4, 8
    c.sample_clamp_indirect, c.blur_glossy, c.caustics_reflective, c.caustics_refractive = 4.0, 0.6, False, False
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.view_settings.exposure = opt("--exposure", 0.0)

    keyed = set()
    for f in frames:
        file = os.path.join(out, f"{f:04d}.png")
        if os.path.exists(file):
            continue
        began = time.time()
        first, last = next((round(a * path.FPS), round(b * path.FPS) - 1) for _, a, b in path.SHOTS if a * path.FPS - 0.5 < f < b * path.FPS - 0.5)
        for k in (f - 1, f, f + 1):
            if k not in keyed:
                at = min(max(k, first), last)
                room.look(at / path.FPS, k)
                room.tick(at / path.FPS, k)
                if at == k:
                    keyed.add(k)
        t = f / path.FPS
        room.light(t)
        room.show(t)
        c.seed = f
        sc.frame_set(f)
        r.filepath = file
        bpy.ops.render.render(write_still=True)
        print(f"FRAME {f} {time.time() - began:.1f}s", flush=True)
        time.sleep(0.05)


main()
