# -*- coding: utf-8 -*-
"""VRM export + fresh re-import validation for the unified/final R2a character.

Run:
  blender -b build/round5/jk-girl-unified.blend --python-exit-code 1 \
    -P workbench/r-experiments/vrm_roundtrip_r2a.py -- \
    --out-vrm build/round5/jk-girl-unified.vrm --report build/round5/r2a-vrm-roundtrip.json
"""
from __future__ import annotations
import argparse, json, os, sys, time
from datetime import datetime, timezone
import bpy


def mesh_report(o):
    names = [g.name for g in o.vertex_groups]
    w = [{names[g.group]: g.weight for g in v.groups if g.weight > 0} for v in o.data.vertices]
    return {
        "name": o.name, "verts": len(o.data.vertices), "faces": len(o.data.polygons),
        "uv_layers": [u.name for u in o.data.uv_layers],
        "materials": [s.material.name if s.material else None for s in o.material_slots],
        "vgroups": len(names),
        "unweighted": sum(1 for x in w if not x),
        "weight_sum_mean": round(sum(sum(x.values()) for x in w) / max(1, len(w)), 4),
        "shape_keys": ([k.name for k in o.data.shape_keys.key_blocks] if o.data.shape_keys else []),
        "armature_modifier": any(m.type == "ARMATURE" and getattr(m, "object", None) for m in o.modifiers),
    }


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-vrm", default="build/round5/jk-girl-unified.vrm")
    ap.add_argument("--report", default="build/round5/r2a-vrm-roundtrip.json")
    a = ap.parse_args(argv)
    t0 = time.perf_counter()
    before = {}
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    for o in bpy.data.objects:
        if o.type == "MESH" and o.name not in ("Icosphere",) and not o.hide_render:
            before[o.name] = mesh_report(o)
    arm_info = {"bones": len(arm.data.bones), "shape_keys_face": before.get("Face", {}).get("shape_keys", [])}
    out = os.path.abspath(a.out_vrm); os.makedirs(os.path.dirname(out), exist_ok=True)
    result = {"schema": "r2a-vrm-roundtrip/v1",
              "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
              "blender": bpy.app.version_string, "vrm_addon": "4.10.7",
              "before": before, "before_armature": arm_info}
    try:
        res = bpy.ops.export_scene.vrm(filepath=out, armature_object_name=arm.name,
                                       export_gltf_animations=False, ignore_warning=True)
        result["export_operator_result"] = sorted(res)
        result["exported_bytes"] = os.path.getsize(out) if os.path.exists(out) else 0
    except Exception as exc:
        result["export_error"] = repr(exc)
        result["exported_bytes"] = 0
    # fresh mtime re-import
    if os.path.exists(out) and os.path.getsize(out) > 0:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        try:
            r = bpy.ops.import_scene.vrm(filepath=out)
            result["import_operator_result"] = sorted(r)
            bpy.context.view_layer.update()
            after = {}
            for o in bpy.data.objects:
                if o.type == "MESH":
                    after[o.name] = mesh_report(o)
            arm2 = next((o for o in bpy.data.objects if o.type == "ARMATURE"), None)
            result["after"] = after
            result["after_armature"] = {"bones": len(arm2.data.bones) if arm2 else 0}
            result["materials_total"] = len(bpy.data.materials)
            result["checks"] = {
                "armature_bones_equal": (bool(arm2) and len(arm2.data.bones) == len(arm.data.bones)) if False else (len(arm2.data.bones) == arm_info["bones"]) if arm2 else False,
                "face_shape_key_count_equal": (len(after.get("Face", {}).get("shape_keys", [])) == len(arm_info["shape_keys_face"])),
                "all_meshes_uv": all(bool(m["uv_layers"]) for m in after.values()),
                "all_meshes_weighted": all(m["unweighted"] == 0 for m in after.values()),
                "mtoon_materials": len([m for m in bpy.data.materials if "MToon" in m.name or "Mtoon" in m.name]),
            }
        except Exception as exc:
            result["import_error"] = repr(exc)
    result["total_s"] = round(time.perf_counter() - t0, 3)
    with open(a.report, "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=1)
    print("VRM_ROUNDTRIP_DONE", result.get("exported_bytes"), result.get("checks"), result.get("export_error") or result.get("import_error"))


if __name__ == "__main__":
    main()