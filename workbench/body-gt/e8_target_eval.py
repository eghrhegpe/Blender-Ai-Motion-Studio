"""Evaluate E8 120-deg corrective targets (base LBS + angle-weighted rest-space delta)."""
import json, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent; sys.path[:0] = [str(HERE), str(HERE.parents[1] / "tools")]
import e3_foot_quality as q, e3_topology_transfer as e3, e6_fullbody_stylized as e6
OUT = HERE / "out" / "e8"; E6 = HERE / "out" / "e6"
data = np.load(E6 / "e6_blender_data.npz"); meta = json.load(open(E6 / "e6_blender_meta.json"))
vb = data["v_best"].astype(np.float64); quads = data["quads"].astype(np.int64)
W = data["W"].astype(np.float64); W /= np.maximum(W.sum(1, keepdims=True), 1e-12)
Q = data["Q"].astype(np.float64); names = meta["names"]; parent = np.array(meta["parents"])
FT = names.index("foot.L"); TOE_Y = float(np.mean([Q[names.index(n), 1, 3] for n in names if n.startswith("toe") and n.endswith(".L")]))
FLEX = -float(np.sign(TOE_Y - Q[FT, 1, 3])); kz = Q[4, 2, 3]
keys = np.load(OUT / "e8_target_keys.npz"); tris = e3.fan_tris(quads); tc = vb[tris].mean(1)
band = (np.abs(tc[:, 2] - kz) < 0.075) & (tc[:, 0] > 0.02)
def T(deg): return q.build_pose(Q, [2, 4, 6], parent, [(4, "x", FLEX * float(deg))]) @ np.linalg.inv(Q)
def met(vp):
    r0, r1, r2 = vb[tris[:, 0]], vb[tris[:, 1]], vb[tris[:, 2]]; n0, n1, n2 = vp[tris[:, 0]], vp[tris[:, 1]], vp[tris[:, 2]]
    Er = np.stack([r1 - r0, r2 - r0], 1); En = np.stack([n1 - n0, n2 - n0], 1)
    G = Er @ Er.transpose(0, 2, 1) + 1e-18 * np.eye(2); F = En.transpose(0, 2, 1) @ np.linalg.inv(G) @ Er
    S = np.linalg.svd(F, compute_uv=False)[:, :2]; s1 = np.clip(S[:, 0], 1e-9, None); s2 = np.clip(S[:, 1], 1e-9, None)
    a, b = s2[band], s1[band]
    return dict(s2_min=round(float(a.min()), 3), s2_p05=round(float(np.percentile(a, 5)), 3),
                s2_lt03=round(float((a < 0.3).mean()), 3), s1_max=round(float(b.max()), 3))
report = {"flex_world_x_deg_sign": FLEX, "weight_rule": "smoothstep(clamp(deg/120))", "variants": {}}
for vid in ("base", "T1", "T2", "T3"):
    D = keys[f"D_{vid}"].astype(np.float64); entry = {}
    for deg in (30, 60, 90, 105, 120):
        x = min(1.0, deg / 120.0); w = x * x * (3 - 2 * x)
        vp = e6.lbs_dense(vb + w * D, T(deg), W)
        entry[str(deg)] = dict(w=round(w, 4), **met(vp))
    report["variants"][vid] = entry
    print(vid, {a: (v["s2_min"], v["s2_p05"], v["s1_max"], v["s2_lt03"]) for a, v in entry.items()})
(OUT / "e8_target_eval_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
