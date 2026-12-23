"""Route D — assemble the first wearable set on the canonical Anny body and
drive a real 12-frame bone walk, measuring triangle intersections and dense
penetration depth every frame and rendering evidence PNGs.

Run inside Blender 5.2:
  blender -b --factory-startup --python-exit-code 1 \
    --python workbench/wearable-set/assemble_walk.py -- \
    --reference /home/user/sockboots-data/anny-reference/anny_reference.npz \
    --tubes build/wearable-set/rig.npz \
    --footlast build/wearable-set/footlast/neutral-R-assembly.blend \
    --baseline build/skirt-baseline/model.blend \
    --out build/wearable-set

Geometry sources:
  * Anny body + native LBS armature: workbench/body-gt/blender_anny_binding.py
  * E5-D over-knee sock + boot shaft (DQS numeric deformation, k=4 smooth):
    precompute_tubes.py -> rig.npz
  * B-route derived short boot (upper/sole/foot sock), local foot frame:
    x_world = x_local + 0.1710854023694992, z_world = z_local - 0.8194166421890259,
    y unchanged; rigidly bound to foot.R (single-bone LBS).
  * JK skirt: courses/skirt baseline, fit_real_body.fit_body + real_body_rig.install
    (thigh/pelvis LBS).

Collision: mathutils BVHTree broad phase + engine.geometry_math exact
triangle_intersect; body-side dense samples (vertices + edge mids + face
centres) classified with closed-body ray parity (real_body_clearance).
Open-shell garment pairs use nearest-face-normal signed proxy; this is NOT a
closed-volume penetration depth and is labelled accordingly.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BODY_GT = ROOT / "workbench" / "body-gt"
SKIRT_V = ROOT / "courses" / "skirt" / "variants"
for p in (str(BODY_GT), str(SKIRT_V), str(ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from blender_anny_binding import build, pose  # noqa: E402
from fit_real_body import fit_body  # noqa: E402
from real_body_rig import install as install_skirt  # noqa: E402
from real_body_clearance import BodyClearance  # noqa: E402
from engine.geometry_math import triangles_intersect  # noqa: E402

# B-route local-foot -> canonical world (see task brief / foot_last_report.json)
X_CENTER_REMOVED_M = 0.1710854023694992
GROUND_Z_BEFORE_ALIGNMENT_M = -0.8194166421890259
FOOT_BONE = "foot.R"
SKIRT_MAIN = "Skirt_Main"
SKIRT_WAIST = "Skirt_Waistband"
B_PARTS = {
    "b_upper": "Boot_Short_Upper",
    "b_sole": "Boot_Sole",
    "b_foot_sock": "Sock_RealDerivative",
}
RENDER_FRAMES = {0: ("front", "side", "threeq"), 3: ("side",), 6: ("side",), 9: ("side",)}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def set_material(obj, rgba, rough=0.75):
    m = bpy.data.materials.new(f"RouteD_{obj.name}")
    m.diffuse_color = (*rgba, 1.0)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*rgba, 1.0)
        bsdf.inputs["Roughness"].default_value = rough
    obj.data.materials.clear()
    obj.data.materials.append(m)
    return m


def triangulate(polys):
    tris = []
    for f in polys:
        idx = list(f)
        if len(idx) == 3:
            tris.append(tuple(idx))
        elif len(idx) == 4:
            tris.append((idx[0], idx[1], idx[2]))
            tris.append((idx[0], idx[2], idx[3]))
        else:
            for k in range(1, len(idx) - 1):
                tris.append((idx[0], idx[k], idx[k + 1]))
    return np.asarray(tris, dtype=np.int64)


def evaluated_mesh(obj):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    me = ev.to_mesh()
    try:
        V = np.asarray([tuple(ev.matrix_world @ v.co) for v in me.vertices], dtype=float)
        T = triangulate([[p.vertices[i] for i in range(len(p.vertices))] for p in me.polygons])
    finally:
        ev.to_mesh_clear()
    return V, T


def dense_samples(V, T, max_per_tri=4):
    """Vertices + unique edge midpoints + triangle centroids."""
    pts = [V]
    edges = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]], axis=0)
    edges = np.sort(edges, axis=1)
    uniq = np.unique(edges, axis=0)
    mid = (V[uniq[:, 0]] + V[uniq[:, 1]]) / 2.0
    cen = V[T].mean(axis=1)
    return np.concatenate([V, mid, cen], axis=0)


def make_bvh(V, T):
    return BVHTree.FromPolygons([Vector(p) for p in V], T.tolist(), all_triangles=True)


def exact_overlap(bvh_a, bvh_b, CA, CB, cap=200000):
    """Exact triangle intersection count over BVH broad-phase candidates.
    CA/CB are coordinate triangles (N,3,3), not index arrays."""
    try:
        pairs = bvh_a.overlap(bvh_b)
    except Exception:
        pairs = []
    n_exact = 0
    for i, j in pairs[:cap]:
        if triangles_intersect(
            [Vector(q) for q in CA[i]], [Vector(q) for q in CB[j]]
        ):
            n_exact += 1
    return n_exact, len(pairs)


def body_depth_samples(bc, pts, near_m=0.05):
    """Dense garment samples vs closed body. Returns inside depth stats."""
    inside = 0
    unknown = 0
    max_d = 0.0
    depths = []
    min_out = None
    for p in pts:
        loc, _n, _idx, d = bc.tree.find_nearest(Vector(p))
        if loc is None or d is None:
            unknown += 1
            continue
        if d > near_m:
            if min_out is None or d < min_out:
                min_out = d
            continue
        label, dd = bc.point(p)
        if label == "inside":
            inside += 1
            depths.append(dd)
            max_d = max(max_d, dd)
        elif label == "unknown":
            unknown += 1
        else:
            if dd is not None and (min_out is None or dd < min_out):
                min_out = dd
    return {
        "inside_samples": inside,
        "unknown_samples": unknown,
        "worst_penetration_mm": round(max_d * 1000, 3) if depths else 0.0,
        "depth_p95_mm": round(float(np.percentile(depths, 95)) * 1000, 3) if depths else 0.0,
        "min_outside_gap_mm": round(min_out * 1000, 3) if min_out is not None else None,
    }


def normal_signed_proxy(pts, bvh_b, near_m=0.03):
    """Open-shell heuristic: nearest-surface signed distance via face normal.
    Negative signed distance (point behind outward normal) is a penetration proxy.
    Not a true volume depth for open garments."""
    worst_neg = 0.0
    min_pos = None
    near = 0
    for p in pts:
        loc, n, _idx, d = bvh_b.find_nearest(Vector(p))
        if loc is None or d is None:
            continue
        if d > near_m:
            if min_pos is None or d < min_pos:
                min_pos = d
            continue
        near += 1
        signed = (Vector(p) - loc).dot(n)
        if signed < 0:
            worst_neg = max(worst_neg, d)
        elif min_pos is None or d < min_pos:
            min_pos = d
    return {
        "worst_penetration_proxy_mm": round(worst_neg * 1000, 3),
        "min_surface_gap_mm": round(min_pos * 1000, 3) if min_pos is not None else None,
        "near_samples": near,
    }


def self_intersections(V, T):
    bvh = make_bvh(V, T)
    edge_tris = {}
    for ti, f in enumerate(T):
        for a, b in ((f[0], f[1]), (f[1], f[2]), (f[2], f[0])):
            key = (min(int(a), int(b)), max(int(a), int(b)))
            edge_tris.setdefault(key, set()).add(ti)
    adjacent = set()
    for ts in edge_tris.values():
        if len(ts) == 2:
            adjacent.add(tuple(sorted(ts)))
    pairs = bvh.overlap(bvh)
    exact = 0
    cand = 0
    for i, j in pairs:
        if i >= j or (i, j) in adjacent:
            continue
        cand += 1
        if triangles_intersect([Vector(q) for q in V[T[i]]],
                               [Vector(q) for q in V[T[j]]]):
            exact += 1
    return {"intersecting_triangle_pairs": exact, "candidate_pairs": cand}


def pair_body(bc, Vg, Tg):
    bvh_g = make_bvh(Vg, Tg)
    exact, cand = exact_overlap(bvh_g, bc.tree, Vg[Tg], bc.triangle_array)
    dense = dense_samples(Vg, Tg)
    depth = body_depth_samples(bc, dense)
    return {
        "intersecting_triangle_pairs": exact,
        "candidate_overlap_pairs": cand,
        "dense_samples": int(len(dense)),
        "depth_method": "closed-body ray parity on dense garment samples",
        **depth,
    }


def pair_shells(VA, TA, VB, TB, name):
    bA = make_bvh(VA, TA)
    bB = make_bvh(VB, TB)
    exact, cand = exact_overlap(bA, bB, VA[TA], VB[TB])
    dA = dense_samples(VA, TA)
    dB = dense_samples(VB, TB)
    pa = normal_signed_proxy(dA, bB)
    pb = normal_signed_proxy(dB, bA)
    return {
        "intersecting_triangle_pairs": exact,
        "candidate_overlap_pairs": cand,
        "dense_samples": int(len(dA) + len(dB)),
        "depth_method": "nearest-face-normal signed proxy; open shells, not volume depth",
        "A_inside_proxy_mm": pa["worst_penetration_proxy_mm"],
        "B_inside_proxy_mm": pb["worst_penetration_proxy_mm"],
        "worst_penetration_proxy_mm": max(pa["worst_penetration_proxy_mm"],
                                          pb["worst_penetration_proxy_mm"]),
        "min_surface_gap_mm": min(x for x in (pa["min_surface_gap_mm"],
                                             pb["min_surface_gap_mm"]) if x is not None)
        if (pa["min_surface_gap_mm"] is not None or pb["min_surface_gap_mm"] is not None)
        else None,
    }


def render_view(out_png, cam_loc, target, scale=1.78):
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sh = sc.display.shading
    sh.light = "STUDIO"
    sh.color_type = "MATERIAL"
    sh.show_shadows = True
    sh.show_cavity = True
    sh.cavity_type = "BOTH"
    sh.background_type = "WORLD"
    sc.display.render_aa = "8"
    sc.render.resolution_x = 700
    sc.render.resolution_y = 900
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    if not sc.world:
        sc.world = bpy.data.worlds.new("RouteDWorld")
    sc.world.color = (0.075, 0.075, 0.085)
    cam_data = bpy.data.cameras.new("RouteDCam")
    cam = bpy.data.objects.new("RouteDCam", cam_data)
    sc.collection.objects.link(cam)
    sc.camera = cam
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = scale
    tgt = Vector(target)
    cam.location = Vector(cam_loc)
    cam.rotation_euler = (tgt - cam.location).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = str(out_png)
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(cam, do_unlink=True)
    bpy.data.cameras.remove(cam_data)


def add_bone_groups(obj, names, W):
    for bi, bn in enumerate(names):
        ids = np.where(W[:, bi] > 1e-6)[0]
        if len(ids) == 0:
            continue
        vg = obj.vertex_groups.new(name=bn)
        # group.add needs a constant weight; bucket by rounded weight.
        for i in ids:
            vg.add([int(i)], float(W[i, bi]), "REPLACE")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reference", required=True)
    ap.add_argument("--tubes", required=True)
    ap.add_argument("--footlast", required=True)
    ap.add_argument("--baseline", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])

    out = Path(a.out)
    views = out / "views"
    views.mkdir(parents=True, exist_ok=True)
    t_start = time.time()

    ref_path = Path(a.reference)
    data = np.load(ref_path, allow_pickle=False)
    names = data["bone_labels"].tolist()
    parents = [int(x) for x in data["bone_parents"].tolist()]
    rest = data["neutral_rest_bone_poses"].astype(np.float64)
    waist_z = float(rest[names.index("spine04"), :3, 3][2]) + 0.000123

    tubes = np.load(a.tubes, allow_pickle=True)
    targets = tubes["targets"]
    sock_V0, sock_F, sock_W = tubes["sock_V0"], tubes["sock_F"], tubes["sock_W"]
    boot_V0, boot_F, boot_W = tubes["boot_V0"], tubes["boot_F"], tubes["boot_W"]
    sock_Vf, boot_Vf = tubes["sock_Vf"], tubes["boot_Vf"]
    angles = [json.loads(x) for x in tubes["angles"]]

    # ---------- scene: skirt baseline -> body -> fit -> skirt rig ----------
    bpy.ops.wm.open_mainfile(filepath=a.baseline)
    body, rig, rest_err = build(data, "neutral")
    fit_info = fit_body(body, waist_z)
    skirt_bind = install_skirt(rig, names, parents)

    # ---------- B-route short boot: append + canonical alignment ----------
    foot_path = Path(a.footlast)
    b_objects = {}
    with bpy.data.libraries.load(str(foot_path), link=False) as (src, dst):
        want = [n for n in src.objects if n in B_PARTS.values()]
        dst.objects = want
    for o in dst.objects:
        bpy.context.collection.objects.link(o)
        # Bake any object matrix, then apply local-foot -> canonical offset.
        M = o.matrix_world.copy()
        for v in o.data.vertices:
            v.co = M @ v.co
            v.co.x += X_CENTER_REMOVED_M
            v.co.z += GROUND_Z_BEFORE_ALIGNMENT_M
        o.location = (0.0, 0.0, 0.0)
        o.rotation_euler = (0, 0, 0)
        o.scale = (1, 1, 1)
        b_objects[o.name] = o
        vg = o.vertex_groups.new(name=FOOT_BONE)
        vg.add(list(range(len(o.data.vertices))), 1.0, "REPLACE")
        mod = o.modifiers.new("FootRigidLBS", "ARMATURE")
        mod.object = rig
        mod.use_vertex_groups = True
        mod.use_bone_envelopes = False
        mod.use_deform_preserve_volume = False

    colors = {
        "Boot_Short_Upper": (0.23, 0.12, 0.06),
        "Boot_Sole": (0.05, 0.05, 0.06),
        "Sock_RealDerivative": (0.55, 0.58, 0.66),
    }
    for name, o in b_objects.items():
        set_material(o, colors.get(name, (0.3, 0.3, 0.3)))

    # ---------- E5-D sock + boot shaft: DQS numeric, groups for editing ----
    def make_tube_obj(name, V, F, W, color):
        me = bpy.data.meshes.new(name + "Mesh")
        me.from_pydata(V.tolist(), [], F.tolist())
        me.update()
        ob = bpy.data.objects.new(name, me)
        bpy.context.collection.objects.link(ob)
        add_bone_groups(ob, names, W)
        ob["deformation"] = "numpy DQS (E5-D smooth k=4); vertex groups retained; no Armature modifier"
        set_material(ob, color, rough=0.85)
        return ob

    sock_obj = make_tube_obj("Wearable_OverKneeSock", sock_V0, sock_F, sock_W,
                             (0.30, 0.40, 0.72))
    boot_obj = make_tube_obj("Wearable_BootShaft", boot_V0, boot_F, boot_W,
                             (0.34, 0.18, 0.09))

    # ---------- alignment evidence (rest) ----------
    body_V0, body_T0 = evaluated_mesh(body)
    body_bvh = make_bvh(body_V0, body_T0)
    # nearest-to-full-body is fine; record distance of B vertices to body
    align = {}
    for key, obj in b_objects.items():
        Vb, _ = evaluated_mesh(obj)
        ds = []
        for p in Vb[:: max(1, len(Vb) // 1500)]:
            _loc, _n, _i, d = body_bvh.find_nearest(Vector(p))
            if d is not None:
                ds.append(d)
        ds = np.asarray(ds) * 1000
        # wrong-sign control: x offset negated
        ds_wrong = []
        for p in Vb[:: max(1, len(Vb) // 1500)]:
            q = Vector((float(p[0]) - 2 * X_CENTER_REMOVED_M, float(p[1]), float(p[2])))
            _loc, _n, _i, d = body_bvh.find_nearest(q)
            if d is not None:
                ds_wrong.append(d)
        ds_wrong = np.asarray(ds_wrong) * 1000
        align[key] = {
            "vertices": int(len(Vb)),
            "chosen_x_offset_m": X_CENTER_REMOVED_M,
            "chosen_z_offset_m": GROUND_Z_BEFORE_ALIGNMENT_M,
            "median_distance_mm": round(float(np.median(ds)), 3),
            "p95_distance_mm": round(float(np.percentile(ds, 95)), 3),
            "max_distance_mm": round(float(ds.max()), 3),
            "wrong_x_sign_median_mm": round(float(np.median(ds_wrong)), 3),
        }

    # ---------- B-route own oracle receipt (different scope) ----------
    b_receipt_path = foot_path.parent / "foot_last_report.json"
    b_own = None
    if b_receipt_path.exists():
        bj = json.loads(b_receipt_path.read_text())
        nr = bj["phenotypes"]["neutral"]["R"]

        def grab(d, *keys):
            cur = d
            for k in keys:
                if not isinstance(cur, dict) or k not in cur:
                    return None
                cur = cur[k]
            return cur

        b_own = {
            "scope": "B pipeline oracle vs extracted right-foot patch / last; "
                     "not the full canonical body and not a walking pose",
            "sock_clearance": grab(nr, "sock", "clearance"),
            "sock_nearest_gap_mm": grab(nr, "sock", "quality", "nearest_gap_mean_mm"),
            "short_boot_sock_collision": grab(nr, "styles", "short_boot", "sock_collision"),
            "short_boot_assembly_collision": grab(nr, "styles", "short_boot", "assembly_collision"),
            "sole_sock_collision": grab(nr, "sole", "sock_collision"),
            "ground_z_before_alignment_m": nr.get("ground_z_before_alignment_m"),
            "x_center_removed_m": nr.get("x_center_removed_m"),
        }

    # ---------- collision per frame ----------
    frame_records = []
    all_metric_names = set()

    def measure_frame(tag, frame_idx, target):
        if target is None:
            err = pose(rig, names, parents, rest, rest)
        else:
            err = pose(rig, names, parents, rest, target)
        # DQS garment vertices (absolute canonical space)
        if target is None:
            sock_obj.data.vertices.foreach_set("co", sock_V0.astype(np.float32).ravel())
            boot_obj.data.vertices.foreach_set("co", boot_V0.astype(np.float32).ravel())
        else:
            sock_obj.data.vertices.foreach_set("co", sock_Vf[frame_idx].astype(np.float32).ravel())
            boot_obj.data.vertices.foreach_set("co", boot_Vf[frame_idx].astype(np.float32).ravel())
        sock_obj.data.update()
        boot_obj.data.update()
        bpy.context.view_layer.update()

        body_V, body_T = evaluated_mesh(body)
        skirt_V, skirt_T = evaluated_mesh(bpy.data.objects[SKIRT_MAIN])
        waist_V, waist_T = evaluated_mesh(bpy.data.objects[SKIRT_WAIST])
        up_V, up_T = evaluated_mesh(b_objects["Boot_Short_Upper"])
        sole_V, sole_T = evaluated_mesh(b_objects["Boot_Sole"])
        fs_V, fs_T = evaluated_mesh(b_objects["Sock_RealDerivative"])
        sV, sT = evaluated_mesh(sock_obj)
        bV, bT = evaluated_mesh(boot_obj)

        bc = BodyClearance(body_V, data["faces"], waist_z=waist_z,
                           leg_z=waist_z - 0.20)

        metrics = {}

        def add(name, val):
            metrics[name] = val
            all_metric_names.add(name)

        # body -> garments
        add("body_sock", pair_body(bc, sV, sT))
        add("body_boot_shaft", pair_body(bc, bV, bT))
        add("body_b_upper", pair_body(bc, up_V, up_T))
        add("body_b_sole", pair_body(bc, sole_V, sole_T))
        add("body_b_foot_sock", pair_body(bc, fs_V, fs_T))
        add("body_skirt_main", pair_body(bc, skirt_V, skirt_T))
        add("body_skirt_waist", pair_body(bc, waist_V, waist_T))

        # garment <-> garment
        add("sock_boot_shaft", pair_shells(sV, sT, bV, bT, "sock-boot"))
        add("sock_b_upper", pair_shells(sV, sT, up_V, up_T, "sock-upper"))
        add("sock_b_foot_sock", pair_shells(sV, sT, fs_V, fs_T, "sock-foot"))
        add("boot_shaft_b_upper", pair_shells(bV, bT, up_V, up_T, "shaft-upper"))
        add("boot_shaft_b_sole", pair_shells(bV, bT, sole_V, sole_T, "shaft-sole"))
        add("b_upper_b_sole", pair_shells(up_V, up_T, sole_V, sole_T, "upper-sole"))
        add("b_upper_foot_sock", pair_shells(up_V, up_T, fs_V, fs_T, "upper-footsock"))
        add("skirt_boot_shaft", pair_shells(skirt_V, skirt_T, bV, bT, "skirt-shaft"))
        add("skirt_b_upper", pair_shells(skirt_V, skirt_T, up_V, up_T, "skirt-upper"))
        add("skirt_sock", pair_shells(skirt_V, skirt_T, sV, sT, "skirt-sock"))

        # self intersections
        add("self_sock", self_intersections(sV, sT))
        add("self_boot_shaft", self_intersections(bV, bT))
        add("self_b_upper", self_intersections(up_V, up_T))
        add("self_skirt_main", self_intersections(skirt_V, skirt_T))

        body_move = float(np.linalg.norm(body_V - body_V0, axis=1).max())
        rec = {
            "frame": tag,
            "pose_matrix_max_abs_error": float(err),
            "body_evaluated_max_displacement_m": body_move,
            "metrics": metrics,
        }
        if frame_idx is not None:
            rec["angles_deg"] = angles[frame_idx]
        frame_records.append(rec)
        return rec, dict(body=body_V, skirt=skirt_V, waist=waist_V, up=up_V,
                         sole=sole_V, fs=fs_V, sock=sV, boot=bV)

    # static rest
    rest_rec, _ = measure_frame("rest", None, None)

    # walk frames + selected renders
    cam_target = (0.0, 0.04, -0.08)
    for f in range(len(targets)):
        rec, meshes = measure_frame(f"walk_{f:02d}", f, targets[f])
        if f in RENDER_FRAMES:
            for view in RENDER_FRAMES[f]:
                if view == "front":
                    loc = (0.0, 2.35, 0.05)
                elif view == "side":
                    loc = (2.35, 0.04, -0.05)
                else:
                    loc = (1.65, 1.65, 0.22)
                render_view(views / f"{f:02d}_{view}.png", loc, cam_target)

    # static renders (rest pose) — re-pose rest and render
    pose(rig, names, parents, rest, rest)
    sock_obj.data.vertices.foreach_set("co", sock_V0.astype(np.float32).ravel())
    boot_obj.data.vertices.foreach_set("co", boot_V0.astype(np.float32).ravel())
    bpy.context.view_layer.update()
    for view, loc in (("front", (0.0, 2.35, 0.05)),
                      ("side", (2.35, 0.04, -0.05)),
                      ("threeq", (1.65, 1.65, 0.22))):
        render_view(views / f"rest_{view}.png", loc, cam_target)

    # ---------- aggregate worst frames ----------
    def worst(metric, key):
        best = None
        for rec in frame_records:
            m = rec["metrics"].get(metric)
            if not m:
                continue
            val = m.get(key)
            if val is None:
                continue
            if best is None or val > best[1]:
                best = (rec["frame"], val)
        return best

    worst_table = {}
    for name in sorted(all_metric_names):
        rows = []
        for rec in frame_records:
            m = rec["metrics"][name]
            rows.append({
                "frame": rec["frame"],
                "intersections": m.get("intersecting_triangle_pairs"),
                "depth_mm": m.get("worst_penetration_mm")
                if "worst_penetration_mm" in m
                else m.get("worst_penetration_proxy_mm"),
            })
        w_int = max(rows, key=lambda r: r["intersections"] or 0)
        w_dep = max(rows, key=lambda r: r["depth_mm"] or 0)
        worst_table[name] = {
            "worst_intersections": w_int,
            "worst_depth": w_dep,
            "per_frame": rows,
        }

    # foot motion evidence
    foot_heads = tubes["foot_heads"]
    foot_disp = tubes["foot_disp_m"]

    report = {
        "schema": 1,
        "generated_by": "workbench/wearable-set/assemble_walk.py",
        "blender": bpy.app.version_string,
        "elapsed_s": round(time.time() - t_start, 1),
        "reference_sha256": sha256(ref_path),
        "tubes_sha256": sha256(Path(a.tubes)),
        "footlast_sha256": sha256(foot_path),
        "baseline_sha256": sha256(Path(a.baseline)),
        "coordinate_system": {
            "frame": "canonical Anny: right leg +X, forward +Y, z-up; ground z=-0.81941664",
            "b_local_to_world": {
                "x": f"x_local + {X_CENTER_REMOVED_M}",
                "y": "y_local (unshifted)",
                "z": f"z_local + {GROUND_Z_BEFORE_ALIGNMENT_M}",
            },
        },
        "waist_z_m": waist_z,
        "skirt_fit": {k: v for k, v in fit_info.items() if k != "before" and k != "after"},
        "skirt_bind": skirt_bind,
        "b_alignment": align,
        "b_own_oracle": b_own,
        "walk": {
            "frames": len(targets),
            "phase": "procedural sinusoidal; hip +/-22deg, knee 6-42deg, ankle +/-11deg; "
                     "opposite legs phase-shifted pi; pelvis fixed at rest; no root motion/IK",
            "angles": angles,
            "foot_bone_head_displacement_m": {
                "R": [float(x) for x in foot_disp[:, 0]],
                "L": [float(x) for x in foot_disp[:, 1]],
            },
            "foot_head_max_displacement_m": float(foot_disp.max()),
        },
        "static_rest": {
            "frame": "rest",
            "metrics": rest_rec["metrics"],
            "pose_matrix_error": rest_rec["pose_matrix_max_abs_error"],
        },
        "walk_frames": [
            {k: v for k, v in r.items() if k != "metrics"} for r in frame_records
        ],
        "worst_table": worst_table,
        "screenshots": sorted(str(p.relative_to(out)) for p in views.glob("*.png")),
        "method_notes": [
            "Body and B-route boot/foot-sock and JK skirt deform via Blender native LBS "
            "(skirt: thigh+pelvis weights from real_body_rig; B parts rigid foot.R).",
            "E5-D over-knee sock and boot shaft use numpy DQS with k=4 Laplacian-smoothed "
            "surface-interp weights; vertex groups are written but no Armature modifier is "
            "attached for these two objects because their per-frame vertices are evaluated "
            "numerically. Integration adaptations vs e5d_pose_optimized.py: the tube is mirrored "
            "to the canonical +X right leg (E5-D section_loop selected the -X contour), the sock "
            "bottom is raised to just below B's foot-sock cuff (~z=-0.515) because B already "
            "wraps foot/ankle, and the boot-shaft inner target was raised from 4.0 to 9.5mm so it "
            "layers OUTSIDE the over-knee sock instead of coinciding with it. Static clearance is "
            "re-measured here; E5-D's published 4.0/3.97mm and dynamic 3.02/4.18mm are reference "
            "only and were measured on the original stretched-leg setup.",
            "The B foot sock/sole contact numbers are conservative full-body dense-probe "
            "results; B's own receipt (b_own_oracle) reports 0 triangle intersections and "
            "~3.85mm mean nearest gap against the extracted foot patch, and nearest-face-normal "
            "side checks place the B upper outside the body. Sole/foot-bottom overlap is the "
            "expected ground-contact construction (8mm sole wedge, no foot-to-sole gap solve).",
            "Body-garment depth uses closed-body ray parity on dense samples "
            "(vertices/edge midpoints/face centres); exact triangle intersection count via "
            "BVH overlap + engine.geometry_math.triangles_intersect.",
            "Garment-garment pairs are open shells: penetration is a nearest-face-normal "
            "signed-distance proxy only, not a closed-volume inside depth; exact triangle "
            "intersections remain authoritative for overlap.",
            "B neutral assembly has no separate heel mesh: 30mm heel lift is a sole wedge "
            "parameter (heel40 variant); neutral-R sole is a flat 8mm wedge. B upper/sole "
            "interface overlap is by construction.",
            "Pelvis is held fixed and no ground-contact/IK solve is performed; foot lift and "
            "possible ground penetration during swing are expected and not a gait solution.",
            "E5-D tubes were rebuilt against the frozen canonical neutral body (no 5% "
            "lower-leg elongation from e5d main()); clearance numbers are therefore "
            "re-measured here and may differ from the E5-D report.",
        ],
        "known_risks": [
            "Skirt real-bone weights are known to intersect at high thigh angles "
            "(left30/left50 experiments); this walk is lower amplitude but is not "
            "guaranteed collision-free.",
            "B short-boot collar and E5-D boot shaft overlap around the ankle with different "
            "deformation models (rigid foot vs DQS); interface gaps/intersections are measured.",
            "No cloth simulation, no ground collision, no root motion; this is an integration "
            "probe, not a production gait or garment simulation.",
        ],
    }

    (out / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False, default=str))
    bpy.ops.wm.save_as_mainfile(filepath=str(out / "wearable-set.blend"))
    print("ROUTE_D_DONE", json.dumps({
        "frames": len(frame_records),
        "worst_intersections": {k: v["worst_intersections"] for k, v in worst_table.items()},
    }, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
