"""E9-B: local material slack (rest-space ease) at the popliteal crease instead of
unfolding the fold. A garment needs extra material at the knee back so it folds
rather than tucks into itself; test amplitudes 0-4 mm on the gap2_wall2 sock.
Run: python3 workbench/body-gt/e9_sock_slack.py --sweep
     python3 workbench/body-gt/e9_sock_slack.py --eval 3
"""
import argparse, json, math, sys
from pathlib import Path
import numpy as np, trimesh
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "tools")]
import e3_topology_transfer as e3, e5_independent_sock as e5, e5d_pose_optimized as e5d, e6_fullbody_stylized as e6
from probe_anny_reference import descendants

OUT = HERE / "out" / "e9"; E6 = HERE / "out" / "e6"
meta = json.load(open(E6 / "e6_blender_meta.json")); names = meta["names"]; parent = np.array(meta["parents"])
d = np.load(E6 / "e6_blender_data.npz"); v = d["v_best"].astype(np.float64); quads = d["quads"].astype(np.int64)
Wb = d["W"].astype(np.float64); Wb /= np.maximum(Wb.sum(1, keepdims=True), 1e-12); Q = d["Q"].astype(np.float64)
tris = e3.fan_tris(quads)
if trimesh.Trimesh(v, tris, process=False).volume < 0:
    tris = tris[:, ::-1].copy()
KN = names.index("lowerleg01.L")
frame = np.load(OUT / "e9_flex_frame.npz"); HINGE = frame["hinge"]; SIGN = float(frame["sign"][0])
KNEE = frame["knee"]; ANTERIOR = frame["anterior"]


def pose_T(deg):
    if deg == 0:
        return np.eye(4)[None].repeat(Q.shape[0], 0)
    t = math.radians(SIGN * float(deg)); a = HINGE / np.linalg.norm(HINGE)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    R = np.eye(3) + math.sin(t) * K + (1 - math.cos(t)) * (K @ K)
    C = np.eye(4); C[:3, :3] = R; C[:3, 3] = KNEE - R @ KNEE
    Wp = Q.copy(); idx = descendants(KN, parent); Wp[idx] = C @ Wp[idx]
    return Wp @ np.linalg.inv(Q)


cache = np.load(OUT / "e9_sock_data.npz")
V = cache["V"].astype(np.float64); F = cache["F"].astype(np.int64); Wk = cache["Wk"].astype(np.float64)
E = np.unique(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 3]], F[:, [3, 0]]]), axis=0)
st = np.concatenate([F[:, [0, 1, 2]], F[:, [0, 2, 3]]], axis=0)
trisets = [set(map(int, t)) for t in st]
kz = float(KNEE[2])

vc = np.zeros_like(V)
for f in F:
    vc[f] += np.cross(V[f[1]] - V[f[0]], V[f[2]] - V[f[0]])
vn = vc / np.maximum(np.linalg.norm(vc, axis=1, keepdims=True), 1e-12)
# 朝外定向：内表面法向朝人体，直接用会推进体内；用体表最近面法向统一翻正
body_rest = trimesh.Trimesh(v, tris, process=False)
cp, dist, tid = trimesh.proximity.closest_point(body_rest, V)
fn_b = body_rest.face_normals[tid]
flip = np.einsum("ij,ij->i", vn, fn_b) < 0
vn[flip] *= -1.0
print("oriented normals flipped", int(flip.sum()), "of", len(V), flush=True)
post = np.clip(np.dot(V - KNEE, ANTERIOR), -0.2, 0.2)
fam = 1.0 / (1.0 + np.exp(post / 0.02))
gz = np.exp(-((V[:, 2] - kz) / 0.055) ** 2)
wslack = fam * gz
print("slack weights: >0.05", int((wslack > 0.05).sum()), "max", round(float(wslack.max()), 3), flush=True)


def slack_rest(amp_mm):
    return V + (amp_mm / 1000.0) * wslack[:, None] * vn


def metrics(bv, sv, V0):
    body = trimesh.Trimesh(bv, tris, process=False); fn = body.face_normals
    r = e5d.clearance_stats(body, fn, sv, st)
    tc = bv[tris].mean(1)
    near = (tc[:, 0] > -0.02) & (tc[:, 2] < kz + 0.30) & (tc[:, 2] > kz - 0.55)
    r["triangle_intersections_sock_body"] = int(e5.intersect_pairs(sv[st], bv[tris[near]]))
    r["sock_self_intersections"] = int(e5.self_intersections(sv[st], trisets))
    es = e5.edge_stretch(V0, sv, E)
    r["max_edge_stretch"] = es["max_edge_stretch"]; r["min_edge_stretch"] = es["min_edge_stretch"]
    return r


KEYS = ("min_clearance_mm", "triangle_intersections_sock_body", "sock_self_intersections",
        "max_edge_stretch", "min_edge_stretch")


def run_amp(amp):
    V0 = slack_rest(amp); entry = {}
    for deg in (0, 30, 60, 90, 120):
        T = pose_T(deg)
        bw = e6.lbs_dense(v, T, Wb); sv = e6.lbs_dense(V0, T, Wk)
        r = metrics(bw, sv, V0); entry[str(deg)] = {k: r[k] for k in KEYS}
        print(amp, deg, entry[str(deg)], flush=True)
    return entry


ap = argparse.ArgumentParser(); ap.add_argument("--sweep", action="store_true"); ap.add_argument("--eval", type=float, default=None)
a = ap.parse_args()
if a.eval is not None:
    rep = {"schema": "e9-sock-slack/v1", "tag": "gap2_wall2", "amp_mm": a.eval,
           "slack_field": "sigmoid(posterior/0.02)*exp(-((z-knee_z)/0.055)^2)", "poses": run_amp(a.eval)}
    (OUT / f"e9_slack_{a.eval:g}.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
if a.sweep:
    rep = {"schema": "e9-sock-slack-sweep/v1", "tag": "gap2_wall2",
           "solver": "rest-space posterior knee ease along vertex normal",
           "slack_field": "sigmoid(posterior/0.02)*exp(-((z-knee_z)/0.055)^2)", "amps": {}}
    for amp in (0.0, 1.0, 2.0, 3.0, 4.0):
        rep["amps"][f"{amp:g}"] = run_amp(amp)
        (OUT / "e9_slack_sweep.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
    np.savez_compressed(OUT / "e9_slack_rest.npz", V=V.astype(np.float32), F=F.astype(np.int32),
                        wslack=wslack.astype(np.float32), vn=vn.astype(np.float32))
    print("sweep done")