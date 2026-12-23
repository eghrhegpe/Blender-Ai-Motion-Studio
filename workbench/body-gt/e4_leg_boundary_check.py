"""E4 leg_len 形变场的边界连续性检查（审查 §二.3）：全局 z 阈值在骨盆/大腿、双腿之间、裆部边界的几何影响。

检查（原始 Anny rest 素体，leg_len +5%，z_c = upperleg02 骨头高度）：
  1. 硬边界：z >= z_c 的顶点位移必须严格为 0；z < z_c 顶点位移 = δ·(z−z_c)。
  2. 跨边界三角形：顶点分居 z_c 两侧的三角形——面积比、法线夹角、是否翻转。
  3. 跨边界边：一条边两端分居两侧——拉伸比。
  4. 裆部/双腿之间：不存在连接左右腿（x 异号）的边；两腿内侧最小间隙前后变化；裆部附近顶点最小 |x| 前后。
  5. 全体三角面：翻转数、最小面积比。
用法：python workbench/body-gt/e4_leg_boundary_check.py [--out workbench/body-gt/out]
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

LABELS = ["gender", "age", "muscle", "weight", "height", "proportions"]
DELTA = 0.05


def tris_of(q):
    return np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]], axis=0)


def face_normals(v, t):
    n = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
    a = np.linalg.norm(n, axis=1)
    return n / np.maximum(a[:, None], 1e-20), 0.5 * a


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=HERE / "out")
    args = ap.parse_args()
    out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)

    model = anny.Anny(topology="anny-quads").to(dtype=torch.float32)
    with torch.no_grad():
        o = model(phenotype_kwargs={k: torch.tensor([0.5]) for k in LABELS})
    names = list(model.bone_labels)
    v0 = o["rest_vertices"][0].numpy().astype(np.float64)
    heads = o["rest_bone_heads"][0].numpy().astype(np.float64)
    quads = model.faces.numpy().astype(np.int64)
    tris = tris_of(quads)
    z_c = float(heads[names.index("upperleg02.R"), 2])
    v1 = v0.copy(); below = v0[:, 2] < z_c
    v1[below, 2] = z_c + (v0[below, 2] - z_c) * (1 + DELTA)
    disp = np.linalg.norm(v1 - v0, axis=1) * 1000.0

    n0, a0 = face_normals(v0, tris); n1, a1 = face_normals(v1, tris)
    cosang = np.clip((n0 * n1).sum(1), -1, 1)
    ang = np.degrees(np.arccos(cosang))
    area_ratio = a1 / np.maximum(a0, 1e-20)
    cross_tri = below[tris].any(axis=1) & (~below[tris]).any(axis=1)

    # 边（网格唯一边）
    edges = np.unique(np.concatenate([quads[:, [0, 1]], quads[:, [1, 2]], quads[:, [2, 3]], quads[:, [3, 0]]]), axis=0)
    e0 = np.linalg.norm(v0[edges[:, 0]] - v0[edges[:, 1]], axis=1)
    e1 = np.linalg.norm(v1[edges[:, 0]] - v1[edges[:, 1]], axis=1)
    er = e1 / np.maximum(e0, 1e-20)
    cross_edge = below[edges[:, 0]] != below[edges[:, 1]]

    # 左右腿分离
    left = v0[:, 0] < -0.02; right = v0[:, 0] > 0.02
    lr_edge = (left[edges[:, 0]] & right[edges[:, 1]]) | (right[edges[:, 0]] & left[edges[:, 1]])
    leg_band_before = v0[(v0[:, 2] < z_c) & (v0[:, 2] > z_c - 0.20)]
    leg_band_after = v1[(v0[:, 2] < z_c) & (v0[:, 2] > z_c - 0.20)]
    gap_before = float(np.abs(leg_band_before[:, 0]).min() * 1000.0)
    gap_after = float(np.abs(leg_band_after[:, 0]).min() * 1000.0)

    # 裆部局部：z∈[z_c-0.01, z_c+0.01] 的顶点、边、三角
    near = np.abs(v0[:, 2] - z_c) < 0.01
    report = {
        "delta": DELTA, "z_c": round(z_c, 4),
        "hard_boundary": {"verts_below": int(below.sum()), "verts_above": int((~below).sum()),
                          "above_max_disp_mm": round(float(disp[~below].max()), 9),
                          "below_min_disp_mm": round(float(disp[below].min()), 4)},
        "cross_boundary_tris": {
            "count": int(cross_tri.sum()),
            "area_ratio_min": round(float(area_ratio[cross_tri].min()), 4),
            "area_ratio_max": round(float(area_ratio[cross_tri].max()), 4),
            "normal_angle_deg_max": round(float(ang[cross_tri].max()), 3),
            "normal_angle_deg_p95": round(float(np.percentile(ang[cross_tri], 95)), 3),
            "flipped": int((cosang[cross_tri] < 0).sum()),
        },
        "cross_boundary_edges": {"count": int(cross_edge.sum()),
                                  "stretch_min": round(float(er[cross_edge].min()), 4),
                                  "stretch_max": round(float(er[cross_edge].max()), 4),
                                  "stretch_mean": round(float(er[cross_edge].mean()), 4)},
        "all_tris": {"flipped": int((cosang < 0).sum()),
                     "min_area_mm2": round(float(a1.min()) * 1e6, 4),
                     "area_ratio_min": round(float(area_ratio.min()), 3),
                     "area_ratio_max": round(float(area_ratio.max()), 3),
                     "normal_angle_deg_max": round(float(ang.max()), 2)},
        "left_right_legs": {"edges_connecting_LR": int(lr_edge.sum()),
                            "min_inner_x_gap_mm_before": round(gap_before, 3),
                            "min_inner_x_gap_mm_after": round(gap_after, 3)},
        "near_crotch_band_verts": int(near.sum()),
    }
    (out / "e4_leg_boundary_check.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(report, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()