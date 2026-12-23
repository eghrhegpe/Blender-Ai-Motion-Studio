"""E6-D2: E5-D derived over-knee sock with LBS + Laplacian weight smoothing.

Upstream E5-D used DQS + smoothed weights on the neutral body; on the E6
stylized leg DQS degrades badly at 90 deg knee flexion.  This script keeps
the same E5-D sock geometry and weight smoothing (k=4, lambda=0.5) but skins
with LBS, and sweeps the static construction clearance target.

Run:
  python3 workbench/body-gt/e6_sock_lbs_k4.py --target-mm 6.0 --k 4
Outputs:
  workbench/body-gt/out/e6/sock_e5d_lbs_target{target}_report.json
  workbench/body-gt/out/e6/e6_sock_lbs_target{target}_render_data.npz
"""
import argparse
import gc
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
import trimesh
import anny

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "tools")]

import e3_foot_quality as q  # noqa: E402
import e3_topology_transfer as e3  # noqa: E402
import e5_independent_sock as e5  # noqa: E402
import e5d_pose_optimized as e5d  # noqa: E402
import e6_fullbody_stylized as e6  # noqa: E402
import e6_sock_e5d as m  # noqa: E402
from probe_anny_reference import anchors, descendants  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target-mm", type=float, default=6.0)
    ap.add_argument("--k", type=int, default=4)
    ap.add_argument("--wall-mm", type=float, default=2.0)
    ap.add_argument("--out-prefix", default=None)
    args = ap.parse_args()
    target = args.target_mm
    k = args.k
    out = HERE / "out" / "e6"
    out.mkdir(parents=True, exist_ok=True)
    tag = args.out_prefix or f"e6_sock_lbs_target{target}"
    report_path = out / f"{tag}_report.json"
    render_path = out / f"{tag}_render_data.npz"

    model = anny.Anny(local_changes="default", facial_actions="all", topology="anny-quads",
                      rig="anny", skinning_method="lbs")
    o = model()
    V0 = o["vertices"][0].detach().cpu().numpy().astype(np.float64)
    QUADS = model.faces.detach().cpu().numpy().astype(np.int64)
    Q = o["bone_poses"][0].detach().cpu().numpy().astype(np.float64)
    names = list(model.bone_labels)
    parent = np.asarray([int(x) for x in model.bone_parents])
    Wb = model.dense_vertex_bone_weights.detach().cpu().numpy().astype(np.float64)
    Wb /= np.maximum(Wb.sum(1, keepdims=True), 1e-12)
    L_IDX = [i for i, n in enumerate(names)
             if n.endswith(".L") and any(t in n.lower() for t in ("leg", "foot", "toe"))]
    canon, chains = anchors(names, parent, o["rest_bone_heads"][0].detach().cpu().numpy().astype(np.float64))
    sign_y = float(canon[1, 1])
    wl = Wb[:, L_IDX].sum(1)
    side = float(np.sign(V0[wl > .5, 0].mean()))
    chain = [ch for ch in chains if Q[ch[0], 0, 3] * side > .01][0]

    v = np.load(out / "e6_best_body_v.npy").astype(np.float64)
    tris = e3.fan_tris(QUADS)
    if trimesh.Trimesh(v, tris, process=False).volume < 0:
        tris = tris[:, ::-1].copy()
    knee_z = float(Q[chain[1], 2, 3])
    ankle_z = float(Q[chain[2], 2, 3])
    z_bottom = ankle_z + 0.02
    z_top = knee_z + e5.OVER_KNEE_M

    t0 = time.time()
    V, F, st, t_inner, info = m.build_tube_plus(
        v, tris, z_bottom, z_top, target, wall_mm=args.wall_mm, nr=56, ns=80)
    print("built", V.shape, F.shape, info["volume_cm3"], info["clearance_passes"],
          round(time.time() - t0, 1), flush=True)

    trisets = [set(t) for t in st]
    edges = np.unique(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 3]], F[:, [3, 0]]]), axis=0)
    ctri = v[tris].mean(1)
    near = (ctri[:, 0] > -0.02) & (ctri[:, 2] < z_top + 0.10) & (ctri[:, 2] > z_bottom - 0.15)
    tris_near = tris[near]
    leg_set = set([int(x) for x in L_IDX] + descendants(int(chain[0]), parent))
    W0 = e5.transfer_weights(V, v, Wb, Q, names, parent, leg_set, "surface_interp")
    Wk = e5d.smooth_weights(W0, F, k, 0.5)

    def ev(bv, sv):
        body = trimesh.Trimesh(bv, tris, process=False)
        fn = body.face_normals
        r = e5d.clearance_stats(body, fn, sv, st)
        r["inner_wall_min_clearance_mm"] = e5d.clearance_stats(body, fn, sv, st, t_inner)["min_clearance_mm"]
        r["triangle_intersections_sock_body"] = int(e5.intersect_pairs(sv[st], bv[tris_near]))
        r["sock_self_intersections"] = int(e5.self_intersections(sv[st], trisets))
        r["max_edge_stretch"] = e5.edge_stretch(V, sv, edges)["max_edge_stretch"]
        r["min_edge_stretch"] = e5.edge_stretch(V, sv, edges)["min_edge_stretch"]
        return r

    static = ev(v, V)
    print("static", static["min_clearance_mm"], static["inner_wall_min_clearance_mm"],
          static["triangle_intersections_sock_body"], static["sock_self_intersections"], flush=True)
    res = {"static": static, "info": info, "target_mm": target, "skin": "LBS",
           "smooth_k": k, "poses": {}}
    render = {"v_body0": v, "quads": QUADS, "sock_v0": V, "sock_quads": F,
              "b_static": v, "s_static": V}
    poses = {
        "knee_60": [(chain[1], "x", sign_y * 60.0)],
        "knee_90": [(chain[1], "x", sign_y * 90.0)],
        "combo_hip30_knee60_ankle20": [(chain[0], "x", sign_y * 30.0),
                                       (chain[1], "x", sign_y * 60.0),
                                       (chain[2], "x", sign_y * 20.0)],
    }
    for pn, moves in poses.items():
        Wp = q.build_pose(Q, chain, parent, moves)
        T = Wp @ np.linalg.inv(Q)
        bv = e6.lbs_dense(v, T, Wb)
        sv = e6.lbs_dense(V, T, Wk)
        r = ev(bv, sv)
        res["poses"][pn] = r
        print(pn, "LBS k", k, "target", target, r["min_clearance_mm"],
              r["triangle_intersections_sock_body"], r["sock_self_intersections"],
              r["max_edge_stretch"], r["min_edge_stretch"], flush=True)
        gc.collect()
        render["b_" + pn] = bv
        render["s_" + pn] = sv
    report_path.write_text(json.dumps(res, indent=2))
    np.savez_compressed(render_path, **render)
    print("wrote", report_path, render_path, flush=True)


if __name__ == "__main__":
    main()