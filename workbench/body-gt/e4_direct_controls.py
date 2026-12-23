"""E4 小实验：在网格空间直接构造 3 个语义形变场（腿长 / 小腿围 / 肩宽），绕过 Anny phenotype 参数。

做法：固定 Anny 中性素体（anny-quads，13,718 顶点），每个控制量 = 一个局部、平滑、保拓扑的顶点映射 V' = T_d(V)：
  leg_len        腿长 +5%：裆高 z_c 以下沿 Z 线性拉伸，z_c 以上（骨盆/躯干/头）完全不动
  calf_girth     小腿围 +8%：膝 (-0.35) 到踝 (-0.749) 之间绕小腿轴的径向缩放，sin^4 窗两端为 0 且斜率为 0
  shoulder_width 肩宽带 +6%：z∈[0.36,0.58] 的 X 缩放，sin^4 窗在 0.58 处归零（头 z>0.60 不动）

然后做两件事：
1. 语义独立性：用 neutral 顶点索引固定的“量体”算 14 个尺寸，逐控制看哪些变了（预期内）哪些不该变却变了（泄漏）。
2. 新控制量的 Jacobian SVD：∂V/∂c（3 列）的列余弦、奇异值与条件数；以及 ∂m/∂c（量体对 3 控制的耦合矩阵）。

用法：
  python workbench/body-gt/e4_direct_controls.py [--out workbench/body-gt/out]
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import torch
from scipy.spatial import ConvexHull

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in (str(ROOT), str(HERE)):
    if p not in sys.path:
        sys.path.insert(0, p)

import anny  # noqa: E402
from e1_param_recovery import make_forward  # noqa: E402

# 中性素体的解剖地标（单位 m）。注意：本脚本网格是 Anny identity-pose `vertices`，它相对
# bind-time `rest_vertices` 不是严格整体平移（最佳刚体拟合残差 mean 4.56 / max 11.45 mm，
# 见 e1_contract_check.json）。因此下列常量只是默认值；main() 里会用该姿态的 `bone_poses`
# 实际把 rest 骨头变换到 identity 姿态坐标后覆盖（约 crotch −0.1000 / knee −0.3962 / ankle −0.7958）。
Z_SHIFT_IDENTITY_VS_REST = -0.0458
Z_CROTCH = -0.10          # rest −0.0542（upperleg02 头高 / 裆部表面）
Z_KNEE = -0.3959          # rest −0.3501 (lowerleg01)
Z_ANKLE = -0.7944         # rest −0.7486 (foot)
SHOULDER_BAND = (0.36, 0.58)

# 三个控制的标称幅度（同时用于量体变化与 Jacobian 点）
DELTAS = {"leg_len": 0.05, "calf_girth": 0.08, "shoulder_width": 0.06}


def smooth_bump(z, lo, hi):
    """sin^4 窗：区间 [lo,hi] 内 0→1→0，两端值与一阶导均为 0。"""
    t = np.clip((z - lo) / (hi - lo), 0.0, 1.0)
    return (np.sin(np.pi * t) ** 4)


def deform_leg_len(v, delta, z_c=Z_CROTCH):
    out = v.copy()
    m = v[:, 2] < z_c
    out[m, 2] = z_c + (v[m, 2] - z_c) * (1.0 + delta)
    return out


def deform_calf_girth(v, delta, leg_axis):
    out = v.copy()
    w = smooth_bump(v[:, 2], Z_ANKLE, Z_KNEE)
    for side, c in leg_axis.items():
        m = (v[:, 2] > Z_ANKLE) & (v[:, 2] < Z_KNEE) & ((v[:, 0] > 0.02) if side == "R" else (v[:, 0] < -0.02))
        s = 1.0 + delta * w[m]
        out[m, 0] = c[0] + (v[m, 0] - c[0]) * s
        out[m, 1] = c[1] + (v[m, 1] - c[1]) * s
    return out


def deform_shoulder_width(v, delta, band=SHOULDER_BAND):
    out = v.copy()
    w = smooth_bump(v[:, 2], band[0], band[1])
    out[:, 0] = v[:, 0] * (1.0 + delta * w)
    return out


def girth_xy(v, mask):
    pts = v[mask][:, :2]
    if len(pts) < 8:
        return 0.0
    return float(ConvexHull(pts).area)  # scipy 2D: .area 是周长


def build_measure_defs(v0):
    """量体定义全部绑定在 neutral 顶点索引上：形变后仍量同一批顶点。"""
    z0 = v0[:, 2]
    x0 = v0[:, 0]
    y0 = v0[:, 1]
    defs = {
        "total_height": lambda v: float(v[:, 2].max() - v[:, 2].min()),
        "leg_length": lambda v: float(np.mean(v[np.abs(z0 - Z_CROTCH) < 0.012][:, 2]) - v[:, 2].min()),
        "knee_z": lambda v: float(np.mean(v[np.abs(z0 - Z_KNEE) < 0.035][:, 2])),
        "ankle_z": lambda v: float(np.mean(v[np.abs(z0 - Z_ANKLE) < 0.015][:, 2])),
        "pelvis_z": lambda v: float(np.mean(v[np.abs(z0 - 0.05) < 0.015][:, 2])),
        "head_top_z": lambda v: float(v[z0 > 0.62][:, 2].max()),
        "head_height": lambda v: float(v[z0 > 0.62][:, 2].max() - np.mean(v[np.abs(z0 - 0.56) < 0.012][:, 2])),
        "head_width": lambda v: float(v[z0 > 0.62][:, 0].max() - v[z0 > 0.62][:, 0].min()),
        "shoulder_band_width": lambda v: float(v[(z0 > 0.44) & (z0 < 0.52)][:, 0].max() - v[(z0 > 0.44) & (z0 < 0.52)][:, 0].min()),
        "neck_width": lambda v: float(v[np.abs(z0 - 0.565) < 0.012][:, 0].max() - v[np.abs(z0 - 0.565) < 0.012][:, 0].min()),
        # 躯干宽度排除 A-pose 手臂：只取中立 |x|<0.22 的顶点
        "chest_width": lambda v: float(v[(np.abs(z0 - 0.30) < 0.02) & (np.abs(x0) < 0.18)][:, 0].max() - v[(np.abs(z0 - 0.30) < 0.02) & (np.abs(x0) < 0.18)][:, 0].min()),
        "waist_width": lambda v: float(v[(np.abs(z0 - 0.118) < 0.02) & (np.abs(x0) < 0.18)][:, 0].max() - v[(np.abs(z0 - 0.118) < 0.02) & (np.abs(x0) < 0.18)][:, 0].min()),
        "waist_depth": lambda v: float(v[np.abs(z0 - 0.118) < 0.02][:, 1].max() - v[np.abs(z0 - 0.118) < 0.02][:, 1].min()),
        "hip_width": lambda v: float(v[(np.abs(z0 - 0.0) < 0.025) & (np.abs(x0) < 0.18)][:, 0].max() - v[(np.abs(z0 - 0.0) < 0.025) & (np.abs(x0) < 0.18)][:, 0].min()),
        "thigh_girth_R": lambda v: girth_xy(v, (z0 > -0.28) & (z0 < -0.22) & (x0 > 0.02)),
        "calf_girth_R": lambda v: girth_xy(v, (z0 > -0.58) & (z0 < -0.52) & (x0 > 0.02)),
        "ankle_girth_R": lambda v: girth_xy(v, (z0 > -0.77) & (z0 < -0.73) & (x0 > 0.02)),
        "foot_length": lambda v: float(v[z0 < -0.80][:, 1].max() - v[z0 < -0.80][:, 1].min()),
    }
    return defs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=HERE / "out")
    args = ap.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    model = anny.Anny(topology="anny-quads").to(dtype=torch.float32)
    pose = torch.eye(4)[None, None].repeat(1, model.bone_count, 1, 1)
    forward = make_forward(model, pose)
    with torch.no_grad():
        v0 = forward(torch.full((6,), 0.5)).numpy().astype(np.float64)
        o0 = model(pose_parameters=pose, phenotype_kwargs={k: torch.tensor([0.5]) for k in
                                                           ("gender", "age", "muscle", "weight", "height", "proportions")})
    names = list(model.bone_labels)
    rest_m = o0["rest_bone_poses"][0].numpy().astype(np.float64)
    posed_m = o0["bone_poses"][0].numpy().astype(np.float64)
    def posed_head_z(bone):
        i = names.index(bone)
        return float((posed_m[i] @ np.linalg.inv(rest_m[i]) @ np.r_[rest_m[i, :3, 3], 1.0])[2])
    global Z_CROTCH, Z_KNEE, Z_ANKLE
    Z_CROTCH, Z_KNEE, Z_ANKLE = posed_head_z("upperleg02.R"), posed_head_z("lowerleg01.R"), posed_head_z("foot.R")
    print("posed landmarks z: crotch", round(Z_CROTCH, 4), "knee", round(Z_KNEE, 4), "ankle", round(Z_ANKLE, 4))
    faces = model.faces.detach().numpy()
    n_vert = len(v0)
    print("neutral verts", n_vert, "faces", faces.shape, "height", round(v0[:, 2].max() - v0[:, 2].min(), 4))

    # 手臂是否落在裆部以下？（若在，腿长拉伸会把手臂一起拉长——需要知道）
    arm_below = int(((v0[:, 2] < Z_CROTCH) & (np.abs(v0[:, 0]) > 0.28)).sum())
    print("verts below crotch with |x|>0.28 (arms):", arm_below)

    leg_axis = {}
    for side, mask in (("R", (v0[:, 2] > -0.60) & (v0[:, 2] < -0.50) & (v0[:, 0] > 0.02)),
                       ("L", (v0[:, 2] > -0.60) & (v0[:, 2] < -0.50) & (v0[:, 0] < -0.02))):
        leg_axis[side] = (float(v0[mask, 0].mean()), float(v0[mask, 1].mean()))
    print("calf axes", {k: tuple(round(x, 4) for x in c) for k, c in leg_axis.items()})

    def apply(control, delta):
        if control == "leg_len":
            return deform_leg_len(v0, delta)
        if control == "calf_girth":
            return deform_calf_girth(v0, delta, leg_axis)
        if control == "shoulder_width":
            return deform_shoulder_width(v0, delta)
        raise ValueError(control)

    meas = build_measure_defs(v0)
    base = {k: f(v0) for k, f in meas.items()}
    # 基线合理性（打印 mm）
    print("baseline measurements (mm):", {k: round(base[k] * 1000, 1) for k in
          ("total_height", "leg_length", "shoulder_band_width", "calf_girth_R", "waist_width", "head_height")})

    controls = ["leg_len", "calf_girth", "shoulder_width"]
    report = {
        "neutral": {"vertices": int(n_vert), "faces": [int(x) for x in faces.shape], "height_m": round(float(base["total_height"]), 4),
                    "crotch_z": Z_CROTCH, "knee_z": Z_KNEE, "ankle_z": Z_ANKLE, "shoulder_band": SHOULDER_BAND,
                    "arm_verts_below_crotch": arm_below},
        "deltas": DELTAS,
        "baseline_measurements_mm": {k: round(float(x) * 1000, 2) for k, x in base.items()},
        "controls": {},
    }

    # 网格完整性检查（三角化四边面）
    tris = np.concatenate([faces[:, [0, 1, 2]], faces[:, [0, 2, 3]]], axis=0)

    def mesh_health(v):
        a = v[tris[:, 0]]; b = v[tris[:, 1]]; c = v[tris[:, 2]]
        area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
        edges = np.concatenate([np.linalg.norm(v[faces[:, 0]] - v[faces[:, 1]], axis=1),
                                np.linalg.norm(v[faces[:, 1]] - v[faces[:, 2]], axis=1)])
        return {"min_tri_area_mm2": round(float(area.min()) * 1e6, 4),
                "zero_area_tris": int((area < 1e-12).sum()),
                "max_edge_len_mm": round(float(edges.max()) * 1000, 2)}

    health0 = mesh_health(v0)
    report["neutral"]["mesh_health"] = health0

    # 1) 标称幅度下的量体变化
    jac_vs = []
    jac_m = []
    for c in controls:
        d = DELTAS[c]
        v_new = apply(c, d)
        changes = {}
        for k, f in meas.items():
            val = f(v_new)
            dm = (val - base[k]) * 1000.0
            changes[k] = {"delta_mm": round(float(dm), 2), "delta_pct": round(float(dm / (abs(base[k]) * 1000.0) * 100.0), 2)}
        # 位移统计
        disp = np.linalg.norm(v_new - v0, axis=1) * 1000.0
        moved = disp > 1e-6
        report["controls"][c] = {
            "nominal_delta": d,
            "moved_vertices": int(moved.sum()),
            "moved_fraction": round(float(moved.mean()), 4),
            "max_displacement_mm": round(float(disp.max()), 2),
            "mean_displacement_moved_mm": round(float(disp[moved].mean()), 2),
            "measurement_changes": changes,
            "mesh_health": mesh_health(v_new),
        }
        # 2) 控制量 Jacobian（中心差分 δ=±0.01）
        h = 0.01
        vp = apply(c, d + h)
        vm = apply(c, d - h)
        jac_vs.append((vp - vm).reshape(-1) / (2 * h))
        jac_m.append(np.array([(meas[k](vp) - meas[k](vm)) / (2 * h) for k in meas]))
        print(f"\n== {c} (delta={d})  moved={int(moved.sum())} ({moved.mean()*100:.1f}%)  max_disp={disp.max():.1f} mm")
        for k in meas:
            ch = changes[k]
            flag = "  <-- intended-ish" if abs(ch["delta_pct"]) >= 1.0 else ""
            if abs(ch["delta_mm"]) >= 0.05 or abs(ch["delta_pct"]) >= 0.1:
                print(f"   {k:20s} {ch['delta_mm']:+8.2f} mm  ({ch['delta_pct']:+6.2f}%){flag}")

    # 控制量之间的顶点空间正交性 + SVD（归一化列后看方向独立；直接看原始列看灵敏度平衡）
    jv = np.stack(jac_vs, axis=1)  # (3N, 3)  m per unit control
    norms = np.linalg.norm(jv, axis=0)
    cos = (jv.T @ jv) / np.outer(norms, norms)
    jvn = jv / norms
    _, sn, vtn = np.linalg.svd(jvn, full_matrices=False)
    _, s_raw, _ = np.linalg.svd(jv, full_matrices=False)
    jm = np.stack(jac_m, axis=1)  # (M, 3)  m per unit control
    m_norms = np.linalg.norm(jm, axis=0)
    jmn = jm / m_norms
    _, msn, mvtn = np.linalg.svd(jmn, full_matrices=False)
    report["jacobian"] = {
        "control_order": controls,
        "vertex_rms_mm_per_unit": {c: round(float(n / np.sqrt(n_vert) * 1000.0), 2) for c, n in zip(controls, norms)},
        "vertex_cosine": [[round(float(x), 4) for x in row] for row in cos],
        "normalized_singular_values": [round(float(x), 4) for x in sn],
        "normalized_condition_number": round(float(sn[0] / max(sn[-1], 1e-12)), 3),
        "raw_singular_values_rms_mm": [round(float(x / np.sqrt(n_vert) * 1000.0), 2) for x in s_raw],
        "raw_condition_number": round(float(s_raw[0] / max(s_raw[-1], 1e-12)), 2),
        "measurement_col_norm_mm_per_unit": {c: round(float(n * 1000.0), 2) for c, n in zip(controls, m_norms)},
        "measurement_normalized_singular_values": [round(float(x), 4) for x in msn],
        "measurement_normalized_condition_number": round(float(msn[0] / max(msn[-1], 1e-12)), 3),
        "measurement_weakest_right_vector": {c: round(float(mvtn[-1, i]), 3) for i, c in enumerate(controls)},
    }
    print("\nsemantic-independence summary")
    print("  vertex RMS mm/unit:", report["jacobian"]["vertex_rms_mm_per_unit"])
    print("  vertex cosine matrix:", report["jacobian"]["vertex_cosine"])
    print("  normalized sigma:", report["jacobian"]["normalized_singular_values"], "cond", report["jacobian"]["normalized_condition_number"])
    print("  measurement normalized sigma:", report["jacobian"]["measurement_normalized_singular_values"],
          "cond", report["jacobian"]["measurement_normalized_condition_number"])
    path = out / "e4_direct_controls.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("wrote", path)


if __name__ == "__main__":
    main()