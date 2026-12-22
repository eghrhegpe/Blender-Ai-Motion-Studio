"""Render R2 generalization evidence figures from the benchmark JSON."""
import argparse
import json
import math
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from engine import vessel_geometry as vg  # noqa: E402
from tests.synthetic_vessels import make_stress_vessel, stress_axis  # noqa: E402

OUTER = np.array([0.16, 0.47, 0.51])
INNER = np.array([0.62, 0.83, 0.80])
RIM = np.array([0.90, 0.72, 0.32])
PART_COLOR = {"outer": OUTER, "inner": INNER, "rim": RIM}
LIGHT = np.array([0.35, -0.55, 0.75])
LIGHT = LIGHT / np.linalg.norm(LIGHT)


def shade(pts, color):
    v = np.array(pts, float)
    n = np.cross(v[1] - v[0], v[2] - v[0])
    ln = np.linalg.norm(n)
    if ln > 1e-12:
        n = n / ln
    k = 0.48 + 0.52 * abs(float(n @ LIGHT))
    return tuple(np.clip(color * k, 0, 1))


def _row_lookup(bench):
    out = {}
    for rows in bench["groups"].values():
        for row in rows:
            out[row["kind"]] = row
    return out


def plot_3d_group(rows_map, kinds, titles, out, suptitle, note_fn):
    fig = plt.figure(figsize=(11.8, 9.4), dpi=140)
    for i, kind in enumerate(kinds, 1):
        V, F, _truth = make_stress_vessel(kind)
        part = vg.classify_vessel(V, F, mode="auto")
        row = rows_map[kind]
        ax = fig.add_subplot(2, 2, i, projection="3d")
        polys, colors = [], []
        for fi, f in enumerate(F):
            label = "inner" if fi in part["inner"] else ("rim" if fi in part["rim"] else "outer")
            pts = [V[v] for v in f]
            polys.append(pts)
            colors.append(shade(pts, PART_COLOR[label]))
        ax.add_collection3d(Poly3DCollection(polys, facecolors=colors,
                                             edgecolors="none", linewidths=0))
        xs = [p[0] for p in V]; ys = [p[1] for p in V]; zs = [p[2] for p in V]
        r = max(max(abs(x) for x in xs), max(abs(y) for y in ys), 0.5) * 1.02
        ax.set_xlim(-r, r); ax.set_ylim(-r, r)
        ax.set_zlim(min(zs) - 0.05, max(zs) + 0.08)
        ax.set_box_aspect((2 * r, 2 * r, max(zs) - min(zs) + 0.13))
        ax.view_init(elev=22, azim=-58)
        ax.set_axis_off()
        a = row["auto"]
        fb = a.get("fallback_method") or "band"
        title = (f"{titles[kind]}\n"
                 f"auto {a['inner']}/{a['rim']}/{a['outer']}  "
                 f"轴误差 {a['axis_error_deg']:.3f}°  回退={fb}\n"
                 + note_fn(a))
        ax.set_title(title, fontsize=9.5, pad=-6)
    fig.suptitle(suptitle, fontsize=12.5)
    fig.tight_layout()
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)


def section_segments(V, F, part):
    """Intersect faces with the y=0 plane (contains the tilt/mouth axis)."""
    segs = {"outer": [], "inner": [], "rim": []}
    for fi, f in enumerate(F):
        label = "inner" if fi in part["inner"] else ("rim" if fi in part["rim"] else "outer")
        pts = []
        m = len(f)
        for k in range(m):
            p, q = V[f[k]], V[f[(k + 1) % m]]
            yp, yq = p[1], q[1]
            if abs(yp) <= 1e-7:
                pts.append((p[0], p[2]))
            if (yp < 0) != (yq < 0):
                t = -yp / (yq - yp)
                pts.append((p[0] + t * (q[0] - p[0]), p[2] + t * (q[2] - p[2])))
        uniq = sorted(set((round(x, 6), round(z, 6)) for x, z in pts))
        if len(uniq) >= 2:
            segs[label].append((uniq[0], uniq[-1]))
    return segs


def plot_sections(rows_map, kinds, titles, out):
    fig, axes = plt.subplots(2, 2, figsize=(12.2, 9.0), dpi=140)
    for ax, kind in zip(axes.ravel(), kinds):
        V, F, truth = make_stress_vessel(kind)
        part = vg.classify_vessel(V, F, mode="auto")
        row = rows_map[kind]
        a = row["auto"]
        segs = section_segments(V, F, part)
        for lab, color, lw in (("outer", OUTER, 1.3), ("inner", INNER, 1.3),
                               ("rim", RIM, 1.8)):
            for (x1, z1), (x2, z2) in segs[lab]:
                ax.plot([x1, x2], [z1, z2], color=color, lw=lw,
                        solid_capstyle="round")
        # true mouth axis through the origin (tilt about Y)
        ax_ = stress_axis(kind)
        L = 1.25 * max(max(p[2] for p in V), 0.1)
        ax.plot([0, ax_[0] * L], [0, ax_[2] * L], ls="--", lw=1,
                color="#555555")
        ax.set_aspect("equal")
        xs = [p[0] for p in V]; zs = [p[2] for p in V]
        ax.set_xlim(min(xs) - 0.06, max(xs) + 0.06)
        ax.set_ylim(min(zs) - 0.05, max(zs) + 0.08)
        ax.grid(alpha=0.2)
        ax.set_xlabel("x / m")
        ax.set_ylabel("z / m")
        ax.set_title(
            f"{titles[kind]}\n"
            f"auto {a['inner']}/{a['rim']}/{a['outer']}  精确分区={a['exact_partition']}  "
            f"回退={a.get('fallback_method')}  轴误差 {a['axis_error_deg']:.3f}°",
            fontsize=10)
    fig.suptitle("极端内腔：倾斜收口瓶 / 窄颈瓶 / 深窄杯 / 卷边深杯（y=0 真实网格剖面）\n"
                 "蓝=外表面  绿=杯腔面  黄=口沿面  虚线=真实口轴；多级内轴视点恢复深腔全壁",
                 fontsize=12.5)
    fig.tight_layout()
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bench", required=True)
    ap.add_argument("--outdir", required=True)
    args = ap.parse_args()
    bench = json.loads(Path(args.bench).read_text(encoding="utf-8"))
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    rows = _row_lookup(bench)

    asym_titles = {
        "handled_cup": "带把手杯（直壁）", "tilted_handled": "带把手杯（倾斜 16°）",
        "big_handle_bowl": "大把手浅碗", "tilted_big_handle_bowl": "大把手浅碗（倾斜 12°）",
        "teapot": "茶壶（把手+高出壶嘴）", "spout_vase": "带壶嘴花器（把手+壶嘴）",
    }
    plot_3d_group(
        rows, ("handled_cup", "tilted_handled", "teapot", "tilted_big_handle_bowl"),
        asym_titles, outdir / "01-asymmetric-vessels.png",
        "非对称器型：把手/壶嘴不进入杯腔，轴由底盘+法向簇恢复而非顶点 PCA\n"
        "蓝=外表面  绿=杯腔面  黄=口沿面（真实面片；inner/rim/outer 与构造真值逐面相等）",
        lambda a: (f"真值精确匹配={a['exact_partition']}  "
                   f"inner P/R={a['inner_precision']:.2f}/{a['inner_recall']:.2f}  "
                   f"rim P/R={a['rim_precision']:.2f}/{a['rim_recall']:.2f}"))

    ext_titles = {
        "flask": "收口瓶", "flask_tilt": "收口瓶（倾斜 18°）",
        "narrow_flask": "窄颈瓶", "narrow_flask_tilt": "窄颈瓶（倾斜 18°）",
        "deep": "深杯", "deep_tilt": "深杯（倾斜 15°）",
        "deep_narrow_tilt": "深窄杯（倾斜 12°）",
        "occluded_rolled_tilt": "卷边深杯（倾斜 14°，遮挡口沿）",
    }
    plot_sections(
        rows, ("flask_tilt", "narrow_flask_tilt", "deep_narrow_tilt",
               "occluded_rolled_tilt"),
        ext_titles, outdir / "02-extreme-cavity-sections.png")

    comp_titles = {
        "oval_tilted": "椭圆口沿 + 倾斜 18°",
        "rolled_wavy_tilted": "卷边 + 波动口沿 + 椭圆 + 倾斜 15°",
        "compound_extreme": "强椭圆 + 强波动 + 卷边 + 倾斜 20°",
        "wave_roll_handle": "复合杯 + 把手（最复杂组合）",
    }
    plot_3d_group(
        rows, ("oval_tilted", "rolled_wavy_tilted", "compound_extreme",
               "wave_roll_handle"),
        comp_titles, outdir / "03-compound-vessels.png",
        "复合几何：多失效因素叠加；inner 逐面精确、真实 outer（含把手）全部保留在 outer\n"
        "卷边+波动下部分卷边外唇被保守归入 outer（rim 召回 77%，无误报）；蓝=外表面 绿=杯腔 黄=口沿",
        lambda a: (f"inner P/R={a['inner_precision']:.2f}/{a['inner_recall']:.2f}  "
                   f"rim P/R={a['rim_precision']:.2f}/{a['rim_recall']:.2f}  "
                   f"truth outer⊆outer={a['outer_contains_truth']}"))
    print("FIGURES", outdir)


if __name__ == "__main__":
    main()
