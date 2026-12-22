"""Step 0 probe: export Anny neutral bodies and phenotype variants as OBJ.

Requires the optional research environment (`pip install anny==0.6.2` + CPU torch);
it is NOT part of the repo runtime deps and is not imported by tests.

Usage:
    python workbench/body-gt/probe_anny.py [--out workbench/body-gt/out]

Outputs:
    anny_neutral_anny_quads.obj    default topology, neutral phenotype (all 0.5)
    anny_neutral_makehuman.obj     MakeHuman quad topology, neutral phenotype
    anny_<variant>.obj             phenotype / non-uniform scale variants (see VARIANTS)
    anny_report.json               topology facts, bbox, timings, labels
"""
import argparse
import json
import time
from pathlib import Path

import torch
import anny

NEUTRAL = {"gender": 0.5, "age": 0.5, "muscle": 0.5, "weight": 0.5,
           "height": 0.5, "proportions": 0.5}

# name -> (phenotype overrides, pure geometric post-scale (sx, sy, sz))
VARIANTS = {
    "height_tiny": ({"height": 0.52}, None),     # 灵敏度下界
    "height_med": ({"height": 0.62}, None),      # 明显但同一体型族
    "weight_med": ({"weight": 0.65}, None),
    "muscle_med": ({"muscle": 0.70}, None),
    "proportions_med": ({"proportions": 0.65}, None),
    "scale_wide_105": ({}, (1.05, 1.0, 1.05)),   # 纯几何：宽+高 +5%，厚不变（对齐后厚 -4.8%）
    "scale_uniform_95": ({}, (0.95, 0.95, 0.95)),  # 纯几何：整体 -5%（bbox 对齐应完全抵消）
}


def write_obj(path, verts, faces):
    lines = [f"v {v[0]:.6f} {v[1]:.6f} {v[2]:.6f}" for v in verts]
    for f in faces:
        lines.append("f " + " ".join(str(int(i) + 1) for i in f))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def face_hist(faces):
    hist = {}
    for row in faces:
        k = int(len(row))
        hist[k] = hist.get(k, 0) + 1
    return {str(k): v for k, v in sorted(hist.items())}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "out")
    args = ap.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    report = {"labels": {}, "variants": {}, "topology": {}}

    for topo, tag in (("anny-quads", "anny_quads"), ("makehuman", "makehuman")):
        t0 = time.time()
        model = anny.Anny(local_changes="default", facial_actions="all",
                          topology=topo, rig="anny").to(dtype=torch.float32)
        t1 = time.time()
        pose = torch.eye(4)[None, None].repeat(1, model.bone_count, 1, 1)
        phen = {k: 0.5 for k in model.phenotype_labels}
        out_d = model(pose_parameters=pose, phenotype_kwargs=phen)
        verts = out_d["vertices"].squeeze(0).detach().cpu().numpy().astype(float)
        faces = model.faces.detach().cpu().numpy()
        hist = face_hist(faces)
        name = f"anny_neutral_{tag}.obj"
        write_obj(out / name, verts, faces)
        report["topology"][topo] = {
            "file": name,
            "vertices": int(verts.shape[0]),
            "faces": int(faces.shape[0]),
            "face_size_hist": hist,
            "quad_ratio": round(hist.get("4", 0) / max(1, len(faces)), 4),
            "bones": int(model.bone_count),
            "bbox_min": [round(float(x), 4) for x in verts.min(axis=0)],
            "bbox_max": [round(float(x), 4) for x in verts.max(axis=0)],
            "height_m": round(float(verts[:, 2].max() - verts[:, 2].min()), 4),
            "init_s": round(t1 - t0, 1),
        }
        report["labels"] = {
            "phenotype": list(model.phenotype_labels),
            "local_changes_count": len(list(model.local_change_labels)),
        }
        print(topo, report["topology"][topo], flush=True)
        if topo != "anny-quads":
            del model
            continue
        # variants stay on anny-quads (the topology recommended for reuse)
        for vname, (ov, scale) in VARIANTS.items():
            p2 = dict(phen)
            p2.update(ov)
            o = model(pose_parameters=pose, phenotype_kwargs=p2)
            vv = o["vertices"].squeeze(0).detach().cpu().numpy().astype(float)
            if scale:
                vv = vv * torch.tensor(scale, dtype=torch.float32).numpy()[None, :]
            fn = f"anny_{vname}.obj"
            write_obj(out / fn, vv, faces)
            report["variants"][vname] = {
                "file": fn,
                "phenotype_overrides": ov,
                "geometric_scale": list(scale) if scale else None,
                "height_m": round(float(vv[:, 2].max() - vv[:, 2].min()), 4),
            }
            print("variant", vname, report["variants"][vname]["height_m"], flush=True)
        del model

    (out / "anny_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                                          encoding="utf-8")
    print("wrote", out / "anny_report.json")


if __name__ == "__main__":
    main()