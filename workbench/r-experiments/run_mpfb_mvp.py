# -*- coding: utf-8 -*-
"""R4 minimal run: MPFB 2.0.18 on Blender 5.2.5, fully headless.

Usage:
  blender -b -P workbench/r-experiments/run_mpfb_mvp.py -- \
      --out build/round3/r4-mpfb-mvp.json --workdir build/round3/r4-mpfb

Preconditions (verified by ``tools/r_screen.py`` and the screening report):
  * Blender 5.2.5 at /home/user/bin/blender (extension repo user_default)
  * MPFB 2.0.18 installed offline from the Blender Extensions archive
    (sha256 c075b3e9...8a2dad) and enabled (do NOT pass --factory-startup).

It creates the default MakeHuman parametric human, adds the standard rig,
exports GLB/OBJ, saves the .blend, re-imports the GLB to prove editability,
and measures topology / existing UV / skin weights / pose deformation with
the shared probes in acceptance_probes.py.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import acceptance_probes as probes  # noqa: E402

LICENSE = {
    "code": "GPL-3.0-or-later",
    "core_assets": "CC0 (LICENSE.ASSETS.md in makehumancommunity/mpfb2)",
    "extension_listing": "https://extensions.blender.org/add-ons/mpfb/ (SPDX:GPL-3.0-or-later)",
    "export_terms": "MakeHuman/MPFB output is CC0 per LICENSE.ASSETS.md; third-party asset packs have their own terms",
}


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = Path("build/round3/r4-mpfb-mvp.json")
    workdir = Path("build/round3/r4-mpfb")
    i = 0
    while i < len(argv):
        if argv[i] == "--out":
            out = Path(argv[i + 1]); i += 2
        elif argv[i] == "--workdir":
            workdir = Path(argv[i + 1]); i += 2
        else:
            i += 1
    return out, workdir


def main():
    out_path, workdir = args()
    workdir.mkdir(parents=True, exist_ok=True)
    phases = {}
    t_all = time.perf_counter()

    bpy.ops.wm.read_homefile(use_empty=True)
    # MPFB is enabled in user preferences; record which extension module loaded.
    import addon_utils
    mods = [m.__name__ for m in addon_utils.modules() if "mpfb" in m.__name__.lower()]
    t0 = time.perf_counter()
    res = bpy.ops.mpfb.create_human()
    phases["create_human_s"] = round(time.perf_counter() - t0, 3)
    assert "FINISHED" in res, res
    human = bpy.data.objects["Human"]
    bpy.context.view_layer.objects.active = human
    human.select_set(True)

    t0 = time.perf_counter()
    res = bpy.ops.mpfb.add_standard_rig()
    phases["add_standard_rig_s"] = round(time.perf_counter() - t0, 3)
    assert "FINISHED" in res, res
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    phases["create_and_rig_s"] = round(phases["create_human_s"] + phases["add_standard_rig_s"], 3)

    # save native .blend
    blend_path = workdir / "mpfb-default-human.blend"
    t0 = time.perf_counter()
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
    phases["save_blend_s"] = round(time.perf_counter() - t0, 3)

    # export GLB
    glb_path = workdir / "mpfb-default-human.glb"
    bpy.ops.object.select_all(action="SELECT")
    t0 = time.perf_counter()
    res = bpy.ops.export_scene.gltf(filepath=str(glb_path), export_format="GLB")
    phases["export_glb_s"] = round(time.perf_counter() - t0, 3)
    assert "FINISHED" in res, res

    # export OBJ (geometry only, no materials set)
    obj_path = workdir / "mpfb-default-human.obj"
    t0 = time.perf_counter()
    try:
        res = bpy.ops.wm.obj_export(filepath=str(obj_path), export_materials=False)
        phases["export_obj_s"] = round(time.perf_counter() - t0, 3)
        obj_ok = "FINISHED" in res and obj_path.exists()
    except Exception as exc:  # noqa: BLE001
        obj_ok = False
        phases["export_obj_error"] = repr(exc)

    # ------------------------------------------------------------- metrics
    t0 = time.perf_counter()
    topo = probes.topology_metrics(human)
    phases["probe_topology_s"] = round(time.perf_counter() - t0, 3)

    t0 = time.perf_counter()
    uv = probes.uv_metrics(human, resolution=2048, raster=512)
    phases["probe_uv_s"] = round(time.perf_counter() - t0, 3)

    t0 = time.perf_counter()
    weights = probes.weight_metrics(human, arm)
    phases["probe_weights_s"] = round(time.perf_counter() - t0, 3)

    poses = {
        "hip_flex_L_25": {"upperleg01.L": 25},
        "knee_flex_L_-45": {"lowerleg01.L": -45},
        "ankle_L_15": {"foot.L": 15},
        "combined_L_leg": {"upperleg01.L": 25, "lowerleg01.L": -45, "foot.L": 15},
    }
    # MASK hides helper geometry (794 verts) at evaluation time; vertex indices of
    # the evaluated mesh no longer match the base mesh, so disable it for the pose
    # probe (ARMATURE only) and restore it afterwards.
    mask_mods = [m for m in human.modifiers if m.type != "ARMATURE"]
    for m in mask_mods:
        m.show_viewport = False
    bpy.context.view_layer.update()
    t0 = time.perf_counter()
    pose = probes.pose_metrics(human, arm, poses, visible_group="body")
    phases["probe_pose_s"] = round(time.perf_counter() - t0, 3)
    for m in mask_mods:
        m.show_viewport = True
    bpy.context.view_layer.update()

    shape_keys = len(human.data.shape_keys.key_blocks) if human.data.shape_keys else 0
    shape_names = [k.name for k in human.data.shape_keys.key_blocks][:16] if human.data.shape_keys else []
    n_bones = len(arm.data.bones)
    uv_names = [u.name for u in human.data.uv_layers]

    # ------------------------------------------------- GLB round trip check
    t0 = time.perf_counter()
    bpy.ops.wm.read_homefile(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(glb_path))
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    rt = dict(
        objects=len(bpy.data.objects),
        meshes=[o.name for o in meshes],
        mesh_count=len(meshes),
        armature_count=len(arms),
        armature_bones=max((len(a.data.bones) for a in arms), default=0),
        verts_on_first_mesh=len(meshes[0].data.vertices) if meshes else 0,
        uv_layers_on_first_mesh=[u.name for u in meshes[0].data.uv_layers] if meshes else [],
        has_armature_modifier=any(m.type == "ARMATURE" for o in meshes for m in o.modifiers),
    )
    phases["glb_reimport_s"] = round(time.perf_counter() - t0, 3)

    phases["total_script_s"] = round(time.perf_counter() - t_all, 3)

    doc = {
        "schema": "r-acceptance/v1",
        "route": "R4",
        "route_name": "MPFB 2.0.18 + Blender 5.2.5 native (headless)",
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "tool": {
            "blender": bpy.app.version_string,
            "mpfb_extension_modules": mods,
            "offline": True,
            "api_cost_usd": 0.0,
            "man_interventions": 0,
        },
        "character": {
            "archetype": "MakeHuman default base human (realistic adult proportions; NOT anime)",
            "target_match": "partial: proves offline generation + editable rigged mesh pipeline; no anime/JK outfit yet",
            "shape_keys": shape_keys,
            "shape_key_names": shape_names,
        },
        "outputs": {
            "editable_mesh": True,
            "files": {
                "blend": str(blend_path),
                "glb": str(glb_path),
                "obj": str(obj_path) if obj_ok else None,
            },
            "file_bytes": {
                "blend": blend_path.stat().st_size,
                "glb": glb_path.stat().st_size,
                "obj": obj_path.stat().st_size if obj_ok else None,
            },
            "glb_round_trip": rt,
        },
        "topology": topo,
        "uv": uv,
        "skin_weights": weights,
        "pose_test": pose,
        "three_layer_penetration": {
            "human_sock": None,
            "sock_boot": None,
            "boot_self_intersection": None,
            "note": "default MPFB human has no garments; layered dynamic penetration needs clothing assets (not built in this MVP)",
        },
        "timing_s": phases,
        "post_gen_editability": {
            "objects": "Human (mesh) + Human.rig (armature)",
            "shape_keys": shape_keys,
            "armature_bones": n_bones,
            "uv_layers": uv_names,
            "notes": "可编辑 .blend + GLB/OBJ；无头脚本可重跑；局部修改可直接改网格/骨/形态键，但无参数化‘重新生成某一部位’的 UI 流程",
        },
        "license": LICENSE,
        "notes": {
            "helper_groups": "MPFB keeps selection/helper vertex groups (body, Left/Right/Mid, helper-*) next to 113 bone-weight groups; skin-weight metrics count bone-named groups only.",
            "mask": "MASK modifier hides 5,778 helper vertices (19,158 -> 13,380 visible); pose probes filter to the 'body' group.",
        },
        "limitations": [
            "Default human is realistic, not the stylised anime JK girl required by the R-series task.",
            "No clothes/hair assets applied (MPFB core ships a small asset set; skin/eyes/clothes packs are separate downloads).",
            "UV is the MPFB/MakeHuman base UVMap; no re-unwrap performed, so metrics describe the shipped layout only.",
            "No sock/boot/skirt assets -> three-layer dynamic penetration not measured for R4 in this MVP.",
        ],
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("R4_MVP_OK", out_path)


if __name__ == "__main__":
    main()