# -*- coding: utf-8 -*-
"""Independent Blender/VRM-Add-on editability probe on the CC0 VRoid source VRM.

Run inside Blender 5.2 with the user-installed VRM extension (no --factory-startup):

  /home/user/bin/blender -b -P workbench/r-experiments/vroid_cc0_vrm_edit_probe.py -- \
      --vrm <AvatarSample_E.vrm> --workdir <dir> --out <vrm-edit-probe.json>

It imports the source VRM through the VRM Add-on for Blender (4.10.5), measures
what is actually editable, performs five local edits (hair colour, outfit
colour, brow removal, expression shape key, lower-body bone pose), exports an
edited VRM, and re-imports it in a fresh empty scene to verify persistence.
No network, no GPU, no GUI.
"""
from __future__ import annotations

import json
import struct
import sys
import time
from pathlib import Path

import bmesh
import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import acceptance_probes as probes  # noqa: E402

VRM_MODULE = "bl_ext.user_default.vrm"


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    vrm, workdir, out = None, Path("build/round3/r2-vroid-cc0/vrm-edit"), Path("build/round3/r2-vroid-cc0-vrm-edit-probe.json")
    i = 0
    while i < len(argv):
        if argv[i] == "--vrm":
            vrm = Path(argv[i + 1]); i += 2
        elif argv[i] == "--workdir":
            workdir = Path(argv[i + 1]); i += 2
        elif argv[i] == "--out":
            out = Path(argv[i + 1]); i += 2
        else:
            i += 1
    if vrm is None:
        raise SystemExit("--vrm is required")
    return vrm, workdir, out


def enable_vrm_addon():
    try:
        bpy.ops.preferences.addon_enable(module=VRM_MODULE)
    except Exception as exc:  # noqa: BLE001
        raise SystemExit(f"cannot enable VRM add-on {VRM_MODULE}: {exc}")
    if not hasattr(bpy.ops.import_scene, "vrm"):
        raise SystemExit("import_scene.vrm operator is missing after enabling the VRM add-on")


def fresh_empty():
    bpy.ops.wm.read_homefile(use_empty=True)


def find_scene():
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    meshes = {o.name: o for o in bpy.data.objects if o.type == "MESH"}
    return arm, meshes


def eval_positions(obj):
    deps = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(deps)
    me = ev.to_mesh()
    n = len(me.vertices)
    co = np.empty(n * 3, dtype=np.float64)
    me.vertices.foreach_get("co", co)
    ev.to_mesh_clear()
    return co.reshape(n, 3)


def image_mean(img):
    w, h = img.size
    px = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    rgb = px.reshape(-1, 4)[:, :3]
    return [round(float(x), 5) for x in rgb.mean(axis=0)]


def base_color_images(mesh_obj, fragments, exclude=("_spe", "_nml", "Matcap", "Rim", "Shader_None")):
    """Unique TEX_IMAGE images on materials of ``mesh_obj`` whose name matches fragments."""
    out = {}
    for mat in [m for m in mesh_obj.data.materials if m and m.use_nodes]:
        if not any(f in mat.name for f in fragments):
            continue
        for node in mat.node_tree.nodes:
            if node.type != "TEX_IMAGE" or node.image is None:
                continue
            name = node.image.name
            if any(x.lower() in name.lower() for x in exclude):
                continue
            out[name] = node.image
    return out


def tint_materials(mesh_obj, fragments, tint, exclude=("_spe", "_nml", "Matcap", "Rim", "Shader_None")):
    imgs = base_color_images(mesh_obj, fragments, exclude=exclude)
    results = {}
    for name, img in sorted(imgs.items()):
        before = image_mean(img)
        w, h = img.size
        px = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        arr = px.reshape(-1, 4)
        rgb = arr[:, :3].copy()
        arr[:, :3] = np.clip(arr[:, :3] * np.array(tint, dtype=np.float32), 0.0, 1.0)
        changed = np.any(np.abs(arr[:, :3] - rgb) > 1e-6, axis=1)
        img.pixels.foreach_set(arr.ravel())
        img.update()
        img.pack()
        after = image_mean(img)
        results[name] = {
            "size": [w, h],
            "mean_rgb_before": before,
            "mean_rgb_after": after,
            "changed_pixel_fraction": round(float(changed.mean()), 4),
            "tint": list(tint),
        }
    return results


def remove_brow_faces(face_obj):
    idx = next((i for i, m in enumerate(face_obj.data.materials) if m and "FaceBrow" in m.name), None)
    if idx is None:
        raise SystemExit("FaceBrow material not found on Face mesh")
    before = len(face_obj.data.polygons)
    bm = bmesh.new()
    bm.from_mesh(face_obj.data)
    bm.faces.ensure_lookup_table()
    targets = [f for f in bm.faces if f.material_index == idx]
    n_targets = len(targets)
    bmesh.ops.delete(bm, geom=targets, context="FACES")
    bm.to_mesh(face_obj.data)
    bm.free()
    face_obj.data.update()
    after = len(face_obj.data.polygons)
    return {
        "material_index": idx,
        "material": face_obj.data.materials[idx].name,
        "faces_before": before,
        "faces_removed": n_targets,
        "faces_after": after,
        "shape_keys_after": len(face_obj.data.shape_keys.key_blocks) if face_obj.data.shape_keys else 0,
    }


def drive_shape_key(face_obj, key_name="Face.M_F00_000_00_Fcl_ALL_Joy"):
    keys = face_obj.data.shape_keys.key_blocks if face_obj.data.shape_keys else None
    if keys is None or key_name not in keys:
        raise SystemExit(f"shape key {key_name!r} not found; keys={[k.name for k in keys] if keys else None}")
    face_obj.data.shape_keys.key_blocks[key_name].value = 0.0
    bpy.context.view_layer.update()
    rest = eval_positions(face_obj)
    face_obj.data.shape_keys.key_blocks[key_name].value = 1.0
    bpy.context.view_layer.update()
    posed = eval_positions(face_obj)
    face_obj.data.shape_keys.key_blocks[key_name].value = 0.0
    bpy.context.view_layer.update()
    d = np.linalg.norm(posed - rest, axis=1)
    return {
        "shape_key": key_name,
        "max_vertex_displacement_m": round(float(d.max()), 5),
        "moved_vertex_fraction": round(float((d > 1e-6).mean()), 4),
        "vertex_count": int(len(d)),
    }


def pose_leg(arm, body_obj):
    pb_u = arm.pose.bones.get("J_Bip_L_UpperLeg")
    pb_l = arm.pose.bones.get("J_Bip_L_LowerLeg")
    if pb_u is None or pb_l is None:
        raise SystemExit(f"leg bones missing; sample={[b.name for b in arm.data.bones[:30]]}")
    for pb in arm.pose.bones:
        pb.matrix_basis.identity()
    bpy.context.view_layer.update()
    rest = eval_positions(body_obj)
    pb_u.matrix_basis = probes._rotation_about_head(pb_u.bone, 25.0)
    pb_l.matrix_basis = probes._rotation_about_head(pb_l.bone, -45.0)
    bpy.context.view_layer.update()
    posed = eval_positions(body_obj)
    for pb in arm.pose.bones:
        pb.matrix_basis.identity()
    bpy.context.view_layer.update()
    d = np.linalg.norm(posed - rest, axis=1)
    return {
        "bones_deg": {"J_Bip_L_UpperLeg": 25, "J_Bip_L_LowerLeg": -45},
        "max_vertex_displacement_m": round(float(d.max()), 4),
        "moved_vertex_fraction": round(float((d > 1e-6).mean()), 4),
    }


def spring_counts(arm):
    ext = arm.data.vrm_addon_extension
    sb = ext.spring_bone1
    return {
        "springs": len(sb.springs),
        "spring_joints": sum(len(s.joints) for s in sb.springs),
        "colliders": len(sb.colliders),
        "collider_groups": len(sb.collider_groups),
        "humanoid_slots": len(ext.vrm0.humanoid.human_bones),
        "humanoid_slots_nonempty": sum(1 for b in ext.vrm0.humanoid.human_bones if getattr(b, "bone", None)),
    }


def parse_vrm_header(path):
    b = Path(path).read_bytes()
    if len(b) < 20:
        return {"bytes": len(b), "parse_error": "file too short"}
    magic, ver, length = struct.unpack_from("<4sII", b, 0)
    clen, ctype = struct.unpack_from("<I4s", b, 12)
    js = json.loads(b[20:20 + clen].decode("utf-8").rstrip("\x00 "))
    exts = js.get("extensions", {})
    info = {
        "bytes": len(b), "gltf_version": ver, "extensions_used": js.get("extensionsUsed", []),
        "extension_keys": sorted(exts.keys()),
        "nodes": len(js.get("nodes", [])), "meshes": len(js.get("meshes", [])),
        "materials": len(js.get("materials", [])), "images": len(js.get("images", [])),
        "textures": len(js.get("textures", [])),
    }
    if "VRM" in exts:
        v = exts["VRM"]
        info["vrm_spec"] = "VRM0"
        info["meta_title"] = (v.get("meta") or {}).get("title")
        info["humanoid_bones"] = len((v.get("humanoid") or {}).get("humanBones", []))
        info["blend_shape_groups"] = len((v.get("blendShapeMaster") or {}).get("blendShapeGroups", []))
        sec = v.get("secondaryAnimation") or {}
        info["secondary_bone_groups"] = len(sec.get("boneGroups", []))
        info["collider_groups"] = len(sec.get("colliderGroups", []))
    if "VRMC_vrm" in exts:
        v = exts["VRMC_vrm"]
        info["vrm_spec"] = "VRM1"
        info["meta_title"] = (v.get("meta") or {}).get("name")
    return info


def inspect_scene(arm, meshes, label):
    face, body, hair = meshes.get("Face"), meshes.get("Body"), meshes.get("Hair001")
    out = {
        "label": label,
        "objects": sorted(o.name for o in bpy.data.objects if o.type in ("MESH", "ARMATURE")),
        "mesh_objects": sorted(meshes.keys()),
        "armature_bones": len(arm.data.bones),
        "mesh_vertices": {k: len(o.data.vertices) for k, o in sorted(meshes.items())},
        "mesh_faces": {k: len(o.data.polygons) for k, o in sorted(meshes.items())},
        "shape_keys": {k: (len(o.data.shape_keys.key_blocks) if o.data.shape_keys else 0)
                       for k, o in sorted(meshes.items())},
        "shape_key_names_face": [kb.name for kb in face.data.shape_keys.key_blocks] if face and face.data.shape_keys else [],
        "uv_layers": {k: [u.name for u in o.data.uv_layers] for k, o in sorted(meshes.items())},
        "materials_used": {k: [m.name if m else None for m in o.data.materials] for k, o in sorted(meshes.items())},
        "images": len(bpy.data.images),
        "spring": spring_counts(arm) if hasattr(arm.data, "vrm_addon_extension") else None,
        "morph_materials": {k: [m.name if m else None for m in o.data.materials]
                            for k, o in (("Face", face), ("Body", body), ("Hair001", hair)) if o},
    }
    return out


def main():
    vrm_path, workdir, out_path = parse_args()
    workdir.mkdir(parents=True, exist_ok=True)
    edited_path = workdir / "jk-cc0-edited.vrm"
    phases = {}
    t_all = time.perf_counter()
    enable_vrm_addon()

    # ================================================================ import
    fresh_empty()
    t0 = time.perf_counter()
    res = bpy.ops.import_scene.vrm(filepath=str(vrm_path))
    if "FINISHED" not in res:
        raise SystemExit(f"VRM import failed: {res}")
    bpy.context.view_layer.update()
    phases["import_vrm_s"] = round(time.perf_counter() - t0, 3)
    arm, meshes = find_scene()
    face, body, hair = meshes.get("Face"), meshes.get("Body"), meshes.get("Hair001")
    if not all([face, body, hair]):
        raise SystemExit(f"expected Face/Body/Hair001 meshes, got {sorted(meshes)}")
    baseline = inspect_scene(arm, meshes, "source_vrm_imported")
    baseline["vrm_header_source"] = parse_vrm_header(vrm_path)

    # ================================================================ edits
    t0 = time.perf_counter()
    hair_tint = tint_materials(hair, ("Hair",), (0.30, 0.55, 1.25))
    t_hair = round(time.perf_counter() - t0, 3)

    t0 = time.perf_counter()
    outfit_tint = tint_materials(body, ("Onepice",), (0.22, 0.28, 0.55))
    t_outfit = round(time.perf_counter() - t0, 3)

    t0 = time.perf_counter()
    brow_edit = remove_brow_faces(face)
    t_brow = round(time.perf_counter() - t0, 3)

    t0 = time.perf_counter()
    expr_edit = drive_shape_key(face)
    t_expr = round(time.perf_counter() - t0, 3)

    t0 = time.perf_counter()
    rig_edit = pose_leg(arm, body)
    t_rig = round(time.perf_counter() - t0, 3)

    if not hair_tint:
        raise SystemExit("no hair base-colour images were tinted")
    if not outfit_tint:
        raise SystemExit("no outfit base-colour images were tinted")
    edits = {
        "hair_tint": hair_tint,
        "outfit_tint": outfit_tint,
        "brow_removal": brow_edit,
        "expression_drive": expr_edit,
        "rig_pose_drive": rig_edit,
    }
    phases["edit_hair_s"] = t_hair
    phases["edit_outfit_s"] = t_outfit
    phases["edit_brow_s"] = t_brow
    phases["edit_expression_s"] = t_expr
    phases["edit_rig_s"] = t_rig

    # ================================================================ export
    bpy.ops.object.select_all(action="SELECT")
    bpy.context.view_layer.objects.active = arm
    t0 = time.perf_counter()
    res = bpy.ops.export_scene.vrm(filepath=str(edited_path))
    if "FINISHED" not in res or not edited_path.exists():
        raise SystemExit(f"VRM export failed: {res}")
    phases["export_vrm_s"] = round(time.perf_counter() - t0, 3)
    export_info = parse_vrm_header(edited_path)

    # ================================================================ re-import
    fresh_empty()
    t0 = time.perf_counter()
    res = bpy.ops.import_scene.vrm(filepath=str(edited_path))
    if "FINISHED" not in res:
        raise SystemExit(f"edited VRM re-import failed: {res}")
    bpy.context.view_layer.update()
    phases["reimport_edited_vrm_s"] = round(time.perf_counter() - t0, 3)
    arm2, meshes2 = find_scene()
    face2, body2, hair2 = meshes2.get("Face"), meshes2.get("Body"), meshes2.get("Hair001")
    roundtrip = inspect_scene(arm2, meshes2, "edited_vrm_reimported")
    roundtrip["vrm_header_edited"] = export_info

    # verify edits persisted
    t0 = time.perf_counter()
    hair_after = {name: {"mean_rgb": image_mean(img)} for name, img in
                  sorted(base_color_images(hair2, ("Hair",)).items())}
    outfit_after = {name: {"mean_rgb": image_mean(img)} for name, img in
                    sorted(base_color_images(body2, ("Onepice",)).items())}
    brow_remaining_faces = sum(
        1 for m in face2.data.polygons
        if m.material_index < len(face2.data.materials)
        and face2.data.materials[m.material_index]
        and "FaceBrow" in face2.data.materials[m.material_index].name
    )
    expr_after = drive_shape_key(face2)
    rig_after = pose_leg(arm2, body2)
    phases["verify_reimport_s"] = round(time.perf_counter() - t0, 3)
    verification = {
        "hair_mean_rgb_after_reimport": hair_after,
        "outfit_mean_rgb_after_reimport": outfit_after,
        "brow_faces_remaining": brow_remaining_faces,
        "expression_drive_after_reimport": expr_after,
        "rig_pose_drive_after_reimport": rig_after,
        "shape_keys_preserved": roundtrip["shape_keys"].get("Face") == baseline["shape_keys"].get("Face"),
        "armature_bones_preserved": roundtrip["armature_bones"] == baseline["armature_bones"],
        "spring_counts_preserved": roundtrip.get("spring") == baseline.get("spring"),
    }

    phases["total_edit_probe_s"] = round(time.perf_counter() - t_all, 3)
    doc = {
        "schema": "r2-vroid-cc0/vrm-edit-probe/v1",
        "source_vrm": str(vrm_path),
        "source_vrm_bytes": vrm_path.stat().st_size,
        "edited_vrm": str(edited_path),
        "edited_vrm_bytes": edited_path.stat().st_size if edited_path.exists() else None,
        "blender_version": bpy.app.version_string,
        "vrm_addon": {"module": VRM_MODULE, "version": "4.10.5"},
        "phases": phases,
        "baseline": baseline,
        "edits": edits,
        "roundtrip": roundtrip,
        "verification": verification,
        "limitations": [
            "This probes VRoid/VRM editability only; it does not run VRoid Studio (Windows/macOS GUI, absent on Linux) or create a new bespoke JK outfit.",
            "Hair/outfit edits are texture tints; face edit is brow-material face deletion; expression is a single shape-key drive; rig is a two-bone lower-body pose. No cloth simulation or spring-bone runtime simulation is tested.",
            "Export is VRM0 through the VRM Add-on for Blender; exact exporter version and converted material count are recorded in vrm_header_edited.",
        ],
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("R2_VRM_EDIT_PROBE_OK", out_path, json.dumps({
        "baseline_faces": baseline["mesh_faces"], "roundtrip_faces": roundtrip["mesh_faces"],
        "shape_keys_preserved": verification["shape_keys_preserved"],
        "brow_remaining": brow_remaining_faces,
        "total_s": phases["total_edit_probe_s"],
    }))


if __name__ == "__main__":
    main()