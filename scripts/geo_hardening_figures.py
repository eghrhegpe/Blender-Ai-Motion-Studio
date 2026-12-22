"""Render C-path evidence figures from the benchmark and real mesh dumps.

    python3 scripts/geo_hardening_figures.py --outdir DIR --bench bench.json \
        --shots-fill fill-shots.json --shots-cavity cavity-shots.json \
        --probe-fill fill-probe.json --probe-cavity cavity-probe.json \
        --bench-fill fill-bench.json --bench-cavity cavity-bench.json

Outputs:
  01-rim-generalization.png     synthetic straight/tilted/rolled/wavy partitions
  02-volume-convergence.png     fixed grids vs adaptive sampling
  03-fill-vs-cavity.png         same-ruler sections + wall/volume comparison
"""
import argparse
import json
import math
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tests.synthetic_vessels import make_cup  # noqa: E402
from engine import vessel_geometry as vg  # noqa: E402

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


def plot_rim(bench, out):
    by_kind = {r["kind"]: r for r in bench["synthetic"]}
    fig = plt.figure(figsize=(11.5, 9.2), dpi=140)
    titles = {
        "straight": "直壁杯",
        "tilted": "倾斜 18° 杯",
        "rolled": "卷边杯",
        "wavy": "椭圆+波动口沿",
    }
    for i, kind in enumerate(("straight", "tilted", "rolled", "wavy"), 1):
        row = by_kind[kind]
        V, F = make_cup(kind)
        part = vg.classify_vessel(V, F, mode="auto")
        ax = fig.add_subplot(2, 2, i, projection="3d")
        polys, colors = [], []
        for fi, f in enumerate(F):
            label = "inner" if fi in part["inner"] else ("rim" if fi in part["rim"] else "outer")
            pts = [V[v] for v in f]
            polys.append(pts)
            colors.append(shade(pts, PART_COLOR[label], 1.0)[0])
        ax.add_collection3d(Poly3DCollection(polys, facecolors=colors,
                                             edgecolors="none", linewidths=0))
        ax.set_xlim(-0.75, 0.75); ax.set_ylim(-0.75, 0.75); ax.set_zlim(-0.1, 1.45)
        ax.set_box_aspect((1.5, 1.5, 1.55))
        ax.view_init(elev=22, azim=-58)
        ax.set_axis_off()
        p = row["partitions"]
        b, a = p["band"], p["auto"]
        fb = "回退→可见性" if a.get("fallback_from") else "band 直接通过"
        promoted = part.get("rim_promoted") or 0
        title = (f"{titles[kind]}\n"
                 f"band {b['inner']}/{b['rim']}/{b['outer']} 环{b['loops']}  "
                 f"auto {a['inner']}/{a['rim']}/{a['outer']} 环{a['loops']} ({fb}"
                 + (f", rim+{promoted}" if promoted else "") + ")")
        ax.set_title(title, fontsize=10, pad=-6)
    fig.suptitle("阈值无关口沿分类：band 在倾斜/波动口沿漏掉外表面 → auto 可见性回退恢复\n"
                 "蓝=外表面  绿=杯腔面  黄=口沿面（真实求值面片，非示意轮廓）", fontsize=13)
    fig.tight_layout()
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)


def plot_convergence(bench, real, out):
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.2), dpi=140)
    ax = axes[0]
    colors = {"straight": "#2f7f86", "tilted": "#8e44ad",
              "rolled": "#d68910", "wavy": "#c0392b"}
    for row in bench["synthetic"]:
        kind = row["kind"]
        mr = row["cavity"]["multi_resolution"]
        xs = [q["grid"] ** 2 for q in mr]
        ys = [max(q["relative_diff"], 1e-7) for q in mr]
        ax.plot(xs, ys, "-o", ms=4, color=colors[kind], label=f"{kind} 固定网格")
        ad = row["adaptive"]["default"]
        ax.scatter([ad["samples"]], [max(ad["rel_diff"], 1e-7)], marker="*", s=150,
                   color=colors[kind], edgecolor="black", zorder=5)
    ax.plot([], [], "*", color="black", label="自适应默认（base16/depth3）")
    ax.set_xscale("log"); ax.set_yscale("log")
    ax.set_xlabel("XY 射线采样数（固定网格 n×n / 自适应实际采样）")
    ax.set_ylabel("相对网格体积误差")
    ax.set_title("合成杯腔：固定网格 vs 自适应采样")
    ax.grid(True, which="both", alpha=0.25)
    ax.legend(fontsize=7, ncol=2)

    ax = axes[1]
    labels, fixed96, adaptive, adaptive_samples = [], [], [], []
    for key, name in (("real_fill", "正式 FILL 花器"), ("real_cavity", "cavity 高脚花器")):
        if key not in real:
            continue
        r = real[key]
        labels.append(name)
        q96 = next((q for q in r["cavity"]["multi_resolution"] if q["grid"] == 96), None)
        fixed96.append(q96["relative_diff"] if q96 else 0)
        ad = r["adaptive"]["default"]
        adaptive.append(ad["rel_diff"])
        adaptive_samples.append(ad["samples"])
    x = np.arange(len(labels)); w = 0.34
    b1 = ax.bar(x - w / 2, [v * 100 for v in fixed96], w, label="固定 96×96", color="#2f7f86")
    b2 = ax.bar(x + w / 2, [v * 100 for v in adaptive], w, label="自适应默认", color="#d68910")
    for bars in (b1, b2):
        for b in bars:
            ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.005,
                    f"{b.get_height():.3f}%", ha="center", fontsize=8)
    ax.set_xticks(x, [f"{l}\n自适应采样 {n}" for l, n in zip(labels, adaptive_samples)])
    ax.set_ylabel("相对网格体积误差 (%)")
    top = max([v * 100 for v in fixed96] + [v * 100 for v in adaptive] + [0.01])
    ax.set_ylim(0, top * 1.28)
    ax.set_title("真实器型：默认 96×96 仍是主标准，自适应仅作可选复核")
    ax.grid(axis="y", alpha=0.25)
    ax.legend(fontsize=8)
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


def plot_fill_vs_cavity(shots_fill, shots_cavity, probe_fill, probe_cavity, out):
    dumps = [json.loads(Path(p).read_text(encoding="utf-8")) for p in (shots_fill, shots_cavity)]
    probes = [json.loads(Path(p).read_text(encoding="utf-8")) for p in (probe_fill, probe_cavity)]
    labels = ["正式 FILL 花器（35 步）", "cavity 高脚花器（44 步）"]
    fig, axes = plt.subplots(2, 2, figsize=(13.5, 8.8), dpi=140,
                             gridspec_kw={"height_ratios": [2.2, 1.0]})
    for col, (d, pr, label) in enumerate(zip(dumps, probes, labels)):
        ax = axes[0][col]
        tm = pr["wall"]["true_min"]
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
        ax.set_title(f"{label}\n真实最小壁厚 {tm['distance']*1000:.2f} mm（{tm['kind']}）", fontsize=11)
        ax.set_aspect("equal")
        ax.set_xlim(-0.78, 0.78)
        ax.set_ylim(0, 1.98)
        ax.grid(alpha=0.2)
        ax.set_xlabel("径向 x / m")
        ax.set_ylabel("高度 z / m")
    axes[0][0].text(-0.74, 1.88, "蓝=外表面  绿=杯腔面  黄=口沿", fontsize=8.5, color="#333")

    # bottom row: grouped metrics and volumes
    ax = axes[1][0]
    keys = [("face_center_nearest", "面中心"), ("normal_ray", "法向射线")]
    x = np.arange(3); w = 0.34
    fill_vals = [probes[0]["wall"]["face_center_nearest"]["distance"] * 1000,
                 probes[0]["wall"]["normal_ray"]["min_m"] * 1000,
                 probes[0]["wall"]["true_min"]["distance"] * 1000]
    cav_vals = [probes[1]["wall"]["face_center_nearest"]["distance"] * 1000,
                probes[1]["wall"]["normal_ray"]["min_m"] * 1000,
                probes[1]["wall"]["true_min"]["distance"] * 1000]
    b1 = ax.bar(x - w / 2, fill_vals, w, label="正式 FILL", color="#2f7f86")
    b2 = ax.bar(x + w / 2, cav_vals, w, label="cavity", color="#d68910")
    for bars in (b1, b2):
        for b in bars:
            ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.25,
                    f"{b.get_height():.2f}", ha="center", fontsize=8)
    ax.set_xticks(x, ["面中心采样", "法向射线最小", "真实最小 tri-tri"])
    ax.set_ylabel("mm")
    ax.axhline(8, color="#c0392b", ls="--", lw=1, label="8 mm 契约下限")
    ax.set_title("同口径壁厚（mm）")
    ax.grid(axis="y", alpha=0.25)
    ax.legend(fontsize=7)

    ax = axes[1][1]
    vols = [probes[0]["cavity"]["liters"], probes[1]["cavity"]["liters"]]
    bars = ax.bar(["正式 FILL", "cavity"], vols, color=["#2f7f86", "#d68910"])
    for b, v in zip(bars, vols):
        ax.text(b.get_x() + b.get_width() / 2, v + 10, f"{v:.2f} L", ha="center", fontsize=9)
    ax.set_ylabel("L")
    ax.set_title("杯腔体积（封盖网格；96×96 射线交叉校验）")
    ax.grid(axis="y", alpha=0.25)
    fig.suptitle("正式 FILL 与 cavity：同一把 engine.vessel_geometry 尺子", fontsize=13)
    fig.tight_layout()
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--bench", required=True)
    ap.add_argument("--shots-fill", default="")
    ap.add_argument("--shots-cavity", default="")
    ap.add_argument("--probe-fill", default="")
    ap.add_argument("--probe-cavity", default="")
    args = ap.parse_args()
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    bench = json.loads(Path(args.bench).read_text(encoding="utf-8"))
    plot_rim(bench, outdir / "01-rim-generalization.png")
    real = {k: bench[k] for k in ("real_fill", "real_cavity") if k in bench}
    plot_convergence(bench, real, outdir / "02-volume-convergence.png")
    if all((args.shots_fill, args.shots_cavity, args.probe_fill, args.probe_cavity)):
        plot_fill_vs_cavity(args.shots_fill, args.shots_cavity,
                            args.probe_fill, args.probe_cavity,
                            outdir / "03-fill-vs-cavity.png")
    print("FIGURES", outdir)


if __name__ == "__main__":
    main()
