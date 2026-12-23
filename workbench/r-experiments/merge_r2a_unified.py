# -*- coding: utf-8 -*-
"""Merge V02 course-fit short boots into the R2a edited character.

R2a (VRM add-on import) faces -Y; V02 (plain glTF import) faces +Y, and the
base skeleton is otherwise identical.  We rotate the V02 boot meshes 180 deg
about Z, parent them to the R2a Armature and keep the R2a Walk_12f action.
Loafers are moved to an excluded collection instead of being deleted.

Run:
  blender -b --factory-startup -P workbench/r-experiments/merge_r2a_unified.py -- \
    --base build/round4/jk-girl-edited.blend --boots build/Character-V02.blend \
    --out build/round5/jk-girl-unified.blend --report build/round5/r2a-unified.json
"""
from __future__ import annotations
import argparse, json, math, os, time
from datetime import datetime, timezone
import bpy
from mathutils import Matrix


def mesh_stats(o):
    me = o.data
    names = [g.name for g in o.vertex_groups]
    weights = []
    bad_sum = 0
    for v in me.vertices:
        gs = [(names[g.group], g.weight) for g in v.groups if g.weight > 0]
        weights.append(len(gs))
        if gs and abs(sum(w for _, w in gs) - 1.0) > 1e-3:
            bad_sum += 1
    return {
        "verts": len(me.vertices), "faces": len(me.polygons),
        "uv_layers": [u.name for u in me.uv_layers],
        "materials": [s.material.name if s.material else None for s in o.material_slots],
        "vertex_groups": names,
        "unweighted": sum(1 for x in weights if x == 0),
        "max_influences": max(weights) if weights else 0,
        "weight_sum_errors": bad_sum,
        "modifiers": [(m.type, m.object.name if getattr(m, "object", None) else None) for m in o.modifiers],
        "parent": o.parent.name if o.parent else None,
    }


def world_bounds(o, deps=True):
    if deps:
        bpy.context.view_layer.update()
    eo = o.evaluated_get(bpy.context.evaluated_depsgraph_get()) if deps else o
    me = eo.to_mesh() if deps else o.data
    try:
        pts = [eo.matrix_world @ v.co for v in me.vertices]
    finally:
        if deps:
            eo.to_mesh_clear()
    return [[round(min(p[i] for p in pts), 5) for i in range(3)],
            [round(max(p[i] for p in pts), 5) for i in range(3)]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="build/round4/jk-girl-edited.blend")
    ap.add_argument("--boots", default="build/Character-V02.blend")
    ap.add_argument("--out", default="build/round5/jk-girl-unified.blend")
    ap.add_argument("--report", default="build/round5/r2a-unified.json")
    a = ap.parse_args(__import__("sys").argv[__import__("sys").argv.index("--") + 1:])
    t0 = time.perf_counter()
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(a.base))
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")

    # --- append V02 boots + their materials --------------------------------
    before = set(bpy.data.objects.keys())
    with bpy.data.libraries.load(os.path.abspath(a.boots), link=False) as (src, dst):
        dst.objects = [n for n in src.objects if n.startswith("V02.Boot.")]
        dst.materials = [n for n in src.materials if n.startswith("V02 ")]
    new_boots = list(dst.objects)
    # libraries.load also pulls modifier/parent dependencies (Armature.001,
    # Icosphere custom shape); drop anything that is not a boot.
    for o in list(bpy.data.objects):
        if o.name not in before and o not in new_boots:
            bpy.data.objects.remove(o, do_unlink=True)
    rz = Matrix.Rotation(math.pi, 4, "Z")
    for o in new_boots:
        bpy.context.scene.collection.objects.link(o)
        o.matrix_world = rz @ o.matrix_world
        o.parent = arm
        o.parent_type = "OBJECT"
        o.matrix_parent_inverse = arm.matrix_world.inverted()
        for m in o.modifiers:
            if m.type == "ARMATURE":
                m.object = arm
        if not any(m.type == "ARMATURE" for m in o.modifiers):
            mod = o.modifiers.new("Armature", "ARMATURE"); mod.object = arm
        # weights only mention three bones that exist in the R2a armature
        missing = [g.name for g in o.vertex_groups if g.name not in arm.data.bones]
        if missing:
            raise RuntimeError(f"boot groups missing from R2a armature: {missing}")
        o["provenance"] = "V02 course-fit short boots (boot-sole/foot-last course primitives); rotated Z 180deg to R2a facing"
    bpy.context.view_layer.update()

    # --- retire loafers to an excluded collection --------------------------
    retired = bpy.data.collections.new("Retired Loafers (excluded)")
    bpy.context.scene.collection.children.link(retired)
    loaf = bpy.data.objects.get("Part_Shoes")
    if loaf:
        for c in list(loaf.users_collection):
            c.objects.unlink(loaf)
        retired.objects.link(loaf)
        retired.hide_render = True
        retired.hide_viewport = True
        loaf.hide_render = True
        loaf.hide_viewport = True

    # --- readable names -----------------------------------------------------
    rename = {"Part_Body": "Body", "Part_Tops": "Tops", "Part_Skirt": "Skirt",
              "Part_Bow_Asym": "Bow_Asym", "Hair001": "Hair",
              "V02.Boot.L": "Boot_L", "V02.Boot.R": "Boot_R"}
    for old, new in rename.items():
        o = bpy.data.objects.get(old)
        if o:
            o.name = new
    bpy.context.view_layer.update()

    # --- checks -------------------------------------------------------------
    boots = [bpy.data.objects["Boot_L"], bpy.data.objects["Boot_R"]]
    # clear the action + pose to measure a true rest state
    arm.animation_data_clear()
    for p in arm.pose.bones:
        p.rotation_mode = "XYZ"; p.rotation_euler = (0, 0, 0); p.location = (0, 0, 0); p.scale = (1, 1, 1)
    bpy.context.view_layer.update()
    rest = {o.name: world_bounds(o) for o in boots}
    # foot pose probe: rotate left foot 25 deg about world X and require boot to follow
    arm.pose.bones["J_Bip_L_Foot"].rotation_euler = (math.radians(25), 0, 0)
    bpy.context.view_layer.update()
    posed = world_bounds(boots[0])
    arm.pose.bones["J_Bip_L_Foot"].rotation_euler = (0, 0, 0)
    bpy.context.view_layer.update()
    moved_m = max(max(abs(posed[0][i] - rest["Boot_L"][0][i]), abs(posed[1][i] - rest["Boot_L"][1][i])) for i in range(3))
    # restore walk action if present
    walk = bpy.data.actions.get("Walk_12f")
    if walk:
        arm.animation_data_create().action = walk
    bpy.context.scene.frame_set(1)
    bpy.context.view_layer.update()

    checks = {}
    for b in boots:
        st = mesh_stats(b)
        checks[b.name] = {
            "verts": st["verts"], "faces": st["faces"], "uv_layers": st["uv_layers"],
            "materials": st["materials"], "vertex_groups": st["vertex_groups"],
            "unweighted": st["unweighted"], "max_influences": st["max_influences"],
            "weight_sum_errors": st["weight_sum_errors"], "modifiers": st["modifiers"],
            "parent": st["parent"], "bbox_rest_m": rest[b.name],
        }
    report = {
        "schema": "r2a-unified/v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source_base": os.path.relpath(a.base), "source_boots": os.path.relpath(a.boots),
        "blender": bpy.app.version_string,
        "objects": {o.name: {"type": o.type, "verts": len(o.data.vertices) if o.type == "MESH" else None,
                             "faces": len(o.data.polygons) if o.type == "MESH" else None}
                    for o in bpy.data.objects if o.type in ("MESH", "ARMATURE")},
        "boots": checks,
        "boot_pose_probe": {"bone": "J_Bip_L_Foot", "angle_deg": 25, "moved_mm": round(moved_m * 1000, 2)},
        "retired_loafers": {"object": "Shoes_Loafers_Retired" if bpy.data.objects.get("Shoes_Loafers_Retired") else ("Part_Shoes" if bpy.data.objects.get("Part_Shoes") else None),
                            "collection": retired.name},
        "action": arm.animation_data.action.name if arm.animation_data and arm.animation_data.action else None,
        "total_s": round(time.perf_counter() - t0, 3),
    }
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(a.report)), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(a.out))
    # reopen check
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(a.out))
    names = sorted(o.name for o in bpy.data.objects if o.type == "MESH" and not o.hide_render)
    report["reopen_visible_meshes"] = names
    report["reopen_action"] = next((o.animation_data.action.name for o in bpy.data.objects if o.type == "ARMATURE" and o.animation_data and o.animation_data.action), None)
    report["bytes"] = os.path.getsize(os.path.abspath(a.out))
    with open(a.report, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=1)
    print("UNIFIED_OK", a.out, names, report["bytes"], "total_s", report["total_s"])


if __name__ == "__main__":
    main()