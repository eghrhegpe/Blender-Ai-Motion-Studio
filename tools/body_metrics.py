#!/usr/bin/env python3
"""Reference-driven geometry metrics: compare a candidate mesh against a GT mesh.

Pure NumPy + Pillow; no Blender and no network.  Reuses the exact
point-to-triangle BVH from ``engine.geometry_math.TriangleBVH`` for surface
distances; silhouettes are orthographic rasterisations drawn with Pillow.

Reported metrics (all in the reference's coordinate frame):

1. ``silhouette_iou`` per orthographic view (front / back / left / right / top)
   and their mean.  ``1.0`` = identical outlines.
2. ``chamfer``: mean exact point-to-surface distance in both directions over
   area-weighted surface samples, plus symmetric mean, P95 and Hausdorff max.
   ``0`` = identical surfaces.  Distances are also given "per mille of the
   reference height" so numbers are comparable across model scales.
3. ``z_bands``: the same Chamfer statistics split into ``--bands`` equal Z
   slices of the reference height, so a local error (belly, shoulder, toe)
   cannot hide inside the whole-body mean or be flattened by one Hausdorff max.

Alignment (``--align``) — two calibers that must not be mixed:
    bbox  形态相似度 / 比例口径: scale the candidate uniformly so its Z extent
          equals the reference's, move its XY bbox centre and Z-min onto the
          reference's (default).  Uniform scaling is invisible here.
    none  资产适配度 / 绝对尺寸口径: compare raw coordinates.  Use this when
          the question is "can this garment/rig really fit this body".

Limitations: silhouettes are opaque outlines (no self-occlusion), sampling is
Monte-Carlo with a fixed seed, and landmarks/ARAP are out of scope here.

Example:
    python tools/body_metrics.py workbench/body-gt/out/anny_neutral_anny_quads.obj \
        workbench/body-gt/out/anny_height.obj \
        --overlay-dir workbench/body-gt/out/overlays --json-out workbench/body-gt/out/height.json
"""
import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.geometry_math import TriangleBVH  # noqa: E402

# view name -> (horizontal axis, vertical axis, sign of horizontal, sign of vertical)
# Vertical is always +Z (up); top view uses -Y as "down the page".
VIEWS = {
    "front": (0, 2, 1.0, 1.0),   # looking along +Y: u = x, v = z
    "back": (0, 2, -1.0, 1.0),   # looking along -Y: u = -x, v = z
    "left": (1, 2, 1.0, 1.0),    # looking along +X: u = y, v = z
    "right": (1, 2, -1.0, 1.0),  # looking along -X: u = -y, v = z
    "top": (0, 1, 1.0, -1.0),    # looking down -Z: u = x, v = -y
}


def load_obj(path):
    """Read vertices and triangles from a Wavefront OBJ (polygons fan-triangulated)."""
    verts = []
    tris = []
    with open(path, "r", encoding="utf-8", errors="ignore") as fh:
        for line in fh:
            if line.startswith("v "):
                parts = line.split()
                verts.append((float(parts[1]), float(parts[2]), float(parts[3])))
            elif line.startswith("f "):
                idx = []
                for token in line.split()[1:]:
                    raw = token.split("/")[0]
                    if not raw:
                        continue
                    i = int(raw)
                    idx.append(i - 1 if i > 0 else len(verts) + i)
                for k in range(1, len(idx) - 1):
                    tris.append((idx[0], idx[k], idx[k + 1]))
    v = np.asarray(verts, dtype=np.float64).reshape(-1, 3)
    t = np.asarray(tris, dtype=np.int64).reshape(-1, 3)
    if len(v) == 0 or len(t) == 0:
        raise ValueError(f"{path}: no vertices/triangles")
    if t.min() < 0 or t.max() >= len(v):
        raise ValueError(f"{path}: face index out of range")
    return v, t


def transform_mesh(verts, tris, align, ref_verts):
    """Apply the alignment transform to a candidate mesh."""
    if align == "none":
        return verts.copy()
    if align != "bbox":
        raise ValueError(f"unknown align mode: {align}")
    ref_lo, ref_hi = ref_verts.min(axis=0), ref_verts.max(axis=0)
    lo, hi = verts.min(axis=0), verts.max(axis=0)
    ref_h = float(ref_hi[2] - ref_lo[2])
    h = float(hi[2] - lo[2])
    if h <= 0 or ref_h <= 0:
        raise ValueError("degenerate height, cannot align")
    s = ref_h / h
    ref_cx, ref_cy = (ref_lo[0] + ref_hi[0]) / 2.0, (ref_lo[1] + ref_hi[1]) / 2.0
    cx, cy = (lo[0] + hi[0]) / 2.0, (lo[1] + hi[1]) / 2.0
    out = verts.astype(np.float64).copy()
    out -= np.array([cx, cy, lo[2]])
    out *= s
    out += np.array([ref_cx, ref_cy, ref_lo[2]])
    return out


def sample_surface(verts, tris, n, rng):
    """Area-weighted uniform samples on the triangle surface."""
    a = verts[tris[:, 0]]
    b = verts[tris[:, 1]]
    c = verts[tris[:, 2]]
    areas = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
    total = float(areas.sum())
    if not math.isfinite(total) or total <= 0:
        raise ValueError("zero-area surface")
    pick = rng.choice(len(tris), size=int(n), p=areas / total)
    r1 = np.sqrt(rng.random(int(n)))
    r2 = rng.random(int(n))
    w0 = 1.0 - r1
    w1 = r1 * (1.0 - r2)
    w2 = r1 * r2
    return (a[pick] * w0[:, None] + b[pick] * w1[:, None] + c[pick] * w2[:, None])


def _bvh(tris_soup):
    return TriangleBVH([tuple(tuple(float(x) for x in p) for p in tri) for tri in tris_soup])


def _tris_soup(verts, tris):
    return verts[tris]


def _bounds_for_views(ref_verts, pad=0.05):
    """Shared 2D frame per view family, derived from the reference only."""
    lo, hi = ref_verts.min(axis=0), ref_verts.max(axis=0)
    out = {}
    for name, (ua, va, su, sv) in VIEWS.items():
        us = [su * lo[ua], su * hi[ua]]
        vs = [sv * lo[va], sv * hi[va]]
        u0, u1 = min(us), max(us)
        v0, v1 = min(vs), max(vs)
        du, dv = max(u1 - u0, 1e-9), max(v1 - v0, 1e-9)
        out[name] = (u0 - du * pad, u1 + du * pad, v0 - dv * pad, v1 + dv * pad)
    return out


def silhouette_mask(verts, tris, view, res, bounds):
    """Rasterise the orthographic silhouette; returns a bool mask (res, res)."""
    ua, va, su, sv = VIEWS[view]
    u0, u1, v0, v1 = bounds
    w = u1 - u0
    h = v1 - v0
    scale = min(res / w, res / h)
    img = Image.new("1", (res, res), 0)
    draw = ImageDraw.Draw(img)
    p = verts
    px = (su * p[:, ua] - u0) * scale + (res - w * scale) / 2.0
    # image row 0 is the top -> vertical coordinate is flipped
    py = res - ((sv * p[:, va] - v0) * scale + (res - h * scale) / 2.0)
    for tri in tris:
        draw.polygon([(px[tri[0]], py[tri[0]]), (px[tri[1]], py[tri[1]]),
                      (px[tri[2]], py[tri[2]])], fill=1, outline=1)
    return np.asarray(img, dtype=bool)


def _iou(a, b):
    inter = int(np.logical_and(a, b).sum())
    union = int(np.logical_or(a, b).sum())
    return 1.0 if union == 0 else inter / union


def _overlay(ref_mask, cand_mask, path, res):
    rgb = np.full((res, res, 3), 255, dtype=np.uint8)
    only_ref = ref_mask & ~cand_mask
    only_cand = cand_mask & ~ref_mask
    both = ref_mask & cand_mask
    rgb[only_ref] = (220, 70, 70)    # red = GT only (missing geometry)
    rgb[only_cand] = (70, 90, 220)   # blue = candidate only (extra geometry)
    rgb[both] = (60, 60, 60)         # dark = agreement
    Image.fromarray(rgb, "RGB").save(path)


def _band_stats(ref_pts, cand_pts, d_r2c, d_c2r, ref_verts, bands, nn):
    """Split both sampled point sets into equal Z slices of the reference height."""
    n = int(bands)
    z_lo = float(ref_verts[:, 2].min())
    z_hi = float(ref_verts[:, 2].max())
    edges = np.linspace(z_lo, z_hi, n + 1)

    def _idx(z):
        return np.clip(np.searchsorted(edges, z, side="right") - 1, 0, n - 1)

    rb = _idx(ref_pts[:, 2])
    cb = _idx(np.clip(cand_pts[:, 2], z_lo, z_hi))
    rows = []
    for i in range(n):
        mr = rb == i
        mc = cb == i
        row = {"band": i, "z_min": round(float(edges[i]), 6), "z_max": round(float(edges[i + 1]), 6),
               "z_norm_min": round(i / n, 4), "z_norm_max": round((i + 1) / n, 4),
               "ref_samples": int(mr.sum()), "cand_samples": int(mc.sum())}
        if mr.any():
            row["ref_to_candidate_mean_per_mille"] = round(float(d_r2c[mr].mean() * nn), 4)
            row["ref_to_candidate_p95_per_mille"] = round(
                float(np.percentile(d_r2c[mr], 95) * nn), 4)
        if mc.any():
            row["candidate_to_reference_mean_per_mille"] = round(float(d_c2r[mc].mean() * nn), 4)
            row["candidate_to_reference_max_per_mille"] = round(float(d_c2r[mc].max() * nn), 4)
        rows.append(row)
    return {"count": n, "space": "reference Z extent split into equal bands (aligned frame)",
            "rows": rows}


def compare(ref, cand, *, align="bbox", views=None, res=256, samples=3000, seed=0,
            overlay_dir=None, bands=5, bvh_cache=None):
    """Compare candidate mesh (verts, tris) against reference mesh.

    Returns a plain dict suitable for JSON.  ``overlay_dir`` writes one PNG per
    view: red = reference only, blue = candidate only, dark = overlap.
    ``bands`` > 0 adds ``z_bands`` (equal-Z-slice Chamfer); 0 disables it.
    """
    ref_verts, ref_tris = ref
    cand_raw_verts, cand_tris = cand
    views = list(views or VIEWS)
    cand_verts = transform_mesh(cand_raw_verts, cand_tris, align, ref_verts)

    ref_h = float(ref_verts[:, 2].max() - ref_verts[:, 2].min())
    bounds = _bounds_for_views(ref_verts)
    masks = {}
    sil = {}
    for name in views:
        rm = silhouette_mask(ref_verts, ref_tris, name, res, bounds[name])
        cm = silhouette_mask(cand_verts, cand_tris, name, res, bounds[name])
        masks[name] = (rm, cm)
        sil[name] = round(float(_iou(rm, cm)), 6)
    sil["mean"] = round(float(np.mean([sil[n] for n in views])), 6)

    rng = np.random.default_rng(seed)
    ref_pts = sample_surface(ref_verts, ref_tris, samples, rng)
    cand_pts = sample_surface(cand_verts, cand_tris, samples, rng)
    ref_soup = _tris_soup(ref_verts, ref_tris)
    cand_soup = _tris_soup(cand_verts, cand_tris)
    ref_bvh = _bvh(ref_soup)
    cand_bvh = _bvh(cand_soup)

    d_c2r = np.array([ref_bvh.nearest_point(tuple(p))[0] for p in cand_pts], dtype=np.float64)
    d_r2c = np.array([cand_bvh.nearest_point(tuple(p))[0] for p in ref_pts], dtype=np.float64)
    nn = 1000.0 / ref_h if ref_h > 0 else float("nan")

    def _stat(v):
        return {
            "mean": round(float(v.mean()), 6),
            "p95": round(float(np.percentile(v, 95)), 6),
            "max": round(float(v.max()), 6),
            "mean_per_mille": round(float(v.mean() * nn), 4),
            "p95_per_mille": round(float(np.percentile(v, 95) * nn), 4),
        }

    chamfer = {
        "candidate_to_reference": _stat(d_c2r),
        "reference_to_candidate": _stat(d_r2c),
        "symmetric_mean": round(float((d_c2r.mean() + d_r2c.mean()) / 2.0), 6),
        "symmetric_mean_per_mille": round(float((d_c2r.mean() + d_r2c.mean()) / 2.0 * nn), 4),
        "hausdorff": round(float(max(d_c2r.max(), d_r2c.max())), 6),
        "samples_per_side": int(samples),
        "seed": int(seed),
    }

    out = {
        "align": align,
        "reference": {"vertices": int(len(ref_verts)), "triangles": int(len(ref_tris)),
                      "height": round(ref_h, 6)},
        "candidate": {"vertices": int(len(cand_raw_verts)), "triangles": int(len(cand_tris))},
        "silhouette_res": int(res),
        "silhouette_iou": sil,
        "chamfer": chamfer,
    }
    if bands and int(bands) > 0:
        out["z_bands"] = _band_stats(ref_pts, cand_pts, d_r2c, d_c2r, ref_verts, bands, nn)
    if overlay_dir:
        od = Path(overlay_dir)
        od.mkdir(parents=True, exist_ok=True)
        for name in views:
            _overlay(masks[name][0], masks[name][1], od / f"silhouette-{name}.png", res)
        out["overlays"] = str(od)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("reference", type=Path)
    ap.add_argument("candidate", type=Path)
    ap.add_argument("--align", choices=("bbox", "none"), default="bbox")
    ap.add_argument("--res", type=int, default=256)
    ap.add_argument("--samples", type=int, default=3000)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--bands", type=int, default=5,
                    help="equal-Z-slice Chamfer bands (0 disables; default 5)")
    ap.add_argument("--overlay-dir", type=Path, default=None)
    ap.add_argument("--json-out", type=Path, default=None)
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)
    if args.bands < 0:
        ap.error("--bands must be >= 0")
    out = compare(load_obj(args.reference), load_obj(args.candidate), align=args.align,
                  res=args.res, samples=args.samples, seed=args.seed, bands=args.bands,
                  overlay_dir=args.overlay_dir)
    text = json.dumps(out, indent=2, ensure_ascii=False)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(text + "\n", encoding="utf-8")
    if not args.quiet:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())