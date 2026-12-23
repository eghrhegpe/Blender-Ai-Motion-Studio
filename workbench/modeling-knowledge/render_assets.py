# -*- coding: utf-8 -*-
"""EEVEE multi-view + wireframe renders for the modeling-knowledge assets.

Run (Blender 5.2 LTS):
  blender -b -P workbench/modeling-knowledge/render_assets.py -- \
      --blend build/modeling-knowledge/modeling-knowledge-assets.blend \
      --out-dir build/modeling-knowledge/renders
"""
from __future__ import annotations
import argparse, json, math, os, sys, time
from datetime import datetime, timezone
import bpy
import numpy as np
from mathutils import Vector

C_STAR = "MK_Asset_StarHairClip"
C_BUCKLE = "MK_Asset_HollowBuckle"
C_GARTER = "MK_Asset_LeatherGarter"
C_BUCKLED = "MK_Asset_BuckledGarter"
C_HUMAN = "MK_Route_Compare_HumanOps"
C_NEG = "MK_Negative_Controls"
ALL_ASSET_COLLS = (C_STAR, C_BUCKLE, C_GARTER, C_BUCKLED, C_HUMAN, C_NEG)

# name, collections, az_deg, el_deg, margin, res_x, res_y
SHOTS = [
    ("01_star_hairclip_top", (C_STAR,), 0, 89, 1.25, 900, 700),
    ("01_star_hairclip_34", (C_STAR,), 28, 48, 1.30, 900, 700),
    ("01_star_hairclip_side", (C_STAR,), 90, 4, 1.25, 900, 700),
    ("02_hollow_buckle_top", (C_BUCKLE,), 0, 89, 1.28, 800, 900),
    ("02_hollow_buckle_34", (C_BUCKLE,), 32, 52, 1.32, 800, 900),
    ("02_hollow_buckle_side", (C_BUCKLE,), 90, 2, 1.30, 900, 500),
    ("03_leather_garter_front", (C_GARTER,), 0, 12, 1.20, 900, 900),
    ("03_leather_garter_34", (C_GARTER,), 35, 22, 1.22, 900, 900),
    ("03_leather_garter_side", (C_GARTER,), 90, 10, 1.20, 900, 900),
    ("04_buckled_garter_front", (C_BUCKLED,), 0, 15, 1.20, 1000, 900),
    ("04_buckled_garter_buckle", (C_BUCKLED,), -42, 18, 1.22, 1000, 900),
    ("04_buckled_garter_side", (C_BUCKLED,), -90, 12, 1.20, 1000, 900),
    ("04_buckled_garter_back", (C_BUCKLED,), 180, 15, 1.20, 1000, 900),
    ("05_compare_proc_vs_human_front", (C_GARTER, C_HUMAN), 0, 18, 1.22, 1100, 800),
    ("05b_compare_buckle_proc_vs_human", (C_BUCKLE, C_HUMAN), 0, 62, 1.35, 1100, 650),
    ("05c_compare_star_proc_vs_human", (C_STAR, C_HUMAN), 0, 72, 1.35, 1100, 650),
    ("06_negative_controls", (C_NEG,), 0, 32, 1.15, 1100, 750),
]
WIRE_SHOTS = [
    ("07_wire_buckle", (C_BUCKLE,), 0, 89, 900, 900, 0.00035),
    ("07_wire_garter_34", (C_GARTER,), 35, 22, 900, 900, 0.00042),
    ("07_wire_buckled_34", (C_BUCKLED,), -42, 20, 1000, 900, 0.00045),
    ("07_wire_star_top", (C_STAR,), 0, 89, 900, 700, 0.00028),
]


def set_collections(vis):
    for n in ALL_ASSET_COLLS:
        c = bpy.data.collections.get(n)
        if c is not None:
            c.hide_render = n not in vis
            c.hide_viewport = n not in vis


def bbox_of(colls):
    pts = []
    for n in colls:
        c = bpy.data.collections.get(n)
        if not c:
            continue
        for o in c.objects:
            if o.type != "MESH" or o.hide_render:
                continue
            for corner in o.bound_box:
                pts.append(o.matrix_world @ Vector(corner))
    arr = np.asarray([[p.x, p.y, p.z] for p in pts])
    return arr.min(0), arr.max(0)


def setup_stage():
    scn = bpy.context.scene
    scn.render.engine = "BLENDER_EEVEE"
    scn.eevee.taa_render_samples = 32
    scn.eevee.use_raytracing = False
    scn.eevee.use_shadows = True
    scn.render.resolution_percentage = 100
    scn.render.image_settings.file_format = "PNG"
    scn.render.film_transparent = False
    try:
        scn.view_settings.view_transform = "Standard"
        scn.view_settings.look = "None"
    except Exception:
        pass
    w = bpy.data.worlds.new("MK_RenderWorld")
    scn.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.14, 0.16, 0.19, 1.0)
    bg.inputs[1].default_value = 0.65
    for name, energy, rot in (("MK_Key", 3.2, (52, 0, 28)), ("MK_Fill", 1.4, (60, 0, -120)),
                              ("MK_Rim", 2.0, (38, 0, 160))):
        sd = bpy.data.lights.new(name, "SUN")
        so = bpy.data.objects.new(name, sd)
        scn.collection.objects.link(so)
        sd.energy = energy
        sd.angle = math.radians(8.0)
        so.rotation_euler = tuple(math.radians(v) for v in rot)
    cd = bpy.data.cameras.new("MK_RenderCam")
    cam = bpy.data.objects.new("MK_RenderCam", cd)
    scn.collection.objects.link(cam)
    scn.camera = cam
    cd.type = "ORTHO"
    return cam, cd


def place_camera(cam, cd, mn, mx, az_deg, el_deg, margin, rx, ry):
    center = 0.5 * (mn + mx)
    diag = float(np.linalg.norm(mx - mn))
    az, el = math.radians(az_deg), math.radians(el_deg)
    # az=0 puts the camera on -Y (character front); el=90 looks straight down.
    d = np.array([math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)])
    cam.location = Vector(center + d * (diag * 2.6 + 0.05))
    look = Vector(center) - cam.location
    cam.rotation_euler = look.to_track_quat("-Z", "Y").to_euler()
    cam.data.ortho_scale = max(float(mx[0] - mn[0]), float(mx[1] - mn[1]),
                               float(mx[2] - mn[2]) * rx / max(ry, 1)) * margin * (rx / min(rx, ry) if rx > ry else 1.0)
    cam.data.clip_start = 0.001
    cam.data.clip_end = 100.0


def render_all(a):
    scn = bpy.context.scene
    cam, cd = setup_stage()
    os.makedirs(a.out_dir, exist_ok=True)
    records = []
    t_all = time.perf_counter()
    only = [x.strip() for x in a.only.split(",")] if getattr(a, "only", "") else None
    def wanted(n):
        return only is None or any(n == p or n.startswith(p) for p in only)
    hidden_human = {"05_compare_proc_vs_human_front": ("HumanRoute_StarBody", "HumanRoute_StarInlay", "HumanRoute_BuckleFrame"),
                    "05b_compare_buckle_proc_vs_human": ("HumanRoute_StarBody", "HumanRoute_StarInlay", "HumanRoute_EllipseGarter", "HumanRoute_BuckledTail"),
                    "05c_compare_star_proc_vs_human": ("HumanRoute_BuckleFrame", "HumanRoute_EllipseGarter", "HumanRoute_BuckledTail")}
    for name, colls, az, el, margin, rx, ry in SHOTS:
        if not wanted(name):
            continue
        set_collections(colls)
        restore = []
        for hn in hidden_human.get(name, ()):
            ho = bpy.data.objects.get(hn)
            if ho is not None:
                restore.append((ho, ho.hide_render)); ho.hide_render = True
        if name == "05_compare_proc_vs_human_front":
            # side-by-side: shift the human ellipse + its wrapped tail by +150 mm in data space
            from mathutils import Matrix as _M
            for hn in ("HumanRoute_EllipseGarter", "HumanRoute_BuckledTail"):
                ho = bpy.data.objects.get(hn)
                if ho is not None:
                    ho.data.transform(_M.Translation((0.150, 0.0, 0.0))); restore.append((ho, "shifted"))
        bpy.context.view_layer.update()
        mn, mx = bbox_of(colls)
        scn.render.resolution_x, scn.render.resolution_y = rx, ry
        place_camera(cam, cd, mn, mx, az, el, margin, rx, ry)
        path = os.path.join(a.out_dir, name + ".png")
        scn.render.filepath = path
        t0 = time.perf_counter()
        bpy.ops.render.render(write_still=True)
        records.append({"name": name, "file": os.path.basename(path), "collections": list(colls),
                        "az_deg": az, "el_deg": el, "res": [rx, ry],
                        "seconds": round(time.perf_counter() - t0, 2)})
        print("[render]", name, records[-1]["seconds"], "s")
        for ho, prev in restore:
            if prev == "shifted":
                from mathutils import Matrix as _M
                ho.data.transform(_M.Translation((-0.150, 0.0, 0.0)))
            else:
                ho.hide_render = prev

    # Wireframe evidence: temporary duplicate copies + Wireframe modifier, originals hidden.
    wire_mat = bpy.data.materials.new("MK_WireMat")
    wire_mat.use_nodes = True
    bs = wire_mat.node_tree.nodes.get("Principled BSDF")
    if bs:
        bs.inputs["Base Color"].default_value = (0.02, 0.85, 0.95, 1)
        bs.inputs["Emission Color"].default_value = (0.02, 0.85, 0.95, 1)
        bs.inputs["Emission Strength"].default_value = 1.5
    tmp_coll = bpy.data.collections.new("MK_WireTemp")
    scn.collection.children.link(tmp_coll)
    for name, colls, az, el, rx, ry, thick in WIRE_SHOTS:
        if not wanted(name):
            continue
        set_collections(())
        # clear old temp
        for o in list(tmp_coll.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        for cn in colls:
            c = bpy.data.collections.get(cn)
            for src in list(c.objects):
                if src.type != "MESH":
                    continue
                dup = src.copy()
                dup.data = src.data.copy()
                dup.hide_render = False
                tmp_coll.objects.link(dup)
                mod = dup.modifiers.new("MK_Wire", "WIREFRAME")
                mod.thickness = thick
                mod.use_replace = True
                dup.data.materials.clear()
                dup.data.materials.append(wire_mat)
        bpy.context.view_layer.update()
        pts = []
        for o in tmp_coll.objects:
            for corner in o.bound_box:
                pts.append(o.matrix_world @ Vector(corner))
        arr = np.asarray([[p.x, p.y, p.z] for p in pts])
        mn, mx = arr.min(0), arr.max(0)
        scn.render.resolution_x, scn.render.resolution_y = rx, ry
        place_camera(cam, cd, mn, mx, az, el, 1.22, rx, ry)
        path = os.path.join(a.out_dir, name + ".png")
        scn.render.filepath = path
        t0 = time.perf_counter()
        bpy.ops.render.render(write_still=True)
        records.append({"name": name, "file": os.path.basename(path), "collections": list(colls),
                        "wireframe": True, "az_deg": az, "el_deg": el, "res": [rx, ry],
                        "seconds": round(time.perf_counter() - t0, 2)})
        print("[render-wire]", name, records[-1]["seconds"], "s")
    for o in list(tmp_coll.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.collections.remove(tmp_coll)
    set_collections((C_STAR, C_BUCKLE, C_GARTER, C_BUCKLED, C_HUMAN, C_NEG))
    if only and os.path.isfile(a.json):
        old = json.load(open(a.json, encoding="utf-8"))
        by = {r["name"]: r for r in old.get("shots", [])}
        for r in records: by[r["name"]] = r
        order = [n for n, *_ in SHOTS] + [n for n, *_ in WIRE_SHOTS]
        merged = [by[n] for n in order if n in by]
        doc = {"schema": "modeling-knowledge-renders/v1",
               "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
               "engine": "BLENDER_EEVEE", "taa_render_samples": 32,
               "shots": merged, "total_seconds": round(sum(r["seconds"] for r in merged), 2)}
    else:
        doc = {
            "schema": "modeling-knowledge-renders/v1",
            "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "engine": "BLENDER_EEVEE", "taa_render_samples": 32,
            "shots": records, "total_seconds": round(time.perf_counter() - t_all, 2),
        }
    with open(a.json, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1)
    print("MK_RENDER_OK", a.json, len(records), "shots_now", len(doc["shots"]), "total_s", doc["total_seconds"])


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", default="/home/user/motion-studio-sockboots/build/modeling-knowledge/modeling-knowledge-assets.blend")
    ap.add_argument("--out-dir", default="/home/user/motion-studio-sockboots/build/modeling-knowledge/renders")
    ap.add_argument("--json", default="/home/user/motion-studio-sockboots/build/modeling-knowledge/render_report.json")
    ap.add_argument("--only", default="", help="comma-separated shot name/prefix filter; merges report")
    a = ap.parse_args(argv)
    bpy.ops.wm.open_mainfile(filepath=a.blend)
    render_all(a)


if __name__ == "__main__":
    main()
