"""E4 → 真实绑定迁移的最小端到端样本（leg_len +5%）：rest 空间形变 + 骨骼重定位 + 独立 LBS 对照。

针对审查 P0：原始 Anny 的 LBS 验证通过不等于 E4 修改人体后仍正确。本脚本不复用旧形态的
姿态 GT，而是：
  1. 在 rest 空间（`rest_vertices` + `rest_bone_poses`，与 `rest_bone_heads` 同一坐标系）施加
     leg_len 形变（裆 z_c 以下线性拉伸，以上不动）。z_c 取 upperleg02 骨头高度（≈ 裆部表面）。
  2. 对所有 rest 骨头位于 z_c 以下的骨骼（膝、小腿、脚、脚趾等全部后代）重定位：新骨头 = 同一映射；
     旋转部分保持不变（平移/拉伸不改变骨朝向）。父链上界（upperleg02）不动。
  3. 用新的 rest 顶点/骨骼矩阵重新生成姿态目标（rest + 右膝屈 40° + 左髋前摆 30°），
     用独立 NumPy LBS 计算参考顶点。
  4. 导出 npz 给 `blender_e4_lbs_check.py`，在 Blender 里用新骨骼矩阵/新权重建 Armature+VertexGroup，
     逐顶点与 NumPy LBS 参考比较（数值一致性），并记录 clearance 锚点偏移。

用法：python workbench/body-gt/e4_rest_binding.py [--out workbench/body-gt/out/e4_binding]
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
DELTA_LEG = 0.05


def descendants(i, parents):
    out, todo = [], [i]
    while todo:
        cur = todo.pop()
        for j, p in enumerate(parents):
            if p == cur and j != cur and j not in out:
                out.append(j)
                todo.append(j)
    return out


def lbs(verts, rest, target, weights, indices):
    """标准 LBS：v' = Σ_i w_i (T_i @ B_i^{-1}) v。权重行和应为 1。"""
    n = len(verts)
    vh = np.concatenate([verts, np.ones((n, 1))], axis=1)
    mats = np.matmul(target, np.linalg.inv(rest))            # (B,4,4)
    out = np.zeros((n, 3))
    for i, (ids, ws) in enumerate(zip(indices, weights)):
        for j, w in zip(ids, ws):
            if w > 0 and int(j) >= 0:
                out[i] += w * (mats[int(j)] @ vh[i])[:3]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=HERE / "out" / "e4_binding")
    ap.add_argument("--delta", type=float, default=DELTA_LEG)
    args = ap.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    model = anny.Anny(topology="anny-quads").to(dtype=torch.float32)
    pk = {k: torch.tensor([0.5]) for k in LABELS}
    with torch.no_grad():
        o = model(phenotype_kwargs=pk)
    names = list(model.bone_labels)
    parents = [int(x) for x in model.bone_parents]
    v0 = o["rest_vertices"][0].numpy().astype(np.float64)
    rest0 = o["rest_bone_poses"][0].numpy().astype(np.float64)
    heads0 = o["rest_bone_heads"][0].numpy().astype(np.float64)
    weights = model.vertex_bone_weights.numpy().astype(np.float64)
    indices = model.vertex_bone_indices.numpy().astype(np.int64)
    faces = model.faces.numpy().astype(np.int64)

    up2 = names.index("upperleg02.R")
    z_c = float(heads0[up2, 2])
    knee = names.index("lowerleg01.R")
    ankle = names.index("foot.R")
    hip_r = names.index("upperleg01.R")
    hip_l = names.index("upperleg01.L")

    # 1) rest 顶点形变（与 E4 leg_len 同一映射）
    v_new = v0.copy()
    m = v0[:, 2] < z_c
    v_new[m, 2] = z_c + (v0[m, 2] - z_c) * (1.0 + args.delta)

    # 2) 骨骼重定位：所有 head z < z_c 的骨骼（含膝、踝、脚、脚趾等全部后代）
    moved_bones = [i for i in range(len(names)) if heads0[i, 2] < z_c]
    rest_new = rest0.copy()
    for i in moved_bones:
        rest_new[i, 2, 3] = z_c + (heads0[i, 2] - z_c) * (1.0 + args.delta)
    # 父链自洽检查：被移动骨骼的父也必须被移动，或父为边界骨（upperleg02）
    boundary = []
    for i in moved_bones:
        p = parents[i]
        if p >= 0 and p != i and p not in moved_bones:
            boundary.append({"bone": names[i], "parent": names[p]})
    # 反向：未移动骨不能有被移动祖先的兄弟子骨等 —— 只记录
    knee_z_new = float(rest_new[knee, 2, 3])
    ankle_z_new = float(rest_new[ankle, 2, 3])

    # 3) 姿态目标
    def bend(rest, bone_idx, axis, deg):
        tgt = rest.copy()
        t = np.radians(deg)
        c, s = np.cos(t), np.sin(t)
        if axis == "x":
            R = np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
        else:
            R = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
        h = rest[bone_idx, :3, 3]
        C = np.eye(4); C[:3, :3] = R; C[:3, 3] = h - R @ h
        idx = [bone_idx] + descendants(bone_idx, parents)
        tgt[idx] = C @ rest[idx]
        return tgt

    poses = {
        "rest_after_retarget": rest_new.copy(),
        "knee_bend_R_40": bend(rest_new, knee, "x", 40.0),
        "hip_swing_L_30": bend(rest_new, hip_l, "x", 30.0),
        "hip_and_knee": bend(bend(rest_new, hip_l, "x", 30.0), knee, "x", 40.0),
    }
    pose_verts = {k: lbs(v_new, rest_new, t, weights, indices) for k, t in poses.items()}

    npz = out / "e4_rest_binding.npz"
    np.savez(npz, faces=faces, bone_labels=np.asarray(names), bone_parents=np.asarray(parents),
             vertex_bone_weights=weights.astype(np.float32), vertex_bone_indices=indices.astype(np.int32),
             rest_vertices=v_new, rest_bone_poses=rest_new,
             pose_labels=np.asarray(list(poses)),
             pose_bone_poses=np.stack([poses[k] for k in poses]),
             pose_vertices=np.stack([pose_verts[k] for k in poses]))

    # 网格健康 + 参考 LBS 自洽性
    tris = np.concatenate([faces[:, [0, 1, 2]], faces[:, [0, 2, 4 - 1]]], axis=0)
    def health(v):
        a = v[tris[:, 0]]; b = v[tris[:, 1]]; c = v[tris[:, 2]]
        area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
        return {"min_tri_area_mm2": round(float(area.min()) * 1e6, 4), "zero_area_tris": int((area < 1e-12).sum())}

    report = {
        "delta": args.delta,
        "z_crotch_rest": round(z_c, 4),
        "landmarks_m": {
            "knee_R": {"before": round(float(heads0[knee, 2]), 4), "after": round(knee_z_new, 4)},
            "ankle_R": {"before": round(float(heads0[ankle, 2]), 4), "after": round(ankle_z_new, 4)},
            "total_height": {"before": round(float(v0[:, 2].max() - v0[:, 2].min()), 4),
                             "after": round(float(v_new[:, 2].max() - v_new[:, 2].min()), 4)},
        },
        "moved_bones": {"count": len(moved_bones), "total": len(names),
                        "names": [names[i] for i in moved_bones][:40]},
        "boundary_edges_to_static_parent": boundary,
        "rest_lbs_identity_max_mm": round(float(np.abs(pose_verts["rest_after_retarget"] - v_new).max() * 1000), 6),
        "mesh_health_before": health(v0), "mesh_health_after": health(v_new),
        "clearance_anchor_note": {
            "waist_z": "spine04 rest z unchanged (above crotch)",
            "leg_z_band": "real_body_clearance 的 leg_z 区间若含膝/踝需按 landmarks_m 同步下移",
        },
        "npz": str(npz),
    }
    (out / "numpy_lbs_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("z_crotch_rest", "landmarks_m", "rest_lbs_identity_max_mm",
                                             "mesh_health_before", "mesh_health_after")}, indent=2))
    print("moved bones:", len(moved_bones), "boundary parents:", boundary[:4])


if __name__ == "__main__":
    main()