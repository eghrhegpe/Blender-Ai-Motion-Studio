"""E9: build a sock-side knee corrective target. Instead of only asking for more
skin gap, the posed sock is relaxed with position-based constraints (edge strain
clamp + body clearance + local self-collision repulsion), then inverse-skinned to
rest space and stored as angle-driven deltas (D60/D90/D120).
Run: python3 workbench/body-gt/e9_sock_target.py [--tag gap2_wall2] [--solve] [--eval]

NEGATIVE RESULT (kept on purpose): the solver diverges. Clearance pushes the sock
through 1446 -> 4061 -> 4451 vertices per round while the self-intersection term
saturates at its 300-pair detection cap, so no usable target key is produced.
E9 therefore moved to the popliteal-ease study in e9_sock_slack.py; this file is
kept as the recorded dead end, not as a working path.
"""
import argparse, json, math, sys, time
from pathlib import Path
import numpy as np, trimesh
from scipy.spatial import cKDTree
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "tools")]
import e3_topology_transfer as e3, e5_independent_sock as e5, e5d_pose_optimized as e5d, e6_fullbody_stylized as e6
from probe_anny_reference import descendants

OUT = HERE / "out" / "e9"; OUT.mkdir(parents=True, exist_ok=True); E6 = HERE / "out" / "e6"; E8 = HERE / "out" / "e8"
meta = json.load(open(E6 / "e6_blender_meta.json")); names = meta["names"]; parent = np.array(meta["parents"])
d = np.load(E6 / "e6_blender_data.npz")
v = d["v_best"].astype(np.float64); quads = d["quads"].astype(np.int64)
Wb = d["W"].astype(np.float64); Wb /= np.maximum(Wb.sum(1, keepdims=True), 1e-12); Q = d["Q"].astype(np.float64)
tris = e3.fan_tris(quads)
if trimesh.Trimesh(v, tris, process=False).volume < 0: tris = tris[:, ::-1].copy()
KN = names.index("lowerleg01.L"); FT = names.index("foot.L")
frame = np.load(OUT / "e9_flex_frame.npz"); HINGE = frame["hinge"]; SIGN = float(frame["sign"][0]); KNEE = frame["knee"]
TOE_Y = float(np.mean([Q[names.index(n), 1, 3] for n in names if n.startswith("toe") and n.endswith(".L")]))
FLEX_WORLD = -float(np.sign(TOE_Y - Q[FT, 1, 3]))

def rot_about(deg):
    t = math.radians(SIGN * float(deg)); a = HINGE / np.linalg.norm(HINGE)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    R = np.eye(3) + math.sin(t) * K + (1 - math.cos(t)) * (K @ K)
    C = np.eye(4); C[:3, :3] = R; C[:3, 3] = KNEE - R @ KNEE
    return C

def pose_T(deg):
    C = np.eye(4) if deg == 0 else rot_about(deg)
    Wp = Q.copy(); idx = descendants(KN, parent); Wp[idx] = C @ Wp[idx]
    return Wp @ np.linalg.inv(Q)

# ---- sock data (weights built once and cached) ----
CACHE = OUT / "e9_sock_data.npz"
def load_sock(tag):
    builds = np.load(E8 / "e8_sock_builds.npz")
    V = builds[f"{tag}_V"].astype(np.float64); F = builds[f"{tag}_F"].astype(np.int64)
    if CACHE.exists():
        z = np.load(CACHE)
        if z["tag"].item() == tag: return V, F, z["Wk"].astype(np.float64)
    L_IDX = [i for i, n in enumerate(names) if n.endswith(".L") and any(t in n.lower() for t in ("leg", "foot", "toe"))]
    chain_hip = names.index("upperleg01.L"); leg_set = set([int(x) for x in L_IDX] + descendants(chain_hip, parent))
    W0 = e5.transfer_weights(V, v, Wb, Q, names, parent, leg_set, "surface_interp")
    Wk = e5d.smooth_weights(W0, F, 4, 0.5)
    np.savez_compressed(CACHE, tag=np.array(tag), V=V.astype(np.float32), F=F.astype(np.int32), Wk=Wk.astype(np.float32))
    return V, F, Wk

def sock_edges(F):
    return np.unique(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 3]], F[:, [3, 0]]]), axis=0)

def self_pairs(T, tri_sets, cell_scale=2.4, limit=400):
    n = len(T); c = T.mean(1); r = np.linalg.norm(T - c[:, None], axis=2).max(1)
    cell = max(cell_scale * float(r.max()), 1e-5)
    keys = np.floor(c / cell).astype(np.int64)
    buckets = {}
    for i, k in enumerate(map(tuple, keys)): buckets.setdefault(k, []).append(i)
    tmin, tmax = T.min(1), T.max(1); out = []
    for k, idxs in buckets.items():
        neigh = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    neigh.extend(buckets.get((k[0] + dx, k[1] + dy, k[2] + dz), ()))
        for i in idxs:
            for j in neigh:
                if j <= i: continue
                if np.any(tmax[i] < tmin[j]) or np.any(tmax[j] < tmin[i]): continue
                if tri_sets[i] & tri_sets[j]: continue
                if e5.tri_tri(T[i], T[j]):
                    out.append((i, j))
                    if len(out) >= limit: return out
    return out

def strain_solve(x, E, L0, cmin, cmax, iters=30, stiff=0.7):
    for _ in range(iters):
        dd = x[E[:, 1]] - x[E[:, 0]]; L = np.linalg.norm(dd, axis=1) + 1e-12
        tgt = np.clip(L, cmin * L0, cmax * L0)
        corr = ((tgt - L) / L)[:, None] * dd * (0.5 * stiff)
        np.add.at(x, E[:, 0], corr); np.add.at(x, E[:, 1], -corr)
    return x

def collide(x, body, margin, chunk=400):
    need_n = 0
    for i in range(0, len(x), chunk):
        pts = x[i:i + chunk]
        cp, dist, tid = trimesh.proximity.closest_point(body, pts)
        fn = body.face_normals[tid]
        s = np.einsum("ij,ij->i", pts - cp, fn)
        need = s < margin
        if need.any():
            x[i:i + chunk][need] += fn[need] * ((margin - s[need])[:, None])
        need_n += int(need.sum())
    return x, need_n

def relax(x, F, E, L0, body, rounds=6, cmin=0.62, cmax=1.75, margin_mm=0.4):
    margin = margin_mm / 1000.0
    for r in range(rounds):
        x = strain_solve(x, E, L0, cmin, cmax, iters=25, stiff=0.5)
        x, pushed = collide(x, body, margin)
        print(f"    relax round {r}: clearance-pushed {pushed}", flush=True)
    return x

def inv_apply(delta_target, base, W):
    T = np.zeros((W.shape[1], 4, 4))
    for b in range(W.shape[1]): T[b] = np.eye(4)
    M = np.einsum("nb,bij->nij", W, T)
    return np.linalg.solve(M + 1e-12 * np.eye(3), (delta_target - base)[:, :, None])[:, :, 0]

def metrics(body_v, body_tris, sv, st, trisets, V0, edges, band=None):
    body = trimesh.Trimesh(body_v, body_tris, process=False); fn = body.face_normals
    r = e5d.clearance_stats(body, fn, sv, st)
    tc = body_v[body_tris].mean(1); near = (tc[:, 0] > -0.02) & (tc[:, 2] < -0.20) & (tc[:, 2] > -0.95)
    r["triangle_intersections_sock_body"] = int(e5.intersect_pairs(sv[st], body_v[body_tris[near]]))
    r["sock_self_intersections"] = int(e5.self_intersections(sv[st], trisets))
    es = e5.edge_stretch(V0, sv, edges); r["max_edge_stretch"] = es["max_edge_stretch"]; r["min_edge_stretch"] = es["min_edge_stretch"]
    return r

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--tag", default="gap2_wall2")
    ap.add_argument("--solve", action="store_true"); ap.add_argument("--eval", action="store_true")
    a = ap.parse_args()
    t0 = time.time(); V, F, Wk = load_sock(a.tag); print("sock", V.shape, "weights done", round(time.time() - t0, 1), flush=True)
    E = sock_edges(F); L0 = np.linalg.norm(V[E[:, 0]] - V[E[:, 1]], axis=1)
    st = np.concatenate([F[:, [0, 1, 2]], F[:, [0, 2, 3]]], axis=0); trisets = [set(map(int, t)) for t in st]
    keys_path = OUT / "e9_sock_keys.npz"
    if a.solve:
        keys = {"D60": np.zeros_like(V), "D90": np.zeros_like(V), "D120": np.zeros_like(V)}
        rep = {"schema": "e9-sock-target/v1", "tag": a.tag, "solver": "PBD strain clamp (cmin .6/cmax 1.8) + body clearance 0.4mm + local self repulsion",
               "flex_axis": "hip-to-hip lateral hinge (e9_flex_axis.json)", "angles": {}}
        for deg in (60, 90, 120):
            T = pose_T(deg); base = e6.lbs_dense(V, T, Wk)
            body = trimesh.Trimesh(e6.lbs_dense(v, T, Wb), tris, process=False)
            x = relax(base.copy(), F, E, L0, body, rounds=6)
            M = np.einsum("nb,bij->nij", Wk, T)
            A = M[:, :3, :3]
            D = np.linalg.solve(A + 1e-9 * np.eye(3), (x - base)[:, :, None])[:, :, 0]
            keys[f"D{deg}"] = D
            pre = metrics(e6.lbs_dense(v, T, Wb), tris, base, st, trisets, V, E)
            post = metrics(e6.lbs_dense(v, T, Wb), tris, x, st, trisets, V, E)
            rep["angles"][str(deg)] = {"before": {k: pre[k] for k in ("min_clearance_mm", "triangle_intersections_sock_body", "sock_self_intersections", "max_edge_stretch", "min_edge_stretch")},
                                       "after": {k: post[k] for k in ("min_clearance_mm", "triangle_intersections_sock_body", "sock_self_intersections", "max_edge_stretch", "min_edge_stretch")},
                                       "delta_max_mm": round(float(np.linalg.norm(D, axis=1).max() * 1000), 2),
                                       "posed_move_max_mm": round(float(np.linalg.norm(x - base, axis=1).max() * 1000), 2)}
            print(deg, "before", rep["angles"][str(deg)]["before"], "after", rep["angles"][str(deg)]["after"], flush=True)
        np.savez_compressed(keys_path, **keys, V0=V.astype(np.float32), F=F.astype(np.int32), Wk=Wk.astype(np.float32))
        (OUT / f"e9_sock_target_{a.tag}.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
    if a.eval:
        keys = np.load(keys_path); D60 = keys["D60"].astype(np.float64); D90 = keys["D90"].astype(np.float64); D120 = keys["D120"].astype(np.float64)
        def weights(deg):
            if deg <= 60: x = deg / 60.0; w = x * x * (3 - 2 * x); return w * D60
            if deg <= 90: x = (deg - 60) / 30.0; w = x * x * (3 - 2 * x); return (1 - w) * D60 + w * D90
            x = min(1.0, (deg - 90) / 30.0); w = x * x * (3 - 2 * x); return (1 - w) * D90 + w * D120
        out = {"schema": "e9-sock-eval/v1", "tag": a.tag, "poses": {}}
        for deg in (0, 30, 60, 90, 120):
            T = pose_T(deg); bw = e6.lbs_dense(v, T, Wb); sv = e6.lbs_dense(V + weights(deg), T, Wk)
            r = metrics(bw, tris, sv, st, trisets, V, E)
            out["poses"][str(deg)] = {k: r[k] for k in ("min_clearance_mm", "triangle_intersections_sock_body", "sock_self_intersections", "max_edge_stretch", "min_edge_stretch", "penetrating_samples")}
            print(deg, out["poses"][str(deg)], flush=True)
        (OUT / f"e9_sock_eval_{a.tag}.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print("done", round(time.time() - t0, 1))

if __name__ == "__main__":
    main()
