"""X2: artist-method boot authoring probe — structured zones, not sock inflation.

Research question: how do character artists actually build a boot, and what is the smallest
AI-understandable operation set that reproduces it? Zones (from shoemaking anatomy / Blender
box-modeling tutorials):
  last (foot shell: toe allowance + toe spring + measured widths)  -> upper (vamp/toe cap/heel counter panels)
  outsole + heel block                                              -> sole assembly
  welt rim sweep                                                    -> seam between upper and sole
  shaft loft (calf clearance, p=2.2 ellipse)                        -> boot leg
  collar torus sweep                                                -> padded top rim
  Subdivision Surface + Bevel                                       -> stylised smooth finish
All dimensions are driven by landmarks measured from the E6 right foot (rest pose, see report json).

Run: blender -b -t 4 --factory-startup --python-exit-code 1 -P workbench/body-gt/x2_artist_boot.py -- \
        --out workbench/body-gt/out/e6/x2 [--render] [--samples 20] [--res 700]
"""
import argparse
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector


def smooth_profile(ctrl, n):
    """ctrl: [(t, value)] -> dense smoothed samples at n stations in [0,1] (piecewise linear + 2 box blurs)."""
    c = np.asarray(ctrl, dtype=float)
    ts = np.linspace(0.0, 1.0, n)
    v = np.interp(ts, c[:, 0], c[:, 1])
    k = np.array([1, 4, 6, 4, 1], dtype=float); k /= k.sum()
    for _ in range(3):
        v = np.convolve(np.pad(v, 2, mode="edge"), k, mode="valid")
    return ts, v


def ring_superellipse(cx, cy, w, zbot, ztop, p_top, p_bot, n):
    """Closed loft ring in the X-Z plane at depth y=cy. Superellipse: flat bottom (p_bot), rounded-box top (p_top)."""
    a = np.linspace(0, 2 * math.pi, n, endpoint=False)
    ca, sa = np.cos(a), np.sin(a)
    p = np.where(sa >= 0, p_top, p_bot)
    x = cx + w * np.sign(ca) * np.abs(ca) ** (2.0 / p)
    zc = 0.5 * (zbot + ztop); hz = 0.5 * (ztop - zbot)
    z = zc + hz * np.sign(sa) * np.abs(sa) ** (2.0 / p)
    return np.stack([x, np.full(n, cy), z], axis=1)


def loft(rings, pole_start=None, pole_end=None, cap_ngon=False):
    """rings: list of (n,3) -> V, F (quads + fan tris or ngon caps)."""
    n = len(rings[0]); V = []; F = []
    for r in rings:
        V.extend([tuple(map(float, p)) for p in r])
    for i in range(len(rings) - 1):
        a = i * n; b = (i + 1) * n
        for j in range(n):
            j2 = (j + 1) % n
            F.append((a + j, a + j2, b + j2, b + j))
    if pole_start is not None:
        pi = len(V); V.append(tuple(map(float, pole_start)))
        for j in range(n): F.append((pi, (j + 1) % n, j))            # winding: outward at heel (+y) side
    elif cap_ngon:
        F.append(tuple(range(n - 1, -1, -1)))
    if pole_end is not None:
        pi = len(V); V.append(tuple(map(float, pole_end)))
        base = (len(rings) - 1) * n
        for j in range(n): F.append((pi, base + j, base + (j + 1) % n))
    elif cap_ngon:
        base = (len(rings) - 1) * n
        F.append(tuple(base + j for j in range(n)))
    return V, F


def torus_along_ellipse(cx, cy, z0, rx, ry, tube_r, seg=40, tube_n=10):
    V = []; F = []
    for i in range(seg):
        th = 2 * math.pi * i / seg
        c = np.array([cx + rx * math.cos(th), cy + ry * math.sin(th), z0])
        # local frame: radial outward (ellipse normal approx) and up
        out = np.array([math.cos(th) / rx, math.sin(th) / ry, 0.0]); out /= np.linalg.norm(out)
        up = np.array([0.0, 0.0, 1.0])
        for j in range(tube_n):
            ph = 2 * math.pi * j / tube_n
            V.append(tuple(c + tube_r * (math.cos(ph) * out + math.sin(ph) * up)))
    for i in range(seg):
        i2 = (i + 1) % seg
        for j in range(tube_n):
            j2 = (j + 1) % tube_n
            F.append((i * tube_n + j, i2 * tube_n + j, i2 * tube_n + j2, i * tube_n + j2))
    return V, F


def make_object(name, V, F, mats, fmat=None):
    me = bpy.data.meshes.new(name); me.from_pydata(V, [], [tuple(f) for f in F]); me.update()
    for m in mats: me.materials.append(m)
    if fmat is not None:
        for poly, mi in zip(me.polygons, fmat): poly.material_index = int(mi)
    ob = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(ob)
    for p_ in me.polygons: p_.use_smooth = True
    return ob


def build_boot(prefix, P, M):
    """Build one boot from parameter dict P; returns list of created objects."""
    objs = []
    yh, yt = P["heel_y"], P["toe_y"]                    # heel back (+y) .. toe tip (-y)
    ts, w = smooth_profile(P["half_width_mm"], P["n_stations"]); w = w / 1000.0
    _, ztop = smooth_profile(P["top_z_mm"], P["n_stations"]); ztop = ztop / 1000.0
    _, cx = smooth_profile(P["cx_mm"], P["n_stations"]); cx = cx / 1000.0
    zfloor = P["last_bottom_z"]                          # top of sole = bottom of last
    spring = P["toe_spring_mm"] / 1000.0
    zb = zfloor + spring * np.clip((ts - 0.55) / 0.45, 0, 1) ** 2 + P["heel_spring_mm"] / 1000.0 * np.clip((0.25 - ts) / 0.25, 0, 1) ** 2
    ys = yh + (yt - yh) * ts
    nseg = P["ring_segments"]
    # 1) upper (last-shaped shell)
    rings = [ring_superellipse(cx[i], ys[i], w[i], zb[i], ztop[i], P["p_top"], P["p_bot"], nseg) for i in range(1, len(ts) - 1)]
    V, F = loft(rings, pole_start=(cx[0], yh + 0.004, 0.5 * (zb[0] + ztop[0])), pole_end=(cx[-1], yt - 0.003, 0.5 * (zb[-1] + ztop[-1])))
    # panel faces by station (artist: toe cap / heel counter / vamp-quarter)
    fmat = []; nr = len(rings)
    for fi, f in enumerate(F):
        if fi < nseg or fi >= len(F) - nseg:
            fmat.append(0); continue               # caps = base leather
        band = (fi - nseg) // nseg if fi >= nseg else 0
        # band index does not count start fan; compute from vertex ring index instead
        ridx = min(v for v in f) // nseg if min(v for v in f) < nr * nseg else nr - 1
        tmid = ts[ridx + 1]
        fmat.append(1 if tmid > P["toe_cap_t"] else (2 if tmid < P["heel_counter_t"] else 0))
    upper = make_object(prefix + "_upper", V, F, [M["leather"], M["leather_dark"], M["leather_dark"]], fmat)
    sub = upper.modifiers.new("Subsurf", "SUBSURF"); sub.levels = P["subsurf"]; sub.render_levels = P["subsurf"]
    objs.append(upper)
    # 2) outsole (+ heel block) : boxy slab following the last plan & toe spring
    def slab(t0, t1, grow_xy, thick, p=8.0, n=32):
        m = max(4, P["n_stations"] // 2); tt = np.linspace(t0, t1, m)
        ww = np.interp(tt, ts, w) + grow_xy
        zbb = np.interp(tt, ts, zb); cc = np.interp(tt, ts, cx); yy = yh + (yt - yh) * tt
        rr = [ring_superellipse(cc[i], yy[i], ww[i], zbb[i] - thick, zbb[i] + 0.001, p, p, n) for i in range(m)]
        return loft(rr, cap_ngon=True)
    V, F = slab(0.0, 1.0, 0.0035, P["outsole_mm"] / 1000.0)
    outsole = make_object(prefix + "_outsole", V, F, [M["rubber"]])
    outsole.data.polygons.foreach_set("use_smooth", [False] * len(outsole.data.polygons))
    bev = outsole.modifiers.new("Bevel", "BEVEL"); bev.width = 0.0025; bev.segments = 2
    objs.append(outsole)
    Vh, Fh = slab(-0.0, P["heel_block_t"], 0.002, P["outsole_mm"] / 1000.0 + P["heel_lift_mm"] / 1000.0)
    heel = make_object(prefix + "_heel", Vh, Fh, [M["rubber"]])
    bev = heel.modifiers.new("Bevel", "BEVEL"); bev.width = 0.002; bev.segments = 2
    objs.append(heel)
    # 3) welt rim: thin proud band at the upper/sole seam
    m = P["n_stations"]; ww = w + 0.0045
    rings_w = [ring_superellipse(cx[i], ys[i], ww[i], zb[i] - 0.001, zb[i] + 0.0075, 8, 8, nseg) for i in range(0, m, 2)]
    Vw, Fw = loft(rings_w, cap_ngon=True)
    welt = make_object(prefix + "_welt", Vw, Fw, [M["welt"]])
    objs.append(welt)
    # 4) shaft: loft from ankle cover up the calf (measured calf centers/radii in P["shaft"])
    rings_s = []
    for z, cxs, cys, rx, ry, p in P["shaft"]:
        a = np.linspace(0, 2 * math.pi, nseg, endpoint=False)
        rings_s.append(np.stack([cxs + rx * np.sign(np.cos(a)) * np.abs(np.cos(a)) ** (2 / p), cys + ry * np.sign(np.sin(a)) * np.abs(np.sin(a)) ** (2 / p), np.full(nseg, z)], axis=1))
    Vs, Fs = loft(rings_s)
    shaft = make_object(prefix + "_shaft", Vs, Fs, [M["leather"], M["lining"]], None)
    so = shaft.modifiers.new("Solidify", "SOLIDIFY"); so.thickness = 0.003; so.offset = 1.0; so.use_rim = True; so.material_offset = 1; so.material_offset_rim = 1
    sub = shaft.modifiers.new("Subsurf", "SUBSURF"); sub.levels = P["subsurf"]; sub.render_levels = P["subsurf"]
    objs.append(shaft)
    # 5) collar: padded torus sweep around shaft top
    zt, cxt, cyt, rxt, ryt, _ = P["shaft"][-1]
    Vc, Fc = torus_along_ellipse(cxt, cyt, zt, rxt + 0.001, ryt + 0.001, P["collar_r_mm"] / 1000.0, seg=44, tube_n=10)
    collar = make_object(prefix + "_collar", Vc, Fc, [M["leather_dark"]])
    objs.append(collar)
    return objs, {"upper_v": len(upper.data.vertices), "upper_f": len(upper.data.polygons), "shaft_v": len(shaft.data.vertices),
                  "outsole_f": len(outsole.data.polygons), "welt_f": len(welt.data.polygons), "collar_f": len(collar.data.polygons),
                  "panels": {"toe_cap_faces": int(sum(1 for m_ in fmat if m_ == 1)), "heel_counter_faces": int(sum(1 for m_ in fmat if m_ == 2))}}


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(); ap.add_argument("--out", type=Path, required=True); ap.add_argument("--render", action="store_true")
    ap.add_argument("--samples", type=int, default=20); ap.add_argument("--res", type=int, default=700)
    ap.add_argument("--variant", action="store_true", help="also render a second parameter variant (higher shaft, fuller toe box)")
    args = ap.parse_args(argv); args.out.mkdir(parents=True, exist_ok=True)
    # --- landmarks measured from E6 right foot (rest, sock outer wall, z < -0.70) ---
    LAND = {"foot_toe_y": -0.1979, "foot_heel_y": 0.0605, "foot_len_mm": 258.4, "ball_w_mm": 112.3, "heel_w_mm": 69.9,
            "ankle_joint": [-0.1766, -0.0039, -0.7833], "floor_z": -0.8662,
            "calf": [(-0.72, -0.1786, -0.0043, 34.7, 47.7), (-0.62, -0.1710, -0.0072, 46.3, 50.9), (-0.45, -0.1500, -0.0211, 59.6, 63.1)]}
    # artist allowances: last length = foot + 15 mm (8 toe + 7 heel), widths = measured + 3 mm ease
    P = {
        "heel_y": 0.0675, "toe_y": -0.206, "last_bottom_z": -0.8662, "n_stations": 44, "ring_segments": 24,
        "half_width_mm": [(0.00, 13), (0.04, 32), (0.10, 36.5), (0.25, 41.5), (0.45, 50), (0.62, 56.5), (0.72, 57.5), (0.85, 51), (0.94, 41), (0.98, 30), (1.0, 12)],
        "top_z_mm": [(0.00, -744), (0.10, -742), (0.25, -746), (0.38, -752), (0.50, -760), (0.60, -774), (0.70, -789), (0.80, -797), (0.90, -808), (0.97, -821), (1.0, -846)],
        "cx_mm": [(0.0, -180), (0.3, -181), (0.65, -183), (0.9, -178), (1.0, -176)],
        "p_top": 2.7, "p_bot": 5.5, "toe_spring_mm": 11.0, "heel_spring_mm": 0.0, "toe_cap_t": 0.80, "heel_counter_t": 0.12,
        "outsole_mm": 15.0, "heel_lift_mm": 8.0, "heel_block_t": 0.27, "collar_r_mm": 6.5, "subsurf": 2,
        "shaft": [(-0.775, -0.177, -0.004, 0.0455, 0.0555, 2.3), (-0.742, -0.177, -0.004, 0.0445, 0.0540, 2.3), (-0.72, -0.178, -0.004, 0.043, 0.052, 2.3),
                  (-0.62, -0.171, -0.007, 0.052, 0.056, 2.3), (-0.54, -0.160, -0.014, 0.058, 0.061, 2.3), (-0.47, -0.150, -0.021, 0.064, 0.067, 2.3)],
    }
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scn = bpy.context.scene
    scn.render.engine = "CYCLES"; scn.cycles.device = "CPU"; scn.cycles.samples = args.samples; scn.cycles.use_denoising = True
    scn.render.resolution_x = args.res; scn.render.resolution_y = args.res
    world = bpy.data.worlds.new("W"); scn.world = world; world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.86, 0.88, 0.92, 1.0); world.node_tree.nodes["Background"].inputs[1].default_value = 0.6
    try: scn.view_settings.view_transform = "AgX"
    except Exception: pass

    def mat(name, rgb, rough=0.6, metal=0.0):
        m = bpy.data.materials.new(name); m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]; b.inputs["Base Color"].default_value = (*rgb, 1.0); b.inputs["Roughness"].default_value = rough
        if "Metallic" in b.inputs: b.inputs["Metallic"].default_value = metal
        return m
    M = {"leather": mat("LeatherChestnut", (0.16, 0.075, 0.03), 0.36), "leather_dark": mat("LeatherDark", (0.06, 0.028, 0.014), 0.30),
         "welt": mat("Welt", (0.42, 0.28, 0.15), 0.6), "rubber": mat("Rubber", (0.014, 0.014, 0.016), 0.75), "lining": mat("Lining", (0.05, 0.03, 0.02), 0.8),
         "floor": mat("Floor", (0.55, 0.57, 0.61), 0.9)}
    rep = {"landmarks_E6_right_foot": LAND, "params": P, "zones": {}}
    objs, zinfo = build_boot("x2", P, M); rep["zones"]["base"] = zinfo
    floor_z = P["last_bottom_z"] - (P["outsole_mm"] + P["heel_lift_mm"]) / 1000.0
    fm = bpy.data.meshes.new("Floor"); r = 2.0
    fm.from_pydata([(-r, -r, floor_z), (r, -r, floor_z), (r, r, floor_z), (-r, r, floor_z)], [], [(0, 1, 2, 3)]); fm.update(); fm.materials.append(M["floor"])
    scn.collection.objects.link(bpy.data.objects.new("Floor", fm))
    # lights
    sun_d = bpy.data.lights.new("Sun", "SUN"); sun_d.energy = 2.2; sun_d.angle = math.radians(12)
    sun = bpy.data.objects.new("Sun", sun_d); scn.collection.objects.link(sun); sun.rotation_euler = (math.radians(48), 0, math.radians(35))
    for loc, e, sz in (((-1.6, -1.6, 0.4), 120, 1.8), ((1.6, 0.8, 0.1), 45, 1.5)):
        ld = bpy.data.lights.new("AreaX", "AREA"); ld.energy = e; ld.size = sz
        lo = bpy.data.objects.new("AreaX", ld); scn.collection.objects.link(lo); lo.location = loc
        lo.rotation_euler = (Vector((-0.18, -0.05, -0.80)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    cam_d = bpy.data.cameras.new("Cam"); cam = bpy.data.objects.new("Cam", cam_d); scn.collection.objects.link(cam); scn.camera = cam; cam_d.type = "ORTHO"
    ctr = Vector((-0.178, -0.062, -0.72))
    shots = [("x2_boot_34.png", Vector((0.0, 0.0, 0.0)), Vector((1.55, -1.25, 0.55)), 0.62),
             ("x2_boot_side.png", Vector((0.0, 0.0, 0.0)), Vector((2.0, 0.0, 0.12)), 0.62),
             ("x2_boot_front_low.png", Vector((0.0, 0.0, 0.0)), Vector((0.75, -1.85, 0.22)), 0.58)]
    rep["shots"] = []
    if args.render:
        for fn, off, loc, scale in shots:
            cam_d.ortho_scale = scale; cam.location = ctr + off + loc; cam.rotation_euler = ((ctr + off) - cam.location).to_track_quat("-Z", "Y").to_euler()
            scn.render.filepath = str(args.out / fn); bpy.ops.render.render(write_still=True); rep["shots"].append(fn)
        if args.variant:
            # parametric re-use: one dict edit -> taller shaft, fuller/rounder toe box, chunkier sole
            for o in objs: bpy.data.objects.remove(o, do_unlink=True)
            P2 = json.loads(json.dumps(P))
            P2["shaft"] = [(-0.775, -0.177, -0.004, 0.0455, 0.0555, 2.3), (-0.72, -0.177, -0.004, 0.044, 0.053, 2.3), (-0.70, -0.176, -0.005, 0.045, 0.053, 2.3), (-0.60, -0.170, -0.010, 0.054, 0.058, 2.3),
                           (-0.52, -0.158, -0.017, 0.061, 0.063, 2.3), (-0.44, -0.147, -0.024, 0.068, 0.070, 2.3), (-0.36, -0.139, -0.028, 0.072, 0.074, 2.3)]
            P2["p_top"] = 3.3; P2["outsole_mm"] = 22.0; P2["heel_lift_mm"] = 14.0; P2["collar_r_mm"] = 8.0
            P2["top_z_mm"] = [(0.0, -744), (0.1, -742), (0.25, -746), (0.38, -752), (0.50, -758), (0.60, -770), (0.70, -785), (0.80, -793), (0.90, -805), (0.97, -819), (1.0, -846)]
            objs2, zinfo2 = build_boot("x2v", P2, M); rep["zones"]["variant"] = zinfo2; rep["variant_params_diff"] = {"shaft_top_z": -0.36, "p_top": 3.3, "outsole_mm": 22, "heel_lift_mm": 14, "collar_r_mm": 8}
            for fn, off, loc, scale in [("x2_variant_34.png", Vector((0.0, 0.0, 0.0)), Vector((1.55, -1.25, 0.55)), 0.78),
                                        ("x2_variant_side.png", Vector((0.0, 0.0, 0.0)), Vector((2.0, 0.0, 0.12)), 0.76)]:
                cam_d.ortho_scale = scale; cam.location = ctr + off + loc; cam.rotation_euler = ((ctr + off) - cam.location).to_track_quat("-Z", "Y").to_euler()
                scn.render.filepath = str(args.out / fn); bpy.ops.render.render(write_still=True); rep["shots"].append(fn)
    rep["samples"] = args.samples; rep["res"] = args.res
    (args.out / "x2_boot_report.json").write_text(json.dumps(rep, indent=2) + "\n")
    print("[x2] zones:", json.dumps(rep["zones"]), flush=True)


if __name__ == "__main__":
    main()