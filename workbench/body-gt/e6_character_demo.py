"""E6 bonus: assemble a wear-able outfit on the E4 body for a native Blender render.

  * full over-knee socks on BOTH legs: right = E6 full sock (e6_fullsock.npz, DQS k=2 posed),
    left = the same sock mirrored across x=0 (left leg is unposed, so posed == mirrored rest)
  * boot shafts on both legs: E5-D tube builder (build_tube), independent surface_interp weights
    + Laplacian k=4 + DQS
  * JK pleated skirt: procedural single-wall A-line skirt (96 theta x 14 rings, 24 pleats,
    20 mm pleat depth at hem) derived from the body section at the waist; independent weights
    (surface_interp + Laplacian k=2) + DQS; white hem band via face material index.

Exports out/e6/char/e6_character.npz consumed by e6_blender_character.py (Cycles CPU render).
This is a visual demo of the E6 outfit stack, not an acceptance test (skirt has no clearance gate).
Run: python3 workbench/body-gt/e6_character_demo.py
"""
import argparse
import json
import math
import time
from pathlib import Path

import numpy as np
import torch
import trimesh

import anny
import e5_independent_sock as e5
import e5d_pose_optimized as d
import e6_sock_system as e6

HERE = Path(__file__).resolve().parent


def mirror_bone_cols(W, names):
    idx = {n: i for i, n in enumerate(names)}
    perm = np.arange(len(names))
    for i, n in enumerate(names):
        if n.endswith(".R"):
            perm[i] = idx[n[:-2] + ".L"]
        elif n.endswith(".L"):
            perm[i] = idx[n[:-2] + ".R"]
    return W[:, perm]


def topk(W, k=4):
    idx = np.argsort(-W, axis=1)[:, :k]; w = np.take_along_axis(W, idx, axis=1)
    w = w / np.maximum(w.sum(1, keepdims=True), 1e-12)
    return idx, w


def torso_loop(v, tris, z):
    """Single torso section loop at height z (|centroid x| < 6 cm; excludes arm loops)."""
    mesh = trimesh.Trimesh(v, tris, process=False)
    sec = mesh.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
    cands = []
    for poly in sec.discrete:
        p2 = np.asarray(poly)[:, :2]; c = p2.mean(0)
        if abs(c[0]) < 0.06 and len(p2) > 20:
            cands.append((len(p2), p2))
    if not cands:
        raise RuntimeError(f"no torso loop at z={z}")
    return max(cands, key=lambda x: x[0])[1]


def build_skirt(v1, tris, Wb, rest, names, parents, leg_set, pose):
    z_w, z_h = 0.145, -0.115
    loop = torso_loop(v1, tris, z_w)
    c2 = np.asarray(loop).mean(0)
    nt, nr = 96, 14; pleats = 24
    th = np.arange(nt) * 2 * math.pi / nt
    rb = np.array([e5.ray_radius(np.asarray(loop), c2, t) or 0.15 for t in th])
    rb = rb + 0.004
    V = np.zeros((nr, nt, 3))
    for r in range(nr):
        t = r / (nr - 1)
        z = z_w + (z_h - z_w) * t
        a = 0.002 + 0.020 * t ** 1.2
        rr = rb * (1.0 + 0.06 * t) + 0.10 * t + a * (0.5 + 0.5 * np.cos(pleats * th))
        V[r, :, 0] = c2[0] + rr * np.cos(th); V[r, :, 1] = c2[1] + rr * np.sin(th); V[r, :, 2] = z
    Vf = V.reshape(-1, 3)
    F = []
    for r in range(nr - 1):
        for s in range(nt):
            F.append([r * nt + s, r * nt + (s + 1) % nt, (r + 1) * nt + (s + 1) % nt, (r + 1) * nt + s])
    F = np.asarray(F, dtype=np.int64)
    fmat = np.array([1 if (q // nt) >= nr - 3 else 0 for q in range(len(F))], dtype=np.int64)  # hem band white
    W = e5.transfer_weights(Vf, v1, Wb, rest, names, parents, leg_set, "surface_interp")
    W = d.smooth_weights(W, F, 2, lam=0.5)
    S = d.dqs(Vf, rest, pose, W)
    return {"V": Vf, "F": F, "W": W, "S": S, "fmat": fmat, "info": {"rings": nr, "theta": nt, "quads": len(F), "pleats": pleats, "z_waist": z_w, "z_hem": z_h}}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", type=Path, default=HERE / "out" / "e6" / "char"); args = ap.parse_args()
    out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    model = anny.Anny(topology="anny-quads").to(dtype=torch.float32)
    b = e6.make_body(model); v1, tris, Wb, rest, names, parents, leg_set = b["v"], b["tris"], b["Wb"], b["rest"], b["names"], b["parents"], b["leg_set"]
    pose = e5.chain_pose(rest, names, parents, e6.ROTS)
    # --- socks from the fullsock npz
    z = np.load(HERE / "out" / "e6" / "e6_fullsock.npz")
    sV, sF, Wk = z["sock_V"], z["sock_F"], z["W_full"].astype(np.float64)
    # faces = quad walls + cuff rim (sF) + toe-cap triangles (sock_Fcap, E6 toe closure)
    sFl = [list(map(int, q)) for q in sF] + [list(map(int, t)) for t in z["sock_Fcap"]]
    nq_sock = len(sFl)
    sockR = {"V": sV, "F": sFl, "W": Wk, "S": z["sock_pose_dqs"].astype(np.float64), "fmat": np.zeros(nq_sock, dtype=np.int64)}
    nst = len(z["sock_stations"]); NS = int(z["NS"]); nq_ring = (nst - 1) * 2 * NS
    sockR["fmat"][nq_ring + np.arange(NS)] = 1  # cuff rim quads (consecutive after wall quads) white
    sockR["fmat"][len(sF):] = 0  # toe cap navy
    # left sock: build NATIVELY on the left leg (side=+1: left-leg foot/section station finding on the real
    # body, no mirroring -> real body normals & left-foot cross-sections), fresh surface_interp weights +
    # smoothing k=2 + DQS. A mirrored right sock poked at the asymmetric left toes; a mirrored-body build
    # produced inflated rings (25 mm from the skin) because the mirrored mesh has inverted normals.
    kneeL = float(rest[names.index("lowerleg01.L"), 2, 3]); ankleL = float(rest[names.index("foot.L"), 2, 3])
    sL = e6.build_full_sock(b["body"], kneeL, ankleL, 26, 12, 36, NS, side=1)
    sVL = sL["V"]
    sFL = [list(map(int, q)) for q in sL["F"]] + [list(map(int, t)) for t in sL["Fcap"]]
    WL = e5.transfer_weights(sVL, v1, Wb, rest, names, parents, leg_set, "surface_interp")
    WL = d.smooth_weights(WL, sL["F"], 2, lam=0.5)
    SL = d.dqs(sVL, rest, pose, WL)
    fmatL = np.zeros(len(sFL), dtype=np.int64); nstL = len(sL["stations"])
    fmatL[(nstL - 1) * 2 * NS + np.arange(NS)] = 1   # cuff rim white (cap tris stay navy index 0)
    sockL = {"V": sVL, "F": sFL, "W": WL, "S": SL, "fmat": fmatL, "info": sL["info"]}
    # --- boots (E5-D tube)
    boots = {}
    for side, sgn in (("R", 1.0), ("L", -1.0)):
        V, F, st, t_inner, info = d.build_tube(v1, tris, b["ankle1"] + 0.015, b["knee1"] - 0.03, 13.0, wall_mm=2.5, nr=44, ns=64)
        W = e5.transfer_weights(V, v1, Wb, rest, names, parents, leg_set, "surface_interp")
        W = d.smooth_weights(W, F, 4, lam=0.5)
        if side == "R":
            S = d.dqs(V, rest, pose, W); VV = V; WW = W
        else:
            VV = V * np.array([-1.0, 1.0, 1.0]); S = VV.copy(); WW = mirror_bone_cols(W, names)
        q_inner = ((np.arange(len(F)) % 2) == 1)
        fmat = np.where(q_inner, 2, 0).astype(np.int64)  # inner lining darker
        boots[side] = {"V": VV, "F": F, "W": WW, "S": S, "fmat": fmat, "info": info}
    skirt = build_skirt(v1, tris, Wb, rest, names, parents, leg_set, pose)
    print("[char] sockR", nq_sock, "sockL built natively tris", len(sL["st"]), "boot", len(boots["R"]["F"]), "skirt", skirt["info"], f"{time.time()-t0:.0f}s", flush=True)
    # --- pack all objects to npz (top-4 weights per object)
    save = {"body_v": v1, "body_tris": tris, "rest": rest, "pose": pose, "names": np.array(names), "parents": np.array(parents)}
    bidx, bw = topk(Wb, 12); save["body_w_idx"] = bidx; save["body_w_val"] = bw
    save["body_S"] = e5.lbs_dense(v1, rest, pose, Wb)
    objs = {"sockR": sockR, "sockL": sockL, "bootR": boots["R"], "bootL": boots["L"], "skirt": skirt}
    for k, o in objs.items():
        idx, w = topk(o["W"], 8)
        save[f"{k}_V"] = o["V"]; save[f"{k}_F"] = np.array([np.asarray(f, dtype=np.int64) for f in o["F"]], dtype=object); save[f"{k}_S"] = o["S"]; save[f"{k}_w_idx"] = idx; save[f"{k}_w_val"] = w; save[f"{k}_fmat"] = o["fmat"]
    np.savez_compressed(out / "e6_character.npz", **save)
    rep = {"objects": {k: {"quads": int(len(o["F"])), "verts": int(len(o["V"])), "materials": sorted(set(int(x) for x in o["fmat"]))} for k, o in objs.items()},
           "boot_info": {k: {kk: vv for kk, vv in boots[k]["info"].items() if kk != "clearance_passes"} for k in boots},
           "skirt_info": skirt["info"], "pose": e6.ROTS, "elapsed_s": round(time.time() - t0, 1),
           "scope": "visual character demo: full sock (E6) both legs, boot shafts (E5-D tube), procedural JK pleated skirt; skirt has no clearance acceptance"}
    (out / "e6_character_report.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(rep["objects"]), flush=True)


if __name__ == "__main__":
    main()