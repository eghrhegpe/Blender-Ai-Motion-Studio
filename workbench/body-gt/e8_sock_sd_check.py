"""Geometry check for E8 SurfaceDeform socks (same口径 as e8_sock_sweep.py).
Run per tag: E8_SD_TAG=gap6_wall2 python3 workbench/body-gt/e8_sock_sd_check.py
"""
import json, os, sys
from pathlib import Path
import numpy as np, trimesh
HERE = Path(__file__).resolve().parent; OUT = HERE / "out" / "e8"; E6 = HERE / "out" / "e6"
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "tools")]
import e3_foot_quality as q, e3_topology_transfer as e3, e5_independent_sock as e5, e5d_pose_optimized as e5d, e6_fullbody_stylized as e6
TAG = os.environ["E8_SD_TAG"]
e6d = np.load(E6 / "e6_blender_data.npz"); meta = json.load(open(E6 / "e6_blender_meta.json"))
v = e6d["v_best"].astype(np.float64); quads = e6d["quads"].astype(np.int64); W = e6d["W"].astype(np.float64); Q = e6d["Q"].astype(np.float64)
W /= np.maximum(W.sum(1, keepdims=True), 1e-12); names = meta["names"]; parent = np.array(meta["parents"])
KN = names.index("lowerleg01.L"); FT = names.index("foot.L")
TOE_Y = float(np.mean([Q[names.index(n), 1, 3] for n in names if n.startswith("toe") and n.endswith(".L")]))
FLEX = -float(np.sign(TOE_Y - Q[FT, 1, 3])); tris = e3.fan_tris(quads)
if trimesh.Trimesh(v, tris, process=False).volume < 0: tris = tris[:, ::-1].copy()
kz = float(Q[KN, 2, 3]); az = float(Q[names.index("lowerleg02.L"), 2, 3]); z_bottom = az + 0.02; z_top = kz + 0.08
ctri = v[tris].mean(1); near = (ctri[:, 0] > -0.02) & (ctri[:, 2] < z_top + 0.10) & (ctri[:, 2] > z_bottom - 0.15); tris_near = tris[near]
builds = np.load(OUT / "e8_sock_builds.npz"); V0 = builds[f"{TAG}_V"].astype(np.float64); F = builds[f"{TAG}_F"].astype(np.int64)
st = np.concatenate([F[:, [0, 1, 2]], F[:, [0, 2, 3]]], axis=0); trisets = [set(map(int, t)) for t in st]
edges = np.unique(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 3]], F[:, [3, 0]]]), axis=0)
sd = np.load(OUT / "e8_sock_sd_eval.npz")
def T(deg): return q.build_pose(Q, [], parent, [(KN, "x", FLEX * float(deg))]) @ np.linalg.inv(Q)
entry = {"tag": TAG, "method": "SurfaceDeform", "poses": {}}
for deg in (0, 30, 60, 90, 120):
    bv = e6.lbs_dense(v, T(deg), W) if deg else v
    sv = sd[f"{TAG}__{deg}"].astype(np.float64)
    body = trimesh.Trimesh(bv, tris, process=False); fn = body.face_normals
    r = e5d.clearance_stats(body, fn, sv, st)
    r["triangle_intersections_sock_body"] = int(e5.intersect_pairs(sv[st], bv[tris_near]))
    r["sock_self_intersections"] = int(e5.self_intersections(sv[st], trisets))
    es = e5.edge_stretch(V0, sv, edges); r["max_edge_stretch"] = es["max_edge_stretch"]; r["min_edge_stretch"] = es["min_edge_stretch"]
    entry["poses"][str(deg)] = r
    print(TAG, deg, r["min_clearance_mm"], r["triangle_intersections_sock_body"], r["sock_self_intersections"], r["min_edge_stretch"], flush=True)
(OUT / f"e8_sock_sd_cfg_{TAG}.json").write_text(json.dumps(entry, indent=2), encoding="utf-8")
