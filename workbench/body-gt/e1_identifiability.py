"""E1 附加探针：Anny 形态参数的可辨识性（为什么盲测恢复出来的参数会互相补偿）。

两部分，都只看中性参数点附近的几何反馈：
1. Jacobian 共线性：每个 phenotype 参数单独 +0.02 引起的顶点位移方向（mm / 单位参数）两两余弦。
2. 补偿曲线：把 weight 固定到错误值（0.32，隐藏真值 0.64），其余 5 个参数自由优化，
   看表面上是否能被其余参数吸收到毫米级。

用法：
  python workbench/body-gt/e1_identifiability.py [--out workbench/body-gt/out]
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


def jacobian_cosines(forward, step=0.02):
    with torch.no_grad():
        v0 = forward(torch.full((len(LABELS),), 0.5)).numpy()
        cols = []
        for i in range(len(LABELS)):
            p = torch.full((len(LABELS),), 0.5)
            p[i] += step
            cols.append(((forward(p).numpy() - v0) / step).reshape(-1))
    d = np.stack(cols)
    gram = d @ d.T
    norm = np.sqrt(np.diag(gram))
    cos = gram / np.outer(norm, norm)
    norms_mm = {k: round(float(n * 1000.0), 2) for k, n in zip(LABELS, norm)}  # metres -> mm per unit param
    return {"labels": LABELS, "cosine": [[round(float(x), 3) for x in row] for row in cos],
            "displacement_mm_per_unit": norms_mm}


def fit_with_fixed(forward, target, fix_idx, fix_val, init, iters=400, lr=0.03):
    init_z = torch.tensor([float(torch.logit(torch.tensor(float(v))).clamp(-8, 8)) for v in init])
    z = init_z.clone().requires_grad_(True)
    opt = torch.optim.Adam([z], lr=lr)
    idx = torch.arange(len(LABELS))
    for _ in range(iters):
        opt.zero_grad()
        p = torch.where(idx == fix_idx, torch.tensor(float(fix_val)), torch.sigmoid(z))
        loss = ((forward(p) - target) ** 2).mean()
        loss.backward()
        opt.step()
    with torch.no_grad():
        p = torch.where(idx == fix_idx, torch.tensor(float(fix_val)), torch.sigmoid(z))
        loss = ((forward(p) - target) ** 2).mean().item() * 1e6
    return round(float(loss), 3), {k: round(float(x), 4) for k, x in zip(LABELS, p)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=HERE / "out")
    ap.add_argument("--iters", type=int, default=400)
    args = ap.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    model = anny.Anny(topology="anny-quads").to(dtype=torch.float32)
    pose = torch.eye(4)[None, None].repeat(1, model.bone_count, 1, 1)
    forward = make_forward(model, pose)
    hidden = [HIDDEN.get(k, 0.5) for k in LABELS]
    with torch.no_grad():
        target = forward(torch.tensor(hidden, dtype=torch.float32))

    report = {"hidden": HIDDEN, "jacobian_at_neutral": jacobian_cosines(forward), "compensation": {}}
    jac = report["jacobian_at_neutral"]
    for w, note in ((0.32, "wrong_by_-0.32(as recovered by absolute blind test)"), (0.64, "hidden_truth")):
        loss_mm2, params = fit_with_fixed(forward, target, LABELS.index("weight"), w, hidden, iters=args.iters)
        report["compensation"][f"weight_{w}"] = {"note": note, "final_loss_mm2": loss_mm2,
                                                 "params": params}
        print(f"weight fixed at {w} ({note}): loss={loss_mm2} mm^2 params={params}")
    print("cosine matrix:", json.dumps(jac["cosine"]))
    print("displacement mm/unit:", jac["displacement_mm_per_unit"])
    path = out / "e1_identifiability.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("wrote", path)


if __name__ == "__main__":
    main()