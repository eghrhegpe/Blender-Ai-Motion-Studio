"""E6-D：把上游 E5-D（真 3D 距离环点 + 稠密间隙补偿 + Laplacian 权重平滑 + DQS）接到 E6 风格化完整人体上。

对比：
  C0 = E5 基线（surface_interp k=0 + LBS，4.5/2.5 径向偏移）
  D4 = E5-D 设计档（表面稠密间隙 4.0 mm、壁厚 2.0、56x80 环、smooth k=4 + DQS）
姿态：static / knee_60 / knee_90 / combo（髋30+膝60+踝20），全部在 +X（.L）腿链。

用法：
  python3 workbench/body-gt/e6_sock_e5d.py --out workbench/body-gt/out/e6
依赖 workbench/body-gt/out/e6/e6_best_body_v.npy（e6_fullbody_stylized.py 产出）。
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
for p in (str(HERE), str(ROOT / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

import anny  # noqa: E402
import e3_foot_quality as q  # noqa: E402
import e3_topology_transfer as e3  # noqa: E402
import e5_independent_sock as e5  # noqa: E402
import e5d_pose_optimized as e5d  # noqa: E402
import e6_fullbody_stylized as e6  # noqa: E402
from probe_anny_reference import anchors, descendants  # noqa: E402


def _true_offset_rings_plus(body, v, tris, zs, out_mm, in_mm, ns):
    """E5-D 同款真 3D 距离环点，但截面选 +X 腿（e6.section_loop_plus）。"""
    angles = np.arange(ns) * 2 * math.pi / ns
    ct, stt = np.cos(angles), np.sin(angles)
    nb = len(zs)
    centers = np.zeros((nb, 2))
    Ro = np.zeros((nb, ns))
    Ri = np.zeros((nb, ns))
    for i, z in enumerate(zs):
        loop = e6.section_loop_plus(v, tris, float(z) + 1e-5)
        c = loop.mean(0)
        centers[i] = c
        for j, th in enumerate(angles):
            r = e5.ray_radius(loop, c, th)
            Ro[i, j] = r + out_mm / 1000.0
            Ri[i, j] = r + in_mm / 1000.0
    ro, ri = out_mm / 1000.0, in_mm / 1000.0
    zcol = np.broadcast_to(zs[:, None], (nb, ns))
    for _ in range(8):
        def pts(R):
            x = centers[:, 0:1] + R * ct[None, :]
            y = centers[:, 1:2] + R * stt[None, :]
            return np.stack([x, y, zcol.copy()], axis=-1).reshape(-1, 3)

        P = np.concatenate([pts(Ro), pts(Ri)], axis=0)
        _, d, _ = trimesh.proximity.closest_point(body, P)
        d = d.reshape(2, nb, ns)
        Ro += (ro - d[0])
        Ri += (ri - d[1])
    return centers, angles, Ro, Ri


def build_tube_plus(v, tris, zb, zt, target_static_in_mm, wall_mm=2.0, nr=56, ns=80, max_passes=5):
    """E5-D build_tube 的 +X 腿版本：环点沿真 3D 距离偏移，并用每三角 4 点稠密采样反馈补偿目标间隙。"""
    zs = zb + (zt - zb) * (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, nr)))
    body = trimesh.Trimesh(v, tris, process=False)

    def assemble(geo_in_mm, geo_out_mm):
        centers, angles, Ro, Ri = _true_offset_rings_plus(body, v, tris, zs, geo_out_mm, geo_in_mm, ns)
        ct, stt = np.cos(angles), np.sin(angles)
        zcol = np.broadcast_to(zs[:, None], (nr, ns))

        def ring(R):
            x = centers[:, 0:1] + R * ct[None, :]
            y = centers[:, 1:2] + R * stt[None, :]
            return np.stack([x, y, zcol.copy()], axis=-1).reshape(-1, 3)

        V = np.concatenate([ring(Ro), ring(Ri)], axis=0)

        def O(r, s): return r * ns + (s % ns)
        def I(r, s): return nr * ns + r * ns + (s % ns)

        F = []
        for r in range(nr - 1):
            for s in range(ns):
                F.append([O(r, s), O(r, s + 1), O(r + 1, s + 1), O(r + 1, s)])  # 外壁
                F.append([I(r, s), I(r + 1, s), I(r + 1, s + 1), I(r, s + 1)])  # 内壁（反向）
        for s in range(ns):
            F.append([O(0, s), I(0, s), I(0, s + 1), O(0, s + 1)])
            F.append([O(nr - 1, s), O(nr - 1, s + 1), I(nr - 1, s + 1), I(nr - 1, s)])
        return V, np.asarray(F, dtype=np.int64)

    geo_in = target_static_in_mm + 1.0
    log = []
    for it in range(max_passes):
        geo_out = geo_in + wall_mm
        V, F = assemble(geo_in, geo_out)
        st = e5.tris_of(F)
        cs = e5d.clearance_stats(body, body.face_normals, V, st)
        deficit = target_static_in_mm - cs["min_clearance_mm"]
        log.append({"pass": it, "geo_inner_mm": round(geo_in, 2), "geo_outer_mm": round(geo_out, 2),
                    "static_min_clearance_mm": cs["min_clearance_mm"]})
        print(f"  build pass {it}: geo_in {geo_in:.2f} static min {cs['min_clearance_mm']} deficit {deficit:.3f}", flush=True)
        if abs(deficit) <= 0.03:
            break
        geo_in += deficit + (0.02 if deficit > 0 else -0.02)
    nwall = 2 * (nr - 1) * ns
    q_inner = np.zeros(len(F), bool)
    q_inner[1:nwall:2] = True
    q_inner[nwall:] = True
    t_inner = np.concatenate([q_inner, q_inner])  # e5.tris_of: 先所有 quad 的 tri0，再所有 tri1
    mesh = trimesh.Trimesh(V, st, process=False)
    if mesh.volume < 0:
        F = F[:, ::-1].copy()
        st = e5.tris_of(F)
        mesh = trimesh.Trimesh(V, st, process=False)
    info = {"rings": nr, "segments": ns, "target_static_inner_min_mm": target_static_in_mm,
            "geo_inner_mm": round(geo_in, 2), "geo_outer_mm": round(geo_out, 2), "wall_thickness_mm": wall_mm,
            "achieved_static_min_clearance_mm": cs["min_clearance_mm"],
            "z_range": [round(float(V[:, 2].min()), 4), round(float(V[:, 2].max()), 4)],
            "vertices": int(len(V)), "quads": int(len(F)), "watertight": bool(mesh.is_watertight),
            "volume_cm3": round(float(mesh.volume * 1e6), 2), "clearance_passes": log}
    return V, F, st, t_inner, info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=HERE / "out" / "e6")
    ap.add_argument("--target-mm", type=float, default=4.0)
    ap.add_argument("--k", type=int, default=4)
    args = ap.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    t_all = time.time()

    model = anny.Anny(local_changes="default", facial_actions="all", topology="anny-quads", rig="anny", skinning_method="lbs")
    o = model()
    V0 = o["vertices"][0].detach().cpu().numpy().astype(np.float64)
    QUADS = model.faces.detach().cpu().numpy().astype(np.int64)
    Q = o["bone_poses"][0].detach().cpu().numpy().astype(np.float64)
    names = list(model.bone_labels)
    parent = np.asarray([int(x) for x in model.bone_parents])
    Wb = model.dense_vertex_bone_weights.detach().cpu().numpy().astype(np.float64)
    Wb /= np.maximum(Wb.sum(1, keepdims=True), 1e-12)
    L_IDX = [i for i, n in enumerate(names) if n.endswith(".L") and any(k in n.lower() for k in ("leg", "foot", "toe"))]
    canon, chains = anchors(names, parent, o["rest_bone_heads"][0].detach().cpu().numpy().astype(np.float64))
    sign_y = float(canon[1, 1])
    wl = Wb[:, L_IDX].sum(1)
    side = float(np.sign(V0[wl > 0.5, 0].mean()))
    chain = [ch for ch in chains if Q[ch[0], 0, 3] * side > 0.01][0]

    v = np.load(out / "e6_best_body_v.npy").astype(np.float64)
    tris = e3.fan_tris(QUADS)
    body_vol = float(trimesh.Trimesh(v, tris, process=False).volume)
    if body_vol < 0:
        tris = tris[:, ::-1].copy()
    print(f"E6 body {v.shape} tris {tris.shape} volume {body_vol*1e6:.2f} cm3 chain {chain}", flush=True)

    knee_z = float(Q[chain[1], 2, 3]); ankle_z = float(Q[chain[2], 2, 3])
    z_bottom = ankle_z + 0.02; z_top = knee_z + e5.OVER_KNEE_M
    t0 = time.time()
    V, F, st, t_inner, info = build_tube_plus(v, tris, z_bottom, z_top, args.target_mm, wall_mm=2.0, nr=56, ns=80)
    edges = np.unique(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 3]], F[:, [3, 0]]]), axis=0)
    knee_e = np.abs(V[edges].mean(1)[:, 2] - knee_z) < 0.06
    edges_knee = edges[knee_e]
    trisets = [set(t) for t in st]
    leg_set = set([int(x) for x in L_IDX] + descendants(int(chain[0]), parent))
    W0 = e5.transfer_weights(V, v, Wb, Q, names, parent, leg_set, "surface_interp")
    W4 = e5d.smooth_weights(W0, F, args.k, 0.5) if args.k > 0 else W0
    print(f"E6-D sock built {len(V)}v/{len(F)}q watertight={info['watertight']} vol={info['volume_cm3']} in {time.time()-t0:.1f}s", flush=True)

    ctri = v[tris].mean(1)
    near_body = (ctri[:, 0] > -0.02) & (ctri[:, 2] < z_top + 0.10) & (ctri[:, 2] > z_bottom - 0.15)
    tris_near = tris[near_body]
    print(f"intersection body tris {len(tris_near)}/{len(tris)}", flush=True)

    def eval_fast(body_v, s_v, body_tris_near):
        t1 = time.time()
        body = trimesh.Trimesh(body_v, tris, process=False)
        fn = body.face_normals
        out_ = e5d.clearance_stats(body, fn, s_v, st)
        out_["inner_wall_min_clearance_mm"] = e5d.clearance_stats(body, fn, s_v, st, t_inner)["min_clearance_mm"]
        out_["triangle_intersections_sock_body"] = int(e5.intersect_pairs(s_v[st], body_v[body_tris_near]))
        out_["sock_self_intersections"] = int(e5.self_intersections(s_v[st], trisets))
        es_all = e5.edge_stretch(V, s_v, edges)
        es_knee = e5.edge_stretch(V, s_v, edges_knee)
        out_["max_edge_stretch"] = es_all["max_edge_stretch"]; out_["min_edge_stretch"] = es_all["min_edge_stretch"]
        out_["knee_band_max_edge_stretch"] = es_knee["max_edge_stretch"]
        out_["knee_band_min_edge_stretch"] = es_knee["min_edge_stretch"]
        out_["sock_volume_cm3"] = round(float(trimesh.Trimesh(s_v, st, process=False).volume * 1e6), 2)
        out_["eval_seconds"] = round(time.time() - t1, 1)
        return out_

    # static
    static = eval_fast(v, V, tris_near)
    print(f"static: min_clr {static['min_clearance_mm']} cross {static['triangle_intersections_sock_body']} self {static['sock_self_intersections']} ({static['eval_seconds']}s)", flush=True)

    poses = {
        "static": [],
        "knee_60": [(chain[1], "x", sign_y * 60.0)],
        "knee_90": [(chain[1], "x", sign_y * 90.0)],
        "combo_hip30_knee60_ankle20": [(chain[0], "x", sign_y * 30.0), (chain[1], "x", sign_y * 60.0), (chain[2], "x", sign_y * 20.0)],
    }
    results = {"static": static}
    render = {"v_body0": v, "quads": QUADS, "sock_v0": V, "sock_quads": F}
    for pname, moves in poses.items():
        if pname == "static":
            s_d4 = V; b_pose = v
            Wpose = Q
        else:
            Wpose = q.build_pose(Q, chain, parent, moves)
            T = Wpose @ np.linalg.inv(Q)
            b_pose = e6.lbs_dense(v, T, Wb)
            s_c0 = e6.lbs_dense(V, T, W0)
            s_d4 = e5d.dqs(V, Q, Wpose, W4)
            c0 = eval_fast(b_pose, s_c0, tris_near)
            print(f"{pname} C0(LBS,k0): min_clr {c0['min_clearance_mm']} cross {c0['triangle_intersections_sock_body']} self {c0['sock_self_intersections']} stretch {c0['max_edge_stretch']}/{c0['min_edge_stretch']} ({c0['eval_seconds']}s)", flush=True)
            results.setdefault(pname, {})["C0_LBS_k0"] = c0
            render["s_c0_" + pname] = s_c0
        d4 = eval_fast(b_pose, s_d4, tris_near)
        print(f"{pname} D4(DQS,k{args.k}): min_clr {d4['min_clearance_mm']} cross {d4['triangle_intersections_sock_body']} self {d4['sock_self_intersections']} stretch {d4['max_edge_stretch']}/{d4['min_edge_stretch']} ({d4['eval_seconds']}s)", flush=True)
        if pname == "static":
            results["static"] = d4
        else:
            results.setdefault(pname, {})["D4_DQS_k%d" % args.k] = d4
        render["b_" + pname] = b_pose
        render["s_" + pname] = s_d4

    report = {
        "scope": "E6-D: E5-D true-3D-offset sock + dense clearance 4.0mm + Laplacian smooth k=4 + DQS on E6 stylized complete body (+X/.L leg); C0=LBS+surface_interp baseline",
        "body": {"vertices": int(len(v)), "quads": int(len(QUADS)), "volume_cm3": round(body_vol * 1e6, 2), "chain": [names[i] for i in chain]},
        "sock": info,
        "weights": {"method": "surface_interp + Laplacian smooth" if args.k else "surface_interp", "smooth_k": args.k, "lam": 0.5, "skin": "DQS", "baseline": "LBS k=0"},
        "poses": results,
        "wall_s": round(time.time() - t_all, 1),
    }
    (out / "sock_e5d_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    np.savez_compressed(out / "e6_sock_e5d_render_data.npz", **render)
    print(f"wrote {out / 'sock_e5d_report.json'} wall {report['wall_s']}s", flush=True)


if __name__ == "__main__":
    main()