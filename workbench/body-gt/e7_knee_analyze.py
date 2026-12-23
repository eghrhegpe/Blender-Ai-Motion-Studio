"""E7 metrics from Blender-evaluated knee poses (LBS/DQS/CS/helper) + DQS oracle check."""
import json, sys
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "tools")]
import e3_foot_quality as q
import e3_topology_transfer as e3
import e5d_pose_optimized as e5d

OUT = HERE / "out" / "e7"
E6 = HERE / "out" / "e6"
data = np.load(E6 / "e6_blender_data.npz")
vb = data["v_best"].astype(np.float64); v0 = data["v0"].astype(np.float64)
quads = data["quads"].astype(np.int64); W = data["W"].astype(np.float64); Q = data["Q"].astype(np.float64)
meta = json.load(open(E6 / "e6_blender_meta.json", encoding="utf-8"))
names = meta["names"]; parent = np.array(meta["parents"])
KNEE = names.index("lowerleg01.L"); knee_h = Q[KNEE, :3, 3]
FT = names.index("foot.L")
TOE_Y = float(np.mean([Q[names.index(n), 1, 3] for n in names if n.startswith("toe") and n.endswith(".L")]))
ANTERIOR_SIGN = float(np.sign(TOE_Y - Q[FT, 1, 3])); FLEX_SIGN = -ANTERIOR_SIGN
ev = np.load(OUT / "e7_eval.npz")
tris = e3.fan_tris(quads); tc = vb[tris].mean(1)
band = (np.abs(tc[:, 2] - knee_h[2]) < 0.075) & (tc[:, 0] > 0.02)
print("knee band tris", int(band.sum()))

def metrics(vp, rest):
    tri = e3.fan_tris(quads)
    r0, r1, r2 = rest[tri[:, 0]], rest[tri[:, 1]], rest[tri[:, 2]]
    n0, n1, n2 = vp[tri[:, 0]], vp[tri[:, 1]], vp[tri[:, 2]]
    Er = np.stack([r1 - r0, r2 - r0], 1); En = np.stack([n1 - n0, n2 - n0], 1)
    G = Er @ Er.transpose(0, 2, 1) + 1e-18 * np.eye(2)
    F = En.transpose(0, 2, 1) @ np.linalg.inv(G) @ Er
    S = np.linalg.svd(F, compute_uv=False)[:, :2]
    s1 = np.clip(S[:, 0], 1e-9, None); s2 = np.clip(S[:, 1], 1e-9, None)
    a, b = s2[band], s1[band]
    # knee-band area ratio (triangle area sum)
    ar = np.linalg.norm(np.cross(r1 - r0, r2 - r0), axis=1) * 0.5
    an = np.linalg.norm(np.cross(n1 - n0, n2 - n0), axis=1) * 0.5
    # volume of closed body
    vol = float(np.abs(np.einsum("ij,ij->i", vp[tri[:, 0]], np.cross(vp[tri[:, 1]], vp[tri[:, 2]])).sum() / 6.0) * 1e6)
    return dict(s2_min=round(float(a.min()), 3), s2_p05=round(float(np.percentile(a, 5)), 3),
                s2_lt03=round(float((a < 0.3).mean()), 3), s1_max=round(float(b.max()), 3),
                s1_p95=round(float(np.percentile(b, 95)), 3), s2_flips=int((s2[band] <= 0).sum()),
                area_ratio=round(float(an[band].sum() / ar[band].sum()), 3), volume_cm3=round(vol, 1))

res = {}
for vn in ["orig_lbs", "orig_dqs", "e6_lbs", "e6_dqs", "e6_cs", "e6_helper"]:
    rest = v0 if vn.startswith("orig") else vb
    res[vn] = {}
    for ang in [0, 30, 60, 90, 120]:
        vp = ev[f"{vn}__{ang}"].astype(np.float64)
        res[vn][str(ang)] = metrics(vp, rest)
    print(vn, {k: (v["s2_min"], v["s2_p05"], v["s1_max"], v["s2_lt03"]) for k, v in res[vn].items()})

# DQS oracle check: numpy custom DQS vs Blender native Preserve Volume at 90
Wp = q.build_pose(Q, [2, 4, 6], parent, [(4, "x", FLEX_SIGN * 90.0)])
W_norm = W / np.maximum(W.sum(1, keepdims=True), 1e-12)
py_dqs = e5d.dqs(vb, Q, Wp, W_norm)
nat_dqs = ev["e6_dqs__90"].astype(np.float64)
diff = np.linalg.norm(py_dqs - nat_dqs, axis=1) * 1000
dqs_oracle = dict(max_mm=round(float(diff.max()), 4), mean_mm=round(float(diff.mean()), 4), p95_mm=round(float(np.percentile(diff, 95)), 4))
print("DQS native vs numpy@90", dqs_oracle)
# LBS oracle check E6
py_lbs = q.build_pose(Q, [2, 4, 6], parent, [(4, "x", FLEX_SIGN * 90.0)])
T = Wp @ np.linalg.inv(Q)
import e6_fullbody_stylized as e6
lbs = e6.lbs_dense(vb, T, W_norm)
diff2 = np.linalg.norm(lbs - ev["e6_lbs__90"].astype(np.float64), axis=1) * 1000
lbs_oracle = dict(max_mm=round(float(diff2.max()), 4), mean_mm=round(float(diff2.mean()), 4))
print("LBS native vs numpy@90", lbs_oracle)

report = {"flex_world_x_deg_sign": FLEX_SIGN, "anterior_sign_y": ANTERIOR_SIGN, "angles": [0, 30, 60, 90, 120], "knee_band": "|z-knee_z|<0.075, x>0.02", "variants": res,
          "dqs_native_vs_numpy_knee90": dqs_oracle, "lbs_native_vs_numpy_knee90": lbs_oracle}
(OUT / "e7_knee_report.json").write_text(json.dumps(report, indent=2))
print("wrote", OUT / "e7_knee_report.json")
