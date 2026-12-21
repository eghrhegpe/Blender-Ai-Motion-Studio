"""Render comparable evidence figures for the three vessel proportions.

System Python (matplotlib):
  python3 courses/goblet_cavity/render_vessel_shots.py --outdir DIR \
      --labels "高脚花器,高脚杯,高脚果盘" dump1.json dump2.json dump3.json \
      [--crease base.json,crease05.json,crease10.json]
Outputs: 01-three-vessels.png, 02-sections-classification.png,
03-control-cages.png, 04-wall-metrics.png (and 05-crease-tradeoff.png).
"""
import argparse
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from mpl_toolkits.mplot3d.art3d import Line3DCollection, Poly3DCollection

OUTER = np.array([0.16, 0.47, 0.51])
INNER = np.array([0.62, 0.83, 0.80])
RIM = np.array([0.90, 0.72, 0.32])
PART_COLOR = {"outer": OUTER, "inner": INNER, "rim": RIM}
LIGHT = np.array([0.35, -0.55, 0.75])
LIGHT = LIGHT / np.linalg.norm(LIGHT)


def shade(verts, color, alpha=1.0):
    v = np.array(verts, float)
    n = np.cross(v[1] - v[0], v[2] - v[0])
    ln = np.linalg.norm(n)
    if ln > 1e-12:
        n = n / ln
    k = 0.48 + 0.52 * abs(float(n @ LIGHT))
    return (tuple(np.clip(color * k, 0, 1)), alpha)


def setup_3d(ax, title, bounds):
    zmax = 1.95
    ax.set_xlim(-0.82, 0.82)
    ax.set_ylim(-0.82, 0.82)
    ax.set_zlim(0, zmax)
    ax.set_box_aspect((1.64, 1.64, zmax))
    ax.view_init(elev=16, azim=-62)
    ax.set_axis_off()
    ax.set_title(title, fontsize=12, pad=2)


def plot_vessels(dumps, labels, out):
    fig = plt.figure(figsize=(13.5, 9.2), dpi=140)
    for i, (d, label) in enumerate(zip(dumps, labels), 1):
        ax = fig.add_subplot(2, 2, i, projection="3d")
        polys, colors = [], []
        for f in d["faces"]:
            polys.append(f["v"])
            colors.append(shade(f["v"], OUTER, 1.0)[0])
        pc = Poly3DCollection(polys, facecolors=colors, edgecolors="none", linewidths=0)
        ax.add_collection3d(pc)
        setup_3d(ax, f"{label}   H={d['bounds']['z_max']:.2f} m", d["bounds"])
    ax = fig.add_subplot(2, 2, 4)
    ax.axis("off")
    txt = (
        "同一骨架 · 三种器型\n\n"
        "高脚花器  44 步  H=1.884 m  控制环 15\n"
        "高脚杯    44 步  H=1.886 m  控制环 15\n"
        "高脚果盘  44 步  H=1.138 m  控制环 15\n\n"
        "同视角（方位 −62°，俯角 16°）、同世界尺度坐标。\n"
        "三份模型由同一套命令骨架只改环线高度/半径与杯腔参数得到；\n"
        "图中为求值后网格面，不是手绘轮廓。"
    )
    ax.text(0.02, 0.55, txt, fontsize=12, va="top", linespacing=1.8)
    fig.tight_layout()
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)


def section_segments(d, angle):
    ca, sa = math.cos(angle), math.sin(angle)
    segs = {"outer": [], "inner": [], "rim": []}
    for f in d["faces"]:
        vs = []
        for x, y, z in f["v"]:
            xr = x * ca - y * sa
            yr = x * sa + y * ca
            vs.append((xr, yr, z))
        pts = []
        n = len(vs)
        for k in range(n):
            a, b = vs[k], vs[(k + 1) % n]
            ya, yb = a[1], b[1]
            if abs(ya) < 1e-7 and abs(yb) < 1e-7:
                pts.extend([(a[0], a[2]), (b[0], b[2])])
            elif (ya < 0) != (yb < 0):
                t = -ya / (yb - ya)
                pts.append((a[0] + t * (b[0] - a[0]), a[2] + t * (b[2] - a[2])))
            elif abs(ya) < 1e-7:
                pts.append((a[0], a[2]))
            elif abs(yb) < 1e-7:
                pts.append((b[0], b[2]))
        if len(pts) >= 2:
            pts = sorted(set((round(p[0], 6), round(p[1], 6)) for p in pts))
            for k in range(0, len(pts) - 1, 2):
                segs[f["part"]].append((pts[k], pts[k + 1]))
    return segs


def plot_sections(dumps, labels, out):
    fig, axes = plt.subplots(1, 3, figsize=(14, 6.2), dpi=140)
    for ax, d, label in zip(axes, dumps, labels):
        tm = d["wall"]["true_min"]
        ix, iy, iz = tm["inner_point"]
        angle = -math.atan2(iy, ix) + 0.37 * (2 * math.pi / 32)
        segs = section_segments(d, angle)
        for part, color, lw in (("outer", OUTER, 1.4), ("inner", INNER, 1.4), ("rim", RIM, 1.8)):
            for (x1, z1), (x2, z2) in segs[part]:
                ax.plot([x1, x2], [z1, z2], color=color, lw=lw, solid_capstyle="round")
        pi = (math.hypot(ix, iy), iz)
        ox, oy, oz = tm["outer_point"]
        po = (math.hypot(ox, oy), oz)
        ax.plot([pi[0], po[0]], [pi[1], po[1]], color="#c0392b", lw=2.2)
        ax.scatter([pi[0], po[0]], [pi[1], po[1]], s=22, color="#c0392b", zorder=5)
        ax.set_title(f"{label}\n真实最小壁厚 {tm['distance']*1000:.2f} mm（红点处）", fontsize=11)
        ax.set_aspect("equal")
        ax.set_xlim(-0.78, 0.78)
        ax.set_ylim(0, 1.98)
        ax.grid(alpha=0.2)
        ax.set_xlabel("径向 x / m")
        ax.set_ylabel("高度 z / m")
    axes[0].text(-0.74, 1.955, "蓝=外表面  绿=杯腔面  黄=口沿带", fontsize=8.5, color="#333")
    fig.suptitle("实测剖面与杯腔分类（过最薄点的竖直剖面；连接点为真实最小壁厚）", fontsize=13)
    fig.tight_layout()
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)


def plot_cages(dumps, labels, out):
    fig = plt.figure(figsize=(14, 6.2), dpi=140)
    for i, (d, label) in enumerate(zip(dumps, labels), 1):
        ax = fig.add_subplot(1, 3, i, projection="3d")
        v = np.array(d["cage_vertices"], float)
        segs = [[v[a], v[b]] for a, b in d["cage_edges"]]
        ax.add_collection3d(Line3DCollection(segs, colors="#8a8f98", linewidths=0.45, alpha=0.55))
        loops = d["control_loops"]["loops"]
        colors = plt.cm.viridis(np.linspace(0.1, 0.9, len(loops)))
        # Highlight every semantic loop ordered along the cage adjacency path.
        order = d["control_loops"]["order"]
        for pos, lid in enumerate(order[:10]):
            lp = loops[lid]
            pts = [p for p in v if abs(p[2] - lp["z"]) < 0.002 and
                   abs(math.hypot(p[0], p[1]) - lp["r_mean"]) < 0.003]
            if not pts:
                continue
            cen = np.mean(pts, axis=0)
            pts = sorted(pts, key=lambda p: math.atan2(p[1] - cen[1], p[0] - cen[0]))
            ring = pts + [pts[0]]
            ax.plot([p[0] for p in ring], [p[1] for p in ring], [p[2] for p in ring],
                    color=colors[pos], lw=2.0)
        setup_3d(ax, f"{label}\n{len(loops)} 个拓扑闭环 · 路径顺序 {d['control_loops']['graph_is_path']}",
                 d["bounds"])
    fig.suptitle("控制笼真实拓扑环线（高亮前 10 个语义环，按邻接路径着色）", fontsize=13)
    fig.tight_layout()
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)


def plot_metrics(dumps, labels, out):
    metrics = {
        "面中心采样": [d["wall"]["face_center_nearest"]["distance"] * 1000 for d in dumps],
        "法向射线最小": [d["wall"]["normal_ray"]["min_m"] * 1000 for d in dumps],
        "真实最小壁厚": [d["wall"]["true_min"]["distance"] * 1000 for d in dumps],
    }
    volumes = [d["cavity"]["liters"] for d in dumps]
    x = np.arange(len(labels))
    w = 0.25
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.5, 4.6), dpi=140)
    for k, (name, vals) in enumerate(metrics.items()):
        bars = ax1.bar(x + (k - 1) * w, vals, w, label=name)
        for b, val in zip(bars, vals):
            ax1.text(b.get_x() + b.get_width() / 2, val + 0.3, f"{val:.1f}", ha="center", fontsize=8)
    ax1.set_xticks(x, labels)
    ax1.set_ylabel("mm")
    ax1.set_title("三种壁厚口径必须分开看")
    ax1.legend(fontsize=8)
    ax1.grid(axis="y", alpha=0.25)
    bars = ax2.bar(labels, volumes, color="#2f7f86")
    for b, val in zip(bars, volumes):
        ax2.text(b.get_x() + b.get_width() / 2, val + 8, f"{val:.1f} L", ha="center", fontsize=9)
    ax2.set_ylabel("L")
    ax2.set_title("杯腔容积（带口沿封盖的网格体积，96×96 射线交叉校验）")
    ax2.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)


def plot_crease(paths, out):
    probes = [json.loads(Path(p).read_text(encoding="utf-8")) for p in paths]
    labels = ["CREASE 0（正式 V1）", "CREASE 0.5", "CREASE 1.0"]
    true = [p["wall"]["true_min"]["distance"] * 1000 for p in probes]
    fc = [p["wall"]["face_center_nearest"]["distance"] * 1000 for p in probes]
    vol = [p["cavity"]["liters"] for p in probes]
    height = [p["bounds"]["z_max"] for p in probes]
    x = np.arange(3)
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.2), dpi=140)
    for ax, vals, title, unit in (
            (axes[0], true, "真实最小壁厚", "mm"),
            (axes[1], fc, "口沿面中心采样距离", "mm"),
            (axes[2], vol, "杯腔体积", "L")):
        bars = ax.bar(x, vals, color=["#2f7f86", "#d68910", "#c0392b"])
        for b, val in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, val + max(vals) * 0.02, f"{val:.1f}", ha="center", fontsize=9)
        ax.set_xticks(x, ["0", "0.5", "1.0"])
        ax.set_title(title + f"（{unit}）")
        ax.set_xlabel("CREASE 值")
        ax.grid(axis="y", alpha=0.25)
    fig.suptitle("口沿折痕实验复核：表面采样看似变厚，真实最小壁厚反而在 z≈1.42 处塌陷", fontsize=12)
    fig.tight_layout()
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--labels", required=True)
    ap.add_argument("--crease", default="")
    ap.add_argument("dumps", nargs="+")
    args = ap.parse_args()
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    labels = args.labels.split(",")
    dumps = [json.loads(Path(p).read_text(encoding="utf-8")) for p in args.dumps]
    assert len(labels) == len(dumps)
    plot_vessels(dumps, labels, outdir / "01-three-vessels.png")
    plot_sections(dumps, labels, outdir / "02-sections-classification.png")
    plot_cages(dumps, labels, outdir / "03-control-cages.png")
    plot_metrics(dumps, labels, outdir / "04-wall-metrics.png")
    if args.crease:
        plot_crease(args.crease.split(","), outdir / "05-crease-tradeoff.png")
    print("rendered", outdir)


if __name__ == "__main__":
    main()