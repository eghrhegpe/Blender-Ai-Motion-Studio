"""E7-C: build knee-angle-driven pose-space corrective shape keys for E6 body.

Corrected flexion (world Rx +deg in this Anny source frame).
Key1 (90deg): inverse-skinned delta from knee-helper target (best corrected-flexion 90 shape).
Key2 (120deg): inverse-skinned delta from E6 LBS baseline (best available corrected-flexion 120 shape;
Corrective Smooth / helper / DQS all fold or over-stretch at 120 in this weight setup).
Outputs out/e7/e7_psd_keys.npz and e7_psd_report.json.
"""
import json, sys
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "tools")]
import e3_foot_quality as q
import e3_topology_transfer as e3
import e6_fullbody_stylized as e6

OUT = HERE / "out" / "e7"; E6 = HERE / "out" / "e6"
data = np.load(E6 / "e6_blender_data.npz")
vb = data["v_best"].astype(np.float64); quads = data["quads"].astype(np.int64)
W = data["W"].astype(np.float64); W /= np.maximum(W.sum(1, keepdims=True), 1e-12)
Q = data["Q"].astype(np.float64); meta = json.load(open(E6 / "e6_blender_meta.json", encoding="utf-8"))
parent = np.array(meta["parents"]); kz = Q[4, 2, 3]
names = meta["names"]; FT = names.index("foot.L")
TOE_Y = float(np.mean([Q[names.index(n), 1, 3] for n in names if n.startswith("toe") and n.endswith(".L")]))
ANTERIOR_SIGN = float(np.sign(TOE_Y - Q[FT, 1, 3])); FLEX_SIGN = -ANTERIOR_SIGN
ev = np.load(OUT / "e7_eval.npz")
tris = e3.fan_tris(quads); tc = vb[tris].mean(1); band = (np.abs(tc[:, 2] - kz) < 0.075) & (tc[:, 0] > 0.02)

def pose_T(ang):
    Wp = q.build_pose(Q, [2, 4, 6], parent, [(4, "x", FLEX_SIGN * float(ang))])
    return Wp @ np.linalg.inv(Q)
def lbs(vv, T): return e6.lbs_dense(vv, T, W)
def inv_apply(target, base, T):
    M = np.einsum("nb,bij->nij", W, T)
    return np.linalg.solve(M, np.concatenate([target - base, np.zeros((len(W), 1))], 1)[:, :, None])[:, :3, 0]
def metrics(vp):
    r0, r1, r2 = vb[tris[:, 0]], vb[tris[:, 1]], vb[tris[:, 2]]
    n0, n1, n2 = vp[tris[:, 0]], vp[tris[:, 1]], vp[tris[:, 2]]
    Er = np.stack([r1 - r0, r2 - r0], 1); En = np.stack([n1 - n0, n2 - n0], 1)
    G = Er @ Er.transpose(0, 2, 1) + 1e-18 * np.eye(2); F = En.transpose(0, 2, 1) @ np.linalg.inv(G) @ Er
    S = np.linalg.svd(F, compute_uv=False)[:, :2]; s1 = np.clip(S[:, 0], 1e-9, None); s2 = np.clip(S[:, 1], 1e-9, None)
    a, b = s2[band], s1[band]
    return dict(s2_min=round(float(a.min()), 3), s2_p05=round(float(np.percentile(a, 5)), 3),
                s2_lt03=round(float((a < 0.3).mean()), 3), s1_max=round(float(b.max()), 3),
                s1_p95=round(float(np.percentile(b, 95)), 3))

T90 = pose_T(90); T120 = pose_T(120)
D1 = inv_apply(ev["e6_helper__90"].astype(np.float64), lbs(vb, T90), T90)
D2 = inv_apply(ev["e6_lbs__120"].astype(np.float64), lbs(vb, T120), T120)
np.savez_compressed(OUT / "e7_psd_keys.npz", D1=D1.astype(np.float32), D2=D2.astype(np.float32))
report = {"route": "PSD dual key (corrected flexion): D1 from helper@90, D2 from E6 LBS@120", "flex_world_x_deg_sign": FLEX_SIGN,
          "delta_max_mm": [round(float(np.linalg.norm(D1, axis=1).max() * 1000), 1), round(float(np.linalg.norm(D2, axis=1).max() * 1000), 1)],
          "delta_mean_mm": [round(float(np.linalg.norm(D1, axis=1).mean() * 1000), 2), round(float(np.linalg.norm(D2, axis=1).mean() * 1000), 2)],
          "poses": {}}
for ang in [0, 30, 60, 75, 90, 105, 120]:
    if ang <= 90:
        x = ang / 90.0; w1 = x * x * (3 - 2 * x); w2 = 0.0
    else:
        x = min(1.0, (ang - 90) / 30.0); w2 = x * x * (3 - 2 * x); w1 = 1.0 - w2
    vp = lbs(vb + w1 * D1 + w2 * D2, pose_T(ang))
    report["poses"][str(ang)] = dict(shape_key_D1=round(w1, 4), shape_key_D2=round(w2, 4), **metrics(vp))
(OUT / "e7_psd_report.json").write_text(json.dumps(report, indent=2))
print(json.dumps(report, indent=2))
