"""E1/E4 契约核对（2026-12-23）：在改动结论之前先把两套前向模型与顶点来源口径用数值钉死。

检查三件事：
  1. e1_param_recovery / e1_jacobian_svd / e4_direct_controls 用的 `anny.Anny(topology="anny-quads")`
     与 e1_param_blind / e1_metric_grad 用的 `Anny(local_changes="default", facial_actions="all",
     topology="anny-quads", rig="anny")` 在相同参数下是否逐顶点一致（max abs diff）。
  2. Anny 的 identity-pose `vertices` 与 `rest_vertices` 的差异（E4 现状用前者，绑定资产用后者）。
  3. E1-OPTIMIZER 三个隐藏目标相对 0.5 的偏移量（供文档口径核对）。

用法：python workbench/body-gt/e1_contract_check.py [--out workbench/body-gt/out]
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
import e1_param_blind as e1  # noqa: E402

LABELS = e1.LABELS


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=HERE / "out")
    args = ap.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    model_a = anny.Anny(topology="anny-quads").to(dtype=torch.float32)
    model_b = anny.Anny(local_changes="default", facial_actions="all",
                        topology="anny-quads", rig="anny").to(dtype=torch.float32)
    pose = torch.eye(4)[None, None].repeat(1, model_a.bone_count, 1, 1)

    thetas = {
        "neutral": [0.5] * 6,
        "e1_hidden": [0.5, 0.5, 0.62, 0.64, 0.68, 0.66],
        "t3": [0.5, 0.5, 0.64, 0.62, 0.60, 0.56],
    }
    rows = {}
    for name, th in thetas.items():
        pk_a = {k: torch.tensor([th[i]]) for i, k in enumerate(LABELS)}
        pk_b = {k: torch.tensor([th[i]]) for i, k in enumerate(LABELS)}
        with torch.no_grad():
            va = model_a(pose_parameters=pose, phenotype_kwargs=pk_a)
            vb = model_b(phenotype_kwargs=pk_b)
        d = (va["vertices"] - vb["vertices"]).abs()
        rows[name] = {
            "max_abs_diff_m": round(float(d.max()), 12),
            "rms_diff_mm": round(float(d.pow(2).mean().sqrt()) * 1000.0, 9),
        }

    # 2. identity-pose vertices vs rest_vertices at neutral
    with torch.no_grad():
        out_a = model_a(pose_parameters=pose, phenotype_kwargs={k: torch.tensor([0.5]) for k in LABELS})
        v_id = out_a["vertices"][0].numpy().astype(np.float64)
        v_rest = out_a["rest_vertices"][0].numpy().astype(np.float64)
        heads = out_a["rest_bone_heads"][0].numpy().astype(np.float64)
    d = np.linalg.norm(v_id - v_rest, axis=1)
    # 最佳刚体拟合（Kabsch）：identity = R @ rest + t；残差说明两者不是严格刚体平移
    rc = v_rest - v_rest.mean(0); vc = v_id - v_id.mean(0)
    U, S, Vt = np.linalg.svd(rc.T @ vc)
    R = Vt.T @ np.diag([1, 1, np.sign(np.linalg.det(Vt.T @ U.T))]) @ U.T
    t = v_id.mean(0) - R @ v_rest.mean(0)
    res = np.linalg.norm(v_id - ((R @ v_rest.T).T + t), axis=1)
    names = list(model_a.bone_labels)
    rest_m = out_a["rest_bone_poses"][0].numpy().astype(np.float64)
    posed_m = out_a["bone_poses"][0].numpy().astype(np.float64)
    posed_heads = {}
    for bn in ("upperleg02.R", "lowerleg01.R", "foot.R", "toe1-1.R", "head", "shoulder01.R"):
        i = names.index(bn)
        h = (posed_m[i] @ np.linalg.inv(rest_m[i]) @ np.r_[rest_m[i, :3, 3], 1.0])[:3]
        posed_heads[bn] = {"rest_z": round(float(rest_m[i, 2, 3]), 4), "identity_pose_z": round(float(h[2]), 4),
                           "identity_pose_xyz": [round(float(x), 4) for x in h]}
    rest_diff = {
        "max_abs_component_m": round(float(np.abs(v_id - v_rest).max()), 6),
        "max_vertex_dist_mm": round(float(d.max() * 1000.0), 3),
        "mean_vertex_dist_mm": round(float(d.mean() * 1000.0), 3),
        "moved_gt_1mm_vertices": int((d > 0.001).sum()),
        "best_fit_rigid_residual_mm": {"mean": round(float(res.mean() * 1000.0), 3),
                                        "max": round(float(res.max() * 1000.0), 3),
                                        "p99": round(float(np.percentile(res, 99) * 1000.0), 3),
                                        "vertices_gt_1mm": int((res > 0.001).sum())},
        "best_fit_rigid_R": [[round(float(x), 5) for x in row] for row in R],
        "best_fit_rigid_t": [round(float(x), 5) for x in t],
        "posed_bone_landmarks_from_bone_poses": posed_heads,
    }

    t_offsets = {k: {p: round(v - 0.5, 3) for p, v in h.items()} for k, h in e1.TARGETS.items()}
    report = {
        "forward_model_equivalence": rows,
        "identity_vertices_vs_rest_vertices": rest_diff,
        "e1_target_offsets_from_0p5": t_offsets,
        "rest_bone_count": int(len(heads)),
    }
    (out / "e1_contract_check.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                                               encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()