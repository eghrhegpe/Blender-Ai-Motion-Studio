# -*- coding: utf-8 -*-
"""CPU Cycles contact-sheet renderer for the R2 CC0 VRoid GLB (headless, no GPU).

Why not ``lochara render``: its Blender Eevee render hung >180 s on this headless
VM (no GPU/EGL), while CPU Cycles rendered all four views in ~4 s.

  /home/user/bin/blender -b --factory-startup -P workbench/r-experiments/render_vroid_cc0.py -- \
      --glb <jk-cc0.glb> --out <contact-sheet.png>
"""
from __future__ import annotations

import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Vector


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    glb, out = None, "build/round3/r2-vroid-cc0/contact-sheet.png"
    i = 0
    while i < len(argv):
        if argv[i] == "--glb":
            glb = argv[i + 1]; i += 2
        elif argv[i] == "--out":
            out = argv[i + 1]; i += 2
        else:
            i += 1
    if not glb:
        raise SystemExit("--glb is required")
    return glb, out


def world_bounds(obj):
    deps = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(deps)
    me = ev.to_mesh()
    n = len(me.vertices)
    co = np.empty(n * 3, dtype=np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    m = np.array(ev.matrix_world)
    w = co @ m[:3, :3].T + m[:3, 3]
    ev.to_mesh_clear()
    return w.min(0), w.max(0)


def main():
    glb, out = args()
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    bpy.ops.wm.read_homefile(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=glb)
    bpy.context.view_layer.update()
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = 24
    sc.cycles.use_denoising = False
    sc.render.resolution_x, sc.render.resolution_y = 420, 640
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"

    world = bpy.data.worlds.new("W"); sc.world = world; world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.10, 0.12, 0.16, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.8

    meshes = {o.name: o for o in bpy.data.objects if o.type == "MESH"}
    body = meshes.get("Body") or next(iter(meshes.values()))
    face = meshes.get("Face") or body
    blo, bhi = world_bounds(body)
    flo, fhi = world_bounds(face)
    center = Vector(((blo + bhi) / 2).tolist())
    span = float((bhi - blo).max()) * 1.08
    face_center = Vector(((flo + fhi) / 2).tolist())
    face_span = float((fhi - flo).max()) * 1.9
    print("FRAMING body", blo.round(2), bhi.round(2), "face", flo.round(2), fhi.round(2))

    for name, loc, energy, size, color in [
        ("Key", (1.8, 2.6, 2.6), 350 * span * span, span, (1, 1, 1)),
        ("Fill", (-2.8, 1.2, 1.4), 140 * span * span, span, (0.72, 0.82, 1.0)),
        ("Rim", (-0.5, -2.6, 2.2), 280 * span * span, span, (1, 0.9, 0.8)),
    ]:
        ld = bpy.data.lights.new(name, "AREA"); ld.energy = energy; ld.size = size; ld.color = color
        o = bpy.data.objects.new(name, ld); sc.collection.objects.link(o)
        o.location = Vector(loc); o.rotation_euler = (center - o.location).to_track_quat("-Z", "Y").to_euler()

    camd = bpy.data.cameras.new("Cam"); cam = bpy.data.objects.new("Cam", camd)
    sc.collection.objects.link(cam); sc.camera = cam; camd.angle = math.radians(30)

    # glTF import of this VRoid asset faces +Y (front camera sits at +Y).
    shots = [
        ("front", (0, 1, 0.04), center, span),
        ("three_quarter", (0.62, 0.82, 0.08), center, span),
        ("back", (0, -1, 0.04), center, span),
        ("face", (0.15, 1, 0.03), face_center, face_span),
    ]
    frames = []
    t0 = time.perf_counter()
    for name, d, target, framing_span in shots:
        d = Vector(d).normalized()
        dist = framing_span / (2 * math.tan(math.radians(15))) * 1.05
        cam.location = target + d * dist
        cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
        path = os.path.join(os.path.dirname(out), name + ".png")
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)
        img = bpy.data.images.load(path); ww, hh = img.size
        px = np.empty(ww * hh * 4, dtype=np.float32); img.pixels.foreach_get(px)
        frames.append(px.reshape(hh, ww, 4)); os.remove(path)
        print("shot", name, "t", round(time.perf_counter() - t0, 2))

    sheet = np.concatenate(frames, axis=1)
    out_img = bpy.data.images.new("sheet", width=sheet.shape[1], height=sheet.shape[0])
    out_img.pixels.foreach_set(sheet.ravel())
    out_img.filepath_raw = out; out_img.file_format = "PNG"; out_img.save()
    print("WROTE", out, "total_s", round(time.perf_counter() - t0, 2))


if __name__ == "__main__":
    main()