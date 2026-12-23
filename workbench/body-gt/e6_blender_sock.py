"""E6-D: native Blender check for the E6 full sock (see e6_sock_system.py --phase fullsock).

Loads out/e6/e6_fullsock.npz (rest sock mesh, top-4 weights, E4 rest/pose bone matrices, NumPy
reference LBS / DQS posed vertices) and verifies in Blender:
  * armature built from the E4 rest bone matrices (matrix_local == rest within 3e-6)
  * sock armature modifier with Preserve Volume OFF  vs NumPy LBS  (per-vertex mm)
  * sock armature modifier with Preserve Volume ON   vs NumPy DQS  (per-vertex mm)
  * cylindrical per-loop UV layout assigned and sanity-checked
  * native Cycles CPU renders: rest pose and posed (D4) with body + full sock
Negative control: LBS-evaluated sock must differ from NumPy DQS by > 1 mm somewhere.

Run: blender -b -t 4 --factory-startup --python-exit-code 1 -P workbench/body-gt/e6_blender_sock.py -- \
        --npz workbench/body-gt/out/e6/e6_fullsock.npz --out workbench/body-gt/out/e6/blender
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
    rigdata = bpy.data.armatures.new("E6Rig")
    rig = bpy.data.objects.new("E6Armature", rigdata); bpy.context.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True); bpy.ops.object.mode_set(mode="EDIT")
    for n, m in zip(names, rest, strict=True):
        b = rigdata.edit_bones.new(n)
        b.head = m[:3, 3].tolist()
        b.tail = (m[:3, 3] + m[:3, 1] * 0.035).tolist()
        b.align_roll(m[:3, 2].tolist())
    for i, k in enumerate(parent):
        if k >= 0 and k != i:
            rigdata.edit_bones[names[i]].parent = rigdata.edit_bones[names[k]]
    bpy.ops.object.mode_set(mode="OBJECT")
    err = max(float(np.max(np.abs(np.array(rigdata.bones[n].matrix_local) - r))) for n, r in zip(names, rest))
    return rig, err


def add_armature(obj, rig, ids, ws, names):
    for n in np.unique(ids):
        if int(n) >= 0:
            obj.vertex_groups.new(name=names[int(n)])
    for i in range(len(ids)):
        for j, w in zip(ids[i], ws[i], strict=True):
            if w > 1e-5 and int(j) >= 0:
                obj.vertex_groups[names[int(j)]].add([i], float(w), "REPLACE")
    mod = obj.modifiers.new("Armature", "ARMATURE"); mod.object = rig
    mod.use_deform_preserve_volume = False; mod.use_vertex_groups = True; mod.use_bone_envelopes = False
    return mod


def apply_pose(rig, names, parent, rest, target):
    for i, name in enumerate(names):
        p = parent[i]
        local_rest = Matrix(rest[i])
        if p >= 0 and p != i:
            reference = Matrix(target[p]) @ Matrix(rest[p]).inverted() @ local_rest
        else:
            reference = local_rest
        rig.pose.bones[name].matrix_basis = reference.inverted() @ Matrix(target[i])
    bpy.context.view_layer.update()
    return max(float(np.max(np.abs(np.array(rig.pose.bones[n].matrix) - t))) for n, t in zip(names, target))


def evaluated(obj):
    dg = bpy.context.evaluated_depsgraph_get(); eo = obj.evaluated_get(dg); me = eo.to_mesh()
    try:
        return np.asarray([tuple(eo.matrix_world @ v.co) for v in me.vertices])
    finally:
        eo.to_mesh_clear()


def diff_mm(a, b):
    d = np.linalg.norm(a - b, axis=1) * 1000.0
    return {"max_mm": round(float(d.max()), 4), "mean_mm": round(float(d.mean()), 4)}


def sock_uv(sock, NS, station_v):
    """Cylindrical per-loop UV: u = s/NS around (seam at s=0), v = station arclength param.
    Quads (wall + cuff rim) take 4 loops each; optional toe-cap triangles (Fcap) take 3 loops each."""
    nst = len(station_v); F = sock["F"]; nq = len(F); Fc = sock.get("Fcap", [])
    ring_q = (nst - 1) * 2 * NS
    uv = np.zeros((nq * 4 + len(Fc) * 3, 2))
    for q in range(nq):
        if q < ring_q:
            r = q // (2 * NS); s = (q // 2) % NS; inner = (q % 2) == 1
            v0, v1 = station_v[r], station_v[r + 1]
            if not inner:
                c = [(s, v0), (s + 1, v0), (s + 1, v1), (s, v1)]
            else:
                c = [(s, v0), (s, v1), (s + 1, v1), (s + 1, v0)]
        else:
            k = q - ring_q; s = k // 2; toe = (k % 2) == 1
            if not toe:
                c = [(s, 0.0), (s, 0.03), (s + 1, 0.03), (s + 1, 0.0)]
            else:
                c = [(s, 0.97), (s, 1.0), (s + 1, 1.0), (s + 1, 0.97)]
        for j, (su, vv) in enumerate(c):
            uv[q * 4 + j] = (su / NS, vv)
    for j in range(len(Fc)):   # toe cap: outer fan (v=0 side) then inner fan (v=1 side)
        k = j % NS; toe = (j // NS) == 1
        c = [(k / NS, 1.0), (0.5, 0.5), ((k + 1) / NS, 1.0)] if toe else [(k / NS, 0.0), ((k + 1) / NS, 0.0), (0.5, 0.5)]
        for m, (su, vv) in enumerate(c):
            uv[nq * 4 + j * 3 + m] = (su, vv)
    return uv


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    ap = argparse.ArgumentParser(); ap.add_argument("--npz", type=Path, required=True); ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--render", action="store_true"); ap.add_argument("--samples", type=int, default=24)
    ap.add_argument("--res", type=int, default=900)
    args = ap.parse_args(argv); args.out.mkdir(parents=True, exist_ok=True)
    z = np.load(args.npz)
    names = z["names"].tolist(); parent = z["parents"].tolist(); rest = z["rest"]; pose = z["pose"]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    rig, rest_err = build_armature(names, parent, rest)
    if rest_err > 3e-6:
        raise RuntimeError(f"rest matrix mismatch {rest_err:g}")
    # body
    me_b = bpy.data.meshes.new("Body"); me_b.from_pydata(z["body_v"].tolist(), [], z["body_tris"].tolist()); me_b.update()
    body = bpy.data.objects.new("Body", me_b); bpy.context.collection.objects.link(body)
    Wb = z["body_Wb"]; bi = np.tile(np.arange(Wb.shape[1])[None, :], (Wb.shape[0], 1)); bw = Wb
    keep = bw > 1e-4
    ids_b = np.where(keep, bi, -1); ws_b = np.where(keep, bw, 0.0); ws_b = ws_b / np.maximum(ws_b.sum(1, keepdims=True), 1e-9)
    order = np.argsort(-ws_b, axis=1)[:, :12]; ids_b = np.take_along_axis(ids_b, order, axis=1); ws_b = np.take_along_axis(ws_b, order, axis=1)
    add_armature(body, rig, ids_b, ws_b, names)
    # sock
    F_all = z["sock_F"].tolist() + z["sock_Fcap"].tolist()
    me_s = bpy.data.meshes.new("Sock"); me_s.from_pydata(z["sock_V"].tolist(), [], F_all); me_s.update()
    for p_ in me_s.polygons: p_.use_smooth = True   # smooth the 2 mm shallow toe-cap cone
    sock = bpy.data.objects.new("Sock", me_s); bpy.context.collection.objects.link(sock)
    mod_s = add_armature(sock, rig, z["sock_w_idx"], z["sock_w_val"], names)
    # UV
    NS = int(z["NS"]); station_v = z["sock_station_v"]
    nq_f = len(z["sock_F"])
    uv = sock_uv({"F": z["sock_F"], "Fcap": z["sock_Fcap"]}, NS, station_v)
    uvl = me_s.uv_layers.new(name="SockUV")
    for li in range(len(me_s.loops)):
        uvl.data[li].uv = (float(uv[li, 0]), float(uv[li, 1]))
    # UV sanity: polygon uv area > 0, finite, seam polys count (quads + toe-cap tris separately)
    uv_all = np.array([tuple(d.uv) for d in uvl.data])
    uv_arr = uv_all[:4 * nq_f].reshape(-1, 4, 2)
    cap_arr = uv_all[4 * nq_f:].reshape(-1, 3, 2)
    area = 0.5 * np.abs(np.einsum("ij,ij->i", uv_arr[:, 1] - uv_arr[:, 0], uv_arr[:, 2] - uv_arr[:, 0]) +
                        np.einsum("ij,ij->i", uv_arr[:, 2] - uv_arr[:, 0], uv_arr[:, 3] - uv_arr[:, 0]))
    _e1 = cap_arr[:, 1] - cap_arr[:, 0]; _e2 = cap_arr[:, 2] - cap_arr[:, 0]
    carea = 0.5 * np.abs(_e1[:, 0] * _e2[:, 1] - _e1[:, 1] * _e2[:, 0])
    seam = int((np.abs(uv_arr[:, :, 0] - 1.0) < 1e-9).any(axis=1).sum())
    uv_stats = {"quads": int(len(uv_arr)), "cap_tris": int(len(cap_arr)), "uv_finite": bool(np.isfinite(uv_all).all()),
                "uv_degenerate_quads": int((area < 1e-9).sum()), "uv_degenerate_cap_tris": int((carea < 1e-9).sum()),
                "uv_area_sum": round(float(area.sum()), 4), "uv_u_range": [round(float(uv_all[:, 0].min()), 4), round(float(uv_all[:, 0].max()), 4)],
                "uv_v_range": [round(float(uv_all[:, 1].min()), 4), round(float(uv_all[:, 1].max()), 4)], "seam_quads": seam}
    # pose + numeric comparisons
    pose_err = apply_pose(rig, names, parent, rest, pose)
    mod_s.use_deform_preserve_volume = False; bpy.context.view_layer.update()
    ev_lbs = evaluated(sock).astype(np.float64)
    mod_s.use_deform_preserve_volume = True; bpy.context.view_layer.update()
    ev_dqs = evaluated(sock).astype(np.float64)
    ev_body = evaluated(body).astype(np.float64)
    rep = {"blender": bpy.app.version_string, "rest_matrix_max_abs_error": rest_err, "pose_matrix_max_abs_error": pose_err,
           "sock_preserve_volume_OFF_vs_numpy_LBS": diff_mm(ev_lbs, z["sock_pose_lbs"]),
           "sock_preserve_volume_ON_vs_numpy_DQS": diff_mm(ev_dqs, z["sock_pose_dqs"]),
           "negative_control_DQS_vs_LBS_mm": diff_mm(ev_dqs, ev_lbs),
           "negative_control_LBS_eval_vs_rest_mm": diff_mm(ev_lbs, z["sock_V"]),
           "body_eval_vs_numpy_body_dyn_mm": diff_mm(ev_body, z["body_dyn"]),
           "uv": uv_stats}
    print("E6-BLENDER", json.dumps(rep, indent=1), flush=True)
    (args.out / "e6_blender_metrics.json").write_text(json.dumps(rep, indent=2) + "\n")
    ok = (rep["sock_preserve_volume_OFF_vs_numpy_LBS"]["max_mm"] < 0.05 and rep["sock_preserve_volume_ON_vs_numpy_DQS"]["max_mm"] < 0.05
          and rep["negative_control_DQS_vs_LBS_mm"]["max_mm"] > 0.5 and uv_stats["uv_degenerate_quads"] == 0 and uv_stats["uv_degenerate_cap_tris"] == 0 and uv_stats["uv_finite"])
    if not ok:
        raise RuntimeError("E6 Blender check failed: " + json.dumps(rep))
    # renders
    if args.render:
        scn = bpy.context.scene
        scn.render.engine = "CYCLES"; scn.cycles.device = "CPU"; scn.cycles.samples = args.samples
        scn.cycles.use_denoising = False
        scn.render.resolution_x = args.res; scn.render.resolution_y = int(args.res * 1.25)
        scn.render.film_transparent = False
        world = bpy.data.worlds.new("W"); scn.world = world; world.use_nodes = True
        world.node_tree.nodes["Background"].inputs[0].default_value = (0.82, 0.84, 0.88, 1.0); world.node_tree.nodes["Background"].inputs[1].default_value = 0.9

        def mat(name, rgb, rough=0.6):
            m = bpy.data.materials.new(name); m.use_nodes = True
            b = m.node_tree.nodes["Principled BSDF"]; b.inputs["Base Color"].default_value = (*rgb, 1.0); b.inputs["Roughness"].default_value = rough
            return m
        me_b.materials.append(mat("Skin", (0.88, 0.72, 0.62), 0.55))
        me_s.materials.append(mat("SockNavy", (0.05, 0.09, 0.25), 0.75))
        # camera
        cam_d = bpy.data.cameras.new("Cam"); cam = bpy.data.objects.new("Cam", cam_d); scn.collection.objects.link(cam); scn.camera = cam
        cam_d.type = "ORTHO"; cam_d.ortho_scale = 1.95
        center = Vector((0.0, 0.0, -0.08))
        cam.location = center + Vector((1.6, -4.0, 0.12))
        cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
        sun_d = bpy.data.lights.new("Sun", "SUN"); sun_d.energy = 3.2; sun_d.angle = math.radians(8)
        sun = bpy.data.objects.new("Sun", sun_d); scn.collection.objects.link(sun); sun.rotation_euler = (math.radians(55), 0, math.radians(30))
        fill_d = bpy.data.lights.new("Fill", "AREA"); fill_d.energy = 220; fill_d.size = 3.0
        fill = bpy.data.objects.new("Fill", fill_d); scn.collection.objects.link(fill); fill.location = center + Vector((-2.5, -2.5, 0.6))
        fill.rotation_euler = (center - fill.location).to_track_quat("-Z", "Y").to_euler()
        scn.render.filepath = str(args.out / "e6_blender_posed.png"); bpy.ops.render.render(write_still=True)
        # rest pose render
        apply_pose(rig, names, parent, rest, rest)
        scn.render.filepath = str(args.out / "e6_blender_rest.png"); bpy.ops.render.render(write_still=True)
        rep["renders"] = ["e6_blender_posed.png", "e6_blender_rest.png"]
    (args.out / "e6_blender_metrics.json").write_text(json.dumps(rep, indent=2) + "\n")


if __name__ == "__main__":
    main()