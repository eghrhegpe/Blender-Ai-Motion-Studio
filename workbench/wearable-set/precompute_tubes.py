"""Route D integration probe — precompute E5-D design sock/boot-shaft geometry,
transferred+smoothed weights and 12-frame procedural walk bone matrices.

Runs with the scientific Python (/opt/python3.12/bin/python3) which has numpy,
trimesh, torch, anny.  The Anny reference npz is ALREADY canonical
(right leg +X, +Y forward, z-up; ground z=-0.81941664).  E5-D's own main() uses
the raw anny model frame (Rz180) plus a 5% lower-leg elongation for its
stress pose; for the wearable assembly we build tubes directly against the
frozen canonical neutral body and do NOT apply the elongation, so the B foot
last and the skirt fit share the exact same rest body.  Clearance is therefore
re-measured by the Blender assembly script; the E5-D report numbers are only a
design reference, not claimed here.

Outputs build/wearable-set/rig.npz:
  names, parents, rest, targets(12,N,4,4), angles(12,2,3), foot_heads(12,2,3),
  body_lbs_max_m(12), sock_V0/sock_F/sock_W/sock_Vf, boot_*, z_bounds, info.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
BODY_GT = ROOT / "workbench" / "body-gt"
sys.path.insert(0, str(BODY_GT))

import e5_independent_sock as e5  # noqa: E402
import e5d_pose_optimized as e5d  # noqa: E402
from e4_rest_binding import descendants  # noqa: E402

REFERENCE = Path("/home/user/sockboots-data/anny-reference/anny_reference.npz")
OUT = ROOT / "build" / "wearable-set" / "rig.npz"
N_FRAMES = 12
HIP_DEG = 22.0
KNEE_BASE_DEG = 6.0
KNEE_SWING_DEG = 36.0
ANKLE_DEG = 11.0
SOCK_TARGET_MM = 4.0
# Integration layering: the E5-D boot shaft is worn OVER the over-knee sock
# (sock outer surface ~7mm from body). E5-D's verified 4.0mm inner clearance
# was an alternative single-layer shaft; here we demand a larger inner gap so
# the two concentric shells do not coincide. Re-measured by assemble_walk.py.
BOOT_TARGET_MM = 9.5
OVER_KNEE_M = 0.10
# B-route foot sock top is at local z~0.3168 -> world -0.5026 (foot_last_report
# sock_top_z_m=0.285 ring measure). E5-D over-knee tube starts just below that
# cuff; the foot/ankle is wrapped by B's derived sock shell, avoiding a doubled
# shin layer.
SOCK_ZB_M = -0.515


def build_weights(data, names):
    idx = data["vertex_bone_indices"]
    w = data["vertex_bone_weights"]
    nb = len(names)
    W = np.zeros((idx.shape[0], nb))
    rows = np.repeat(np.arange(idx.shape[0]), idx.shape[1])
    ids = idx.reshape(-1)
    ws = w.reshape(-1)
    ok = (ws > 0) & (ids >= 0)
    np.add.at(W, (rows[ok], ids[ok]), ws[ok])
    W /= W.sum(1, keepdims=True)
    return W


def leg_angles(phase):
    """Sinusoidal probe gait; positive X rotation swings the leg toward +Y."""
    hip = HIP_DEG * np.sin(phase)
    knee = KNEE_BASE_DEG + KNEE_SWING_DEG * max(0.0, np.sin(phase))
    ankle = ANKLE_DEG * np.sin(phase + 0.55)
    return hip, knee, ankle


def walk_targets(rest, names, parents):
    """12 absolute bone-matrix targets; only R/L leg chains move, pelvis fixed."""
    targets = []
    angles = []
    foot_heads = []
    for f in range(N_FRAMES):
        ph = 2 * np.pi * f / N_FRAMES
        t = rest.copy()
        row = {}
        for side, p in (("R", ph), ("L", ph + np.pi)):
            hip, knee, ankle = leg_angles(p)
            row[side] = {"hip_deg": hip, "knee_deg": knee, "ankle_deg": ankle}
            # e5.bend_inplace rotates around the bone head and descends to foot.
            e5.bend_inplace(t, names.index(f"upperleg01.{side}"), "x", hip, parents)
            e5.bend_inplace(t, names.index(f"lowerleg01.{side}"), "x", knee, parents)
            e5.bend_inplace(t, names.index(f"foot.{side}"), "x", ankle, parents)
        targets.append(t)
        angles.append(row)
        foot_heads.append([
            t[names.index("foot.R"), :3, 3].copy(),
            t[names.index("foot.L"), :3, 3].copy(),
        ])
    return np.asarray(targets), np.asarray(angles, dtype=object), np.asarray(foot_heads)


def mirror_to_right_leg(V, W, names):
    """E5-D section_loop picks the -X (left) contour in canonical frame; the
    B-route boot is on +X (right). Reflect geometry and swap paired L/R weight
    columns. Anny neutral is mirror-symmetric, so clearance is unchanged."""
    V = V.copy()
    V[:, 0] *= -1.0
    perm = np.arange(len(names))
    for i, n in enumerate(names):
        if n.endswith(".L"):
            perm[i] = names.index(n[:-2] + ".R")
        elif n.endswith(".R"):
            perm[i] = names.index(n[:-2] + ".L")
    W = W[:, perm]
    return V, W


def make_tube(tag, v, tris, Wb, rest, names, parents, leg_set, zb, zt, target_mm, nr, ns):
    t0 = time.time()
    V, F, st, t_inner, info = e5d.build_tube(
        v, tris, zb, zt, target_mm, wall_mm=2.0, nr=nr, ns=ns
    )
    W = e5.transfer_weights(
        V, v, Wb, rest, names, parents, leg_set, "surface_interp"
    )
    W = e5d.smooth_weights(W, F, k=4, lam=0.5)
    V, W = mirror_to_right_leg(V, W, names)
    # Static dense signed clearance against the canonical body.
    import trimesh
    body = trimesh.Trimesh(v, tris, process=False)
    stat = e5d.clearance_stats(body, body.face_normals, V, st)
    print(f"[{tag}] {time.time()-t0:.0f}s V={len(V)} quads={len(F)} "
          f"z=({V[:,2].min():.4f},{V[:,2].max():.4f}) "
          f"static_min={stat['min_clearance_mm']}mm pen={stat['max_penetration_mm']}",
          flush=True)
    return {"V": V, "F": F, "W": W, "info": info, "static": stat}


def main():
    t0 = time.time()
    data = np.load(REFERENCE, allow_pickle=False)
    names = data["bone_labels"].tolist()
    parents = [int(x) for x in data["bone_parents"].tolist()]
    v = data["neutral_rest_vertices"].astype(np.float64)
    quads = data["faces"]
    tris = e5.tris_of(quads)
    rest = data["neutral_rest_bone_poses"].astype(np.float64)
    Wb = build_weights(data, names)
    print(f"[ref] verts={len(v)} quads={len(quads)} bones={len(names)} "
          f"zmin={v[:,2].min():.4f} zmax={v[:,2].max():.4f}", flush=True)

    def head(n):
        return float(rest[names.index(n), :3, 3][2])

    knee_r, ankle_r = head("lowerleg01.R"), head("foot.R")
    knee_l, ankle_l = head("lowerleg01.L"), head("foot.L")
    print(f"[z] knee R={knee_r:.4f} ankle R={ankle_r:.4f} "
          f"knee L={knee_l:.4f} ankle L={ankle_l:.4f}", flush=True)

    legs = [names.index("upperleg01.R"), names.index("upperleg01.L")]
    leg_set = set(legs + descendants(legs[0], parents) + descendants(legs[1], parents))

    sock = make_tube(
        "sock", v, tris, Wb, rest, names, parents, leg_set,
        SOCK_ZB_M, knee_r + OVER_KNEE_M, SOCK_TARGET_MM, 56, 80
    )
    boot = make_tube(
        "boot_shaft", v, tris, Wb, rest, names, parents, leg_set,
        ankle_r + 0.015, knee_r - 0.03, BOOT_TARGET_MM, 44, 64
    )

    targets, angles, foot_heads = walk_targets(rest, names, parents)
    # Independent numpy LBS evidence that the body really moves per frame.
    body_move = []
    for t in targets:
        vb = e5.lbs_dense(v, rest, t, Wb)
        body_move.append(float(np.linalg.norm(vb - v, axis=1).max()))
    body_move = np.asarray(body_move)

    def dqs_frames(tube):
        out = np.empty((N_FRAMES, len(tube["V"]), 3))
        for f, t in enumerate(targets):
            out[f] = e5d.dqs(tube["V"], rest, t, tube["W"])
        return out

    sock_vf = dqs_frames(sock)
    boot_vf = dqs_frames(boot)

    # Foot-head displacement evidence vs rest.
    rest_foot = np.array([rest[names.index("foot.R"), :3, 3],
                          rest[names.index("foot.L"), :3, 3]])
    foot_disp = np.linalg.norm(foot_heads - rest_foot[None], axis=2)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        OUT,
        names=np.asarray(names), parents=np.asarray(parents),
        rest=rest, targets=targets,
        angles=np.asarray([json.dumps(a) for a in angles]),
        foot_heads=foot_heads, foot_disp_m=foot_disp, body_lbs_max_m=body_move,
        sock_V0=sock["V"], sock_F=sock["F"], sock_W=sock["W"], sock_Vf=sock_vf,
        sock_info=json.dumps(sock["info"]), sock_static=json.dumps(sock["static"]),
        boot_V0=boot["V"], boot_F=boot["F"], boot_W=boot["W"], boot_Vf=boot_vf,
        boot_info=json.dumps(boot["info"]), boot_static=json.dumps(boot["static"]),
        z_bounds=np.asarray([ankle_r + 0.02, knee_r + OVER_KNEE_M,
                             ankle_r + 0.015, knee_r - 0.03, knee_r, ankle_r]),
    )
    summary = {
        "frames": N_FRAMES, "hip_deg": HIP_DEG, "knee_deg_range": [KNEE_BASE_DEG, KNEE_BASE_DEG + KNEE_SWING_DEG],
        "ankle_deg": ANKLE_DEG, "pelvis": "fixed at rest (no root motion / no IK ground contact)",
        "foot_head_max_disp_m": float(foot_disp.max()),
        "body_lbs_max_m_per_frame": [float(x) for x in body_move],
        "sock_static": sock["static"], "boot_static": boot["static"],
        "elapsed_s": round(time.time() - t0, 1),
    }
    (OUT.parent / "precompute_summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == "__main__":
    main()
