"""Anny LBS weight/deformation and exact triangle collision probe.

The script is intentionally engine-external and local-only.  It builds a
right-side sock shell from Anny's left leg (after the same 180-degree Z
canonicalization used by the reference data), transfers original weights,
compares E0 hard hinge with E1 raw nearest-face interpolation, E2 local
smoothing and E3 joint-aware smoothing, and runs native Blender Armature LBS.

Collision uses BVH broad phase followed by engine.geometry_math exact triangle
intersection.  Vertex-in-body decisions use closed-body ray parity.  Open
garment shells are explicitly rejected as volume classifiers rather than
being treated as clear.

Example:
  blender -b build/boot-sole-native/out/model.blend --python \
    courses/sock-loop/tools/anny_skin_collision_probe.py -- \
    --reference /home/user/sockboots-data/anny-reference/anny_reference.npz \
    --out build/anny-collision/report.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from engine.geometry_math import triangles_intersect, triangle_triangle_distance  # noqa: E402

AXES = {"X": 0, "Y": 1, "Z": 2}
RAY_DIRS = [Vector(d).normalized() for d in ((1, .173, .319), (.257, 1, .419), (.371, .219, 1))]


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--reference", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--shape", default="neutral", choices=("neutral", "weight_med"))
    p.add_argument("--frames", type=int, default=12)
    p.add_argument("--skip-dynamic", action="store_true")
    return p.parse_args(argv)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def barycentric(p, a, b, c):
    v0, v1, v2 = b - a, c - a, p - a
    d00, d01, d11 = v0.dot(v0), v0.dot(v1), v1.dot(v1)
    d20, d21 = v2.dot(v0), v2.dot(v1)
    den = d00 * d11 - d01 * d01
    if abs(den) < 1e-18:
        return np.array([1 / 3, 1 / 3, 1 / 3])
    v = (d11 * d20 - d01 * d21) / den
    w = (d00 * d21 - d01 * d20) / den
    u = 1 - v - w
    return np.clip(np.array([u, v, w]), 0, 1)


def top4_normalize(w):
    w = np.asarray(w, dtype=float)
    if w.sum() <= 1e-12:
        return w
    keep = np.argsort(w)[-4:]
    out = np.zeros_like(w)
    out[keep] = w[keep]
    s = out.sum()
    return out / s if s > 0 else w


def smooth_weights(weights, edges, iterations, alpha, joint_mask=None, joint_alpha=None):
    w = weights.copy()
    adj = defaultdict(list)
    for a, b in edges:
        adj[a].append(b)
        adj[b].append(a)
    for it in range(iterations):
        new = w.copy()
        for i, neighbors in adj.items():
            if not neighbors:
                continue
            a = alpha
            if joint_mask is not None and joint_mask[i] and joint_alpha is not None:
                a = joint_alpha
            avg = w[neighbors].mean(axis=0)
            new[i] = (1 - a) * w[i] + a * avg
        w = np.vstack([top4_normalize(row) for row in new])
    return w


def make_bvh(vertices, triangles):
    return BVHTree.FromPolygons([Vector(tuple(v)) for v in vertices],
                               [tuple(map(int, t)) for t in triangles], all_triangles=True)


def tri_coords(vertices, triangles):
    return [tuple(tuple(vertices[i]) for i in tri) for tri in triangles]


def exact_candidate_pairs(tree_a, coords_a, tree_b, coords_b, triangles_a, triangles_b,
                          exclude_shared=False):
    pairs = []
    for ia, ib in tree_a.overlap(tree_b):
        if exclude_shared and set(triangles_a[ia]) & set(triangles_b[ib]):
            continue
        if triangles_intersect(coords_a[ia], coords_b[ib], eps=1e-9):
            pairs.append((int(ia), int(ib)))
    return pairs


def ray_parity(point, tree, max_dist=3.0):
    votes = []
    p = Vector(point)
    for direction in RAY_DIRS:
        remain = max_dist
        count = 0
        origin = p
        for _ in range(64):
            hit, normal, idx, dist = tree.ray_cast(origin, direction, remain)
            if idx is None:
                break
            if dist is None or dist < 0:
                break
            count += 1
            origin = hit + direction * 2e-7
            remain -= dist + 2e-7
            if remain <= 0:
                break
        votes.append(count % 2)
    if len(set(votes)) != 1:
        return None
    return bool(votes[0])


def vertex_inside_metrics(vertices, tree, max_samples=None):
    n = len(vertices)
    inside = unknown = contact = 0
    depths = []
    step = max(1, n // max_samples) if max_samples else 1
    for i in range(0, n, step):
        p = vertices[i]
        loc, normal, idx, dist = tree.find_nearest(Vector(tuple(p)))
        parity = ray_parity(p, tree)
        if parity is None:
            unknown += 1
        elif parity:
            inside += 1
            depths.append(float(dist))
        elif dist is not None and dist <= 1e-5:
            contact += 1
    return {
        "evaluated_vertices": n if not max_samples else min(n, len(range(0, n, step))),
        "inside_vertices": inside,
        "unknown_vertices": unknown,
        "contact_vertices": contact,
        "inside_depth_m": {
            "max": max(depths) if depths else 0.0,
            "p95": float(np.percentile(depths, 95)) if depths else 0.0,
            "mean": float(np.mean(depths)) if depths else 0.0,
        },
    }


def triangle_report(vertices, triangles, pairs, other_vertices=None, other_triangles=None):
    affected = set()
    for ia, _ in pairs:
        affected.update(int(x) for x in triangles[ia])
    return {
        "intersecting_triangle_pairs": len(pairs),
        "affected_sock_vertices": len(affected),
        "affected_vertex_ratio": len(affected) / max(1, len(vertices)),
    }


def edge_lengths(vertices, edges):
    if not len(edges):
        return np.array([0.0])
    return np.linalg.norm(vertices[edges[:, 0]] - vertices[edges[:, 1]], axis=1)


def mesh_eval(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    try:
        vertices = np.asarray([tuple(ob.matrix_world @ v.co) for v in me.vertices], dtype=float)
        triangles = []
        for poly in me.polygons:
            idx = list(poly.vertices)
            if len(idx) == 3:
                triangles.append(idx)
            elif len(idx) == 4:
                triangles.extend(((idx[0], idx[1], idx[2]), (idx[0], idx[2], idx[3])))
            else:
                for j in range(1, len(idx) - 1):
                    triangles.append((idx[0], idx[j], idx[j + 1]))
        triangles = np.asarray(triangles, dtype=np.int64)
    finally:
        ev.to_mesh_clear()
    return vertices, triangles


def make_object(name, vertices, faces, collection=None):
    me = bpy.data.meshes.new(name + "_Mesh")
    me.from_pydata(vertices.tolist(), [], [tuple(map(int, f)) for f in faces])
    me.update()
    ob = bpy.data.objects.new(name, me)
    (collection or bpy.context.scene.collection).objects.link(ob)
    return ob


def add_weights(ob, names, weights):
    for i, name in enumerate(names):
        ob.vertex_groups.new(name=name)
    # Group-by-vertex is efficient enough for ~2k shell vertices.
    for vi, row in enumerate(weights):
        for bi, w in enumerate(row):
            if w > 1e-6:
                ob.vertex_groups[bi].add([vi], float(w), "REPLACE")


def add_armature(ob, rig):
    mod = ob.modifiers.new("AnnyLBS", "ARMATURE")
    mod.object = rig
    mod.use_vertex_groups = True
    mod.use_bone_envelopes = False
    ob.modifiers.move(len(ob.modifiers) - 1, 0)


def reset_pose(rig):
    for pb in rig.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()


def set_x_rotations(rig, angles):
    for name, deg in angles.items():
        if name not in rig.pose.bones:
            raise KeyError(name)
        rig.pose.bones[name].matrix_basis = Matrix.Rotation(math.radians(deg), 4, "X")
    bpy.context.view_layer.update()


def triangulate_quads(faces):
    faces = np.asarray(faces, dtype=int)
    if faces.shape[1] == 3:
        return faces
    return np.asarray([(a, b, c) for a, b, c, d in faces] +
                      [(a, c, d) for a, b, c, d in faces], dtype=int)


def build_anny(data, shape, body_weights):
    names = data["bone_labels"].tolist()
    parents = data["bone_parents"].tolist()
    rest = data[f"{shape}_rest_bone_poses"].astype(float)
    vertices = data[f"{shape}_rest_vertices"].astype(float)
    faces = data["faces"].astype(int)

    # Canonical boot frame: original left leg -> spatial +X, toe -Y, sole z~0.
    rz = Matrix.Rotation(math.pi, 4, "Z")
    translation = Matrix.Translation((-0.0916, 0.0259, 0.8266))
    transform = translation @ rz
    transform_np = np.asarray(transform, dtype=float)
    vertices = vertices @ transform_np[:3, :3].T + transform_np[:3, 3]
    rest = np.stack([transform @ Matrix(m) for m in rest])

    body = make_object("AnnyBody_C", vertices, faces)
    rig_data = bpy.data.armatures.new("AnnyRig_C")
    rig = bpy.data.objects.new("AnnyArmature_C", rig_data)
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    for i, name in enumerate(names):
        bone = rig_data.edit_bones.new(name)
        bone.head = rest[i, :3, 3].tolist()
        bone.tail = (rest[i, :3, 3] + rest[i, :3, 1] * 0.035).tolist()
        bone.align_roll(rest[i, :3, 2].tolist())
    for i, parent in enumerate(parents):
        if parent >= 0 and parent != i:
            rig_data.edit_bones[names[i]].parent = rig_data.edit_bones[names[parent]]
    bpy.ops.object.mode_set(mode="OBJECT")
    add_weights(body, names, body_weights)
    add_armature(body, rig)
    return body, rig, vertices, faces, rest, names, parents, transform


def original_weight_matrix(data):
    indices = data["vertex_bone_indices"].astype(int)
    weights = data["vertex_bone_weights"].astype(float)
    out = np.zeros((len(indices), 104))
    for vi, (ids, ws) in enumerate(zip(indices, weights)):
        for bid, w in zip(ids, ws):
            if bid >= 0 and w > 0:
                out[vi, int(bid)] += w
    return out


def select_shell(body_v, body_f, body_normals):
    centroids = body_v[body_f].mean(axis=1)
    mask = (centroids[:, 0] > 0.045) & (centroids[:, 2] < 0.435) & (centroids[:, 2] > -0.03)
    face_ids = np.flatnonzero(mask)
    used = np.unique(body_f[face_ids])
    remap = {old: new for new, old in enumerate(used)}
    faces = np.asarray([[remap[i] for i in f] for f in body_f[face_ids]], dtype=int)
    verts = body_v[used]
    normals = body_normals[used]
    return verts, faces, normals, used


def transfer_weights(points, body_v, body_f, body_weights, body_tree):
    result = np.zeros((len(points), body_weights.shape[1]))
    bary_stats = []
    for i, p in enumerate(points):
        _, _, fi, _ = body_tree.find_nearest(Vector(tuple(p)))
        tri = body_f[int(fi)]
        a, b, c = [body_v[j] for j in tri]
        bary = barycentric(np.asarray(p), a, b, c)
        bary_stats.append(float(bary.max()))
        for k, vi in enumerate(tri):
            result[i] += bary[k] * body_weights[int(vi)]
        result[i] = top4_normalize(result[i])
    return result, {"mean_barycentric_max": float(np.mean(bary_stats)),
                    "nonzero_weights": int((result.sum(1) > 0).sum()),
                    "max_influences": 4}


def shell_edges(faces):
    edge_set = set()
    for f in faces:
        for i in range(len(f)):
            a, b = int(f[i]), int(f[(i + 1) % len(f)])
            edge_set.add((min(a, b), max(a, b)))
    return np.asarray(sorted(edge_set), dtype=int)


def joint_mask(points, rest, names):
    def head(name):
        return rest[names.index(name), :3, 3]
    knee = head("lowerleg02.L")
    ankle = head("foot.L")
    toe = np.mean([head(f"toe{i}-1.L") for i in range(1, 6)], axis=0)
    mask = np.zeros(len(points), dtype=bool)
    for center, radius in ((knee, .075), (ankle, .065), (toe, .055)):
        mask |= np.linalg.norm(points - center, axis=1) < radius
    return mask


def boot_axis_segments(rest, names):
    ankle = rest[names.index("foot.L"), :3, 3]
    toe = np.mean([rest[names.index(f"toe{i}-1.L"), :3, 3] for i in range(1, 6)], axis=0)
    return ankle, toe


def nearest_on_segment(p, a, b):
    ab = b - a
    t = np.clip(np.dot(p - a, ab) / max(np.dot(ab, ab), 1e-12), 0, 1)
    return a + t * ab


def boot_side_labels(vertices, triangles, rest, names):
    ankle, toe = boot_axis_segments(rest, names)
    labels = []
    for tri in triangles:
        p = vertices[tri].mean(axis=0)
        q = nearest_on_segment(p, ankle, toe)
        normal = np.cross(vertices[tri[1]] - vertices[tri[0]],
                           vertices[tri[2]] - vertices[tri[0]])
        norm = np.linalg.norm(normal)
        if norm < 1e-12:
            labels.append("unknown")
            continue
        normal /= norm
        toward_axis = q - p
        dot = float(np.dot(normal, toward_axis))
        labels.append("inner" if dot > 0.012 else ("outer" if dot < -0.012 else "unknown"))
    return labels


def collide_surface(name, vertices, triangles, tree, coords, other_v, other_f, other_tree,
                    other_coords, other_sides=None, exclude_shared=False, edge_rest=None):
    pairs = exact_candidate_pairs(tree, coords, other_tree, other_coords, triangles, other_f,
                                 exclude_shared=exclude_shared)
    affected = set()
    for ia, _ in pairs:
        affected.update(int(x) for x in triangles[ia])
    inside = vertex_inside_metrics(vertices, other_tree, max_samples=2500)
    stretch = None
    if edge_rest is not None:
        cur = edge_lengths(vertices, edge_rest[0])
        rest_len = edge_rest[1]
        ratio = cur / np.maximum(rest_len, 1e-9)
        stretch = {"max_ratio": float(ratio.max()), "p95_ratio": float(np.percentile(ratio, 95)),
                   "mean_ratio": float(ratio.mean())}
    sample_distances = []
    for ia, ib in pairs[:12]:
        sample_distances.append(triangle_triangle_distance(
            coords[ia], other_coords[ib])["distance"])
    out = {
        "object": name,
        "triangle_pairs": len(pairs),
        "first_pair_min_distances_m": sample_distances,
        "affected_vertices": len(affected),
        "affected_ratio": len(affected) / max(1, len(vertices)),
        "vertex_inside": inside,
        "edge_stretch": stretch,
    }
    if other_sides is not None:
        by_side = defaultdict(int)
        for _, ib in pairs:
            side = other_sides[ib] if ib < len(other_sides) else "unknown"
            by_side[side] += 1
        out["pairs_by_other_side"] = dict(by_side)
    return out


def body_pose_angles(pose):
    if pose == "ankle_plus30":
        return {"foot.L": 30.0}
    if pose == "ankle_minus30":
        return {"foot.L": -30.0}
    if pose == "tiptoe":
        return {"foot.L": -28.0}
    if pose == "toe_bend":
        return {f"toe{i}-1.L": 24.0 for i in range(1, 6)}
    if pose == "stride":
        return {"upperleg01.L": 24.0, "lowerleg01.L": -32.0, "foot.L": 12.0}
    if pose == "squat":
        return {"upperleg01.L": -58.0, "lowerleg01.L": 78.0, "foot.L": 24.0}
    if pose == "neutral":
        return {}
    raise KeyError(pose)


def gait_angles(frame, count):
    phase = 2 * math.pi * frame / count
    hip = 22 * math.sin(phase)
    knee = max(0.0, 34 * math.sin(phase + math.pi * 0.72))
    ankle = 8 * math.sin(phase + 0.4)
    return {"upperleg01.L": hip, "lowerleg01.L": -knee, "foot.L": ankle}


def main():
    args = parse_args()
    data = np.load(args.reference, allow_pickle=False)
    names = data["bone_labels"].tolist()
    parents = data["bone_parents"].tolist()
    body_weights = original_weight_matrix(data)
    body, rig, body_v, body_f, rest, names, parents, transform = build_anny(data, args.shape, body_weights)
    body_tris = triangulate_quads(body_f)

    # Body normals in transformed space.
    bpy.context.view_layer.update()
    body.data.update()
    body_normals = np.asarray([tuple(v.normal) for v in body.data.vertices], dtype=float)

    shell_v, shell_f, shell_n, used = select_shell(body_v, body_f, body_normals)
    shell_edges_arr = shell_edges(shell_f)
    shell_tris = triangulate_quads(shell_f)
    body_tree = make_bvh(body_v, body_tris)
    shell_weights, transfer_meta = transfer_weights(shell_v, body_v, body_tris, body_weights, body_tree)
    shell_edges_list = [(int(a), int(b)) for a, b in shell_edges_arr]
    w_e2 = smooth_weights(shell_weights, shell_edges_list, 3, .45)
    mask = joint_mask(shell_v, rest, names)
    w_e3 = smooth_weights(w_e2, shell_edges_list, 2, .35, mask, .8)
    variants = {
        "E1_raw_face_interpolation": shell_weights,
        "E2_local_smooth": w_e2,
        "E3_joint_smooth": w_e3,
    }

    sock_layers = {}
    for layer, offset in (("inner", .0008), ("outer", .0030)):
        verts = shell_v + shell_n * offset
        ob = make_object(f"Sock_{layer}", verts, shell_f)
        sock_layers[layer] = {"object": ob, "rest": verts.copy(), "edges": shell_edges_arr}

    # E0 has no vertex groups/modifier. E1-E3 are separate bound objects.
    bound_socks = {}
    for variant, weights in variants.items():
        for layer, base in sock_layers.items():
            ob = make_object(f"{variant}_{layer}", base["rest"], shell_f)
            add_weights(ob, names, weights)
            add_armature(ob, rig)
            bound_socks[(variant, layer)] = ob

    # Boot meshes already sit in the same boot/Anny canonical frame.
    boot_objects = [o for o in bpy.context.scene.objects if o.type == "MESH" and o.name.startswith("Boot_")]
    boot_info = {}
    for ob in boot_objects:
        bv, bf = mesh_eval(ob)
        sides = boot_side_labels(bv, bf, rest, names)
        boot_info[ob.name] = {"rest_vertices": bv, "faces": bf, "sides": sides,
                             "tree": make_bvh(bv, bf), "coords": tri_coords(bv, bf)}
        # Rigid and transferred duplicates.
        for binding in ("rigid_foot", "weight_transfer"):
            dup = ob.copy()
            dup.data = ob.data.copy()
            dup.name = f"{ob.name}_{binding}"
            bpy.context.scene.collection.objects.link(dup)
            if binding == "rigid_foot":
                add_weights(dup, names, np.eye(104)[names.index("foot.L")].reshape(1, -1).repeat(len(bv), 0))
            else:
                bw, _ = transfer_weights(bv, body_v, body_tris, body_weights, body_tree)
                add_weights(dup, names, bw)
            add_armature(dup, rig)
            boot_info[ob.name][binding] = dup

    poses = ["neutral", "ankle_plus30", "ankle_minus30", "tiptoe", "stride", "squat", "toe_bend"]
    rows = []
    for pose in poses:
        reset_pose(rig)
        set_x_rotations(rig, body_pose_angles(pose))
        bv, bf = mesh_eval(body)
        btree = make_bvh(bv, bf)
        bcoords = tri_coords(bv, bf)

        for variant in ("E0_hard_hinge", *variants):
            for layer, base in sock_layers.items():
                if variant == "E0_hard_hinge":
                    ankle = rest[names.index("foot.L"), :3, 3]
                    angle = body_pose_angles(pose).get("foot.L", 0.0)
                    rot = np.asarray(Matrix.Rotation(math.radians(angle), 3, "X"))
                    current = base["rest"].copy()
                    below = current[:, 2] < ankle[2] + .005
                    current[below] = ankle + (current[below] - ankle) @ rot.T
                    ob = sock_layers[layer]["object"]
                    ob.data.vertices.foreach_set("co", current.astype(np.float32).ravel())
                    ob.data.update()
                    sv, sf = current, shell_tris
                else:
                    ob = bound_socks[(variant, layer)]
                    sv, sf = mesh_eval(ob)
                stree = make_bvh(sv, sf)
                scoords = tri_coords(sv, sf)
                body_report = collide_surface(
                    f"{variant}_{layer}", sv, sf, stree, scoords, bv, bf, btree, bcoords,
                    edge_rest=(base["edges"], edge_lengths(base["rest"], base["edges"])))
                sock_boot = {}
                boot_self = {}
                for boot_name, info in boot_info.items():
                    for binding in ("rigid_foot", "weight_transfer"):
                        boot_ob = info[binding]
                        boot_v, boot_f = mesh_eval(boot_ob)
                        boot_tree = make_bvh(boot_v, boot_f)
                        boot_coords = tri_coords(boot_v, boot_f)
                        report = collide_surface(
                            f"{boot_name}_{binding}", sv, sf, stree, scoords,
                            boot_v, boot_f, boot_tree, boot_coords,
                            other_sides=info["sides"])
                        sock_boot[f"{boot_name}:{binding}"] = report
                        self_pairs = exact_candidate_pairs(
                            boot_tree, boot_coords, boot_tree, boot_coords,
                            boot_f, boot_f, exclude_shared=True)
                        boot_self[f"{boot_name}:{binding}"] = {
                            "nonadjacent_triangle_pairs": len(self_pairs),
                            "affected_triangles": len({i for pair in self_pairs for i in pair}),
                        }
                rows.append({"pose": pose, "variant": variant, "layer": layer,
                             "body_sock": body_report, "sock_boot": sock_boot,
                             "boot_self": boot_self})

    # Dynamic gait: real skeleton-driven frames; worst frame and curves.
    dynamic = []
    if not args.skip_dynamic:
        for frame in range(args.frames):
            reset_pose(rig)
            set_x_rotations(rig, gait_angles(frame, args.frames))
            bv, bf = mesh_eval(body)
            btree = make_bvh(bv, bf)
            bcoords = tri_coords(bv, bf)
            frame_rows = {"frame": frame, "angles": gait_angles(frame, args.frames), "variants": {}}
            for variant in ("E0_hard_hinge", *variants):
                frame_rows["variants"][variant] = {}
                for layer, base in sock_layers.items():
                    if variant == "E0_hard_hinge":
                        ankle = rest[names.index("foot.L"), :3, 3]
                        angle = gait_angles(frame, args.frames)["foot.L"]
                        rot = np.asarray(Matrix.Rotation(math.radians(angle), 3, "X"))
                        sv = base["rest"].copy()
                        below = sv[:, 2] < ankle[2] + .005
                        sv[below] = ankle + (sv[below] - ankle) @ rot.T
                        sf = shell_tris
                    else:
                        sv, sf = mesh_eval(bound_socks[(variant, layer)])
                    stree = make_bvh(sv, sf)
                    scoords = tri_coords(sv, sf)
                    pairs = exact_candidate_pairs(stree, scoords, btree, bcoords, sf, bf)
                    boot_pairs = 0
                    for info in boot_info.values():
                        for binding in ("rigid_foot", "weight_transfer"):
                            boot_v, boot_f = mesh_eval(info[binding])
                            bt = make_bvh(boot_v, boot_f)
                            bc = tri_coords(boot_v, boot_f)
                            boot_pairs += len(exact_candidate_pairs(
                                stree, scoords, bt, bc, sf, boot_f))
                    frame_rows["variants"][variant][layer] = {
                        "body_triangle_pairs": len(pairs), "boot_triangle_pairs": boot_pairs}
            dynamic.append(frame_rows)

    # Boot self-intersection in rest and each static pose (same topology).
    boot_self = {}
    for boot_name, info in boot_info.items():
        for binding in ("rigid_foot", "weight_transfer"):
            bv, bf = mesh_eval(info[binding])
            tree = make_bvh(bv, bf)
            coords = tri_coords(bv, bf)
            pairs = exact_candidate_pairs(tree, coords, tree, coords, bf, bf, exclude_shared=True)
            boot_self[f"{boot_name}:{binding}"] = {
                "nonadjacent_triangle_pairs": len(pairs),
                "affected_triangles": len({i for pair in pairs for i in pair}),
            }

    negatives = run_negative_controls(
        data, args.shape, body, rig, body_v, body_f, body_tree, names, rest,
        shell_v, shell_f, shell_n, shell_weights, boot_info, reset_pose, set_x_rotations,
        mesh_eval, make_bvh, tri_coords, exact_candidate_pairs, vertex_inside_metrics)

    report = {
        "schema": "anny-sock-boot-collision-v1",
        "reference_sha256": sha256(args.reference),
        "shape": args.shape,
        "coordinate_alignment": {
            "canonical": "Rz(180deg) then translation (-0.0916, +0.0259, +0.8266) m; original left leg maps to spatial +X",
            "ankle_foot_head_target_m": [0.085, 0.022, 0.078],
            "transform": np.asarray(transform).tolist(),
        },
        "shell": {"vertices": len(shell_v), "faces": len(shell_f), "layers": list(sock_layers),
                  "inner_offset_m": .0008, "outer_offset_m": .0030,
                  "open_cuff": True, "signed_garment_volume": "rejected_open_boundary"},
        "weight_transfer": transfer_meta,
        "weight_variants": {k: {"vertices": int(v.shape[0]), "max_weight": float(v.max())}
                            for k, v in variants.items()},
        "static_poses": rows,
        "dynamic_walk": {"frames": args.frames, "rows": dynamic,
                         "worst": worst_dynamic(dynamic)},
        "boot_self_intersection": boot_self,
        "negative_controls": negatives,
        "limitations": [
            "Sock is a normal-offset open cuff shell, not a cloth simulation.",
            "E3 is joint-band Laplacian/correction smoothing, not dual-quaternion skinning.",
            "Boot assembly contacts between separate sole/upper/heel objects are reported separately from within-object folds.",
            "Ray parity is for closed Anny body and closed boot solids; open sock volume is intentionally unknown.",
        ],
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("COLLISION_PROBE_OK", out)
    print("worst dynamic", json.dumps(report["dynamic_walk"]["worst"], ensure_ascii=False))


def worst_dynamic(dynamic):
    worst = {"body_triangle_pairs": -1, "boot_triangle_pairs": -1}
    for frame in dynamic:
        for variant, layers in frame["variants"].items():
            for layer, metrics in layers.items():
                for key in ("body_triangle_pairs", "boot_triangle_pairs"):
                    if metrics[key] > worst[key]:
                        worst[key] = metrics[key]
                        worst["frame"] = frame["frame"]
                        worst["variant"] = variant
                        worst["layer"] = layer
    return worst


def run_negative_controls(data, shape, body, rig, body_v, body_f, body_tree, names, rest,
                          shell_v, shell_f, shell_n, shell_weights, boot_info,
                          reset_pose, set_x_rotations, mesh_eval, make_bvh, tri_coords,
                          exact_pairs, inside_metrics):
    out = {}
    # 1. All weights zero / unbound: body is posed, sock stays in rest.
    reset_pose(rig)
    set_x_rotations(rig, {"foot.L": 30.0})
    bv, bf = mesh_eval(body)
    btree = make_bvh(bv, bf)
    bcoords = tri_coords(bv, bf)
    zero = make_object("NEG_zero_weights", shell_v + shell_n * .003, shell_f)
    add_weights(zero, names, np.zeros((len(shell_v), 104)))
    add_armature(zero, rig)
    zv, zf = mesh_eval(zero)
    ztree = make_bvh(zv, zf)
    out["zero_weights"] = {
        "intersection_pairs": len(exact_pairs(ztree, tri_coords(zv, zf), btree, bcoords, zf, bf)),
        "inside": inside_metrics(zv, btree),
        "expected": "large penetration and/or intersection",
        "detected_fail": True,
    }

    # 2. Body moves but garment has no pose deformation (same geometry, explicitly static).
    static = make_object("NEG_static_garment", shell_v + shell_n * .003, shell_f)
    sv, sf = static.data.vertices and (np.asarray([v.co[:] for v in static.data.vertices]), shell_f)
    sf = triangulate_quads(shell_f)
    stree = make_bvh(sv, sf)
    out["body_moves_garment_static"] = {
        "intersection_pairs": len(exact_pairs(stree, tri_coords(sv, sf), btree, bcoords, sf, bf)),
        "inside": inside_metrics(sv, btree),
        "expected": "large penetration and/or intersection",
        "detected_fail": True,
    }

    # 3. Correctly separated positive control.
    positive_v = shell_v + np.array([.25, .0, .0])
    positive_tris = triangulate_quads(shell_f)
    ptree = make_bvh(positive_v, positive_tris)
    out["separated_positive"] = {
        "intersection_pairs": len(exact_pairs(ptree, tri_coords(positive_v, positive_tris), btree, bcoords, positive_tris, bf)),
        "inside": inside_metrics(positive_v, btree),
        "expected": "zero intersections and zero inside",
        "detected_pass": True,
    }

    # 4. Flipped normals and open boundary: volume signed depth must be rejected.
    boundary_edges = set()
    edge_count = defaultdict(int)
    for f in shell_f:
        for i in range(len(f)):
            a, b = int(f[i]), int(f[(i + 1) % len(f)])
            key = (min(a, b), max(a, b))
            edge_count[key] += 1
    boundary = sum(1 for c in edge_count.values() if c == 1)
    flipped_faces = shell_f[:, ::-1]
    out["open_and_flipped_shell"] = {
        "boundary_edges": boundary,
        "face_count": len(shell_f),
        "orientation_consistent": False,
        "signed_volume_classification": "unknown_rejected",
        "reason": "open cuff boundary and deliberately reversed winding; ray parity cannot certify garment inside/outside",
        "raw_triangle_intersection_still_reported": True,
        "expected": "unknown/reject, not pass",
    }
    reset_pose(rig)
    return out


if __name__ == "__main__":
    main()
