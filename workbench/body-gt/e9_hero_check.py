"""Triangle-level clearance for E9 hero: T2 corrective-target body + gap2_wall2 sock
(Surface Deform) under correct flexion."""
import json, sys
from pathlib import Path
import numpy as np, trimesh
HERE = Path(__file__).resolve().parent; OUT = HERE / "out" / "e9"; E6 = HERE / "out" / "e6"
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "tools")]
import e3_topology_transfer as e3, e5_independent_sock as e5, e5d_pose_optimized as e5d
TAG = "gap2_wall2_ease2"
d = np.load(E6 / "e6_blender_data.npz"); quads = d["quads"].astype(np.int64); tris = e3.fan_tris(quads)
builds = np.load(OUT / "e8_sock_builds.npz"); F = builds[f"{TAG}_F"].astype(np.int64)
st = np.concatenate([F[:, [0, 1, 2]], F[:, [0, 2, 3]]], axis=0); trisets = [set(map(int, t)) for t in st]
edges = np.unique(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 3]], F[:, [3, 0]]]), axis=0)
ev = np.load(OUT / "e8_hero_eval.npz"); body0 = ev["body__0"].astype(np.float64); sock0 = ev["sock__0"].astype(np.float64)
tc = body0[tris].mean(1); near = (tc[:, 0] > -0.02) & (tc[:, 2] < -0.20) & (tc[:, 2] > -0.95); tris_near = tris[near]
res = {"sock": f"E8 {TAG} (gap 2mm, wall 2mm) SurfaceDeform on T2 target body", "body": "E6 body + E8_Knee120_T2 shape key (Blender-native masked CS)", "poses": {}}
for ang in (0, 30, 60, 90, 120):
    bv = ev[f"body__{ang}"].astype(np.float64); sv = ev[f"sock__{ang}"].astype(np.float64)
    body = trimesh.Trimesh(bv, tris, process=False); fn = body.face_normals
    r = e5d.clearance_stats(body, fn, sv, st)
    r["triangle_intersections_sock_body"] = int(e5.intersect_pairs(sv[st], bv[tris_near]))
    r["sock_self_intersections"] = int(e5.self_intersections(sv[st], trisets))
    es = e5.edge_stretch(sock0, sv, edges); r["max_edge_stretch"] = es["max_edge_stretch"]; r["min_edge_stretch"] = es["min_edge_stretch"]
    res["poses"][str(ang)] = r; print(ang, r["min_clearance_mm"], r["triangle_intersections_sock_body"], r["sock_self_intersections"], r["max_edge_stretch"], r["min_edge_stretch"], flush=True)
(OUT / "e9_hero_report.json").write_text(json.dumps(res, indent=2))
