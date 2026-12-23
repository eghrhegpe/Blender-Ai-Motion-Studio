"""E4 真实袜子适配最小实验：A/B/C/D 四组（静态 + 同侧髋30°/膝40°/踝20° 动态）。

  A  原始人体 + 原始袜子（从原始右小腿表面沿法线外偏 3 mm 复制的小腿袜片，绑定原始权重）
  B  原始袜子 + E4 leg_len +5% 人体（袜子未重派生，原顶点/原权重，绑到 E4 重定位骨架）
  C  从 E4 人体右小腿重新派生袜子（沿 E4 法线外偏 3 mm，静态）
  D  E4 人体 + 重新派生袜子 + 绑定（权重取自派生源顶点，随 E4 骨架 LBS 姿态运动）

指标：袜子顶点到对应人体的有符号距离（trimesh signed_distance，正=在人内部/即穿入，mm）：穿入点数、最大穿入深度、
最小间隙、袜口顶 z 与膝/踝地标差。注意：袜片只是小腿表面 offset patch（非完整封闭筒），权重是直接复制源顶点权重，
没有布料模拟/接缝，只用于验证 A/B/C/D 的区分度与接口，不是生产服装质量。

用法：python workbench/body-gt/e4_sock_experiment.py [--out workbench/body-gt/out/e4_sock]
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import torch
import trimesh

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in (str(ROOT), str(HERE)):
    if p not in sys.path:
        sys.path.insert(0, p)

import anny  # noqa: E402
from e4_rest_binding import descendants, lbs  # noqa: E402

LABELS = ["gender", "age", "muscle", "weight", "height", "proportions"]
DELTA = 0.05
OFFSET = 0.003


def bend_inplace(tgt, bone_idx, axis, deg, parents):
    t = np.radians(deg); c, s = np.cos(t), np.sin(t)
    R = np.array([[1, 0, 0], [0, c, -s], [0, s, c]]) if axis == "x" else np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    h = tgt[bone_idx, :3, 3]
    C = np.eye(4); C[:3, :3] = R; C[:3, 3] = h - R @ h
    idx = [bone_idx] + descendants(bone_idx, parents)
    tgt[idx] = C @ tgt[idx]
    return tgt


def chain(rest, names, parents, rots):
    tgt = rest.copy()
    for bn, axis, deg in rots:
        bend_inplace(tgt, names.index(bn), axis, deg, parents)
    return tgt


def tris_of(quads):
    return np.concatenate([quads[:, [0, 1, 2]], quads[:, [0, 2, 3]]], axis=0)


def derive_sock(v, quads, z_lo, z_hi, names, weights, indices):
    sel = (v[:, 2] > z_lo) & (v[:, 2] < z_hi) & (v[:, 0] < 0.0)  # 右腿在 x<0（foot.R head x=-0.1766）
    idx = np.nonzero(sel)[0]
    remap = -np.ones(len(v), dtype=np.int64); remap[idx] = np.arange(len(idx))
    fsel = quads[sel[quads].all(axis=1)]
    fnew = remap[fsel]
    mesh = trimesh.Trimesh(v, tris_of(quads), process=False)
    n = mesh.vertex_normals[idx]
    sv = v[idx] + OFFSET * n
    return {"vertices": sv, "quads": fnew, "source_index": idx,
            "weights": weights[idx].copy(), "indices": indices[idx].copy()}


def clearance(body_v, body_quads, sock_v):
    m = trimesh.Trimesh(body_v, tris_of(body_quads), process=False)
    # trimesh signed_distance: 正值 = 点在网格内部
    sd = trimesh.proximity.signed_distance(m, sock_v) * 1000.0   # +inside, mm
    # 约定：signed_distance 正 = 在人体内部；worst_signed_clearance_mm > 0 即穿入深度（mm），< 0 为最薄间隙。
    # 注意本函数只采样袜顶点（vertex-only），不是完整三角碰撞；完整验收见 e5_independent_sock.py。
    return {"inside_vertices": int((sd > 0.0).sum()), "max_penetration_mm": round(float(max(sd.max(), 0.0)), 3),
            "worst_signed_clearance_mm": round(float(sd.max()), 3),
            "min_signed_mm": round(float(sd.min()), 3)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=HERE / "out" / "e4_sock")
    args = ap.parse_args()
    out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)

    model = anny.Anny(topology="anny-quads").to(dtype=torch.float32)
    with torch.no_grad():
        o = model(phenotype_kwargs={k: torch.tensor([0.5]) for k in LABELS})
    names = list(model.bone_labels); parents = [int(x) for x in model.bone_parents]
    v0 = o["rest_vertices"][0].numpy().astype(np.float64)
    rest0 = o["rest_bone_poses"][0].numpy().astype(np.float64)
    heads0 = o["rest_bone_heads"][0].numpy().astype(np.float64)
    W = model.vertex_bone_weights.numpy().astype(np.float64)
    I = model.vertex_bone_indices.numpy().astype(np.int64)
    quads = model.faces.numpy().astype(np.int64)

    z_c = float(heads0[names.index("upperleg02.R"), 2])
    # E4 rest body：leg_len +5% 顶点 + 腿子树骨骼重定位
    leg_roots = [names.index("upperleg01.R"), names.index("upperleg01.L")]
    leg_set = sorted(set(leg_roots + descendants(leg_roots[0], parents) + descendants(leg_roots[1], parents)))
    v1 = v0.copy(); m = v0[:, 2] < z_c; v1[m, 2] = z_c + (v0[m, 2] - z_c) * (1 + DELTA)
    rest1 = rest0.copy()
    for i in leg_set:
        if heads0[i, 2] < z_c:
            rest1[i, 2, 3] = z_c + (heads0[i, 2] - z_c) * (1 + DELTA)

    knee0, ankle0 = float(heads0[names.index("lowerleg01.R"), 2]), float(heads0[names.index("foot.R"), 2])
    knee1, ankle1 = float(rest1[names.index("lowerleg01.R"), 2, 3]), float(rest1[names.index("foot.R"), 2, 3])
    zlo0, zhi0 = ankle0 + 0.02, knee0 - 0.03
    sock_A = derive_sock(v0, quads, zlo0, zhi0, names, W, I)
    zlo1, zhi1 = ankle1 + 0.02, knee1 - 0.03
    sock_D = derive_sock(v1, quads, zlo1, zhi1, names, W, I)

    rots = [("upperleg01.R", "x", 30.0), ("lowerleg01.R", "x", 40.0), ("foot.R", "x", 20.0)]
    poses_orig = {"static": rest0, "right_chain_hip30_knee40_ankle20": chain(rest0, names, parents, rots)}
    poses_e4 = {"static": rest1, "right_chain_hip30_knee40_ankle20": chain(rest1, names, parents, rots)}

    groups = {}
    body_orig_dyn = {k: lbs(v0, rest0, t, W, I) for k, t in poses_orig.items()}
    body_e4_dyn = {k: lbs(v1, rest1, t, W, I) for k, t in poses_e4.items()}
    sock_orig_dyn = {k: lbs(sock_A["vertices"], rest0, t, sock_A["weights"], sock_A["indices"]) for k, t in poses_orig.items()}
    sock_orig_on_e4_dyn = {k: lbs(sock_A["vertices"], rest1, t, sock_A["weights"], sock_A["indices"]) for k, t in poses_e4.items()}
    sock_new_dyn = {k: lbs(sock_D["vertices"], rest1, t, sock_D["weights"], sock_D["indices"]) for k, t in poses_e4.items()}

    def row(sock_v, body_v, extra=None):
        r = clearance(body_v, quads, sock_v)
        if extra:
            r.update(extra)
        return r

    groups["A_orig_body_orig_sock"] = {
        "static": row(sock_A["vertices"], v0),
        "dynamic": row(sock_orig_dyn["right_chain_hip30_knee40_ankle20"], body_orig_dyn["right_chain_hip30_knee40_ankle20"]),
        "sock_cuff_z_vs_knee_mm": round((sock_A["vertices"][:, 2].max() - knee0) * 1000, 1),
    }
    groups["B_e4_body_orig_sock"] = {
        "static": row(sock_A["vertices"], v1),
        "dynamic": row(sock_orig_on_e4_dyn["right_chain_hip30_knee40_ankle20"], body_e4_dyn["right_chain_hip30_knee40_ankle20"]),
        "sock_cuff_z_vs_knee_mm": round((sock_A["vertices"][:, 2].max() - knee1) * 1000, 1),
        "sock_cuff_z_original_anatomy_mm": round((sock_A["vertices"][:, 2].max() - knee0) * 1000, 1),
    }
    groups["C_e4_body_rederived_sock_static"] = {
        "static": row(sock_D["vertices"], v1),
        "sock_cuff_z_vs_knee_mm": round((sock_D["vertices"][:, 2].max() - knee1) * 1000, 1),
    }
    groups["D_e4_body_rederived_bound_sock"] = {
        "static": row(sock_D["vertices"], v1),
        "dynamic": row(sock_new_dyn["right_chain_hip30_knee40_ankle20"], body_e4_dyn["right_chain_hip30_knee40_ankle20"]),
        "sock_cuff_z_vs_knee_mm": round((sock_D["vertices"][:, 2].max() - knee1) * 1000, 1),
    }
    report = {
        "delta_leg": DELTA, "sock_offset_mm": OFFSET * 1000,
        "sock_A_vertices": int(len(sock_A["vertices"])), "sock_A_faces": int(len(sock_A["quads"])),
        "sock_D_vertices": int(len(sock_D["vertices"])), "sock_D_faces": int(len(sock_D["quads"])),
        "landmarks_m": {"knee_orig": knee0, "ankle_orig": ankle0, "knee_e4": round(knee1, 4), "ankle_e4": round(ankle1, 4)},
        "pose": rots, "groups": groups,
        "pose_sanity_max_body_displacement_mm": {
            "orig_body": round(float(np.abs(body_orig_dyn["right_chain_hip30_knee40_ankle20"] - v0).max() * 1000), 1),
            "e4_body": round(float(np.abs(body_e4_dyn["right_chain_hip30_knee40_ankle20"] - v1).max() * 1000), 1),
            "orig_sock_A": round(float(np.abs(sock_orig_dyn["right_chain_hip30_knee40_ankle20"] - sock_A["vertices"]).max() * 1000), 1),
            "e4_sock_D": round(float(np.abs(sock_new_dyn["right_chain_hip30_knee40_ankle20"] - sock_D["vertices"]).max() * 1000), 1),
        },
        "scope": "offset patch sock (not closed tube), source-vertex weights copy, trimesh signed_distance; interface/contrast probe only",
    }
    (out / "e4_sock_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(report, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()