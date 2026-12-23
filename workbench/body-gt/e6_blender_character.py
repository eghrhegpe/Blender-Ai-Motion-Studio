"""E6 character render: loads out/e6/char/e6_character.npz (from e6_character_demo.py) and renders
the E4 body wearing JK pleated skirt + full over-knee socks + boot shafts in Cycles CPU (native
armature deformation with Preserve Volume = dual quaternion).

Run: blender -b -t 4 --factory-startup --python-exit-code 1 -P workbench/body-gt/e6_blender_character.py -- \
        --npz workbench/body-gt/out/e6/char/e6_character.npz --out workbench/body-gt/out/e6/char
Use --no-render --save-blend PATH for an editable local scene without Cycles rendering.
"""
import argparse
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector


def build_armature(names, parent, rest):
    rd = bpy.data.armatures.new("Rig"); rig = bpy.data.objects.new("Rig", rd); bpy.context.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig; rig.select_set(True); bpy.ops.object.mode_set(mode="EDIT")
    for n, m in zip(names, rest, strict=True):
        b = rd.edit_bones.new(n); b.head = m[:3, 3].tolist(); b.tail = (m[:3, 3] + m[:3, 1] * 0.035).tolist(); b.align_roll(m[:3, 2].tolist())
    for i, k in enumerate(parent):
        if k >= 0 and k != i:
            rd.edit_bones[names[i]].parent = rd.edit_bones[names[k]]
    bpy.ops.object.mode_set(mode="OBJECT")
    return rig


def apply_pose(rig, names, parent, rest, target):
    for i, name in enumerate(names):
        p = parent[i]; local_rest = Matrix(rest[i])
        reference = Matrix(target[p]) @ Matrix(rest[p]).inverted() @ local_rest if (p >= 0 and p != i) else local_rest
        rig.pose.bones[name].matrix_basis = reference.inverted() @ Matrix(target[i])
    bpy.context.view_layer.update()


def add_mesh(name, V, F, ids, ws, names, rig, mats, fmat, posed_ref):
    Fl = [list(map(int, f)) for f in F]   # object array: quads and/or tris (toe-cap faces)
    me = bpy.data.meshes.new(name); me.from_pydata(V.tolist(), [], Fl); me.update()
    for m in mats: me.materials.append(m)
    if fmat is not None:
        for poly, mi in zip(me.polygons, fmat):
            poly.material_index = int(mi)
    ob = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(ob)
    for n in np.unique(ids):
        if int(n) >= 0:
            ob.vertex_groups.new(name=names[int(n)])
    for i in range(len(ids)):
        for j, w in zip(ids[i], ws[i], strict=True):
            if w > 1e-5 and int(j) >= 0:
                ob.vertex_groups[names[int(j)]].add([i], float(w), "REPLACE")
    mod = ob.modifiers.new("Armature", "ARMATURE"); mod.object = rig
    mod.use_deform_preserve_volume = True; mod.use_vertex_groups = True; mod.use_bone_envelopes = False
    for p_ in me.polygons: p_.use_smooth = True   # smooth shading (sock toe cap cone, tubes, skirt)
    dg = bpy.context.evaluated_depsgraph_get(); eo = ob.evaluated_get(dg); em = eo.to_mesh()
    ev = np.asarray([tuple(eo.matrix_world @ v.co) for v in em.vertices]); eo.to_mesh_clear()
    err = float(np.linalg.norm(ev - posed_ref, axis=1).max() * 1000)
    return ob, err


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    ap = argparse.ArgumentParser(); ap.add_argument("--npz", type=Path, required=True); ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--samples", type=int, default=48); ap.add_argument("--res", type=int, default=960)
    ap.add_argument("--no-render", action="store_true")
    ap.add_argument("--save-blend", type=Path, help="Save the native editable scene (new file only)")
    args = ap.parse_args(argv); args.out.mkdir(parents=True, exist_ok=True)
    if args.save_blend is not None:
        args.save_blend = args.save_blend.resolve()
        if args.save_blend.suffix.lower() != ".blend" or args.save_blend.exists():
            ap.error("--save-blend must be a new .blend file")
    z = np.load(args.npz, allow_pickle=True)
    names = z["names"].tolist(); parent = z["parents"].tolist(); rest = z["rest"]; pose = z["pose"]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    rig = build_armature(names, parent, rest); apply_pose(rig, names, parent, rest, pose)
    scn = bpy.context.scene
    scn.render.engine = "CYCLES"; scn.cycles.device = "CPU"; scn.cycles.samples = args.samples; scn.cycles.use_denoising = True
    scn.render.resolution_x = args.res; scn.render.resolution_y = int(args.res * 1.25)
    world = bpy.data.worlds.new("W"); scn.world = world; world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.86, 0.88, 0.92, 1.0); world.node_tree.nodes["Background"].inputs[1].default_value = 0.55
    try:
        scn.view_settings.view_transform = "AgX"
    except Exception:
        pass

    def mat(name, rgb, rough=0.6, metal=0.0):
        m = bpy.data.materials.new(name); m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]; b.inputs["Base Color"].default_value = (*rgb, 1.0); b.inputs["Roughness"].default_value = rough
        if "Metallic" in b.inputs: b.inputs["Metallic"].default_value = metal
        return m

    M = {"skin": mat("Skin", (0.80, 0.60, 0.50), 0.55), "sock": mat("SockNavy", (0.028, 0.045, 0.135), 0.8), "white": mat("White", (0.82, 0.82, 0.80), 0.8),
         "boot": mat("BootBrown", (0.055, 0.032, 0.02), 0.42), "lining": mat("Lining", (0.02, 0.018, 0.015), 0.8),
         "skirt": mat("SkirtNavy", (0.03, 0.045, 0.14), 0.85), "floor": mat("Floor", (0.55, 0.57, 0.61), 0.9)}
    errs = {}
    V = z["body_v"]; F = z["body_tris"]
    # Match E6's measured LBS body; garment DQS is independent.
    me = bpy.data.meshes.new("Body"); me.from_pydata(V.tolist(), [], F.tolist()); me.update(); me.materials.append(M["skin"])
    body = bpy.data.objects.new("Body", me); bpy.context.collection.objects.link(body)
    ids, ws = z["body_w_idx"], z["body_w_val"]
    for n in np.unique(ids):
        if int(n) >= 0:
            body.vertex_groups.new(name=names[int(n)])
    for i in range(len(ids)):
        for j, w in zip(ids[i], ws[i], strict=True):
            if w > 1e-5 and int(j) >= 0:
                body.vertex_groups[names[int(j)]].add([i], float(w), "REPLACE")
    mod = body.modifiers.new("Armature", "ARMATURE"); mod.object = rig
    mod.use_deform_preserve_volume = False; mod.use_vertex_groups = True; mod.use_bone_envelopes = False
    body_err = None
    if "body_S" in z:
        dg = bpy.context.evaluated_depsgraph_get(); eo = body.evaluated_get(dg); em = eo.to_mesh()
        try:
            ev = np.asarray([tuple(eo.matrix_world @ v.co) for v in em.vertices])
            body_err = float(np.linalg.norm(ev - z["body_S"], axis=1).max() * 1000)
        finally:
            eo.to_mesh_clear()
    spec = {"sockR": [M["sock"], M["white"], M["sock"]], "sockL": [M["sock"], M["white"], M["sock"]],
            "bootR": [M["boot"], M["white"], M["lining"]], "bootL": [M["boot"], M["white"], M["lining"]],
            "skirt": [M["skirt"], M["white"], M["skirt"]]}
    for k, mats in spec.items():
        ob, err = add_mesh(k, z[f"{k}_V"], z[f"{k}_F"], z[f"{k}_w_idx"], z[f"{k}_w_val"], names, rig, mats, z[f"{k}_fmat"], z[f"{k}_S"])
        errs[k] = round(err, 3)
    print("[char-blender] eval-vs-stored mm:", errs, flush=True)
    print("[char-blender] objects:", [(o.name, len(o.data.polygons), [m.name for m in o.data.materials]) for o in bpy.context.scene.objects if o.type == "MESH"], flush=True)
    # floor
    zmin = float(z["body_v"][:, 2].min())
    fm = bpy.data.meshes.new("Floor"); fm.from_pydata([(-3, -3, zmin - 0.002), (3, -3, zmin - 0.002), (3, 3, zmin - 0.002), (-3, 3, zmin - 0.002)], [], [(0, 1, 2, 3)]); fm.update(); fm.materials.append(M["floor"])
    floor = bpy.data.objects.new("Floor", fm); scn.collection.objects.link(floor)
    # lights
    sun_d = bpy.data.lights.new("Sun", "SUN"); sun_d.energy = 1.7; sun_d.angle = math.radians(10)
    sun = bpy.data.objects.new("Sun", sun_d); scn.collection.objects.link(sun); sun.rotation_euler = (math.radians(52), 0, math.radians(35))
    fill_d = bpy.data.lights.new("Fill", "AREA"); fill_d.energy = 70; fill_d.size = 3.5
    fill = bpy.data.objects.new("Fill", fill_d); scn.collection.objects.link(fill); fill.location = (-2.8, -2.8, 0.8)
    fill.rotation_euler = (Vector((0, 0, -0.2)) - fill.location).to_track_quat("-Z", "Y").to_euler()
    cam_d = bpy.data.cameras.new("Cam"); cam = bpy.data.objects.new("Cam", cam_d); scn.collection.objects.link(cam); scn.camera = cam; cam_d.type = "ORTHO"
    shots = [("e6_character_full.png", Vector((0.0, 0.0, -0.03)), Vector((1.7, -4.0, 0.25)), 1.92),
             ("e6_character_outfit.png", Vector((-0.02, 0.0, -0.20)), Vector((1.8, -4.0, 0.18)), 1.18),
             ("e6_character_back.png", Vector((-0.02, 0.0, -0.20)), Vector((-1.8, 4.0, 0.18)), 1.18)]
    if args.save_blend is not None:
        # Select an inspectable initial composition, even when skipping renders.
        _, ctr, loc, scale = shots[0]
        cam_d.ortho_scale = scale; cam.location = ctr + loc
        cam.rotation_euler = (ctr - cam.location).to_track_quat("-Z", "Y").to_euler()
        args.save_blend.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(args.save_blend))
    for fn, ctr, loc, scale in ([] if args.no_render else shots):
        cam_d.ortho_scale = scale; cam.location = ctr + loc; cam.rotation_euler = (ctr - cam.location).to_track_quat("-Z", "Y").to_euler()
        scn.render.filepath = str(args.out / fn); bpy.ops.render.render(write_still=True)
    rep = {"eval_vs_stored_mm": errs, "body_skin": "LBS",
           "garment_skin": "DQS", "body_eval_vs_stored_mm": body_err,
           "blend": str(args.save_blend) if args.save_blend else None,
           "shots": [] if args.no_render else [s[0] for s in shots], "samples": args.samples, "res": args.res,
           "note": "E6 character demo render (body E4 + full socks both legs + boot shafts + procedural pleated skirt); left leg rest, right leg hip30/knee40/ankle20"}
    (args.out / "e6_character_blender.json").write_text(json.dumps(rep, indent=2) + "\n")


if __name__ == "__main__":
    main()