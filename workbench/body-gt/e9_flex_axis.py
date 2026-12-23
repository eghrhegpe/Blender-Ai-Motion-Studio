"""E9: derive the knee flexion axis from the skeleton itself (hip-to-hip lateral
axis) instead of hard-coded world X, verify it reproduces the E7 direction, and
save the frame for downstream pose code.
Run: python3 workbench/body-gt/e9_flex_axis.py
"""
import json, math, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "tools")]
import e5d_pose_optimized as e5d
OUT = HERE / "out" / "e9"; OUT.mkdir(parents=True, exist_ok=True)
E6 = HERE / "out" / "e6"
meta = json.load(open(E6 / "e6_blender_meta.json")); names = meta["names"]; parent = np.array(meta["parents"])
d = np.load(E6 / "e6_blender_data.npz"); v = d["v_best"].astype(np.float64); Q = d["Q"].astype(np.float64); W = d["W"].astype(np.float64)
W /= np.maximum(W.sum(1, keepdims=True), 1e-12)
def head(n): return Q[names.index(n), :3, 3]
def unit(x): return x / max(np.linalg.norm(x), 1e-12)

hip_l, hip_r = head("upperleg01.L"), head("upperleg01.R")
knee = head("lowerleg01.L"); ankle = head("lowerleg02.L")
toes = [head(n) for n in names if n.startswith("toe") and n.endswith(".L")]
toe = np.mean(toes, axis=0)
lateral = unit(hip_l - hip_r)                    # 左向 +X（本 rig）
thigh_dir = unit(knee - hip_l); shin_dir = unit(ankle - knee)
anterior = unit(np.cross(lateral, unit(knee - hip_l) * 0 + np.array([0, 0, 1.0])))  # 临时，下面用脚趾校正
# 前向：脚趾相对踝的水平方向（与 E7 一致的判据），再投影到垂直于 lateral 的平面
fwd = toe - ankle; fwd[2] = 0.0; fwd = unit(fwd - lateral * np.dot(fwd, lateral))
up = unit(np.cross(lateral, fwd))                # 保持右手系
hinge = lateral                                   # 屈膝绕内-外侧轴
# 符号：绕 hinge 正转需让踝向后；用几何判据自动决定
def rodrigues(axis, deg, point, center):
    t = math.radians(deg); a = unit(axis)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    R = np.eye(3) + math.sin(t) * K + (1 - math.cos(t)) * (K @ K)
    return R, (center - R @ center)
R_p, t_p = rodrigues(hinge, 10.0, ankle, knee); cand_p = R_p @ ankle + t_p
R_m, t_m = rodrigues(hinge, -10.0, ankle, knee); cand_m = R_m @ ankle + t_m
posterior = -fwd
sign = 1.0 if np.dot(cand_p - ankle, posterior) > np.dot(cand_m - ankle, posterior) else -1.0
report = {
    "schema": "e9-flex-axis/v1",
    "source": "E6 body rest skeleton (Anny quads, 104 bones)",
    "landmarks": {"hip_L": hip_l.round(5).tolist(), "hip_R": hip_r.round(5).tolist(), "knee": knee.round(5).tolist(),
                  "ankle": ankle.round(5).tolist(), "toe_L_mean": toe.round(5).tolist()},
    "axes": {"lateral_hinge": hinge.round(6).tolist(), "anterior": fwd.round(6).tolist(), "up": up.round(6).tolist()},
    "world_alignment": {"hinge_dot_worldX": round(float(abs(np.dot(hinge, [1, 0, 0]))), 6),
                        "anterior_dot_world_minusY": round(float(abs(np.dot(fwd, [0, -1, 0]))), 6)},
    "flex_sign_about_hinge": sign,
    "thigh_dir": thigh_dir.round(5).tolist(), "shin_dir": shin_dir.round(5).tolist(),
    "thigh_shin_angle_deg_rest": round(float(math.degrees(math.acos(np.clip(np.dot(thigh_dir, shin_dir), -1, 1)))), 3),
}
# 与 world X 旋转的差别（同一角度下踝点位移差）
def pose_worldx(deg):
    t = math.radians(deg); c, s = math.cos(t), math.sin(t)
    R = np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
    return R, knee - R @ knee
for deg in (60, 90, 120):
    Ra, ta = rodrigues(hinge, sign * deg, ankle, knee); a = Ra @ ankle + ta
    Rb, tb = pose_worldx(deg); b = Rb @ ankle + tb
    report[f"ankle_at_{deg}"] = {"hinge_frame": a.round(4).tolist(), "worldX": b.round(4).tolist(),
                                 "diff_mm": round(float(np.linalg.norm(a - b) * 1000), 3),
                                 "posterior_m": round(float(np.dot(a - ankle, posterior)), 4),
                                 "dz_m": round(float(a[2] - ankle[2]), 4)}
np.savez_compressed(OUT / "e9_flex_frame.npz", hinge=hinge, anterior=fwd, up=up, knee=knee, sign=np.array([sign]))
(OUT / "e9_flex_axis.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps(report, indent=2))
