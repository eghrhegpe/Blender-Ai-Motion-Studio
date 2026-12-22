"""Step 1 self-check: run tools/body_metrics.py on the Anny probe exports.

Reference = anny_neutral_anny_quads.obj.  Each candidate is compared once
(bbox alignment) to prove the metric moves for real shape edits and stays
quiet for edits that are not shape edits.

Usage:
    python workbench/body-gt/probe_anny.py          # exports the OBJs (needs anny)
    python workbench/body-gt/run_probe.py [--out workbench/body-gt/out]
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import body_metrics as bm  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

PAIRS = [
    # (candidate file, what changed)
    ("anny_height_tiny.obj", "phenotype height 0.50->0.52 (+1.3% 身高)"),
    ("anny_height_med.obj", "phenotype height 0.50->0.62 (+7.5% 身高)"),
    ("anny_weight_med.obj", "phenotype weight 0.50->0.65"),
    ("anny_muscle_med.obj", "phenotype muscle 0.50->0.70"),
    ("anny_proportions_med.obj", "phenotype proportions 0.50->0.65"),
    ("anny_scale_wide_105.obj", "纯几何 宽/高 +5%、厚不变（对齐后厚 −4.8%）"),
    ("anny_scale_uniform_95.obj", "纯几何 整体 −5%（均匀缩放，bbox 对齐应完全抵消）"),
    ("anny_neutral_makehuman.obj", "换拓扑：makehuman 四边面 vs anny-quads"),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "out")
    ap.add_argument("--res", type=int, default=256)
    ap.add_argument("--samples", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    out = args.out.resolve()
    ref_path = out / "anny_neutral_anny_quads.obj"
    ref = bm.load_obj(ref_path)
    report = {"reference": str(ref_path.name), "res": args.res, "samples": args.samples,
              "seed": args.seed, "pairs": []}
    print(f"{'candidate':28s} {'IoU均值':>8s} {'前':>7s} {'侧':>7s} {'Chamfer‰':>9s} {'Hausdorff‰':>10s}")
    for fname, note in PAIRS:
        cand_path = out / fname
        if not cand_path.exists():
            print("missing", cand_path)
            continue
        res = bm.compare(ref, bm.load_obj(cand_path), align="bbox", res=args.res,
                         samples=args.samples, seed=args.seed,
                         overlay_dir=out / "overlays" / Path(fname).stem)
        sil = res["silhouette_iou"]
        ch = res["chamfer"]
        row = {
            "candidate": fname,
            "note": note,
            "iou_mean": sil["mean"],
            "iou_front": sil["front"],
            "iou_left": sil["left"],
            "iou_top": sil["top"],
            "chamfer_mean_per_mille": ch["symmetric_mean_per_mille"],
            "chamfer_c2r_mean_per_mille": ch["candidate_to_reference"]["mean_per_mille"],
            "chamfer_p95_per_mille": max(ch["candidate_to_reference"]["p95_per_mille"],
                                         ch["reference_to_candidate"]["p95_per_mille"]),
            "hausdorff_per_mille": round(ch["hausdorff"] / res["reference"]["height"] * 1000.0, 4),
            "chamfer_symmetric_mean_m": ch["symmetric_mean"],
            "overlays": res["overlays"],
        }
        report["pairs"].append(row)
        print(f"{fname:28s} {row['iou_mean']:8.4f} {row['iou_front']:7.4f} {row['iou_left']:7.4f} "
              f"{row['chamfer_mean_per_mille']:9.3f} {row['hausdorff_per_mille']:10.3f}", flush=True)
    (out / "metrics_report.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    montage(out, args.res)
    print("wrote", out / "metrics_report.json")


def montage(out, res):
    """Contact sheet: one row per candidate, front + left silhouette overlays."""
    cols = ("front", "left")
    cell, strip = 160, 16
    rows = [f for f, _ in PAIRS if (out / "overlays" / Path(f).stem / "silhouette-front.png").exists()]
    w, h = cell * len(cols), (cell + strip) * len(rows)
    sheet = Image.new("RGB", (w, h), (255, 255, 255))
    draw = ImageDraw.Draw(sheet)
    for r, fname in enumerate(rows):
        for c, view in enumerate(cols):
            im = Image.open(out / "overlays" / Path(fname).stem / f"silhouette-{view}.png").convert("RGB")
            sheet.paste(im.resize((cell, cell), Image.NEAREST), (c * cell, r * (cell + strip)))
        draw.text((4, r * (cell + strip) + cell + 2), Path(fname).stem, fill=(0, 0, 0))
    sheet.save(out / "overlay_montage.png")


if __name__ == "__main__":
    main()