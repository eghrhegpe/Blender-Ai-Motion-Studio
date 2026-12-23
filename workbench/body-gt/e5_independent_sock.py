"""E5 独立服装适配实验：真正独立的过膝袜筒 + 独立权重转移 + 三角穿插验收。

与 E4 的 offset patch 袜片不同：
  E5-A 独立几何：用水平截面（trimesh.section）沿右腿从踝上到膝上 10 cm 逐环求身体截面轮廓，
       每环 32 个方位径向采样，生成带厚度（内 1.5 mm / 外 3.0 mm）的封闭袜筒（内壁+外壁+上下口环形封边）。
  E5-B 独立权重：不复制人体顶点权重，比较三种转移：
       nearest_bone（最近骨段，硬权重）、surface_interp（身体表面 4 近邻反距离插值）、
       volume_weights（到腿骨段距离 1/d^4 体积式混合）。
  E5-C 验收：袜-人三角-三角相交（边-三角 Möller–Trumbore + 候选 AABB/KDTree 预筛）、袜自身自交、
       稠密采样最差有符号间隙（顶点+边中点+面心+内部点）、袜子体积变化、袜口到身体距离、边长拉伸。
  姿态：同侧右腿 右髋 30° → 右膝 40° → 右踝 20°（与 E4 同一条 LBS 链，E4 重定位 rest 骨架）。

用法：python workbench/body-gt/e5_independent_sock.py [--out workbench/body-gt/out/e5]
"""
import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import torch
import trimesh
from scipy.spatial import cKDTree

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in (str(ROOT), str(HERE)):
    if p not in sys.path:
        sys.path.insert(0, p)

import anny  # noqa: E402
from e4_rest_binding import descendants  # noqa: E402

LABELS = ["gender", "age", "muscle", "weight", "height", "proportions"]
DELTA = 0.05
OUT_MM, IN_MM, NSEG, NRINGS = 4.5, 2.5, 40, 64
OVER_KNEE_M = 0.10


def tris_of(quads):
    return np.concatenate([quads[:, [0, 1, 2]], quads[:, [0, 2, 3]]], axis=0)


def bend_inplace(tgt, bone_idx, axis, deg, parents):
    t = np.radians(deg); c, s = np.cos(t), np.sin(t)
    R = np.array([[1, 0, 0], [0, c, -s], [0, s, c]]) if axis == "x" else np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    h = tgt[bone_idx, :3, 3]
    C = np.eye(4); C[:3, :3] = R; C[:3, 3] = h - R @ h
    idx = [bone_idx] + descendants(bone_idx, parents)
    tgt[idx] = C @ tgt[idx]
    return tgt


def chain_pose(rest, names, parents, rots):
    tgt = rest.copy()
    for bn, axis, deg in rots:
        bend_inplace(tgt, names.index(bn), axis, deg, parents)
    return tgt


def lbs_dense(verts, rest, target, W):
    """W: (N, B) 行和为 1。返回 (N,3)。"""
    mats = np.matmul(target, np.linalg.inv(rest))          # (B,4,4)
    vh = np.concatenate([verts, np.ones((len(verts), 1))], axis=1)  # (N,4)
    # (N,B) x (B,4,4) -> (N,4,4) 再乘 vh
    M = np.einsum("nb,bij->nij", W, mats)
    return np.einsum("nij,nj->ni", M, vh)[:, :3]


# ---------- E5-A: 截面 → 独立袜筒 ----------
def ray_radius(loop2d, c, theta):
    d = np.array([math.cos(theta), math.sin(theta)])
    best = None
    n = len(loop2d)
    for i in range(n):
        a = loop2d[i] - c; b = loop2d[(i + 1) % n] - c
        e = b - a
        den = d[0] * e[1] - d[1] * e[0]
        if abs(den) < 1e-12:
            continue
        t = (a[0] * e[1] - a[1] * e[0]) / den
        u = (a[0] * d[1] - a[1] * d[0]) / den
        if t > 1e-9 and -1e-9 <= u <= 1 + 1e-9:
            if best is None or t < best:
                best = t
    return best


def _resample_closed(p, n):
    """闭合折线按弧长重采样为 n 个点；起点取 +x 方向（相对质心 angle≈0）。"""
    p = np.asarray(p, dtype=np.float64)
    if np.linalg.norm(p[0] - p[-1]) < 1e-12:
        p = p[:-1]
    # 起点：质心 +x 方向上最近的点（按角度）
    c = p.mean(0)
    ang = np.arctan2(p[:, 1] - c[1], p[:, 0] - c[0])
    k0 = int(np.argmin(np.abs(ang)))
    p = np.roll(p, -k0, axis=0)
    q = np.vstack([p, p[0]])
    seg = np.linalg.norm(np.diff(q, axis=0), axis=1)
    s = np.concatenate([[0], np.cumsum(seg)])
    t = np.linspace(0, s[-1], n, endpoint=False)
    x = np.interp(t, s, q[:, 0]); y = np.interp(t, s, q[:, 1])
    return np.stack([x, y], axis=1)


def offset_ring(loop2d, off_m, n=NSEG, dense=512):
    """封闭截面环沿外法线偏移 off_m（真法向偏移，不假设圆形/凸形），再按弧长重采样。"""
    p = np.asarray(loop2d, dtype=np.float64)
    if np.linalg.norm(p[0] - p[-1]) < 1e-12:
        p = p[:-1]
    area2 = float(np.sum(p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1]))
    if area2 < 0:
        p = p[::-1].copy()
    c = p.mean(0)
    # 1) 先按弧长密化到 dense
    q = _resample_closed(p, dense)
    # 2) 平滑切线（周期差分）与外法线
    d = np.roll(q, -1, axis=0) - np.roll(q, 1, axis=0)
    nrm = np.stack([d[:, 1], -d[:, 0]], axis=1)
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-12)
    # 检查朝向：外法线应与 (q-c) 同向为主
    if float(np.sum(nrm * (q - c))) < 0:
        nrm = -nrm
    off = q + off_m * nrm
    # 3) 弧长重采样为 NSEG，起点与 q 的 +x 点对齐
    return _resample_closed(off, n)


def section_loop(v, tris, z):
    mesh = trimesh.Trimesh(v, tris, process=False)
    sec = mesh.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
    if sec is None:
        raise RuntimeError(f"no section at z={z}")
    best = None
    for poly in sec.discrete:
        p2 = np.asarray(poly)[:, :2]
        c = p2.mean(0)
        if c[0] < -0.02 and abs(c[0] + 0.15) < 0.12:
            if best is None or abs(c[0] + 0.15) < abs(best.mean(0)[0] + 0.15):
                best = p2
    if best is None:
        best = min((np.asarray(p)[:, :2] for p in sec.discrete), key=lambda p: p[:, 0].mean())
    return best


def build_sock_tube(v, quads, tris, z_bottom, z_top):
    """封闭带厚度袜筒：外壁/内壁/上下口环形封边。返回 (verts, faces)。"""
    # 非均匀环：脚踝/脚跟处截面变化最快，按 t^1.6 向底端加密
    zs = z_bottom + (z_top - z_bottom) * (np.linspace(0.0, 1.0, NRINGS) ** 1.6)
    angles = np.arange(NSEG) * 2 * math.pi / NSEG
    outer, inner = [], []
    for z in zs:
        zz = float(z) + 1e-5
        loop = section_loop(v, tris, zz)
        ro = offset_ring(loop, OUT_MM / 1000.0)
        ri = offset_ring(loop, IN_MM / 1000.0)
        outer.append(np.concatenate([ro, np.full((NSEG, 1), zz)], axis=1))
        inner.append(np.concatenate([ri, np.full((NSEG, 1), zz)], axis=1))
    outer = np.stack(outer); inner = np.stack(inner)       # (R,S,3)
    V = np.concatenate([outer.reshape(-1, 3), inner.reshape(-1, 3)], axis=0)
    def O(r, s): return r * NSEG + (s % NSEG)
    def I(r, s): return NRINGS * NSEG + r * NSEG + (s % NSEG)
    F = []
    for r in range(NRINGS - 1):
        for s in range(NSEG):
            F.append([O(r, s), O(r, s + 1), O(r + 1, s + 1), O(r + 1, s)])      # 外壁
            F.append([I(r, s), I(r + 1, s), I(r + 1, s + 1), I(r, s + 1)])      # 内壁（反向）
    for s in range(NSEG):                                                   # 下口/上口环
        F.append([O(0, s), I(0, s), I(0, s + 1), O(0, s + 1)])
        F.append([O(NRINGS - 1, s), O(NRINGS - 1, s + 1), I(NRINGS - 1, s + 1), I(NRINGS - 1, s)])
    # 间隙修正：环间直纹/凹面法向偏移会在踝、膝等曲率大的地方掉到 3 mm 以下；
    # 对不足目标间隙的顶点沿最近点外法线推出（最多 3 轮），保证静态壁面间隙 >= 目标。
    body_mesh = trimesh.Trimesh(v, tris, process=False)
    for _ in range(3):
        q, d, _ = trimesh.proximity.closest_point(body_mesh, V)
        sd_mm = trimesh.proximity.signed_distance(body_mesh, V) * 1000.0
        for half, target in ((slice(0, NRINGS * NSEG), OUT_MM), (slice(NRINGS * NSEG, 2 * NRINGS * NSEG), IN_MM)):
            need = sd_mm[half] > -target + 0.05
            idxs = np.arange(len(V))[half][need]
            for i in idxs:
                dirv = V[i] - q[i]
                ln = np.linalg.norm(dirv)
                if ln < 1e-9:
                    dirv = V[i] - np.array([V[i, 0] + 0.15, V[i, 1], 0.0])  # 退化兜底：远离腿轴
                    ln = np.linalg.norm(dirv)
                step = (-sd_mm[i] - target + 0.1) / 1000.0
                if step > 0:
                    V[i] = V[i] + dirv / ln * step
    F = np.asarray(F, dtype=np.int64)
    tris_sock = tris_of(F)
    mesh = trimesh.Trimesh(V, tris_sock, process=False)
    if mesh.volume < 0:
        F = F[:, ::-1].copy()
        mesh = trimesh.Trimesh(V, tris_of(F), process=False)
    return V, F, mesh


# ---------- E5-B: 权重转移 ----------
def weights_nearest_bone(p, segs, n_bones, seg_owner):
    best = None; bi = -1
    for k, (a, b) in enumerate(segs):
        ab = b - a; t = np.clip(np.dot(p - a, ab) / max(np.dot(ab, ab), 1e-12), 0, 1)
        d = np.linalg.norm(p - (a + t * ab))
        if best is None or d < best:
            best, bi = d, seg_owner[k]
    return bi


def bone_segments(rest, names, parents, bone_set):
    """每根骨：head → 子骨 head 均值（无子骨则沿 Y 轴 5 cm）。"""
    segs = []
    for i in sorted(bone_set):
        kids = [j for j, p in enumerate(parents) if p == i and j != i]
        a = rest[i, :3, 3]
        b = rest[kids[0], :3, 3] if kids else a + rest[i, :3, 1] * 0.05
        if np.linalg.norm(b - a) < 1e-4:
            b = a + rest[i, :3, 1] * 0.05
        segs.append((a, b, i))
    return segs


def transfer_weights(sock_v, body_v, body_W, rest, names, parents, leg_set, method):
    nb = body_W.shape[1]
    if method == "surface_interp":
        tree = cKDTree(body_v)
        W = np.zeros((len(sock_v), nb))
        dist, idx = tree.query(sock_v, k=4)
        for i in range(len(sock_v)):
            a = 1.0 / (dist[i] ** 2 + 1e-12); a /= a.sum()
            W[i] = (a[:, None] * body_W[idx[i]]).sum(0)
        W /= W.sum(1, keepdims=True)
        return W
    segs = bone_segments(rest, names, parents, leg_set)
    a = np.array([s[0] for s in segs]); b = np.array([s[1] for s in segs]); own = np.array([s[2] for s in segs])
    ab = b - a
    W = np.zeros((len(sock_v), nb))
    for i, p in enumerate(sock_v):
        rel = p - a
        t = np.clip((rel * ab).sum(1) / np.maximum((ab * ab).sum(1), 1e-12), 0, 1)
        d = np.linalg.norm(rel - t[:, None] * ab, axis=1)
        if method == "nearest_bone":
            W[i, own[int(np.argmin(d))]] = 1.0
        elif method == "volume_weights":
            k = 4
            order = np.argsort(d)[:k]
            w = 1.0 / (d[order] ** 4 + 1e-12); w /= w.sum()
            np.add.at(W[i], own[order], w)
        else:
            raise ValueError(method)
    W /= W.sum(1, keepdims=True)
    return W


# ---------- E5-C: 碰撞 / 自交 / 间隙 ----------
def seg_tri_hit(p0, p1, tri, eps=1e-9):
    e1 = tri[1] - tri[0]; e2 = tri[2] - tri[0]
    d = p1 - p0
    h = np.cross(d, e2); a = np.dot(e1, h)
    if abs(a) < eps: return False
    f = 1.0 / a; s = p0 - tri[0]
    u = f * np.dot(s, h)
    if u < -1e-9 or u > 1 + 1e-9: return False
    q = np.cross(s, e1); v = f * np.dot(d, q)
    if v < -1e-9 or u + v > 1 + 1e-9: return False
    t = f * np.dot(e2, q)
    return 1e-9 < t < 1 - 1e-9


def tri_tri(t1, t2):
    for i in range(3):
        if seg_tri_hit(t1[i], t1[(i + 1) % 3], t2): return True
        if seg_tri_hit(t2[i], t2[(i + 1) % 3], t1): return True
    return False


def aabb(T):
    return T.min(1), T.max(1)


def intersect_pairs(Ta, Tb, max_pairs_report=50):
    """AABB 预筛（质心 KDTree 半径）+ 边-三角精确测试。返回相交三角形对数。"""
    ca = Ta.mean(1); cb = Tb.mean(1)
    ra = np.linalg.norm(Ta - ca[:, None], axis=2).max(1)
    rb = np.linalg.norm(Tb - cb[:, None], axis=2).max(1)
    tree = cKDTree(cb)
    amin, amax = aabb(Ta); bmin, bmax = aabb(Tb)
    count = 0
    for i in range(len(Ta)):
        r = ra[i] + rb.max()
        cand = tree.query_ball_point(ca[i], r)
        for j in cand:
            if r < ra[i] + rb[j]: continue
            if np.any(amax[i] < bmin[j]) or np.any(bmax[j] < amin[i]): continue
            if tri_tri(Ta[i], Tb[j]):
                count += 1
    return count


def self_intersections(T, tri_vertex_sets, max_pairs_report=50):
    c = T.mean(1)
    r = np.linalg.norm(T - c[:, None], axis=2).max(1)
    rmax = r.max()
    tree = cKDTree(c)
    tmin, tmax = aabb(T)
    count = 0
    for i in range(len(T)):
        for j in tree.query_ball_point(c[i], r[i] + rmax):
            if j <= i: continue
            if r[i] + r[j] < np.linalg.norm(c[i] - c[j]): continue
            if np.any(tmax[i] < tmin[j]) or np.any(tmax[j] < tmin[i]): continue
            if tri_vertex_sets[i] & tri_vertex_sets[j]: continue   # 相邻三角共享顶点不算
            if tri_tri(T[i], T[j]):
                count += 1
    return count


def dense_samples(v, tris):
    pts = [v]
    a, b, c = v[tris[:, 0]], v[tris[:, 1]], v[tris[:, 2]]
    pts += [(a + b) / 2, (b + c) / 2, (c + a) / 2, (a + b + c) / 3]
    return np.concatenate(pts, axis=0)


def signed_clearance(body_v, body_tris, sock_v, sock_tris):
    m = trimesh.Trimesh(body_v, body_tris, process=False)
    sd = trimesh.proximity.signed_distance(m, dense_samples(sock_v, sock_tris)) * 1000.0  # +inside
    return {"worst_signed_clearance_mm": round(float(sd.max()), 3),
            "max_penetration_mm": round(float(max(sd.max(), 0.0)), 3),
            "samples_inside": int((sd > 0.0).sum()), "samples_total": int(len(sd)),
            "min_signed_mm": round(float(sd.min()), 3)}


def edge_stretch(v0, v1, edges):
    l0 = np.linalg.norm(v0[edges[:, 0]] - v0[edges[:, 1]], axis=1)
    l1 = np.linalg.norm(v1[edges[:, 0]] - v1[edges[:, 1]], axis=1)
    ratio = l1 / np.maximum(l0, 1e-12)
    return {"max_edge_stretch": round(float(ratio.max()), 3), "min_edge_stretch": round(float(ratio.min()), 3)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=HERE / "out" / "e5")
    args = ap.parse_args()
    out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    model = anny.Anny(topology="anny-quads").to(dtype=torch.float32)
    with torch.no_grad():
        o = model(phenotype_kwargs={k: torch.tensor([0.5]) for k in LABELS})
    names = list(model.bone_labels); parents = [int(x) for x in model.bone_parents]
    v0 = o["rest_vertices"][0].numpy().astype(np.float64)
    rest0 = o["rest_bone_poses"][0].numpy().astype(np.float64)
    heads0 = o["rest_bone_heads"][0].numpy().astype(np.float64)
    W_slots = model.vertex_bone_weights.numpy().astype(np.float64)
    I_slots = model.vertex_bone_indices.numpy().astype(np.int64)
    nb = len(names)
    Wb = np.zeros((len(W_slots), nb))
    rows = np.repeat(np.arange(len(W_slots)), W_slots.shape[1])
    ids = I_slots.reshape(-1); ws = W_slots.reshape(-1)
    ok = (ws > 0) & (ids >= 0)
    np.add.at(Wb, (rows[ok], ids[ok]), ws[ok])
    Wb /= Wb.sum(1, keepdims=True)
    quads = model.faces.numpy().astype(np.int64)
    tris_b = tris_of(quads)

    z_c = float(heads0[names.index("upperleg02.R"), 2])
    legs = [names.index("upperleg01.R"), names.index("upperleg01.L")]
    leg_set = sorted(set(legs + descendants(legs[0], parents) + descendants(legs[1], parents)))
    v1 = v0.copy(); m = v0[:, 2] < z_c; v1[m, 2] = z_c + (v0[m, 2] - z_c) * (1 + DELTA)
    rest1 = rest0.copy()
    for i in leg_set:
        if heads0[i, 2] < z_c:
            rest1[i, 2, 3] = z_c + (heads0[i, 2] - z_c) * (1 + DELTA)

    knee0, ankle0 = float(heads0[names.index("lowerleg01.R"), 2]), float(heads0[names.index("foot.R"), 2])
    knee1, ankle1 = float(rest1[names.index("lowerleg01.R"), 2, 3]), float(rest1[names.index("foot.R"), 2, 3])
    rots = [("upperleg01.R", "x", 30.0), ("lowerleg01.R", "x", 40.0), ("foot.R", "x", 20.0)]
    pose0 = chain_pose(rest0, names, parents, rots)
    pose1 = chain_pose(rest1, names, parents, rots)

    # E5-A 几何生成：原始袜（来自原始人体截面） + 重派生袜（来自 E4 人体截面）
    sock_o_v, sock_o_f, sock_o_mesh = build_sock_tube(v0, quads, tris_b, ankle0 + 0.02, knee0 + OVER_KNEE_M)
    sock_n_v, sock_n_f, sock_n_mesh = build_sock_tube(v1, quads, tris_b, ankle1 + 0.02, knee1 + OVER_KNEE_M)
    sock_o_tris = tris_of(sock_o_f); sock_n_tris = tris_of(sock_n_f)

    # 环索引（袜口=最上一圈外壁顶点）
    def cuff_idx(nv):
        base = nv  # outer half first, last ring = NRINGS-1
        return np.arange((NRINGS - 1) * NSEG, NRINGS * NSEG)

    # E5-B 独立权重转移（只对重派生袜；原始袜用源人体 surface_interp 作为“原始绑定”）
    W_o_orig = transfer_weights(sock_o_v, v0, Wb, rest0, names, parents, set(leg_set), "surface_interp")
    W_methods = {}
    for meth in ("nearest_bone", "surface_interp", "volume_weights"):
        W_methods[meth] = transfer_weights(sock_n_v, v1, Wb, rest1, names, parents, set(leg_set), meth)

    sock_edges = np.unique(np.concatenate([sock_n_f[:, [0, 1]], sock_n_f[:, [1, 2]], sock_n_f[:, [2, 3]], sock_n_f[:, [3, 0]]]), axis=0)
    sock_n_trisets = [set(t) for t in sock_n_tris]
    sock_o_trisets = [set(t) for t in sock_o_tris]

    def eval_pair(body_v, body_quit, body_tris, sock_v, sock_tris, sock_trisets, static=True):
        r_pen = signed_clearance(body_v, body_tris, sock_v, sock_tris)
        bad = intersect_pairs(sock_tris_triangles(sock_tris, sock_v), body_triangles(body_v, body_tris))
        selfbad = self_intersections(sock_tris_triangles(sock_tris, sock_v), sock_trisets)
        return {"triangle_intersections_sock_body": int(bad), "sock_self_intersections": int(selfbad), **r_pen}

    def sock_tris_triangles(ti, v):
        return v[ti]

    def body_triangles(v, ti):
        return v[ti]

    results = {"groups": {}}

    # A: 原始人体 + 原始袜筒几何 + 原始人类表面插值权重
    b0 = v0
    A_s = eval_pair(b0, quads, tris_b, sock_o_v, sock_o_tris, sock_o_trisets)
    sA_dyn = lbs_dense(sock_o_v, rest0, pose0, W_o_orig)
    b0_dyn = lbs_dense(v0, rest0, pose0, Wb)
    A_d = eval_pair(b0_dyn, quads, tris_b, sA_dyn, sock_o_tris, sock_o_trisets)
    results["groups"]["A_orig_body_orig_sock"] = {"static": A_s, "dynamic": A_d,
                                                  "sock_volume_cm3": round(float(sock_o_mesh.volume * 1e6), 2),
                                                  "dynamic_sock_volume_cm3": round(float(trimesh.Trimesh(sA_dyn, sock_o_tris, process=False).volume * 1e6), 2)}

    # B: E4 人体 + 原始袜几何 + 原始权重
    b1 = v1
    B_s = eval_pair(b1, quads, tris_b, sock_o_v, sock_o_tris, sock_o_trisets)
    sB_dyn = lbs_dense(sock_o_v, rest0, pose0, W_o_orig)  # 原权重用原骨架原姿态 → 位置不变（原袜）
    B_d = eval_pair(lbs_dense(v1, rest1, pose1, Wb), quads, tris_b, sB_dyn, sock_o_tris, sock_o_trisets)
    cuff = cuff_idx(sock_o_v)
    bm = trimesh.Trimesh(v0, tris_b, process=False)
    cuff_err_s = trimesh.proximity.signed_distance(bm, sock_o_v[cuff]) * 1000.0
    bm1 = trimesh.Trimesh(v1, tris_b, process=False)
    cuff_err_b = trimesh.proximity.signed_distance(bm1, sock_o_v[cuff]) * 1000.0
    results["groups"]["B_e4_body_orig_sock"] = {"static": B_s, "dynamic": B_d,
                                                "cuff_signed_dist_vs_orig_body_mean_mm": round(float(cuff_err_s.mean()), 2),
                                                "cuff_signed_dist_vs_e4_body_mean_mm": round(float(cuff_err_b.mean()), 2),
                                                "cuff_vs_new_knee_mm": round(float((sock_o_v[cuff, 2].max() - knee1) * 1000), 1)}

    # C: E4 人体 + 重派生袜筒 + 三种独立权重
    C = {}
    b1_dyn = lbs_dense(v1, rest1, pose1, Wb)
    for meth, Wm in W_methods.items():
        C_s = eval_pair(b1, quads, tris_b, sock_n_v, sock_n_tris, sock_n_trisets)
        s_dyn = lbs_dense(sock_n_v, rest1, pose1, Wm)
        C_d = eval_pair(b1_dyn, quads, tris_b, s_dyn, sock_n_tris, sock_n_trisets)
        vol_d = float(trimesh.Trimesh(s_dyn, sock_n_tris, process=False).volume * 1e6)
        # 袜口到身体（动态）平均/最大有符号距离
        bdyn_mesh = trimesh.Trimesh(b1_dyn, tris_b, process=False)
        cuff_d = trimesh.proximity.signed_distance(bdyn_mesh, s_dyn[cuff_idx(sock_n_v)]) * 1000.0
        C[meth] = {"static": C_s, "dynamic": C_d, **edge_stretch(sock_n_v, s_dyn, sock_edges),
                   "sock_volume_cm3": round(float(sock_n_mesh.volume * 1e6), 2),
                   "dynamic_sock_volume_cm3": round(vol_d, 2),
                   "dynamic_cuff_signed_dist_mean_mm": round(float(cuff_d.mean()), 2),
                   "dynamic_cuff_signed_dist_max_mm": round(float(cuff_d.max()), 2)}
    results["groups"]["C_e4_body_independent_sock"] = C

    report = {
        "delta_leg": DELTA, "sock_offset_outer_mm": OUT_MM, "sock_thickness_mm": OUT_MM - IN_MM,
        "rings": NRINGS, "segments": NSEG, "over_knee_m": OVER_KNEE_M,
        "sock_orig": {"vertices": int(len(sock_o_v)), "quads": int(len(sock_o_f)), "watertight": bool(sock_o_mesh.is_watertight),
                      "volume_cm3": round(float(sock_o_mesh.volume * 1e6), 2),
                      "z_range": [round(float(sock_o_v[:, 2].min()), 4), round(float(sock_o_v[:, 2].max()), 4)]},
        "sock_new": {"vertices": int(len(sock_n_v)), "quads": int(len(sock_n_f)), "watertight": bool(sock_n_mesh.is_watertight),
                     "volume_cm3": round(float(sock_n_mesh.volume * 1e6), 2),
                     "z_range": [round(float(sock_n_v[:, 2].min()), 4), round(float(sock_n_v[:, 2].max()), 4)]},
        "landmarks": {"knee_orig": round(knee0, 4), "ankle_orig": round(ankle0, 4),
                      "knee_e4": round(knee1, 4), "ankle_e4": round(ankle1, 4)},
        "pose": rots, **results, "wall_s": round(time.time() - t0, 1),
        "scope": "independent tube sock from body sections + independent weight transfer; triangle intersection via edge-tri; no cloth sim; D (pose-optimized weights) not included",
    }
    (out / "e5_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(report, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()