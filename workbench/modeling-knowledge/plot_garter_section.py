# -*- coding: utf-8 -*-
"""Extract the real garter cross-section (Blender) and plot it (matplotlib).

  blender -b -P workbench/modeling-knowledge/plot_garter_section.py -- --stage extract
  python3 workbench/modeling-knowledge/plot_garter_section.py -- --stage plot
"""
import argparse, json, math, os, sys
OUT_DIR = "/home/user/motion-studio-sockboots/build/modeling-knowledge"


def extract():
    import bpy, numpy as np
    bpy.ops.wm.open_mainfile(filepath=os.path.join(OUT_DIR, "modeling-knowledge-assets.blend"))
    with bpy.data.libraries.load("/home/user/motion-studio-sockboots/build/round5/jk-girl-unified.blend", link=False) as (df, dt):
        dt.objects = ["Body"]
    for ob in dt.objects:
        bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.update()
    sec = json.load(open(os.path.join(OUT_DIR, "garter_section.json")))
    center = np.array(sec["section_center_uv_m"]); z0 = 0.660
    body = bpy.data.objects["Body"]
    mw = np.array(body.matrix_world)
    V = np.array([v.co[:] for v in body.data.vertices]); Vw = V @ mw[:3, :3].T + mw[:3, 3]
    # plane z=z0 intersections from body edges (dedup)
    pts = []
    for e in body.data.edges:
        a, b = Vw[e.vertices[0]], Vw[e.vertices[1]]
        if (a[2]-z0)*(b[2]-z0) <= 0 and abs(a[2]-b[2]) > 1e-9:
            t = (z0-a[2])/(b[2]-a[2]); p = a + t*(b-a)
            rel = p[:2]-center
            if np.linalg.norm(rel) < 0.0735:
                pts.append(rel)
    pts = np.array(pts)
    ang = np.arctan2(pts[:, 1], pts[:, 0]); order = np.argsort(ang); pts = pts[order]; ang = ang[order]
    rad = np.linalg.norm(pts, axis=1)
    # merge near-duplicate angles by 0.5 deg bins (max radius = outer skin)
    nb = 720; bins = ((ang + math.pi) / (2*math.pi) * nb).astype(int) % nb
    skin = []
    for b in range(nb):
        m = bins == b
        if m.any():
            th = (b + 0.5) / nb * 2*math.pi - math.pi
            skin.append([float(th), float(rad[m].max())])
    # garter band center row vertices
    band = bpy.data.objects["LeatherGarter_Band"]; mwb = np.array(band.matrix_world)
    BV = np.array([v.co[:] for v in band.data.vertices]); BVw = BV @ mwb[:3, :3].T + mwb[:3, 3]
    z_row = 0.660
    sel = np.abs(BVw[:, 2]-z_row) < 0.00015
    rel = BVw[sel][:, :2] - center
    ba = np.arctan2(rel[:, 1], rel[:, 0]); br = np.linalg.norm(rel, axis=1)
    nb2 = 72
    bb = ((ba + math.pi)/(2*math.pi)*nb2).astype(int) % nb2
    inner, outer = [], []
    for b in range(nb2):
        m = bb == b
        if m.any():
            th = (b + 0.5)/nb2*2*math.pi - math.pi
            inner.append([float(th), float(br[m].min())]); outer.append([float(th), float(br[m].max())])
    inner = np.array(inner); outer = np.array(outer)
    z0 = z_row
    # dense angular skin radius for gap estimate
    skin_ang = np.array([s[0] for s in skin]); skin_rad = np.array([s[1] for s in skin])
    sa = np.r_[skin_ang, skin_ang + 2*math.pi]; sr = np.r_[skin_rad, skin_rad]
    gaps = []
    for th, r in inner:
        t = th if th >= sa[0] else th + 2*math.pi
        r_skin = float(np.interp(t, sa, sr))
        gaps.append([float(th), float((r - r_skin)*1000.0)])
    inner = inner.tolist(); outer = outer.tolist()
    doc = {"garter_mid_height_m": z0, "center_uv_m": center.tolist(),
           "skin_contour": skin, "band_inner": inner, "band_outer": outer, "radial_gap_mm": gaps,
           "note": "Skin contour = Body plane z=0.660 intersection; band = LeatherGarter_Band center row; gap = radial difference (approx; exact surface min distance in assets_metrics.json)."}
    json.dump(doc, open(os.path.join(OUT_DIR, "garter_section_profile.json"), "w"), indent=1)
    print("MK_SECTION_EXTRACT_OK", len(skin), len(inner), len(outer))


def plot():
    import numpy as np, matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    doc = json.load(open(os.path.join(OUT_DIR, "garter_section_profile.json")))
    skin = np.array(doc["skin_contour"]); inn = np.array(doc["band_inner"]); out = np.array(doc["band_outer"]); gap = np.array(doc["radial_gap_mm"])
    fig, ax = plt.subplots(1, 2, figsize=(12.4, 5.8), gridspec_kw={"width_ratios": [1.15, 1]})
    a = ax[0]
    for arr, lab, col, lw in ((skin, "Body skin @ z=0.660 m", "#2f6f9f", 2.0), (inn, "Leather garter inner", "#b5651d", 2.0), (out, "Leather garter outer", "#7a3e10", 1.4)):
        xs = np.r_[arr[:, 1]*np.cos(arr[:, 0]), arr[0, 1]*np.cos(arr[0, 0])]
        ys = np.r_[arr[:, 1]*np.sin(arr[:, 0]), arr[0, 1]*np.sin(arr[0, 0])]
        a.plot(xs*1000, ys*1000, label=lab, color=col, lw=lw)
    th = np.linspace(0, 2*np.pi, 200); a.plot(75*np.cos(th), 75*np.sin(th), "--", color="#999", lw=1.2, label="Reference circle r=75 mm (table)")
    a.fill(inn[:, 1]*np.cos(inn[:, 0])*1000, inn[:, 1]*np.sin(inn[:, 0])*1000, color="#b5651d", alpha=0.12)
    a.set_aspect("equal"); a.set_xlabel("x from section centre (mm)"); a.set_ylabel("y from section centre (mm)")
    a.set_title("Measured real cross-section (not a circle)"); a.legend(fontsize=8, loc="upper right"); a.grid(alpha=0.25)
    b = ax[1]
    deg = np.degrees(gap[:, 0]); order = np.argsort(deg); g = gap[order]
    b.plot(deg[order], g[:, 1], color="#b5651d", lw=2)
    b.axhline(2.0, color="#2f6f9f", ls="--", lw=1.2, label="Nominal design gap 2.0 mm")
    b.fill_between(deg[order], 0, g[:, 1], color="#b5651d", alpha=0.12)
    b.set_xlabel("angle around leg (deg)"); b.set_ylabel("approx radial gap (mm)")
    b.set_title(f"Approx radial gap: min {g[:,1].min():.2f} / mean {g[:,1].mean():.2f} / max {g[:,1].max():.2f} mm\n(exact dense surface min = 2.09 mm; see assets_metrics.json)", fontsize=10)
    b.legend(fontsize=8); b.grid(alpha=0.25)
    fig.suptitle("L3 leather garter — real section geometry vs idealized circle", fontsize=13)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    p = os.path.join(OUT_DIR, "renders", "17_garter_section_profile.png"); fig.savefig(p, dpi=150)
    print("MK_SECTION_PLOT_OK", p, "gap range approx", g[:,1].min(), g[:,1].max())


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else sys.argv[1:]
    ap = argparse.ArgumentParser(); ap.add_argument("--stage", choices=["extract", "plot"], required=True); a = ap.parse_args(argv)
    if a.stage == "extract": extract()
    else: plot()
