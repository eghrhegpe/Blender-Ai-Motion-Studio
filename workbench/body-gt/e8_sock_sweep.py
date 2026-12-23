"""E8 sock variable isolation on E6 body under corrected anatomical flexion:
gap sweep (0.5/1/2/4/6 mm, wall=2mm) + wall-thickness sweep (0.5/1/2/4mm at gap=2mm),
using surface-interp + Laplacian k=4 weights + LBS. Saves rest socks for SurfaceDeform.
Run: python3 workbench/body-gt/e8_sock_sweep.py
"""
import json, sys, time
from pathlib import Path
import numpy as np, trimesh, anny

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "tools")]
import e3_foot_quality as q, e3_topology_transfer as e3, e5_independent_sock as e5
import e5d_pose_optimized as e5d, e6_fullbody_stylized as e6, e6_sock_e5d as m
from probe_anny_reference import anchors, descendants

OUT = HERE / "out" / "e8"; OUT.mkdir(parents=True, exist_ok=True)
t0 = time.time()
model = anny.Anny(local_changes="default", facial_actions="all", topology="anny-quads", rig="anny", skinning_method="lbs")
o = model(); V0 = o["vertices"][0].detach().cpu().numpy().astype(np.float64)
QUADS = model.faces.detach().cpu().numpy().astype(np.int64)
Q = o["bone_poses"][0].detach().cpu().numpy().astype(np.float64)
names = list(model.bone_labels); parent = np.asarray([int(x) for x in model.bone_parents])
Wb = model.dense_vertex_bone_weights.detach().cpu().numpy().astype(np.float64); Wb /= np.maximum(Wb.sum(1, keepdims=True), 1e-12)
L_IDX = [i for i, n in enumerate(names) if n.endswith(".L") and any(t in n.lower() for t in ("leg", "foot", "toe"))]
canon, chains = anchors(names, parent, o["rest_bone_heads"][0].detach().cpu().numpy().astype(np.float64))
sign_y = float(canon[1, 1]); wl = Wb[:, L_IDX].sum(1); side = float(np.sign(V0[wl > .5, 0].mean()))
chain = [ch for ch in chains if Q[ch[0], 0, 3] * side > .01][0]
FT = names.index("foot.L"); TOE_Y = float(np.mean([Q[names.index(n), 1, 3] for n in names if n.startswith("toe") and n.endswith(".L")]))
anterior = float(np.sign(TOE_Y - Q[FT, 1, 3])); FLEX = -anterior
v = np.load(HERE / "out" / "e6" / "e6_best_body_v.npy").astype(np.float64)
tris = e3.fan_tris(QUADS)
if trimesh.Trimesh(v, tris, process=False).volume < 0: tris = tris[:, ::-1].copy()
knee_z = float(Q[chain[1], 2, 3]); ankle_z = float(Q[chain[2], 2, 3])
z_bottom = ankle_z + 0.02; z_top = knee_z + e5.OVER_KNEE_M
ctri = v[tris].mean(1)
near = (ctri[:, 0] > -0.02) & (ctri[:, 2] < z_top + 0.10) & (ctri[:, 2] > z_bottom - 0.15)
tris_near = tris[near]
leg_set = set([int(x) for x in L_IDX] + descendants(int(chain[0]), parent))
body_mesh = trimesh.Trimesh(v, tris, process=False); body_fn = body_mesh.face_normals

def pose_T(deg):
    Wp = q.build_pose(Q, chain, parent, [(chain[1], "x", FLEX * float(deg))])
    return Wp @ np.linalg.inv(Q)

Ts = {deg: pose_T(deg) for deg in (0, 30, 60, 90, 120)}
bodies = {deg: (e6.lbs_dense(v, Ts[deg], Wb) if deg else v) for deg in Ts}

def eval_sock(sv, Vrest, st, trisets, edges):
    r = e5d.clearance_stats(body_mesh, body_fn, sv, st)
    r["triangle_intersections_sock_body"] = int(e5.intersect_pairs(sv[st], v[tris_near])) if np.allclose(sv, Vrest) else None
    r["sock_self_intersections"] = int(e5.self_intersections(sv[st], trisets))
    es = e5.edge_stretch(Vrest, sv, edges)
    r["max_edge_stretch"] = es["max_edge_stretch"]; r["min_edge_stretch"] = es["min_edge_stretch"]
    return r

configs = [("gap", g, 2.0) for g in (0.5, 1.0, 2.0, 4.0, 6.0)] + [("wall", 2.0, w) for w in (0.5, 1.0, 4.0)]
import os as _os
_cfg_all = list(configs); _chunk = _os.environ.get("E8_SOCK_CHUNK"); _sel = _os.environ.get("E8_SOCK_SELECT")
if _sel:
    _idx = [int(x) for x in _sel.split(",")]
    out_suffix = "_s" + "_".join(str(x) for x in _idx)
    configs = [_cfg_all[i] for i in _idx]
elif _chunk:
    _a, _b = [int(x) for x in _chunk.split(",")]
    out_suffix = f"_c{_a}_{_b}"
    configs = _cfg_all[_a:_b]
else:
    out_suffix = ""
report = {"schema": "e8-sock-sweep/v1", "flex_world_x_deg_sign": FLEX, "anterior_sign_y": anterior,
          "body": "E6 stylized body; sock E5-D builder; skin=LBS; smooth k=4", "configs": {}}
saved = {"body_v0": v.astype(np.float32), "body_quads": QUADS.astype(np.int32)}
for sweep, gap, wall in configs:
    tag = f"gap{gap:g}_wall{wall:g}"
    print("BUILD", tag, flush=True)
    V, F, st, t_inner, info = m.build_tube_plus(v, tris, z_bottom, z_top, float(gap), wall_mm=float(wall), nr=56, ns=80)
    trisets = [set(int(x) for x in t) for t in st]
    edges = np.unique(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 3]], F[:, [3, 0]]]), axis=0)
    W0 = e5.transfer_weights(V, v, Wb, Q, names, parent, leg_set, "surface_interp")
    Wk = e5d.smooth_weights(W0, F, 4, 0.5)
    saved[f"{tag}_V"] = V.astype(np.float32); saved[f"{tag}_F"] = F.astype(np.int32)
    entry = {"sweep": sweep, "gap_mm": gap, "wall_mm": wall, "info": info, "poses": {}}
    for deg in (0, 30, 60, 90, 120):
        bv = bodies[deg]
        sv = V if deg == 0 else e6.lbs_dense(V, Ts[deg], Wk)
        p = eval_sock(sv, V, st, trisets, edges)
        # recompute exact cross against posed body
        if deg:
            bm = trimesh.Trimesh(bv, tris, process=False); fn = bm.face_normals
            p2 = e5d.clearance_stats(bm, fn, sv, st)
            p2["triangle_intersections_sock_body"] = int(e5.intersect_pairs(sv[st], bv[tris_near]))
            p2["sock_self_intersections"] = p["sock_self_intersections"]
            p2["max_edge_stretch"] = p["max_edge_stretch"]; p2["min_edge_stretch"] = p["min_edge_stretch"]
            p = p2
        entry["poses"][str(deg)] = p
        print(tag, deg, p["min_clearance_mm"], p["triangle_intersections_sock_body"], p["sock_self_intersections"], p["min_edge_stretch"], flush=True)
    report["configs"][tag] = entry
    np.savez_compressed(OUT / f"e8_sock_cfg_{tag}.npz", body_v0=saved["body_v0"], body_quads=saved["body_quads"], V=saved[f"{tag}_V"], F=saved[f"{tag}_F"])
    (OUT / f"e8_sock_cfg_{tag}.json").write_text(json.dumps(entry, indent=2), encoding="utf-8")
np.savez_compressed(OUT / f"e8_sock_builds{out_suffix}.npz", **saved)
report["total_s"] = round(time.time() - t0, 1)
(OUT / f"e8_sock_sweep_report{out_suffix}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
print("DONE", report["total_s"])
