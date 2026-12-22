"""Reference-based geometry metrics for generated meshes (no ground truth assumptions).

All functions take plain numpy vertex/face arrays so they work on Anny output,
marching-cubes output or Blender exports alike.
- silhouette_mask / iou: exact orthographic triangle rasterisation (skimage.draw.polygon)
- chamfer: symmetric surface-sample distance via cKDTree
- section_profile: per-height width/depth extents read off the silhouettes (mm)
"""
import numpy as np
import trimesh
from scipy.spatial import cKDTree
from skimage.draw import polygon as _polygon


def load_mesh(path):
    m = trimesh.load(str(path), process=False, force="mesh")
    return np.asarray(m.vertices, dtype=np.float64), np.asarray(m.faces, dtype=np.int64)


def _project(v, view):
    # front: look along +Y  -> (x, z); side: look along +X -> (y, z)
    if view == "front":
        return np.stack([v[:, 0], v[:, 2]], axis=1)
    if view == "side":
        return np.stack([v[:, 1], v[:, 2]], axis=1)
    raise ValueError(view)


def silhouette_mask(v, f, view, bounds, res):
    """bounds = (u_min, u_max, z_min, z_max) in metres; res in metres/pixel."""
    uv = _project(v, view)
    u0, u1, z0, z1 = bounds
    cols = int(round((u1 - u0) / res)) + 1
    rows = int(round((z1 - z0) / res)) + 1
    mask = np.zeros((rows, cols), dtype=bool)
    c = (uv[:, 0] - u0) / res
    r = (z1 - uv[:, 1]) / res  # row 0 = top
    tri_c = c[f]
    tri_r = r[f]
    for k in range(len(f)):
        rr, cc = _polygon(tri_r[k], tri_c[k], shape=(rows, cols))
        if len(rr):
            mask[rr, cc] = True
    return mask


def iou(a, b):
    inter = np.logical_and(a, b).sum()
    union = np.logical_or(a, b).sum()
    return float(inter) / float(union) if union else 0.0


def chamfer(v1, f1, v2, f2, n=60000, seed=0):
    """Symmetric Chamfer distance in millimetres (mean and p95 of each direction pooled)."""
    m1 = trimesh.Trimesh(v1, f1, process=False)
    m2 = trimesh.Trimesh(v2, f2, process=False)
    np.random.seed(seed)
    p1, _ = trimesh.sample.sample_surface(m1, n)
    p2, _ = trimesh.sample.sample_surface(m2, n)
    d12 = cKDTree(p2).query(p1)[0]
    d21 = cKDTree(p1).query(p2)[0]
    d = np.concatenate([d12, d21]) * 1000.0
    return {"chamfer_mean_mm": float(d.mean()), "chamfer_p95_mm": float(np.percentile(d, 95))}


def section_profile(mask, bounds, res, heights):
    """Row extents of a silhouette mask at given z heights: (width_u, centre_u) in metres."""
    u0, u1, z0, z1 = bounds
    out = {}
    for z in heights:
        r = int(round((z1 - z) / res))
        r = min(max(r, 0), mask.shape[0] - 1)
        row = np.where(mask[r])[0]
        if len(row) == 0:
            out[round(float(z), 4)] = (0.0, float("nan"))
        else:
            out[round(float(z), 4)] = ((row[-1] - row[0] + 1) * res, u0 + 0.5 * (row[0] + row[-1]) * res)
    return out


def compare(v_gen, f_gen, v_gt, f_gt, bounds, res=0.0015, heights=None):
    """All reference metrics of generated vs GT, one dict (JSON-serialisable)."""
    out = {}
    for view in ("front", "side"):
        mg = silhouette_mask(v_gen, f_gen, view, bounds, res)
        mr = silhouette_mask(v_gt, f_gt, view, bounds, res)
        out[f"iou_{view}"] = round(iou(mg, mr), 4)
        if heights:
            pg = section_profile(mg, bounds, res, heights)
            pr = section_profile(mr, bounds, res, heights)
            errs = [abs(pg[z][0] - pr[z][0]) for z in pg]
            out[f"width_mae_mm_{view}"] = round(float(np.mean(errs)) * 1000.0, 2)
            if view == "front":
                out["gt_widths_mm"] = {str(z): round(pr[z][0] * 1000, 1) for z in pr}
                out["gen_widths_mm"] = {str(z): round(pg[z][0] * 1000, 1) for z in pg}
    out.update({k: round(v, 3) for k, v in chamfer(v_gen, f_gen, v_gt, f_gt).items()})
    return out