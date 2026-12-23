"""E1 补充：逐顶点坐标关于 6 个 Anny phenotype 参数的 Jacobian SVD。

回答两个问题（见 docs/BODY-JACOBIAN-SVD.md）：
1. 6 个参数在中性点及若干参数点上，到底有几个有效独立形变自由度（奇异值谱）。
2. 哪个参数组合接近不可观测（最小右奇异向量 + 列归一化后的条件数），以及它的形变落在身体哪些区域。

量化口径：sigma (m / 单位参数) -> 单位参数步长下全顶点位移范数；换成“顶点 RMS”= sigma/sqrt(N)*1000 mm。
右奇异向量 v_k 是参数空间方向（||Δθ||=1）；给定 ||Δθ||=δ 时表面 RMS 位移 = δ * sigma_k / sqrt(N)。

用法：
  python workbench/body-gt/e1_jacobian_svd.py [--out workbench/body-gt/out]
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in (str(ROOT), str(HERE)):
    if p not in sys.path:
        sys.path.insert(0, p)

import anny  # noqa: E402
from e1_param_recovery import HIDDEN, LABELS, make_forward  # noqa: E402

REGIONS = {
    "head(z>0.58)": lambda v: v[:, 2] > 0.58,
    "torso(0.05<z<0.58)": lambda v: (v[:, 2] > 0.05) & (v[:, 2] <= 0.58),
    "arms(|x|>0.26)": lambda v: np.abs(v[:, 0]) > 0.26,
    "legs(z<-0.05)": lambda v: v[:, 2] < -0.05,
    "feet(z<-0.78)": lambda v: v[:, 2] < -0.78,
}


# 创作者语言的“几何量”探针：身高 + 若干高度截面的宽/深（量体剪影的粗版，可用卷尺/卡尺理解）
MEASURE_FRACS = [0.05, 0.15, 0.28, 0.45, 0.62, 0.75, 0.86, 0.95]


def body_measurements(v):
    """v: (N,3) metres. 返回 [身高, 每个高度截面的宽 w、深 d]（米）。"""
    z = v[:, 2]
    zmin, zmax = float(z.min()), float(z.max())
    h = zmax - zmin
    out = [h]
    for f in MEASURE_FRACS:
        zc = zmin + f * h
        near = np.abs(z - zc) < 0.012
        if near.sum() < 8:
            out.extend([0.0, 0.0])
            continue
        out.append(float(v[near, 0].max() - v[near, 0].min()))
        out.append(float(v[near, 1].max() - v[near, 1].min()))
    return np.asarray(out, dtype=np.float64)


def measurement_names():
    names = ["height"]
    for f in MEASURE_FRACS:
        names.extend([f"w@{f:.2f}H", f"d@{f:.2f}H"])
    return names


def jacobian(forward, params, step=0.01):
    """Central-difference Jacobian (3N, 6) + measurement Jacobian (M, 6)."""
    cols = []
    mcols = []
    with torch.no_grad():
        base = torch.tensor(params, dtype=torch.float32)
        for i in range(len(LABELS)):
            hi = base.clone()
            lo = base.clone()
            hi[i] = min(0.99, float(base[i]) + step)
            lo[i] = max(0.01, float(base[i]) - step)
            vh = forward(hi).numpy()
            vl = forward(lo).numpy()
            dh = float(hi[i]) - float(lo[i])
            cols.append((vh - vl).reshape(-1) / dh)
            mcols.append((body_measurements(vh) - body_measurements(vl)) / dh)
    return np.stack(cols, axis=1), np.stack(mcols, axis=1)


def svd_report(forward, params, label, step=0.01):
    j, mj = jacobian(forward, params, step)
    n_vert = j.shape[0] // 3
    # 几何量（创作者语言）的 Jacobian：mm/单位参数，看它自身的条件数
    m_col_norm = np.linalg.norm(mj, axis=0)
    mjn = mj / np.maximum(m_col_norm, 1e-12)
    _, msn, mvtn = np.linalg.svd(mjn, full_matrices=False)
    m_raw_norm = mj * 1000.0
    _, ms_raw, _ = np.linalg.svd(mj, full_matrices=False)   # 原始量体 Jacobian 的真实奇异值
    u, s, vt = np.linalg.svd(j, full_matrices=False)
    rms_mm_per_unit = s / np.sqrt(n_vert) * 1000.0          # vertex-RMS mm for ||dtheta|| = 1
    rms_mm_per_0p1 = rms_mm_per_unit * 0.1                  # same for ||dtheta|| = 0.1
    col_norm = np.linalg.norm(j, axis=0)
    jn = j / np.maximum(col_norm, 1e-12)
    _, sn, vtn = np.linalg.svd(jn, full_matrices=False)     # 1.0 = 完全正交的单位方向
    modes = []
    for k in range(len(s)):
        load = {lab: round(float(vt[k, i]), 3) for i, lab in enumerate(LABELS)}
        # 左奇异向量按顶点（3 坐标一组）归一化能量 -> 区域占比
        uu = u[:, k].reshape(n_vert, 3)
        e = (uu ** 2).sum(axis=1)
        e = e / max(float(e.sum()), 1e-12)
        # 区域掩码用“参考坐标”估不了（这里用顶点静止位置）
        rest = _rest_vertices(forward, params)
        reg = {}
        for name, fn in REGIONS.items():
            m = fn(rest)
            if m.any():
                reg[name] = round(float(e[m].sum()), 3)
        modes.append({
            "k": k + 1,
            "sigma_m_per_unit": round(float(s[k]), 6),
            "vertex_rms_mm_per_unit": round(float(rms_mm_per_unit[k]), 2),
            "vertex_rms_mm_at_dtheta_0p1": round(float(rms_mm_per_0p1[k]), 2),
            "loadings": load,
            "region_energy": reg,
        })
    return {
        "label": label, "params": {lab: round(float(x), 4) for lab, x in zip(LABELS, params)},
        "singular_values_vertex_rms_mm_per_unit": [round(float(x), 2) for x in rms_mm_per_unit],
        "singular_values_m_per_unit": [round(float(x), 6) for x in s],
        "condition_number_raw": round(float(s[0] / max(s[-1], 1e-12)), 1),
        "effective_dof_surface_change_gt_1mm_at_dtheta_0p1": int((rms_mm_per_0p1 > 1.0).sum()),
        "effective_dof_surface_change_gt_2mm_at_dtheta_0p1": int((rms_mm_per_0p1 > 2.0).sum()),
        "column_norm_mm_per_unit": {lab: round(float(c / np.sqrt(n_vert) * 1000.0), 2)
                                    for lab, c in zip(LABELS, col_norm)},
        "normalized_singular_values": [round(float(x), 4) for x in sn],
        "normalized_condition_number": round(float(sn[0] / max(sn[-1], 1e-12)), 2),
        "normalized_modes": [{"k": k + 1, "sigma_hat": round(float(sn[k]), 4),
                              "loadings": {lab: round(float(vtn[k, i]), 3) for i, lab in enumerate(LABELS)},
                              "original_param_loadings": _to_original_params(vtn[k], col_norm)}
                             for k in range(len(sn))],
        "weakest_direction_normalized_params": {lab: round(float(vtn[-1, i]), 4)
                                                 for i, lab in enumerate(LABELS)},
        "weakest_direction_original_params": _to_original_params(vtn[-1], col_norm),
        "cos_with_e1_absolute_error_direction": round(float(abs(np.dot(
            _vec(_to_original_params(vtn[-1], col_norm)), _vec(E1_ABSOLUTE_ERROR)))), 4),
        "modes": modes,
        "measurements_mm_per_unit": m_raw_norm.tolist(),
        "measurement_names": measurement_names(),
        "measurement_col_norm_mm_per_unit": {lab: round(float(c * 1000.0), 2)
                                             for lab, c in zip(LABELS, m_col_norm)},
        "measurement_normalized_singular_values": [round(float(x), 4) for x in msn],
        "measurement_normalized_condition_number": round(float(msn[0] / max(msn[-1], 1e-12)), 2),
        "measurement_weakest_right_vector": {lab: round(float(mvtn[-1, i]), 3) for i, lab in enumerate(LABELS)},
        "measurement_condition_number_raw": round(float(ms_raw[0] / max(ms_raw[-1], 1e-12)), 2),
        "measurement_col_sensitivity_ratio": round(float(m_col_norm.max() / max(m_col_norm.min(), 1e-12)), 1),
    }


# E1 绝对口径补偿解相对真值的参数误差向量 [gender, age, muscle, weight, height, proportions]，
# 来自 docs/media/evidence/body-gt/e1_param_recovery.json:routes.absolute.param_error
E1_ABSOLUTE_ERROR = [0.0225, 0.054, 0.1481, -0.3194, -0.0696, -0.0801]


def _vec(loadings):
    v = np.asarray(list(loadings.values()) if isinstance(loadings, dict)
                   else loadings, dtype=np.float64)
    return v / max(float(np.linalg.norm(v)), 1e-12)


def _to_original_params(v_hat, col_norm):
    """归一化参数坐标的右奇异向量 v_hat 属于 J_hat = J D^{-1} 的坐标系；真实参数扰动为 D^{-1} v_hat。"""
    v = np.asarray(v_hat, dtype=np.float64) / np.maximum(col_norm, 1e-12)
    v = v / max(float(np.linalg.norm(v)), 1e-12)
    return {lab: round(float(x), 4) for lab, x in zip(LABELS, v)}


_REST_CACHE = {}


def _rest_vertices(forward, params):
    key = tuple(round(float(x), 4) for x in params)
    if key not in _REST_CACHE:
        with torch.no_grad():
            _REST_CACHE[key] = forward(torch.tensor(params, dtype=torch.float32)).numpy()
    return _REST_CACHE[key]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=HERE / "out")
    args = ap.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    model = anny.Anny(topology="anny-quads").to(dtype=torch.float32)
    pose = torch.eye(4)[None, None].repeat(1, model.bone_count, 1, 1)
    forward = make_forward(model, pose)

    neutral = [0.5] * len(LABELS)
    hidden = [HIDDEN.get(k, 0.5) for k in LABELS]
    points = [("neutral_0.5", neutral), ("e1_hidden", hidden)]
    rng = np.random.default_rng(20261223)
    for sd in range(3):
        points.append((f"random_{sd}", [round(float(x), 3) for x in rng.uniform(0.25, 0.75, len(LABELS))]))

    report = {"labels": LABELS, "points": {}}
    for name, p in points:
        r = svd_report(forward, p, name)
        report["points"][name] = r
        print(f"\n== {name}: params={r['params']}")
        print("  sigma (vertex RMS mm / unit):", r["singular_values_vertex_rms_mm_per_unit"],
              "cond_raw", r["condition_number_raw"],
              "dof>1mm@0.1:", r["effective_dof_surface_change_gt_1mm_at_dtheta_0p1"],
              "dof>2mm@0.1:", r["effective_dof_surface_change_gt_2mm_at_dtheta_0p1"])
        print("  col norm (mm/unit):", r["column_norm_mm_per_unit"])
        print("  normalized sigma:", r["normalized_singular_values"], "cond_norm", r["normalized_condition_number"])
        print("  measurement col norm (mm/unit):", r["measurement_col_norm_mm_per_unit"],
              "cond_norm", r["measurement_normalized_condition_number"],
              "weakest dir", r["measurement_weakest_right_vector"])
        for m in r["modes"]:
            print(f"   mode{m['k']}  {m['vertex_rms_mm_per_unit']:9.2f} mm/unit  loadings={m['loadings']}  region={m['region_energy']}")
    path = out / "e1_jacobian_svd.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("\nwrote", path)


if __name__ == "__main__":
    main()