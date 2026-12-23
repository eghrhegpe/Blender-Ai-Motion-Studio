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

    # 2) 骨骼语义范围：先按骨架层级取双腿（upperleg01 的整棵后代子树），再做空间映射
    leg_roots = [names.index("upperleg01.R"), names.index("upperleg01.L")]
    leg_set = sorted(set(leg_roots + descendants(leg_roots[0], parents) + descendants(leg_roots[1], parents)))
    leg_set_lookup = set(leg_set)
    moved_expected = {i for i in leg_set if heads0[i, 2] < z_c}
    unmoved_leg = sorted(leg_set_lookup - moved_expected)

    rest_new = rest0.copy()
    for i in leg_set:
        if heads0[i, 2] < z_c:
            rest_new[i, 2, 3] = z_c + (heads0[i, 2] - z_c) * (1.0 + args.delta)
    moved_bones = [i for i in range(len(names)) if float(np.abs(rest_new[i, :3, 3] - rest0[i, :3, 3]).max()) > 1e-12]
    moved_set = set(moved_bones)
    # 断言：语义范围与移动范围一致，且父链边界只能是预期的大腿上段（upperleg02）
    assert moved_set == moved_expected, f"moved set mismatch: {sorted(moved_set ^ moved_expected)}"
    non_leg_moved = [names[i] for i in moved_bones if i not in leg_set_lookup]
    assert not non_leg_moved, f"non-leg bones moved: {non_leg_moved}"
    boundary = []
    for i in moved_bones:
        p = parents[i]
        if p >= 0 and p != i and p not in moved_set:
            boundary.append({"bone": names[i], "parent": names[p]})
    bad_boundary = [b for b in boundary if b["parent"] not in ("upperleg02.L", "upperleg02.R")]
    assert not bad_boundary, f"unexpected boundary parents: {bad_boundary}"
    must_move = [names.index(n) for n in ("lowerleg01.R", "lowerleg01.L", "foot.R", "foot.L")]
    must_move += [i for i, n in enumerate(names) if n.startswith("toe") and i in leg_set_lookup]
    assert all(i in moved_set for i in must_move), "lowerleg/foot/toe descendants not fully covered"

    # 骨骼朝向变化：原旋转部分保留，对倾斜骨段用仿射线性部分映射后量方向夹角
    axis_angle = []
    S = np.diag([1.0, 1.0, 1.0 + args.delta])
    for i in moved_bones:
        d0 = rest0[i, :3, 1] / max(np.linalg.norm(rest0[i, :3, 1]), 1e-12)
        d1 = S @ d0
        d1 = d1 / np.linalg.norm(d1)
        ang = float(np.degrees(np.arccos(np.clip(np.dot(d0, d1), -1.0, 1.0))))
        axis_angle.append((ang, names[i]))
    axis_angle.sort(reverse=True)

    knee_z_new = float(rest_new[knee, 2, 3])
    ankle_z_new = float(rest_new[ankle, 2, 3])

    # 3) 姿态目标
    def bend_inplace(tgt, bone_idx, axis, deg):
        t = np.radians(deg)
        c, s_ = np.cos(t), np.sin(t)
        if axis == "x":
            R = np.array([[1, 0, 0], [0, c, -s_], [0, s_, c]])
        else:
            R = np.array([[c, 0, s_], [0, 1, 0], [-s_, 0, c]])
        h = tgt[bone_idx, :3, 3]
        C = np.eye(4); C[:3, :3] = R; C[:3, 3] = h - R @ h
        idx = [bone_idx] + descendants(bone_idx, parents)
        tgt[idx] = C @ tgt[idx]
        return tgt

    def chain(rotations):
        tgt = rest_new.copy()
        for bone_idx, axis, deg in rotations:
            bend_inplace(tgt, bone_idx, axis, deg)
        return tgt

    ankle = names.index("foot.R")
    poses = {
        "rest_after_retarget": rest_new.copy(),
        "right_knee40": chain([(knee, "x", 40.0)]),
        "left_hip30": chain([(hip_l, "x", 30.0)]),
        # 同一条腿的父子链组合：右髋 30° → 右膝 40° → 右踝 20°
        "right_chain_hip30_knee40_ankle20": chain([(hip_r, "x", 30.0), (knee, "x", 40.0), (ankle, "x", 20.0)]),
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
        "leg_hierarchy": {"leg_bones": len(leg_set), "moved_bones": len(moved_bones), "total_bones": len(names),
                          "unmoved_leg_bones": [names[i] for i in unmoved_leg],
                          "boundary_edges_to_static_parent": boundary,
                          "assertions_passed": True},
        "bone_axis_angle_change_deg": {"max": round(axis_angle[0][0], 3), "bone": axis_angle[0][1],
                                       "note": "旋转部分保持原样；非均匀 Z 拉伸下倾斜骨段的理想朝向会变，此处仅量化偏差"},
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
    print("leg bones:", len(leg_set), "moved:", len(moved_bones), "boundary:", boundary[:4])
    print("max bone axis angle change:", round(axis_angle[0][0], 3), axis_angle[0][1])


if __name__ == "__main__":
    main()