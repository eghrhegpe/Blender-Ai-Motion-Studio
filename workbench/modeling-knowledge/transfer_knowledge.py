# -*- coding: utf-8 -*-
"""Knowledge-transfer experiment: same SectionContour + leather-band builder
produces a bracelet, choker and waist belt by changing only section targets,
plane parameters, width/thickness and assembly composition.

Run (Blender 5.2 LTS):
  blender -b -P workbench/modeling-knowledge/transfer_knowledge.py -- \
      --character /home/user/motion-studio-sockboots/build/round5/jk-girl-unified.blend \
      --out-dir /home/user/motion-studio-sockboots/build/modeling-knowledge
"""
from __future__ import annotations
import argparse, json, math, os, sys, time
from datetime import datetime, timezone
import bpy
import numpy as np
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import mk_lib as mk


def make_contour(targets, origin, axis, *, up_hint, max_radius, half_w, n_rows=5,
                 n_angles=360, smooth_sigma=4.0, dilation=2, center=None):
    origin = np.asarray(origin, dtype=float)
    n, e1, e2 = mk.plane_basis_from_axis(axis, up_hint=up_hint)
    if center is None:
        # bbox centre of all section crossings is robust against uneven triangle
        # density (vertex-mean is pulled toward dense folds / cloth layers).
        seg = mk.collect_section_segments(list(targets), origin, e1, e2, n,
                                          np.zeros(2), max_radius)
        pts = seg.reshape(-1, 2)
        uv = 0.5 * (pts.min(axis=0) + pts.max(axis=0))
    else:
        uv = np.asarray(center, dtype=float)
    rows = np.linspace(-half_w, half_w, n_rows)
    con = mk.SectionContour(list(targets), origin, e1, e2, n, uv, rows,
                            n_angles=n_angles, smooth_sigma=smooth_sigma,
                            max_radius=max_radius, dilation=dilation)
    return con, (n, e1, e2, uv)


def mat_from_local(n, e1, e2, origin, uv, height, offset):
    """Frame on the outer surface: local X=tangent, local Y=limb axis, local Z=normal."""
    p_uv = np.asarray(uv) + offset * np.asarray(n)
    pos = origin + height * np.asarray(e2) + p_uv[0] * e1 + p_uv[1] * np.asarray(n)
    # normal in world
    nvec = p_uv - np.asarray(uv)
    nvec = nvec / max(np.linalg.norm(nvec), 1e-12)
    # convert from (e1,e2) local plane to world: e1/e2 are world vectors from plane_basis
    raise RuntimeError("placeholder")


def world_frame_from_plane(n_world, e1_world, e2_world, t_world, nvec_uv):
    """Map a point's (u,v) normal/tangent into world and build a 4x4 frame."""
    nvec = nvec_uv[0] * e1_world + nvec_uv[1] * e2_world
    nvec = nvec / max(np.linalg.norm(nvec), 1e-12)
    # local tangent around the section is perpendicular to axis and normal
    return nvec


def surface_frame(contour, height, theta, offset):
    """World position + orthonormal (tangent, axis, normal) frame at outer surface."""
    uv = contour.offset_uv_scalar(height, theta, offset)
    n_uv = contour.normal_at_height(height, theta)[0]
    p = contour.origin0 + height * contour.axis + uv[0] * contour.e1 + uv[1] * contour.e2
    n = n_uv[0] * contour.e1 + n_uv[1] * contour.e2
    n = n / np.linalg.norm(n)
    t = np.cross(contour.axis, n)
    t = t / np.linalg.norm(t)
    return p, t, n


def frame_matrix(p, t, axis, n, scale=1.0):
    return Matrix((
        (t[0] * scale, axis[0] * scale, n[0] * scale, p[0]),
        (t[1] * scale, axis[1] * scale, n[1] * scale, p[1]),
        (t[2] * scale, axis[2] * scale, n[2] * scale, p[2]),
        (0.0, 0.0, 0.0, 1.0),
    ))


def star_charm(name, coll, mat, p, t, axis, n, outer_r=0.0075, inner_r=0.0034,
               thickness=0.0014, gap=0.0009):
    prof = mk.star_profile(outer_r, inner_r, n=5, phase=math.pi / 2.0)
    ob = mk.prism_from_profile(name, prof, thickness, coll, mat)
    mk.add_bevel(ob, 0.00028, segments=2, angle_deg=35.0)
    mk.smooth_by_angle(ob, 35.0)
    # prism local Z is thickness; place its back face 0.9 mm off the band outer.
    pp = np.asarray(p) + np.asarray(n) * gap
    ob.matrix_world = frame_matrix(pp, t, axis, n, scale=1.0)
    return ob


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--character", default="/home/user/motion-studio-sockboots/build/round5/jk-girl-unified.blend")
    ap.add_argument("--out-dir", default="/home/user/motion-studio-sockboots/build/modeling-knowledge")
    a = ap.parse_args(argv)
    bpy.ops.wm.open_mainfile(filepath=a.character)
    scn = bpy.context.scene
    rig = bpy.data.objects["Armature"]
    rig.data.pose_position = "REST"
    scn.frame_set(1)
    body = bpy.data.objects["Body"]
    tops = bpy.data.objects["Tops"]
    skirt = bpy.data.objects["Skirt"]
    face = bpy.data.objects["Face"]
    hair = bpy.data.objects["Hair"]
    mats = mk.palette()
    results = {}
    coll_b = mk.ensure_collection("MK_Transfer_Bracelet")
    coll_c = mk.ensure_collection("MK_Transfer_Choker")
    coll_w = mk.ensure_collection("MK_Transfer_Belt")
    t0 = time.perf_counter()

    # ---------- 1) bracelet: same band builder on the left forearm ----------
    b = rig.data.bones["J_Bip_L_LowerArm"]
    p0 = np.array(b.head_local, dtype=float)
    p1 = np.array(b.tail_local, dtype=float)
    arm_axis = (p1 - p0) / np.linalg.norm(p1 - p0)
    arm_origin = p0 + 0.62 * (p1 - p0)
    b_con, _ = make_contour([body], arm_origin, arm_axis, up_hint=(0, 0, 1),
                            max_radius=0.060, half_w=0.007, n_rows=5, n_angles=240,
                            smooth_sigma=4.0, dilation=2)
    b_gap = 0.0015 + 0.0008
    brace, _ = mk.build_leather_band("Transfer_Bracelet_Band", b_con, coll_b, mats["leather"],
                                     width=0.014, thickness=0.0014, gap=b_gap,
                                     bevel=0.00030, row_count=7, n_theta=180)
    b_stitch = mk.add_topstitch_rows("Transfer_Bracelet_Stitch", b_con, coll_b, mats["thread"],
                                     gap=b_gap, thickness=0.0014, width=0.014,
                                     theta_range=(0.0, 2 * math.pi), n_dashes=44,
                                     rows_at=(-0.0040, 0.0040), stitch_len=0.0018,
                                     stitch_w=0.00045, stitch_h=0.00030)
    pp, tt, nn = surface_frame(b_con, 0.0, math.pi, b_gap + 0.0014)
    charm = star_charm("Transfer_Bracelet_StarCharm", coll_b, mats["brass"], pp, tt,
                       b_con.axis, nn, outer_r=0.0075, inner_r=0.0034,
                       thickness=0.0014, gap=0.0010)
    results["bracelet"] = {
        "source_bone": "J_Bip_L_LowerArm", "station": 0.62,
        "origin_m": [round(float(x), 6) for x in arm_origin],
        "parameters": {"width_mm": 14.0, "thickness_mm": 1.4, "nominal_gap_mm": 1.5,
                       "construction_gap_mm": 2.3, "n_theta": 180, "rows": 7},
        "band_metrics": mk.object_metrics(brace, check_self=True),
        "charm_metrics": mk.object_metrics(charm, check_self=True),
        "band_vs_body_exact": mk.exact_intersections(brace, body),
        "band_vs_body_min_distance": mk.surface_min_distance(brace, body),
        "stitch_vs_body_exact": mk.exact_intersections(b_stitch, body),
        "charm_vs_body_exact": mk.exact_intersections(charm, body),
        "band_vs_charm_exact": mk.exact_intersections(brace, charm),
    }

    # ---------- 2) choker: sits over the shirt collar just below the chin ----------
    # Probing showed at z=1.37 Body only covers the back half of the neck while
    # Face covers the throat/chin front to y=-85 mm; a Body-only ring at z=1.374
    # hid inside Face, and a ring hugging the chin looked like a chin strap.
    # Below z=1.352 Face is absent and Tops collar + Body neck form the visible
    # surface, so target their union: a normal choker worn over the collar.
    c_origin = np.array([0.0, 0.0, 1.347])
    c_con, c_aux = make_contour([body, tops], c_origin, (0, 0, 1), up_hint=(0, 1, 0),
                                max_radius=0.12, half_w=0.004, n_rows=7, n_angles=260,
                                smooth_sigma=8.0, dilation=6)
    c_gap = 0.0015 + 0.0025
    choke, _ = mk.build_leather_band("Transfer_Choker_Band", c_con, coll_c, mats["leather_dark"],
                                     width=0.008, thickness=0.0014, gap=c_gap,
                                     bevel=0.00030, row_count=7, n_theta=220)
    pp, tt, nn = surface_frame(c_con, 0.0, -math.pi / 2.0, c_gap + 0.0014)
    c_charm = star_charm("Transfer_Choker_StarPendant", coll_c, mats["brass"], pp, tt,
                         c_con.axis, nn, outer_r=0.0070, inner_r=0.0032,
                         thickness=0.0015, gap=0.0012)
    results["choker"] = {
        "parameters": {"width_mm": 8.0, "thickness_mm": 1.4, "nominal_gap_mm": 1.5,
                       "construction_gap_mm": 4.0, "n_theta": 220, "rows": 7,
                       "targets": ["Body", "Tops"],
                       "origin_m": c_origin.tolist(),
                       "section_center_uv_m": [round(float(x), 5) for x in c_con.center_uv]},
        "band_metrics": mk.object_metrics(choke, check_self=True),
        "pendant_metrics": mk.object_metrics(c_charm, check_self=True),
        "band_vs_body_exact": mk.exact_intersections(choke, body),
        "band_vs_face_exact": mk.exact_intersections(choke, face),
        "band_vs_tops_exact": mk.exact_intersections(choke, tops),
        "band_vs_hair_exact": mk.exact_intersections(choke, hair),
        "band_vs_body_min_distance": mk.surface_min_distance(choke, body),
        "band_vs_face_min_distance": mk.surface_min_distance(choke, face),
        "band_vs_tops_min_distance": mk.surface_min_distance(choke, tops),
        "pendant_vs_body_exact": mk.exact_intersections(c_charm, body),
        "pendant_vs_face_exact": mk.exact_intersections(c_charm, face),
        "pendant_vs_tops_exact": mk.exact_intersections(c_charm, tops),
    }

    # ---------- 3) waist belt: same builder, open band + buckle frame/prong ----------
    w_origin = np.array([0.0, 0.004, 1.005])
    theta_b = -math.pi / 2.0  # front (-Y)
    w_con, w_aux = make_contour([body, tops, skirt], w_origin, (0, 0, 1), up_hint=(0, 1, 0),
                                max_radius=0.175, half_w=0.014, n_rows=9, n_angles=360,
                                smooth_sigma=4.0, dilation=3)
    w_gap = 0.0020 + 0.0020
    # Closed loop belt: the buckle is seated on the outer face instead of cutting
    # a wide free-gap that would flap away from the loose knit vest.
    belt, _ = mk.build_leather_band("Transfer_Belt_Band", w_con, coll_w, mats["leather"],
                                    width=0.028, thickness=0.0022, gap=w_gap,
                                    bevel=0.00042, row_count=9, n_theta=220)
    # Reuse the exact hollow-buckle builder at belt scale (1.15x).
    scale = 1.15
    frame = mk.ring_prism_from_profiles(
        "Transfer_Belt_BuckleFrame",
        mk.rounded_rect_profile(0.0240 * scale, 0.0310 * scale, 0.0050 * scale, corner_n=6),
        mk.rounded_rect_profile(0.0160 * scale, 0.0230 * scale, 0.0020 * scale, corner_n=6),
        0.0029 * scale, coll_w, mats["brass"])
    mk.add_bevel(frame, 0.00055 * scale, segments=3, angle_deg=35.0)
    mk.smooth_by_angle(frame, 35.0)
    frame_back = 0.0030
    # The torso narrows quickly with height, so a purely radial buckle plane
    # would let the band's lower edge push through the frame back. Build the
    # mount frame from the actual 3D surface tangents (theta direction and the
    # tapered vertical direction), placing the frame on the local tangent plane.
    off_outer = w_gap + 0.0022
    uv0 = w_con.offset_uv_scalar(0.0, theta_b, off_outer)
    p0 = w_con.origin0 + uv0[0] * w_con.e1 + uv0[1] * w_con.e2
    eps = 1e-3
    uvt = w_con.offset_uv_scalar(0.0, theta_b + eps, off_outer)
    uvtm = w_con.offset_uv_scalar(0.0, theta_b - eps, off_outer)
    tang = (uvt - uvtm)
    tang_w = tang[0] * w_con.e1 + tang[1] * w_con.e2
    tang_w = tang_w / np.linalg.norm(tang_w)
    uvh = w_con.offset_uv_scalar(0.006, theta_b, off_outer)
    uvhl = w_con.offset_uv_scalar(-0.006, theta_b, off_outer)
    vert_w = (0.012 * w_con.axis + (uvh[0] - uvhl[0]) * w_con.e1 + (uvh[1] - uvhl[1]) * w_con.e2)
    vert_w = vert_w / np.linalg.norm(vert_w)
    n3 = np.cross(tang_w, vert_w)
    if np.dot(n3, w_con.normal_at_height(0.0, theta_b)[0][0] * w_con.e1 +
              w_con.normal_at_height(0.0, theta_b)[0][1] * w_con.e2) < 0:
        n3 = -n3
    n3 = n3 / np.linalg.norm(n3)
    pp = p0 + n3 * frame_back
    M = frame_matrix(pp, tang_w, vert_w, n3, scale=1.0)
    frame.matrix_world = M
    # prong lying across the opening in the frame plane (local X), just in front of
    # the belt gap centre; small rotation about local Z gives the seated look.
    prong_local = mk.cylinder_between("Transfer_Belt_Prong", (0.0, 0.002, 0.00145 * scale),
                                      (1, 0, 0), 0.00070 * scale, 0.0170 * scale,
                                      coll_w, mats["brass"], n=20)
    prong_local.matrix_world = M
    results["belt"] = {
        "parameters": {"width_mm": 28.0, "thickness_mm": 2.2, "nominal_gap_mm": 2.0,
                       "construction_gap_mm": 4.0, "closed_loop": True,
                       "frame_scale": scale, "frame_back_clearance_mm": frame_back * 1000,
                       "n_theta": 220, "rows": 9, "origin_m": w_origin.tolist(),
                       "section_center_uv_m": [round(float(x), 5) for x in w_con.center_uv]},
        "band_metrics": mk.object_metrics(belt, check_self=True),
        "frame_metrics": mk.object_metrics(frame, check_self=True),
        "prong_metrics": mk.object_metrics(prong_local, check_self=True),
        "band_vs_body_exact": mk.exact_intersections(belt, body),
        "band_vs_tops_exact": mk.exact_intersections(belt, tops),
        "band_vs_skirt_exact": mk.exact_intersections(belt, skirt),
        "band_vs_min_distances_mm": {
            "body": mk.surface_min_distance(belt, body)["min_mm"],
            "tops": mk.surface_min_distance(belt, tops)["min_mm"],
            "skirt": mk.surface_min_distance(belt, skirt)["min_mm"],
        },
        "band_vs_frame_exact": mk.exact_intersections(belt, frame),
        "frame_vs_body_exact": mk.exact_intersections(frame, body),
        "frame_vs_tops_exact": mk.exact_intersections(frame, tops),
        "frame_vs_skirt_exact": mk.exact_intersections(frame, skirt),
    }

    # Transfer pieces are authored against the rest-pose reference surface and
    # are not runtime-bound; keep the rig in REST so the saved blend displays
    # them on the body rather than floating away from the posed Walk frame.
    out_blend = os.path.join(a.out_dir, "modeling-knowledge-transfer.blend")
    bpy.ops.wm.save_as_mainfile(filepath=out_blend)
    doc = {
        "schema": "modeling-knowledge-transfer/v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source_character": a.character,
        "method": "same SectionContour + build_leather_band; only targets/plane/width/thickness/gap/composition changed",
        "outputs": {"blend": out_blend, "collections": [coll_b.name, coll_c.name, coll_w.name]},
        "objects": {k: sorted([o.name for o in c.objects]) for k, c in
                    (("bracelet", coll_b), ("choker", coll_c), ("belt", coll_w))},
        "results": results,
        "total_seconds": round(time.perf_counter() - t0, 2),
    }
    json_path = os.path.join(a.out_dir, "transfer_metrics.json")
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1)
    print("MK_TRANSFER_OK", json_path, out_blend)
    for k, v in results.items():
        print(" ", k, "band_euler", v["band_metrics"]["euler_characteristic"],
              "exact", {kk: vv["pairs_exact"] for kk, vv in v.items() if kk.endswith("_exact") and isinstance(vv, dict)})


if __name__ == "__main__":
    main()
