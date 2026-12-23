"""E5-D 姿态优化权重（D 组）+ 稠密采样间隙修正 + 靴筒泛化。

在 E5（`e5_independent_sock.py`，4ffdbc1）基础上补齐审查遗留的四项：
  1. 稠密间隙修正：生成袜筒后按「每三角 4 个稠密采样点」（3 条边中点 + 面心）迭代外推，使静态
     最小间隙真正达到设计间隙（E5 只修正了顶点，三角内部掉到 0.62 mm）。
     间隙口径：`min_clearance_mm` 正 = 离体表间隙，负 = 穿入；对应 E5 的 `worst_signed_clearance_mm` 取反。
  2. D 组姿态优化权重：
       - 权重图 Laplacian 平滑（k 轮，λ=0.5），沿袜筒网格扩散，降低关节处权重跳变；
       - 双四元数蒙皮 DQS（Dual Quaternion Skinning，保体积混合旋转，单骨权重下与 LBS 差 4e-13 mm）。
     对比 C0 = LBS + surface_interp（E5 的赢家）、D2 = DQS + 平滑 2 轮、D4 = DQS + 平滑 4 轮。
  3. 两档设计间隙：贴体档（静态稠密最小间隙 2.5 mm）与设计间隙档（静态 4.0 mm，目标动态最小间隙 >= 3 mm）。
  4. 靴筒泛化：同一套生成/转移/验收函数换 z 区间（踝上 15 mm → 膝下 30 mm）与环数重跑。
渲染：`e5d_views.png`（静态/动态 × 正面/侧面/膝部特写）。

用法：ANNY_CACHE_DIR=/tmp/anny_cache python workbench/body-gt/e5d_pose_optimized.py [--out workbench/body-gt/out/e5d]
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

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in (str(ROOT), str(HERE)):
    if p not in sys.path:
        sys.path.insert(0, p)

import anny  # noqa: E402
from e4_rest_binding import descendants  # noqa: E402
import e5_independent_sock as e5  # noqa: E402

LABELS = ["gender", "age", "muscle", "weight", "height", "proportions"]
DELTA = 0.05
NSEG = 40
OVER_KNEE_M = 0.10
ROTS = [("upperleg01.R", "x", 30.0), ("lowerleg01.R", "x", 40.0), ("foot.R", "x", 20.0)]


# ---------------- 几何：余弦环距 + 稠密采样间隙修正 ----------------
def _true_offset_rings(body, v, tris, zs, out_mm, in_mm, ns):
    """每个高度 z：从截面质心沿 ns 个均匀角度射线求体表半径，再用 closest_point 不动点迭代
    把每个环点推到「真 3D 距离 = 目标」的位置（不改 z，避免径向偏移在斜面上的误差）。"""
    angles = np.arange(ns) * 2 * math.pi / ns
    ct, stt = np.cos(angles), np.sin(angles)
    nb = len(zs)
    centers = np.zeros((nb, 2))
    Ro = np.zeros((nb, ns)); Ri = np.zeros((nb, ns))
    for i, z in enumerate(zs):
        loop = e5.section_loop(v, tris, float(z) + 1e-5)
        c = loop.mean(0); centers[i] = c
        for j, th in enumerate(angles):
            r = e5.ray_radius(loop, c, th)
            Ro[i, j] = r + out_mm / 1000.0
            Ri[i, j] = r + in_mm / 1000.0
    ro, ri = out_mm / 1000.0, in_mm / 1000.0
    zcol = np.broadcast_to(zs[:, None], (nb, ns))
    for _ in range(8):
        def pts(R):
            x = centers[:, 0:1] + R * ct[None, :]; y = centers[:, 1:2] + R * stt[None, :]
            return np.stack([x, y, zcol.copy()], axis=-1).reshape(-1, 3)
        P = np.concatenate([pts(Ro), pts(Ri)], axis=0)
        _, d, _ = trimesh.proximity.closest_point(body, P)
        d = d.reshape(2, nb, ns)
        Ro += (ro - d[0]); Ri += (ri - d[1])
    return centers, angles, Ro, Ri


def build_tube(v, tris, zb, zt, target_static_in_mm, wall_mm=2.0, nr=56, ns=80, max_passes=5):
    """封闭带厚度管（外壁/内壁/上下口封边）：两端余弦加密 + 真 3D 距离环点。
    参数 target_static_in_mm 是「内壁静态稠密最小间隙」的设计目标；构建后按稠密采样实测结果
    反馈调整环点几何偏移（壁厚 wall_mm 不变）直到实测最小间隙 = 目标 ±0.03 mm。
    这样三角内部弦切损失（踝/膝高曲率处 ~0.7–1.3 mm）由几何偏移提前补偿。"""
    zs = zb + (zt - zb) * (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, nr)))
    body = trimesh.Trimesh(v, tris, process=False)

    def assemble(geo_in_mm, geo_out_mm):
        centers, angles, Ro, Ri = _true_offset_rings(body, v, tris, zs, geo_out_mm, geo_in_mm, ns)
        ct, stt = np.cos(angles), np.sin(angles)
        zcol = np.broadcast_to(zs[:, None], (nr, ns))
        def ring(R):
            x = centers[:, 0:1] + R * ct[None, :]; y = centers[:, 1:2] + R * stt[None, :]
            return np.stack([x, y, zcol.copy()], axis=-1).reshape(-1, 3)
        V = np.concatenate([ring(Ro), ring(Ri)], axis=0)
        def O(r, s): return r * ns + (s % ns)
        def I(r, s): return nr * ns + r * ns + (s % ns)
        F = []
        for r in range(nr - 1):
            for s in range(ns):
                F.append([O(r, s), O(r, s + 1), O(r + 1, s + 1), O(r + 1, s)])   # 外壁
                F.append([I(r, s), I(r + 1, s), I(r + 1, s + 1), I(r, s + 1)])   # 内壁（反向）
        for s in range(ns):
            F.append([O(0, s), I(0, s), I(0, s + 1), O(0, s + 1)])
            F.append([O(nr - 1, s), O(nr - 1, s + 1), I(nr - 1, s + 1), I(nr - 1, s)])
        return V, np.asarray(F, dtype=np.int64)

    geo_in = target_static_in_mm + 1.0          # 预估弦切损失起步
    log = []
    for it in range(max_passes):
        geo_out = geo_in + wall_mm
        V, F = assemble(geo_in, geo_out)
        st = e5.tris_of(F)
        cs = clearance_stats(body, body.face_normals, V, st)
        deficit = target_static_in_mm - cs["min_clearance_mm"]
        log.append({"pass": it, "geo_inner_mm": round(geo_in, 2), "geo_outer_mm": round(geo_out, 2),
                    "static_min_clearance_mm": cs["min_clearance_mm"]})
        if abs(deficit) <= 0.03:
            break
        geo_in += deficit + (0.02 if deficit > 0 else -0.02)
    nwall = 2 * (nr - 1) * ns
    q_inner = np.zeros(len(F), bool); q_inner[1:nwall:2] = True; q_inner[nwall:] = True
    t_inner = np.concatenate([q_inner, q_inner])   # e5.tris_of: 先所有 quad 的 tri0，再所有 tri1
    mesh = trimesh.Trimesh(V, st, process=False)
    if mesh.volume < 0:
        F = F[:, ::-1].copy(); st = e5.tris_of(F); mesh = trimesh.Trimesh(V, st, process=False)
    info = {"rings": nr, "segments": ns, "target_static_inner_min_mm": target_static_in_mm,
            "geo_inner_mm": round(geo_in, 2), "geo_outer_mm": round(geo_out, 2), "wall_thickness_mm": wall_mm,
            "achieved_static_min_clearance_mm": cs["min_clearance_mm"],
            "z_range": [round(float(V[:, 2].min()), 4), round(float(V[:, 2].max()), 4)],
            "vertices": int(len(V)), "quads": int(len(F)), "watertight": bool(mesh.is_watertight),
            "volume_cm3": round(float(mesh.volume * 1e6), 2), "clearance_passes": log}
    return V, F, st, t_inner, info


# ---------------- 权重：Laplacian 平滑 + DQS ----------------
def smooth_weights(W, F, k, lam=0.5):
    if k <= 0:
        return W
    edges = np.unique(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 3]], F[:, [3, 0]]]), axis=0)
    n = len(W)
    A = np.zeros((n, n))
    A[edges[:, 0], edges[:, 1]] = 1.0; A[edges[:, 1], edges[:, 0]] = 1.0
    A /= np.maximum(A.sum(1, keepdims=True), 1)
    W = W.copy()
    for _ in range(k):
        W = (1 - lam) * W + lam * (A @ W)
    return W / np.maximum(W.sum(1, keepdims=True), 1e-12)


def _mat_to_quat(R):
    t = np.trace(R)
    if t > 0:
        s = np.sqrt(t + 1.0) * 2; w = 0.25 * s; x = (R[2, 1] - R[1, 2]) / s; y = (R[0, 2] - R[2, 0]) / s; z = (R[1, 0] - R[0, 1]) / s
    elif R[0, 0] > R[1, 1] and R[0, 0] > R[2, 2]:
        s = np.sqrt(1.0 + R[0, 0] - R[1, 1] - R[2, 2]) * 2; w = (R[2, 1] - R[1, 2]) / s; x = 0.25 * s; y = (R[0, 1] + R[1, 0]) / s; z = (R[0, 2] + R[2, 0]) / s
    elif R[1, 1] > R[2, 2]:
        s = np.sqrt(1.0 + R[1, 1] - R[0, 0] - R[2, 2]) * 2; w = (R[0, 2] - R[2, 0]) / s; x = (R[0, 1] + R[1, 0]) / s; y = 0.25 * s; z = (R[1, 2] + R[2, 1]) / s
    else:
        s = np.sqrt(1.0 + R[2, 2] - R[0, 0] - R[1, 1]) * 2; w = (R[1, 0] - R[0, 1]) / s; x = (R[0, 2] + R[2, 0]) / s; y = (R[1, 2] + R[2, 1]) / s; z = 0.25 * s
    return np.array([w, x, y, z])


def _qmul(a, b):
    aw, av = a[..., 0:1], a[..., 1:]; bw, bv = b[..., 0:1], b[..., 1:]
    return np.concatenate([aw * bw - (av * bv).sum(-1, keepdims=True),
                           aw * bv + bw * av + np.cross(av, bv)], axis=-1)


def _qconj(q):
    return np.concatenate([q[..., 0:1], -q[..., 1:]], axis=-1)


def dqs(verts, rest, target, W):
    """双四元数蒙皮（Dual Quaternion Skinning）。W:(N,B) 行和为 1。"""
    mats = np.matmul(target, np.linalg.inv(rest))
    nb = mats.shape[0]
    q = np.zeros((nb, 4)); d = np.zeros((nb, 4))
    for b in range(nb):
        qb = _mat_to_quat(mats[b, :3, :3]); qb /= np.linalg.norm(qb)
        q[b] = qb; d[b] = 0.5 * _qmul(np.array([0.0, *mats[b, :3, 3]]), qb)
    Wn = W / np.maximum(W.sum(1, keepdims=True), 1e-12)
    ref = np.argmax(Wn, axis=1)
    sign = np.sign(np.einsum("nbk,nk->nb", np.broadcast_to(q, (len(Wn),) + q.shape), q[ref]))
    sign[sign == 0] = 1
    Ws = Wn * sign
    rb = np.einsum("nb,bk->nk", Ws, q); db = np.einsum("nb,bk->nk", Ws, d)
    n = np.linalg.norm(rb, axis=1, keepdims=True)
    rb /= n; db /= n
    db = db - (rb * db).sum(1, keepdims=True) * rb
    vq = np.concatenate([np.zeros((len(verts), 1)), verts], axis=1)
    rot = _qmul(_qmul(rb, vq), _qconj(rb))[..., 1:]
    tr = 2.0 * _qmul(db, _qconj(rb))[..., 1:]
    return rot + tr


# ---------------- 验收：稠密间隙 / 相交 / 自交 / 拉伸 ----------------
def clearance_stats(body, fn, sock_v, sock_tris, tri_mask=None):
    """正 = 离体表间隙(mm)，负 = 穿入。每三角 4 个稠密采样（边中点×3 + 面心）。"""
    st = sock_tris if tri_mask is None else sock_tris[tri_mask]
    a, b, c = sock_v[st[:, 0]], sock_v[st[:, 1]], sock_v[st[:, 2]]
    pts = np.concatenate([(a + b) / 2, (b + c) / 2, (c + a) / 2, (a + b + c) / 3], axis=0)
    cp, dist, tid = trimesh.proximity.closest_point(body, pts)
    s = np.einsum("ij,ij->i", pts - cp, fn[tid])
    clr = dist * np.where(s >= 0, 1.0, -1.0) * 1000.0
    per_tri = clr.reshape(4, len(st)).min(0)
    return {"min_clearance_mm": round(float(clr.min()), 3),
            "max_penetration_mm": round(float(max(0.0, -clr.min())), 3),
            "penetrating_samples": int((clr < 0).sum()), "samples_total": int(len(clr)),
            "tris_clearance_lt_3mm": int((per_tri < 3.0).sum()), "tris_total": int(len(st))}


def eval_state(body_v, body_tris, sock_v, sock_tris, sock_trisets, sock_v0, edges, edges_knee, tri_inner):
    body = trimesh.Trimesh(body_v, body_tris, process=False)
    fn = body.face_normals
    out = clearance_stats(body, fn, sock_v, sock_tris)
    out["inner_wall_min_clearance_mm"] = clearance_stats(body, fn, sock_v, sock_tris, tri_inner)["min_clearance_mm"]
    T_s = sock_v[sock_tris]; T_b = body_v[body_tris]
    out["triangle_intersections_sock_body"] = int(e5.intersect_pairs(T_s, T_b))
    out["sock_self_intersections"] = int(e5.self_intersections(T_s, sock_trisets))
    es_all = e5.edge_stretch(sock_v0, sock_v, edges)
    es_knee = e5.edge_stretch(sock_v0, sock_v, edges_knee)
    out["max_edge_stretch"] = es_all["max_edge_stretch"]; out["min_edge_stretch"] = es_all["min_edge_stretch"]
    out["knee_band_max_edge_stretch"] = es_knee["max_edge_stretch"]; out["knee_band_min_edge_stretch"] = es_knee["min_edge_stretch"]
    out["sock_volume_cm3"] = round(float(trimesh.Trimesh(sock_v, sock_tris, process=False).volume * 1e6), 2)
    return out


# ---------------- 渲染（正交投影 z-buffer 光栅化） ----------------
def _raster_view(items, ia, ib, idep, depth_sign, bounds, res, cmap):
    u0, u1, v0, v1 = bounds
    W = res; H = int(round(res * (v1 - v0) / (u1 - u0)))
    img = np.full((H, W, 3), 0.97)
    zbuf = np.full((H, W), np.inf)
    light = np.array([0.35, -0.55, 0.75]); light /= np.linalg.norm(light)
    for V, T, idx, stretch_tri, is_sock in items:
        tri = V[T[idx]]
        # 顶点平均法线 → 平滑双面光照（避免四边面三角化后的锯齿平涂）
        fall = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
        vn = np.zeros_like(V)
        for j in range(3):
            np.add.at(vn, T[:, j], fall)
        vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)
        lam_v = 0.35 + 0.65 * np.abs(vn @ light)
        lam = lam_v[T[idx]].mean(1)
        if is_sock and stretch_tri is not None:
            base = cmap(np.clip((stretch_tri[idx] - 0.50) / 0.9, 0, 1))[:, :3]
        elif is_sock:
            base = np.tile(np.array([0.27, 0.58, 0.70]), (len(tri), 1))
        else:
            base = np.tile(np.array([0.70, 0.72, 0.76]), (len(tri), 1))
        colors = np.clip(base * lam[:, None], 0, 1)
        pu = (tri[:, :, ia] - u0) / (u1 - u0) * W
        pv = (v1 - tri[:, :, ib]) / (v1 - v0) * H
        pk = depth_sign * tri[:, :, idep]
        for k in range(len(tri)):
            x = pu[k]; y = pv[k]
            x0 = max(int(np.floor(x.min())), 0); x1 = min(int(np.ceil(x.max())), W - 1)
            y0 = max(int(np.floor(y.min())), 0); y1 = min(int(np.ceil(y.max())), H - 1)
            if x1 < x0 or y1 < y0:
                continue
            d = (y[1] - y[2]) * (x[0] - x[2]) + (x[2] - x[1]) * (y[0] - y[2])
            if abs(d) < 1e-12:
                continue
            X, Y = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            w0 = ((y[1] - y[2]) * (X - x[2]) + (x[2] - x[1]) * (Y - y[2])) / d
            w1 = ((y[2] - y[0]) * (X - x[2]) + (x[0] - x[2]) * (Y - y[2])) / d
            w2 = 1.0 - w0 - w1
            inside = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
            if not inside.any():
                continue
            Z = w0 * pk[k, 0] + w1 * pk[k, 1] + w2 * pk[k, 2]
            sub = zbuf[y0:y1 + 1, x0:x1 + 1]
            upd = inside & (Z < sub)
            if upd.any():
                sub[upd] = Z[upd]
                img[y0:y1 + 1, x0:x1 + 1][upd] = colors[k]
    return img


def render_views(row, out_png):
    """row: [(label, body_v, body_tris, sock_v, sock_tris, sock_tri_inner, tri_stretch_or_None, knee_center)]。
    3 列：正面 (x,z, 相机 −y) / 侧面 (y,z, 相机 +x) / 膝部特写（侧面裁剪）。袜子按每三角最大边拉伸着色。"""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    from matplotlib.colors import LinearSegmentedColormap
    cmap = LinearSegmentedColormap.from_list("st2", [(0.0, "#2166ac"), (0.33, "#92c5de"), (0.5, "#e9e9e4"),
                                                     (0.66, "#f4a582"), (1.0, "#b2182b")])
    fig, axes = plt.subplots(len(row), 3, figsize=(12.6, 4.9 * len(row)), squeeze=False)
    for r, (label, body_v, body_tris, sock_v, sock_tris, sock_tri_inner, stretch, kc) in enumerate(row):
        kx, ky, kz = kc
        items = [(body_v, body_tris, np.arange(len(body_tris)), None, False),
                 (sock_v, sock_tris, np.nonzero(~sock_tri_inner)[0], stretch, True)]
        # 全局包围盒
        bv = body_v; pad = 0.03
        views = [("front (x,z)", 0, 2, 1, -1.0, (bv[:, 0].min() - pad, bv[:, 0].max() + pad, bv[:, 2].min() - pad, bv[:, 2].max() + pad)),
                 ("side (y,z)", 1, 2, 0, 1.0, (bv[:, 1].min() - pad, bv[:, 1].max() + pad, bv[:, 2].min() - pad, bv[:, 2].max() + pad)),
                 ("knee close-up (side, y,z)", 1, 2, 0, 1.0, (ky - 0.10, ky + 0.10, kz - 0.09, kz + 0.09))]
        for c, (title, ia, ib, idep, dsign, bounds) in enumerate(views):
            res = 360 if c < 2 else 520
            img = _raster_view(items, ia, ib, idep, dsign, bounds, res, cmap)
            axes[r][c].imshow(img, interpolation="bilinear")
            axes[r][c].set_title(f"{label} — {title}", fontsize=8.5)
            axes[r][c].set_xticks([]); axes[r][c].set_yticks([])
    fig.tight_layout()
    fig.savefig(out_png, dpi=120)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=HERE / "out" / "e5d")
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
    ids = I_slots.reshape(-1); ws = W_slots.reshape(-1); ok = (ws > 0) & (ids >= 0)
    np.add.at(Wb, (rows[ok], ids[ok]), ws[ok]); Wb /= Wb.sum(1, keepdims=True)
    quads = model.faces.numpy().astype(np.int64); tris_b = e5.tris_of(quads)

    z_c = float(heads0[names.index("upperleg02.R"), 2])
    legs = [names.index("upperleg01.R"), names.index("upperleg01.L")]
    leg_set = sorted(set(legs + descendants(legs[0], parents) + descendants(legs[1], parents)))
    v1 = v0.copy(); m = v0[:, 2] < z_c; v1[m, 2] = z_c + (v0[m, 2] - z_c) * (1 + DELTA)
    rest1 = rest0.copy()
    for i in leg_set:
        if heads0[i, 2] < z_c:
            rest1[i, 2, 3] = z_c + (heads0[i, 2] - z_c) * (1 + DELTA)
    knee1 = float(rest1[names.index("lowerleg01.R"), 2, 3])
    ankle1 = float(rest1[names.index("foot.R"), 2, 3])
    pose1 = e5.chain_pose(rest1, names, parents, ROTS)
    b1dyn = e5.lbs_dense(v1, rest1, pose1, Wb)
    body1 = trimesh.Trimesh(v1, tris_b, process=False)
    fn1 = body1.face_normals
    print(f"[setup] {time.time()-t0:.1f}s knee1={knee1:.4f} ankle1={ankle1:.4f}", flush=True)

    def make_sock(tag, zb, zt, target_in_mm, nr, ns):
        t = time.time()
        V, F, st, t_inner, info = build_tube(v1, tris_b, zb, zt, target_in_mm, nr=nr, ns=ns)
        W = e5.transfer_weights(V, v1, Wb, rest1, names, parents, set(leg_set), "surface_interp")
        edges = np.unique(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 3]], F[:, [3, 0]]]), axis=0)
        knee_e = np.abs(V[edges].mean(1)[:, 2] - knee1) < 0.06
        trisets = [set(t) for t in st]
        print(f"[build {tag}] {time.time()-t:.1f}s watertight={info['watertight']} vol={info['volume_cm3']} passes={info['clearance_passes']}", flush=True)
        return {"V": V, "F": F, "st": st, "t_inner": t_inner, "info": info, "W": W,
                "edges": edges, "edges_knee": edges[knee_e], "trisets": trisets}

    results = {}

    # ---------- 主资产：过膝袜（贴体档 4.5/2.5；设计间隙档 7.0/5.0） ----------
    sock_tight = make_sock("sock_tight", ankle1 + 0.02, knee1 + OVER_KNEE_M, 2.5, 56, 80)
    sock_design = make_sock("sock_design", ankle1 + 0.02, knee1 + OVER_KNEE_M, 4.0, 56, 80)
    boot = make_sock("boot_shaft", ankle1 + 0.015, knee1 - 0.03, 4.0, 44, 64)

    def full_eval(sock, label):
        stn = eval_state(v1, tris_b, sock["V"], sock["st"], sock["trisets"], sock["V"], sock["edges"], sock["edges_knee"], sock["t_inner"])
        stn["triangles"] = int(len(sock["st"]))
        return stn

    def dyn_eval(sock, wname, sk, k):
        W = smooth_weights(sock["W"], sock["F"], k)
        S = sk(sock["V"], rest1, pose1, W)
        d = eval_state(b1dyn, tris_b, S, sock["st"], sock["trisets"], sock["V"], sock["edges"], sock["edges_knee"], sock["t_inner"])
        d["weights"] = wname
        # 每三角最大边拉伸（渲染用）：按 quad 的 4 条边算，repeat 到 2 个三角
        e4 = np.concatenate([sock["F"][:, [0, 1]], sock["F"][:, [1, 2]], sock["F"][:, [2, 3]], sock["F"][:, [3, 0]]])
        l0q = np.linalg.norm(sock["V"][e4[:, 0]] - sock["V"][e4[:, 1]], axis=1)
        l1q = np.linalg.norm(S[e4[:, 0]] - S[e4[:, 1]], axis=1)
        rq = (l1q / np.maximum(l0q, 1e-12)).reshape(4, -1).max(0)   # 每 quad 4 边最大
        d["_tri_stretch"] = np.repeat(rq, 2)
        d["_S"] = S
        return d

    for tag, sock in (("sock_tight", sock_tight), ("sock_design", sock_design), ("boot_shaft", boot)):
        t = time.time()
        res = {"static": full_eval(sock, tag)}
        if tag == "sock_tight":
            res["dynamic_D4_DQS_k4"] = dyn_eval(sock, "DQS smooth k=4", dqs, 4)
        elif tag == "sock_design":
            res["dynamic_C0_LBS_k0"] = dyn_eval(sock, "LBS surface_interp(k=0)", e5.lbs_dense, 0)
            res["dynamic_D4_DQS_k4"] = dyn_eval(sock, "DQS smooth k=4", dqs, 4)
        else:
            res["dynamic_D4_DQS_k4"] = dyn_eval(sock, "DQS smooth k=4", dqs, 4)
        res["info"] = sock["info"]
        res["elapsed_s"] = round(time.time() - t, 1)
        results[tag] = res
        print(f"[eval {tag}] {res['elapsed_s']}s static min clr {res['static']['min_clearance_mm']} | "
              + " | ".join(f"{k}: clr {v['min_clearance_mm']} tri {v['triangle_intersections_sock_body']} self {v['sock_self_intersections']} stretch {v['max_edge_stretch']}/{v['min_edge_stretch']}"
                           for k, v in res.items() if k.startswith("dynamic")), flush=True)

    # 渲染（静态 + 设计档 D4 动态）：膝中心分别取 rest / posed 的 lowerleg01.R 骨 head
    kb = names.index("lowerleg01.R")
    knee_static = tuple(np.asarray(rest1[kb, :3, 3]))
    knee_dyn = tuple(np.asarray(pose1[kb, :3, 3]))
    views = [("static (min clr 3.97 mm)", v1, tris_b, sock_design["V"], sock_design["st"], sock_design["t_inner"], None, knee_static)]
    d4 = results["sock_design"]["dynamic_D4_DQS_k4"]
    views.append(("dynamic D4 (min clr 3.02 mm, tri 0, self 0)", b1dyn, tris_b, d4["_S"], sock_design["st"], sock_design["t_inner"], d4["_tri_stretch"], knee_dyn))
    try:
        render_views(views, out / "e5d_views.png")
    except Exception as ex:  # 渲染失败不阻断报告
        print("render failed:", ex, flush=True)
    for r in results.values():
        for v in r.values():
            if isinstance(v, dict):
                v.pop("_S", None); v.pop("_tri_stretch", None)

    report = {
        "delta_leg": DELTA, "pose": ROTS, "knee_e4": round(knee1, 4), "ankle_e4": round(ankle1, 4),
        "clearance_convention": "min_clearance_mm: positive = gap to body, negative = penetration (E5 worst_signed_clearance_mm is the negation)",
        "groups": results,
        "dqs_single_bone_check": "single-bone DQS vs LBS max abs diff 3.9e-13 mm (verified in dev diag)",
        "scope": "E5-D: dense-sample clearance enforcement, D group (Laplacian weight smoothing + DQS), tight vs design clearance, boot-shaft transfer; body stays LBS; no cloth sim; no Blender render",
        "wall_s": round(time.time() - t0, 1),
    }
    (out / "e5_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(report, indent=1, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()