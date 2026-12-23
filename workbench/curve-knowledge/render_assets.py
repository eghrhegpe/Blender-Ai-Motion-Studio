# -*- coding: utf-8 -*-
"""EEVEE render suite for curve-knowledge assets, human route, GN route and negatives.

Run:
  /home/user/bin/blender -b -P workbench/curve-knowledge/render_assets.py -- \
      --blend /home/user/motion-studio-sockboots/build/curve-knowledge/curve-knowledge-assets.blend \
      --out-dir /home/user/motion-studio-sockboots/build/curve-knowledge/renders
"""
from __future__ import annotations
import argparse, json, math, os, sys, time
from datetime import datetime, timezone
import bpy
import numpy as np
from mathutils import Vector

ALL_COLLS = ("MK_Curve_RibbonStreamer", "MK_Curve_RibbonBowTail", "MK_Curve_RibbonScarfTail",
             "MK_Curve_HairLockS", "MK_Curve_HairLockBang", "MK_Curve_OrnamentHorn",
             "MK_Curve_GNCompare", "MK_Curve_HumanRoute", "MK_Curve_NegativeControls")

SHOTS = [
    ("01_ribbon_streamer_34", ("MK_Curve_RibbonStreamer",), 30, 16, 1.16, 900, 1120),
    ("02_ribbon_bowtail_34", ("MK_Curve_RibbonBowTail",), 30, 18, 1.20, 900, 1000),
    ("03_ribbon_scarf_34", ("MK_Curve_RibbonScarfTail",), 28, 18, 1.16, 950, 1120),
    ("04_hairlock_s_34", ("MK_Curve_HairLockS",), 32, 12, 1.18, 900, 1120),
    ("04b_hairlock_s_front", ("MK_Curve_HairLockS",), 0, 5, 1.18, 900, 1120),
    ("05_hairlock_bang_34", ("MK_Curve_HairLockBang",), 26, 14, 1.18, 900, 900),
    ("06_ornament_horn_34", ("MK_Curve_OrnamentHorn",), 26, 20, 1.18, 950, 850),
    ("07_compare_ribbon_proc_vs_human", ("MK_Curve_RibbonStreamer", "MK_Curve_HumanRoute"), 0, 10, 1.12, 1200, 900),
    ("08_compare_hairlock_proc_vs_human", ("MK_Curve_HairLockS", "MK_Curve_HumanRoute"), 0, 8, 1.12, 1200, 900),
    ("09_gn_vs_bevel_ribbon", ("MK_Curve_RibbonStreamer", "MK_Curve_GNCompare"), 0, 10, 1.12, 1200, 900),
    ("10_negative_controls", ("MK_Curve_NegativeControls",), 0, 26, 1.10, 1100, 850),
]
WIRE_SHOTS = [
    ("11_wire_ribbon_34", ("MK_Curve_RibbonStreamer",), 30, 14, 950, 1120, 0.00024),
    ("12_wire_hairlock_34", ("MK_Curve_HairLockS",), 30, 12, 950, 1120, 0.00024),
]


def set_collections(vis):
    for n in ALL_COLLS:
        c = bpy.data.collections.get(n)
        if c is not None:
            c.hide_render = n not in vis
            c.hide_viewport = n not in vis
    pc = bpy.data.collections.get("MK_Curve_Profiles")
    if pc is not None:
        pc.hide_render = True


def eval_bbox(objs):
    dg = bpy.context.evaluated_depsgraph_get()
    pts = []
    for o in objs:
        if o.type not in ("MESH", "CURVE") or o.hide_render:
            continue
        if o.users_collection and all(c.hide_render for c in o.users_collection):
            continue
        ev = o.evaluated_get(dg); me = ev.to_mesh()
        try:
            for v in me.vertices:
                p = ev.matrix_world @ v.co
                pts.append((p.x, p.y, p.z))
        finally:
            ev.to_mesh_clear()
    arr = np.asarray(pts)
    return arr.min(0), arr.max(0)


def bbox_of(colls):
    objs = []
    for n in colls:
        c = bpy.data.collections.get(n)
        if c:
            objs.extend(list(c.objects))
    return eval_bbox(objs)


def setup_stage():
    scn = bpy.context.scene
    scn.render.engine = "BLENDER_EEVEE"
    scn.eevee.taa_render_samples = 24
    scn.eevee.use_raytracing = False
    scn.eevee.use_shadows = True
    scn.render.resolution_percentage = 100
    scn.render.image_settings.file_format = "PNG"
    scn.render.film_transparent = False
    try:
        scn.view_settings.view_transform = "Standard"; scn.view_settings.look = "None"
    except Exception:
        pass
    w = bpy.data.worlds.new("MK_CurveWorld"); scn.world = w; w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.12, 0.14, 0.18, 1.0); bg.inputs[1].default_value = 0.65
    for name, energy, rot in (("MK_Key", 3.3, (52, 0, 28)), ("MK_Fill", 1.5, (60, 0, -120)),
                              ("MK_Rim", 2.3, (36, 0, 160))):
        sd = bpy.data.lights.new(name, "SUN"); so = bpy.data.objects.new(name, sd)
        scn.collection.objects.link(so); sd.energy = energy; sd.angle = math.radians(8.0)
        so.rotation_euler = tuple(math.radians(v) for v in rot)
    cd = bpy.data.cameras.new("MK_CurveCam"); cam = bpy.data.objects.new("MK_CurveCam", cd)
    scn.collection.objects.link(cam); scn.camera = cam; cd.type = "ORTHO"
    return cam, cd


def place_camera(cam, cd, mn, mx, az_deg, el_deg, margin, rx, ry):
    center = 0.5 * (mn + mx); diag = float(np.linalg.norm(mx - mn))
    az, el = math.radians(az_deg), math.radians(el_deg)
    d = np.array([math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)])
    cam.location = Vector(center + d * (diag * 2.6 + 0.05))
    look = Vector(center) - cam.location
    cam.rotation_euler = look.to_track_quat("-Z", "Y").to_euler()
    cd.ortho_scale = max(float(mx[0] - mn[0]), float(mx[1] - mn[1]), float(mx[2] - mn[2]) * rx / max(ry, 1)) * margin * (rx / min(rx, ry) if rx > ry else 1.0)
    cd.clip_start = 0.001; cd.clip_end = 100.0


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", default="/home/user/motion-studio-sockboots/build/curve-knowledge/curve-knowledge-assets.blend")
    ap.add_argument("--out-dir", default="/home/user/motion-studio-sockboots/build/curve-knowledge/renders")
    ap.add_argument("--only", default="")
    a = ap.parse_args(argv)
    bpy.ops.wm.open_mainfile(filepath=a.blend)
    scn = bpy.context.scene
    cam, cd = setup_stage(); os.makedirs(a.out_dir, exist_ok=True)
    records = []; only = [x.strip() for x in a.only.split(",") if x.strip()] or None
    def wanted(n): return only is None or any(n == p or n.startswith(p) for p in only)
    for name, colls, az, el, margin, rx, ry in SHOTS:
        if not wanted(name):
            continue
        set_collections(colls)
        hide = []
        if name == "07_compare_ribbon_proc_vs_human":
            hide = ["HumanRoute_HairLock_Curve"]
        elif name == "08_compare_hairlock_proc_vs_human":
            hide = ["HumanRoute_Ribbon_Curve"]
        for hn in hide:
            ho = bpy.data.objects.get(hn)
            if ho: ho.hide_render = True
        bpy.context.view_layer.update()
        mn, mx = bbox_of(colls)
        scn.render.resolution_x, scn.render.resolution_y = rx, ry
        place_camera(cam, cd, mn, mx, az, el, margin, rx, ry)
        path = os.path.join(a.out_dir, name + ".png"); scn.render.filepath = path
        t0 = time.perf_counter(); bpy.ops.render.render(write_still=True)
        records.append({"name": name, "file": os.path.basename(path), "collections": list(colls),
                        "az_deg": az, "el_deg": el, "res": [rx, ry],
                        "seconds": round(time.perf_counter() - t0, 2)})
        print("[render]", name, records[-1]["seconds"], "s", flush=True)
        for hn in hide:
            ho = bpy.data.objects.get(hn)
            if ho: ho.hide_render = False

    wire_mat = bpy.data.materials.new("MK_CurveWire")
    wire_mat.use_nodes = True
    bs = wire_mat.node_tree.nodes.get("Principled BSDF")
    if bs:
        bs.inputs["Base Color"].default_value = (0.02, 0.85, 0.95, 1)
        bs.inputs["Emission Color"].default_value = (0.02, 0.85, 0.95, 1)
        bs.inputs["Emission Strength"].default_value = 1.6
    tmp = bpy.data.collections.new("MK_CurveWireTemp"); scn.collection.children.link(tmp)
    for name, colls, az, el, rx, ry, thick in WIRE_SHOTS:
        if not wanted(name):
            continue
        set_collections(colls)
        tmp.hide_render = False; tmp.hide_viewport = False
        for o in list(tmp.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        for cn in colls:
            for src in list(bpy.data.collections[cn].objects):
                if src.type not in ("CURVE", "MESH") or src.hide_render:
                    continue
                ev = src.evaluated_get(dg)
                try:
                    me = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=False, depsgraph=dg)
                except Exception:
                    me = None
                if me is None or len(me.polygons) == 0:
                    continue
                dup = bpy.data.objects.new("wire_" + src.name, me)
                dup.matrix_world = src.matrix_world.copy()
                tmp.objects.link(dup)
                mod = dup.modifiers.new("Wire", "WIREFRAME"); mod.thickness = thick; mod.use_replace = True
                me.materials.clear(); me.materials.append(wire_mat)
        set_collections(())
        tmp.hide_render = False; tmp.hide_viewport = False
        bpy.context.view_layer.update()
        pts = [o.matrix_world @ Vector(c) for o in tmp.objects for c in o.bound_box]
        arr = np.asarray([[p.x, p.y, p.z] for p in pts])
        mn, mx = arr.min(0), arr.max(0)
        scn.render.resolution_x, scn.render.resolution_y = rx, ry
        place_camera(cam, cd, mn, mx, az, el, 1.18, rx, ry)
        path = os.path.join(a.out_dir, name + ".png"); scn.render.filepath = path
        t0 = time.perf_counter(); bpy.ops.render.render(write_still=True)
        records.append({"name": name, "file": os.path.basename(path), "collections": list(colls),
                        "wireframe": True, "az_deg": az, "el_deg": el, "res": [rx, ry],
                        "seconds": round(time.perf_counter() - t0, 2)})
        print("[render-wire]", name, records[-1]["seconds"], "s", flush=True)
    for o in list(tmp.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(tmp)
    set_collections(ALL_COLLS)
    report_path = os.path.join(a.out_dir, "render_report.json")
    if only and os.path.isfile(report_path):
        old = json.load(open(report_path, encoding="utf-8"))
        by = {r["name"]: r for r in old.get("shots", [])}
        for r in records: by[r["name"]] = r
        order = [n for n, *_ in SHOTS] + [n for n, *_ in WIRE_SHOTS]
        shots = [by[n] for n in order if n in by]
        total = sum(r.get("seconds", 0) for r in old.get("shots", []) if r["name"] not in only) + sum(r["seconds"] for r in records)
    else:
        shots = records; total = sum(r["seconds"] for r in records)
    doc = {"schema": "curve-knowledge-renders/v1",
           "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "engine": "BLENDER_EEVEE", "taa_render_samples": 24,
           "shots": shots, "total_seconds": round(total, 2)}
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    print("MK_CURVE_RENDER_OK", len(shots), doc["total_seconds"], report_path, flush=True)


if __name__ == "__main__":
    main()
