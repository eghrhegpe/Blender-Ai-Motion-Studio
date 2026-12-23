"""R10: knee baseline on the anime character (R-line, VRoid 99-bone body).

E8/E9 mapped Anny's knee (13,718 v, 104 bones, quad topology). The R-line body is
a different asset (4,648 v, 99 bones, VRM J_Bip naming, MToon materials), so the
question "should the E8 corrective be ported here?" needs the same measurement
first: flex the knee about an anatomical hinge derived from the skeleton, then
report the E8 principal-stretch metrics plus knee-band self-intersections.

Run:
    blender -b jk-girl-unified.blend --python r_knee_baseline.py -- --out out/r10 \
        [--angles 0,30,60,90,120] [--only-metrics]

Metrics are identical in formula to e8_target_eval.py (per-triangle deformation
gradient, SVD s1/s2). They are NOT directly comparable in magnitude to Anny:
4,648 v here vs 13,718 v there, and the band covers far fewer triangles.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "tools")]
import tri_intersect as q  # noqa: E402  -- exact edge-triangle predicate, same as E8/E9

BODY_HINTS = ("Body", "Part_Body")


def args_from_blender() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=HERE / "out" / "r10")
    p.add_argument("--angles", default="0,30,60,90,120")
    p.add_argument("--band", type=float, default=0.075, help="half-height of the knee band (m)")
    p.add_argument("--only-metrics", action="store_true")
    p.add_argument("--res", type=int, default=520)
    return p.parse_args(argv)


def pick(armature_hint="J_Bip_L_LowerLeg"):
    arm = next((o for o in bpy.data.objects if o.type == "ARMATURE" and armature_hint in o.data.bones), None)
    if arm is None:
        raise SystemExit("no armature with " + armature_hint)
    bodies = [o for o in bpy.data.objects if o.type == "MESH" and o.find_armature() == arm]
    body = max(bodies, key=lambda o: len(o.data.vertices))
    named = [o for o in bodies if o.name in BODY_HINTS]
    if named:
        body = named[0]
    return arm, body


def hinge_from_skeleton(arm):
    """Anatomical flexion hinge, derived from bones only (no world-axis assumption)."""
    bones = arm.data.bones
    L = {k: np.array(bones[f"J_Bip_L_{k}"].head_local, dtype=np.float64)
         for k in ("UpperLeg", "LowerLeg", "Foot", "ToeBase")}
    R = {k: np.array(bones[f"J_Bip_R_{k}"].head_local, dtype=np.float64) for k in ("UpperLeg", "Foot")}
    lateral = L["UpperLeg"] - R["UpperLeg"]
    lateral /= np.linalg.norm(lateral)
    anterior = L["ToeBase"] - L["LowerLeg"]
    anterior -= lateral * float(anterior @ lateral)
    anterior /= np.linalg.norm(anterior)
    up = np.cross(lateral, anterior)
    up /= np.linalg.norm(up)
    return {"knee": L["LowerLeg"], "lateral": lateral, "anterior": anterior, "up": up,
            "L": L, "R": R}


def apply_flex(arm, hinge, deg: float) -> None:
    """Rotate the lower leg about the hinge by `deg` (sign already resolved)."""
    pb = arm.pose.bones["J_Bip_L_LowerLeg"]
    pb.rotation_mode = "QUATERNION"
    knee = hinge["knee"]
    m = (Matrix.Translation(Vector(knee)) @ Matrix.Rotation(np.radians(deg), 4, Vector(hinge["lateral"]))
         @ Matrix.Translation(-Vector(knee)))
    pb.matrix = m @ pb.bone.matrix_local
    bpy.context.view_layer.update()


def world_verts(obj) -> tuple[np.ndarray, np.ndarray]:
    """Deformed world-space vertices and triangle indices of the evaluated mesh."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    me = ev.to_mesh()
    co = np.empty(len(me.vertices) * 3, dtype=np.float64)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    tri = np.empty(len(me.loop_triangles) * 3, dtype=np.int64)
    me.loop_triangles.foreach_get("vertices", tri)
    tri = tri.reshape(-1, 3)
    mv = np.array(obj.matrix_world, dtype=np.float64)
    co = co @ mv[:3, :3].T + mv[:3, 3]
    ev.to_mesh_clear()
    return co, tri


def stretch(v_rest, v_pose, tris, band):
    r0, r1, r2 = v_rest[tris[:, 0]], v_rest[tris[:, 1]], v_rest[tris[:, 2]]
    n0, n1, n2 = v_pose[tris[:, 0]], v_pose[tris[:, 1]], v_pose[tris[:, 2]]
    er = np.stack([r1 - r0, r2 - r0], 1)
    en = np.stack([n1 - n0, n2 - n0], 1)
    g = er @ er.transpose(0, 2, 1) + 1e-18 * np.eye(2)
    f = en.transpose(0, 2, 1) @ np.linalg.inv(g) @ er
    s = np.linalg.svd(f, compute_uv=False)[:, :2]
    s1 = np.clip(s[:, 0], 1e-9, None)
    s2 = np.clip(s[:, 1], 1e-9, None)
    a, b = s2[band], s1[band]
    return dict(s2_min=round(float(a.min()), 3), s2_p05=round(float(np.percentile(a, 5)), 3),
                s2_lt03=round(float((a < 0.3).mean()), 3), s1_max=round(float(b.max()), 3),
                s1_p95=round(float(np.percentile(b, 95)), 3), tris_in_band=int(band.sum()))


def band_self_intersections(v, tris, band, grid=0.01):
    idx = np.flatnonzero(band)
    if len(idx) == 0:
        return 0
    sub = tris[idx]
    used, remap = np.unique(sub, return_inverse=True)
    return int(q.self_intersections(v[used], remap.reshape(-1, 3), grid=grid)["self_intersections"])


def look_at(cam, target, distance, direction):
    d = Vector(direction).normalized()
    cam.location = Vector(target) + d * distance
    cam.rotation_euler = (Vector(target) - cam.location).to_track_quat("-Z", "Y").to_euler()


def main() -> int:
    a = args_from_blender()
    out = a.out
    out.mkdir(parents=True, exist_ok=True)
    angles = [float(x) for x in a.angles.split(",") if x.strip()]

    arm, body = pick()
    print(f"[r10] armature={arm.name} body={body.name} verts={len(body.data.vertices)}")

    # The shipped .blend is saved mid-action; clear pose so "rest" is really rest.
    if arm.animation_data:
        arm.animation_data_clear()
    for pbone in arm.pose.bones:
        pbone.matrix_basis.identity()
    bpy.context.view_layer.update()
    drift = max(float((arm.pose.bones[n].matrix.translation - Vector(arm.data.bones[n].head_local)).length)
                for n in arm.data.bones.keys())
    print(f"[r10] max bone drift after clearing pose = {drift*1000:.4f} mm")

    bones = arm.data.bones
    hinge = hinge_from_skeleton(arm)
    knee, lateral, anterior, up = hinge["knee"], hinge["lateral"], hinge["anterior"], hinge["up"]

    def apply(deg: float) -> None:
        apply_flex(arm, hinge, deg)

    # Which sign of hinge rotation actually flexes? The ankle must travel posterior and rise.
    def ankle_now() -> np.ndarray:
        bpy.context.view_layer.update()
        return np.array(arm.pose.bones["J_Bip_L_Foot"].matrix.translation, dtype=np.float64)

    rest_ankle = ankle_now()
    signs = {}
    for sign in (+1.0, -1.0):
        apply(sign * 20.0)
        moved = ankle_now() - rest_ankle
        apply(0.0)
        signs[sign] = dict(posterior_m=round(float(-moved @ anterior), 4), dz_m=round(float(moved[2]), 4),
                           moved=round(float(np.linalg.norm(moved)), 4))
    flex_sign = max(signs, key=lambda s: signs[s]["posterior_m"] + signs[s]["dz_m"])
    print(f"[r10] rest ankle {rest_ankle.round(4)} sign test {signs} -> flex_sign={flex_sign:+.0f}")

    apply(0.0)
    rest, tris = world_verts(body)
    tc = rest[tris].mean(1)
    side = 1.0 if knee[0] > 0 else -1.0
    band = (np.abs(tc[:, 2] - knee[2]) < a.band) & (tc[:, 0] * side > 0)

    report = {
        "schema": "r10-knee-baseline/v1",
        "asset": {"blend": bpy.data.filepath, "armature": arm.name, "body": body.name,
                  "verts": int(len(body.data.vertices)), "polys": int(len(body.data.polygons)),
                  "bones": int(len(bones)), "tris_in_band": int(band.sum()), "band_half_height_m": a.band},
        "hinge": {"axis": lateral.round(6).tolist(), "anterior": anterior.round(6).tolist(),
                  "up": up.round(6).tolist(), "knee": knee.round(6).tolist(), "flex_sign": flex_sign},
        "sign_test": {f"{k:+.0f}": v for k, v in signs.items()},
        "pose_reset": {"max_bone_drift_mm": round(drift * 1000.0, 5),
                       "cleared_action": True, "band_side_sign": 1.0 if knee[0] > 0 else -1.0},
        "poses": {},
    }
    print(f"[r10] band tris={band.sum()} of {len(tris)}")

    for deg in angles:
        apply(flex_sign * deg)
        posed, tris2 = world_verts(body)
        assert tris2.shape == tris.shape
        row = stretch(rest, posed, tris, band)
        row["knee_band_self_intersections"] = band_self_intersections(posed, tris, band)
        row["ankle_posterior_m"] = round(float(-(ankle_now() - rest_ankle) @ anterior), 4)
        row["ankle_dz_m"] = round(float((ankle_now() - rest_ankle)[2]), 4)
        report["poses"][str(int(deg))] = row
        np.save(out / f"posed_{int(deg)}.npy", posed.astype(np.float32))
        print(f"[r10] {int(deg):3d} deg s2_min={row['s2_min']} s2_p05={row['s2_p05']} s1_max={row['s1_max']} "
              f"lt03={row['s2_lt03']} self_int={row['knee_band_self_intersections']}")

    np.save(out / "rest.npy", rest.astype(np.float32))
    np.save(out / "tris.npy", tris.astype(np.int32))
    (out / "r10_knee_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    if not a.only_metrics:
        render_shots(arm, body, knee, side, out, angles, flex_sign, a.res, apply)
    print("[r10] done ->", out)
    return 0


def render_shots(arm, body, knee, side, out, angles, flex_sign, res, apply, prefix="r10_knee", before_shot=None):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "SINGLE"
    scene.display.shading.single_color = (0.82, 0.79, 0.75)
    scene.display.shading.show_cavity = True
    scene.display.shading.cavity_type = "BOTH"
    scene.render.resolution_x = res
    scene.render.resolution_y = int(res * 0.95)
    scene.render.film_transparent = False
    cam_data = bpy.data.cameras.get("R10Cam") or bpy.data.cameras.new("R10Cam")
    cam = bpy.data.objects.get("R10CamObj") or bpy.data.objects.new("R10CamObj", cam_data)
    if cam.name not in scene.collection.objects:
        scene.collection.objects.link(cam)
    scene.camera = cam
    cam.data.type = "PERSP"
    cam.data.lens = 85.0
    target = Vector((knee[0], knee[1], knee[2]))
    views = {"side": (1.0 * side, -0.06, 0.02), "inner": (-0.55 * side, -0.75, 0.25)}
    for deg in angles:
        apply(flex_sign * deg)
        if before_shot is not None:
            before_shot(deg)
        for name, direction in views.items():
            look_at(cam, target, 0.95, direction)
            scene.render.filepath = str(out / f"{prefix}_{int(deg)}_{name}.png")
            bpy.ops.render.render(write_still=True)
    apply(0.0)


if __name__ == "__main__":
    raise SystemExit(main())