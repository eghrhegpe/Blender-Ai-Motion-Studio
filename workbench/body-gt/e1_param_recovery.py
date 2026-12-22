"""E1 参数盲测：隐藏 Anny 形态参数，用参考网格几何反馈恢复隐藏值。

验证的是「GT 反馈闭环」本身：优化器只看网格误差，能不能把隐藏的 phenotype 参数找回来；
同时对照两种评价口径（见 docs/BODY-GT-E1.md）：

  absolute  原坐标顶点 MSE —— 等价 body_metrics 的 --align none（资产适配度，绝对尺寸算差异）
  aligned   每个候选先把 bbox 高度等比缩放到参考、XY 居中、Z 落地（等价 --align bbox，形态相似度）

需要可选研究环境（pip install anny==0.6.2 + CPU torch），不属仓库运行时依赖，也不进 CI。

用法：
  python workbench/body-gt/e1_param_recovery.py [--out workbench/body-gt/out] [--iters 120]
"""
import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import anny  # noqa: E402
from tools import body_metrics  # noqa: E402

LABELS = ["gender", "age", "muscle", "weight", "height", "proportions"]
NEUTRAL = {k: 0.5 for k in LABELS}
# 隐藏目标：四个形态参数偏离中性（+0.14 ~ +0.18），gender/age 保持中性但同样给优化器自由
HIDDEN = {"height": 0.68, "weight": 0.64, "muscle": 0.62, "proportions": 0.66}


def triangulate(quads):
    q = np.asarray(quads)
    if q.shape[1] == 3:
        return q
    return np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]], axis=0)


def make_forward(model, pose):
    def forward(params):
        kw = {k: params[i].reshape(1) for i, k in enumerate(LABELS)}
        out = model(pose_parameters=pose, phenotype_kwargs=kw)
        return out["vertices"].squeeze(0)

    return forward


def align_bbox_torch(v, ref_v):
    """一致缩放 + XY 居中 + Z 落地，与 tools/body_metrics.transform_mesh(align='bbox') 同义。"""
    ref_lo, ref_hi = ref_v.min(0).values, ref_v.max(0).values
    lo, hi = v.min(0).values, v.max(0).values
    s = (ref_hi[2] - ref_lo[2]) / (hi[2] - lo[2])
    c = torch.stack([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]])
    t = torch.stack([(ref_lo[0] + ref_hi[0]) / 2, (ref_lo[1] + ref_hi[1]) / 2, ref_lo[2]])
    return (v - c) * s + t


def recover(forward, target_v, mode, iters, lr=0.05, log_every=20):
    z = torch.zeros(len(LABELS), dtype=torch.float32, requires_grad=True)
    opt = torch.optim.Adam([z], lr=lr)
    t0 = time.time()
    traj = []
    for it in range(1, iters + 1):
        opt.zero_grad()
        p = torch.sigmoid(z)
        v = forward(p)
        cand = v if mode == "absolute" else align_bbox_torch(v, target_v)
        loss = ((cand - target_v) ** 2).mean()
        loss.backward()
        opt.step()
        if it % log_every == 0 or it == iters:
            traj.append({"iter": it, "loss_mm2": round(float(loss.item()) * 1e6, 2),
                         "params": {k: round(float(x), 4) for k, x in zip(LABELS, torch.sigmoid(z))}})
    return torch.sigmoid(z).detach().clone(), traj, time.time() - t0


def region_errors(v_raw, target_v, tris):
    """顶点级误差按身体区域拆分（mm），用目标网格的中性坐标分区。"""
    t = target_v.detach().numpy()
    e = np.linalg.norm(v_raw.detach().numpy() - t, axis=1) * 1000.0
    z = t[:, 2]
    x = np.abs(t[:, 0])
    regions = {
        "head(z>0.58)": z > 0.58,
        "torso(0.05<z<0.58)": (z > 0.05) & (z <= 0.58),
        "arms(|x|>0.26)": x > 0.26,
        "legs(z<-0.05)": z < -0.05,
        "hands(|x|>0.46)": x > 0.46,
        "feet(z<-0.78)": z < -0.78,
    }
    return {k: {"mean_mm": round(float(e[m].mean()), 3), "p95_mm": round(float(np.percentile(e[m], 95)), 3),
                "verts": int(m.sum())} for k, m in regions.items() if m.any()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "out")
    ap.add_argument("--iters", type=int, default=120)
    ap.add_argument("--res", type=int, default=192)
    ap.add_argument("--samples", type=int, default=1500)
    args = ap.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    model = anny.Anny(topology="anny-quads").to(dtype=torch.float32)
    pose = torch.eye(4)[None, None].repeat(1, model.bone_count, 1, 1)
    forward = make_forward(model, pose)
    tris = triangulate(model.faces.detach().numpy())
    hidden_vec = torch.tensor([HIDDEN.get(k, NEUTRAL[k]) for k in LABELS], dtype=torch.float32)
    with torch.no_grad():
        target_v = forward(hidden_vec)
    print(f"model ready in {time.time() - t0:.1f}s; target height = {(target_v[:, 2].max() - target_v[:, 2].min()).item():.4f} m")

    report = {"hidden": HIDDEN, "labels": LABELS, "iters": args.iters,
              "target_height_m": round(float((target_v[:, 2].max() - target_v[:, 2].min()).item()), 4),
              "routes": {}}

    gt_plus = (target_v.detach().numpy().astype(float), tris)
    for mode in ("absolute", "aligned"):
        rec, traj, secs = recover(forward, target_v, mode, args.iters)
        with torch.no_grad():
            v_rec = forward(rec).detach()
        p_err = {k: round(float(rec[i] - hidden_vec[i]), 4) for i, k in enumerate(LABELS)}
        # 两种 body_metrics 口径都评：bbox=形态相似度，none=资产适配度
        m_bbox = body_metrics.compare(gt_plus, (v_rec.numpy().astype(float), tris), align="bbox",
                                      res=args.res, samples=args.samples, seed=0)
        m_none = body_metrics.compare(gt_plus, (v_rec.numpy().astype(float), tris), align="none",
                                      res=args.res, samples=args.samples, seed=0)
        route = {
            "seconds": round(secs, 1),
            "recovered": {k: round(float(x), 4) for k, x in zip(LABELS, rec)},
            "param_error": p_err,
            "param_abs_error_mean": round(float(np.mean([abs(x) for x in p_err.values()])), 4),
            "vertex_error_mm": region_errors(v_rec, target_v, tris),
            "silhouette_iou_bbox_align": m_bbox["silhouette_iou"],
            "chamfer_sym_per_mille_bbox_align": m_bbox["chamfer"]["symmetric_mean_per_mille"],
            "silhouette_iou_no_align": m_none["silhouette_iou"],
            "chamfer_sym_per_mille_no_align": m_none["chamfer"]["symmetric_mean_per_mille"],
            "hausdorff_per_mille_bbox_align": round(m_bbox["chamfer"]["hausdorff"] * 1000.0 /
                                                    m_bbox["reference"]["height"], 4),
            "trajectory": traj,
        }
        report["routes"][mode] = route
        print(f"[{mode}] {secs:.1f}s  recovered={route['recovered']}")
        print(f"   param_err={p_err}")
        print(f"   IoU(bbox)={route['silhouette_iou_bbox_align']['mean']}  IoU(none)={route['silhouette_iou_no_align']['mean']}"
              f"  chamfer‰(bbox)={route['chamfer_sym_per_mille_bbox_align']}  chamfer‰(none)={route['chamfer_sym_per_mille_no_align']}")

    # 中性先验基线（未优化）：证明"恢复"不是先验本身就接近
    with torch.no_grad():
        v0 = forward(torch.full((len(LABELS),), 0.5)).detach()
    base_bbox = body_metrics.compare(gt_plus, (v0.numpy().astype(float), tris), align="bbox",
                                     res=args.res, samples=args.samples, seed=0)
    report["neutral_prior_baseline"] = {
        "silhouette_iou_bbox_align": base_bbox["silhouette_iou"],
        "chamfer_sym_per_mille_bbox_align": base_bbox["chamfer"]["symmetric_mean_per_mille"],
        "vertex_error_mm": region_errors(v0, target_v, tris),
    }
    path = out / "e1_report.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("wrote", path)


if __name__ == "__main__":
    main()