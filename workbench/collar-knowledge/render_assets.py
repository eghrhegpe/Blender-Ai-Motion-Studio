# -*- coding: utf-8 -*-
"""EEVEE render suite for L7 collar assets, human route and negative controls.

Camera framing is driven by the *collar* bounding box while the character stays
visible, so every shot is a neck/shoulder close-up that shows real fit.

Run:
  /home/user/bin/blender -b -P workbench/collar-knowledge/render_assets.py -- \
      --blend /home/user/motion-studio-sockboots/build/collar-knowledge/collar-knowledge-assets.blend \
      --out-dir /home/user/motion-studio-sockboots/build/collar-knowledge/renders
"""
from __future__ import annotations
import argparse, json, math, os, sys, time
from datetime import datetime, timezone

import bpy
import numpy as np
from mathutils import Vector

ALL_COLLS = ("MK_Collar_Assets", "MK_Collar_HumanRoute", "MK_Collar_NegativeControls")
ONLY = {"MK_Collar_Assets": ("Collar_Shirt",), "MK_Collar_HumanRoute": (),
        "MK_Collar_NegativeControls": ()}

SHOTS = [
    ("01_shirt_front", "MK_Collar_Assets", ("Collar_Shirt",), 4, 6, 2.05, 900, 900),
    ("02_shirt_front34", "MK_Collar_Assets", ("Collar_Shirt",), 34, 10, 2.05, 900, 900),
    ("03_shirt_side", "MK_Collar_Assets", ("Collar_Shirt",), 86, 6, 2.00, 900, 900),
    ("04_shirt_back34", "MK_Collar_Assets", ("Collar_Shirt",), 148, 14, 2.05, 900, 900),
    ("05_sailor_front34", "MK_Collar_Assets", ("Collar_Sailor",), 30, 8, 2.15, 900, 900),
    ("06_sailor_back34", "MK_Collar_Assets", ("Collar_Sailor",), 152, 16, 2.15, 900, 900),
    ("07_cuff_sleeve", "MK_Collar_Assets", ("Cuff_Sleeve",), 62, 12, 2.30, 900, 900),
    ("08_human_route", "MK_Collar_HumanRoute", (), 30, 8, 2.05, 900, 900),
    ("09_negatives", "MK_Collar_NegativeControls", (), 26, 26, 1.05, 1200, 700),
]
WIRE_SHOTS = [
    ("10_wire_shirt_front34", "MK_Collar_Assets", ("Collar_Shirt",), 40, 10, 1000, 900, 0.00022),
    ("11_wire_sailor_back34", "MK_Collar_Assets", ("Collar_Sailor",), 150, 16, 1000, 900, 0.00022),
]


def set_visibility(active_coll, only_names=()):
    for n in ALL_COLLS:
        c = bpy.data.collections.get(n)
        if c is None:
            continue
        on = (n == active_coll)
        c.hide_render = not on
        c.hide_viewport = not on
        if not on:
            continue
        for o in c.objects:
            o.hide_render = bool(only_names) and o.name not in only_names
    pc = bpy.data.collections.get("MK_Collar_Profiles")
    if pc is not None:
        pc.hide_render = True
        pc.hide_viewport = True


def bbox_of(colls, only_names=()):
    dg = bpy.context.evaluated_depsgraph_get()
    pts = []
    for n in colls:
        c = bpy.data.collections.get(n)
        if c is None:
            continue
        for o in c.objects:
            if o.type not in ("MESH", "CURVE") or o.hide_render:
                continue
            if only_names and o.name not in only_names:
                continue
            ev = o.evaluated_get(dg)
            me = ev.to_mesh()
            try:
                for v in me.vertices:
                    p = ev.matrix_world @ v.co
                    pts.append((p.x, p.y, p.z))
            finally:
                ev.to_mesh_clear()
    arr = np.asarray(pts)
    return arr.min(0), arr.max(0)


def setup_stage():
    scn = bpy.context.scene
    scn.render.engine = "BLENDER_EEVEE"
    scn.eevee.taa_render_samples = 24
    scn.eevee.use_raytracing = False
    scn.render.resolution_percentage = 100
    scn.render.image_settings.file_format = "PNG"
    try:
        scn.view_settings.view_transform = "Standard"
        scn.view_settings.look = "None"
    except Exception:
        pass
    w = bpy.data.worlds.new("MK_CollarWorld")
    scn.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.12, 0.14, 0.18, 1.0)
    bg.inputs[1].default_value = 0.65
    for name, energy, rot in (("MK_Key", 3.3, (52, 0, 28)), ("MK_Fill", 1.5, (60, 0, -120)),
                              ("MK_Rim", 2.3, (36, 0, 160))):
        sd = bpy.data.lights.new(name, "SUN")
        so = bpy.data.objects.new(name, sd)
        scn.collection.objects.link(so)
        sd.energy = energy
        sd.angle = math.radians(8.0)
        so.rotation_euler = tuple(math.radians(v) for v in rot)
    cd = bpy.data.cameras.new("MK_CollarCam")
    cam = bpy.data.objects.new("MK_CollarCam", cd)
    scn.collection.objects.link(cam)
    scn.camera = cam
    cd.type = "ORTHO"
    return cam, cd


def place_camera(cam, cd, mn, mx, az_deg, el_deg, margin, rx, ry):
    center = 0.5 * (mn + mx)
    diag = float(np.linalg.norm(mx - mn))
    az, el = math.radians(az_deg), math.radians(el_deg)
    d = np.array([math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)])
    cam.location = Vector(center + d * (diag * 2.6 + 0.08))
    look = Vector(center) - cam.location
    cam.rotation_euler = look.to_track_quat("-Z", "Y").to_euler()
    span = max(float(mx[0] - mn[0]), float(mx[1] - mn[1]), float(mx[2] - mn[2]))
    cd.ortho_scale = span * margin
    cd.clip_start = 0.001
    cd.clip_end = 100.0


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", default="/home/user/motion-studio-sockboots/build/collar-knowledge/"
                                        "collar-knowledge-assets.blend")
    ap.add_argument("--out-dir", default="/home/user/motion-studio-sockboots/build/collar-knowledge/renders")
    ap.add_argument("--only", default="")
    a = ap.parse_args(argv)
    bpy.ops.wm.open_mainfile(filepath=a.blend)
    scn = bpy.context.scene
    cam, cd = setup_stage()
    os.makedirs(a.out_dir, exist_ok=True)
    records = []
    only = [x.strip() for x in a.only.split(",") if x.strip()] or None

    def wanted(n):
        return only is None or any(n == p or n.startswith(p) for p in only)

    for name, coll, names, az, el, margin, rx, ry in SHOTS:
        if not wanted(name):
            continue
        set_visibility(coll, names)
        bpy.context.view_layer.update()
        mn, mx = bbox_of([coll], names)
        scn.render.resolution_x, scn.render.resolution_y = rx, ry
        place_camera(cam, cd, mn, mx, az, el, margin, rx, ry)
        path = os.path.join(a.out_dir, name + ".png")
        scn.render.filepath = path
        t0 = time.perf_counter()
        bpy.ops.render.render(write_still=True)
        records.append({"name": name, "file": os.path.basename(path), "collection": coll,
                        "objects": list(names), "az_deg": az, "el_deg": el, "res": [rx, ry],
                        "seconds": round(time.perf_counter() - t0, 2)})
        print("[render]", name, records[-1]["seconds"], "s", flush=True)

    wire_mat = bpy.data.materials.new("MK_CollarWire")
    wire_mat.use_nodes = True
    bs = wire_mat.node_tree.nodes.get("Principled BSDF")
    if bs:
        bs.inputs["Base Color"].default_value = (0.02, 0.85, 0.95, 1)
        bs.inputs["Emission Color"].default_value = (0.02, 0.85, 0.95, 1)
        bs.inputs["Emission Strength"].default_value = 1.6
    for name, coll, names, az, el, rx, ry, thick in WIRE_SHOTS:
        if not wanted(name):
            continue
        set_visibility(coll, names)
        tmp = bpy.data.collections.new("MK_CollarWireTemp")
        scn.collection.children.link(tmp)
        dg = bpy.context.evaluated_depsgraph_get()
        src_objs = [o for o in bpy.data.collections[coll].objects if o.name in names]
        for src in src_objs:
            ev = src.evaluated_get(dg)
            me = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=False, depsgraph=dg)
            dup = bpy.data.objects.new("wire_" + src.name, me)
            dup.matrix_world = src.matrix_world.copy()
            tmp.objects.link(dup)
            mod = dup.modifiers.new("Wire", "WIREFRAME")
            mod.thickness = thick
            mod.use_replace = True
            me.materials.clear()
            me.materials.append(wire_mat)
        for o in list(bpy.data.collections[coll].objects):
            o.hide_render = True
        bpy.context.view_layer.update()
        pts = [o.matrix_world @ Vector(c) for o in tmp.objects for c in o.bound_box]
        arr = np.asarray([[p.x, p.y, p.z] for p in pts])
        mn, mx = arr.min(0), arr.max(0)
        scn.render.resolution_x, scn.render.resolution_y = rx, ry
        place_camera(cam, cd, mn, mx, az, el, 1.10, rx, ry)
        path = os.path.join(a.out_dir, name + ".png")
        scn.render.filepath = path
        t0 = time.perf_counter()
        bpy.ops.render.render(write_still=True)
        records.append({"name": name, "file": os.path.basename(path), "collection": coll,
                        "wireframe": True, "az_deg": az, "el_deg": el, "res": [rx, ry],
                        "seconds": round(time.perf_counter() - t0, 2)})
        print("[render-wire]", name, records[-1]["seconds"], "s", flush=True)
        for o in list(tmp.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(tmp)
        for o in list(bpy.data.collections[coll].objects):
            o.hide_render = False

    set_visibility("MK_Collar_Assets", ("Collar_Shirt",))
    report_path = os.path.join(a.out_dir, "render_report.json")
    doc = {"schema": "collar-knowledge-renders/v1",
           "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "engine": "BLENDER_EEVEE", "taa_render_samples": 24,
           "shots": records, "total_seconds": round(sum(r["seconds"] for r in records), 2)}
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    print("MK_COLLAR_RENDER_OK", len(records), doc["total_seconds"], report_path, flush=True)


if __name__ == "__main__":
    main()