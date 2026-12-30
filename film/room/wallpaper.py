"""The wallpaper of the monitor, by day and by night: folds of satin.

blender -b --factory-startup -P film/room/wallpaper.py -- OUT_DIR
"""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector


def folds(x, y):
    a = x * 0.82 + y * 0.55
    b = -x * 0.38 + y * 0.92
    warp = 0.55 * np.sin(1.1 * a + 0.6) + 0.30 * np.sin(2.3 * b + 1.7 * a)
    ridge = np.sin(1.75 * b + 1.5 * warp)
    fine = np.sin(3.4 * b + 2.4 * warp + 0.8 * a)
    return 0.62 * np.sign(ridge) * np.abs(ridge) ** 1.25 + 0.17 * fine + 0.18 * np.sin(0.7 * a - 0.5 * b)


def main():
    out = os.path.abspath(sys.argv[sys.argv.index("--") + 1])
    sc = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    nx, ny = 1100, 760
    X, Y = np.meshgrid(np.linspace(-7, 7, nx), np.linspace(-5, 5, ny))
    v = np.stack([X, Y, folds(X, Y)], -1).reshape(-1, 3)
    i = np.arange(nx * ny).reshape(ny, nx)
    f = np.stack([i[:-1, :-1], i[:-1, 1:], i[1:, 1:], i[1:, :-1]], -1).reshape(-1, 4)
    me = bpy.data.meshes.new("satin")
    me.from_pydata(v.tolist(), [], f.tolist())
    me.shade_smooth()
    o = bpy.data.objects.new("satin", me)
    sc.collection.objects.link(o)
    m = bpy.data.materials.new("satin")
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value, b.inputs["Sheen Weight"].default_value = 0.36, 0.5
    b.inputs["Anisotropic"].default_value = 0.5
    me.materials.append(m)

    lights = []
    for at, size, tint in (((-6, 3.5, 5), 4.0, (1, 0.86, 0.78)), ((6.5, -3, 3.2), 3.0, (1, 0.45, 0.42)), ((0, 7, 2.2), 6.0, (1, 0.72, 0.66))):
        d = bpy.data.lights.new("light", "AREA")
        d.size, d.color = size, tint
        l = bpy.data.objects.new("light", d)
        l.location = at
        l.rotation_euler = (-Vector(at)).to_track_quat("-Z", "Y").to_euler()
        sc.collection.objects.link(l)
        lights.append(d)
    c = bpy.data.cameras.new("camera")
    c.lens = 50
    cam = bpy.data.objects.new("camera", c)
    cam.location, cam.rotation_euler = (0.2, -4.6, 9.6), (math.radians(25), 0, 0)
    sc.collection.objects.link(cam)
    sc.camera = cam
    sc.world = bpy.data.worlds.new("world")
    sc.world.use_nodes = True
    air = sc.world.node_tree.nodes["Background"]

    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "OPTIX"
    prefs.get_devices()
    for d in prefs.devices:
        d.use = d.type == "OPTIX"
    r = sc.render
    r.engine, r.resolution_x, r.resolution_y = "CYCLES", 3840, 2160
    r.image_settings.color_mode = "RGB"
    sc.cycles.device, sc.cycles.samples, sc.cycles.use_denoising = "GPU", 128, True
    sc.view_settings.view_transform, sc.view_settings.look = "AgX", "AgX - Medium High Contrast"
    for name, ink, power, sky in (
        ("wall-light", (0.86, 0.36, 0.30), (900, 420, 520), (1.0, 0.80, 0.76, 0.55)),
        ("wall-dark", (0.20, 0.010, 0.020), (330, 260, 90), (0.10, 0.02, 0.04, 0.10)),
    ):
        b.inputs["Base Color"].default_value = (*ink, 1)
        for d, w in zip(lights, power):
            d.energy = w
        air.inputs[0].default_value, air.inputs[1].default_value = (*sky[:3], 1), sky[3]
        r.filepath = os.path.join(out, name + ".png")
        bpy.ops.render.render(write_still=True)


main()
