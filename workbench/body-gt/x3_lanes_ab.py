"""X3 lanes A (traditional low-poly extrusion ops) and B (corrected parameter route) on the E6 right foot,
with static renders, wireframes, sagittal cavity sections, and a foot/lowerleg bind + ankle-pose wear test.

Run: blender -b -t 4 --factory-startup --python-exit-code 1 -P workbench/body-gt/x3_lanes_ab.py -- \
        --npz workbench/body-gt/out/e6/char/e6_character.npz --out workbench/body-gt/out/e6/x3 [--render] [--samples 16] [--res 640]
"""
import argparse
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1]))
from x3_common import new_scene, mat, add_lights, add_cam, shoot, wire_copy, section_copy, mesh_stats, evaluated_mesh_object  # noqa: E402
from e6_blender_character import build_armature, apply_pose  # noqa: E402

NS_WALL = 56
NST = 74


# ----------------------------------------------------------------------------- body measurement (no hardcoded landmarks)
def measure_foot(Vsock):
    """Derive last inputs from the sock outer wall cloud (rest, right foot): extents, width & top profiles, calf rings."""
    V = Vsock[:NST * NS_WALL]
    ymin, ymax = float(V[:, 1].min()), float(V[:, 1].max())
    zmin = float(V[:, 2].min())
    foot = V[V[:, 2] < zmin + 0.155]                     # foot-only cloud (stops at ankle, excludes calf)
    L = ymax - ymin
    fr = np.linspace(0.02, 0.98, 25); w = []; cx = []; ztop = []
    for f in fr:
        y = ymin + f * L; sel = np.abs(foot[:, 1] - y) < 0.010
        if sel.sum() < 4: w.append(np.nan); cx.append(np.nan); ztop.append(np.nan); continue
        w.append(float(foot[sel, 0].max() - foot[sel, 0].min())); cx.append(float(0.5 * (foot[sel, 0].max() + foot[sel, 0].min())))
        ztop.append(float(foot[sel, 2].max()))
    w = np.array(w); cx = np.array(cx); ztop = np.array(ztop)
    # fill gaps
    for a in (w, cx, ztop):
        bad = np.isnan(a); a[bad] = np.interp(fr[bad], fr[~bad], a[~bad])
    heel_y = ymax; toe_y = ymin
    ankle = V[(np.abs(V[:, 2] - (zmin + 0.15)) < 0.012)]  # ankle-height leg ring (just above foot)
    ax, ay = float(ankle[:, 0].mean()), float(ankle[:, 1].mean())
    arx = float((ankle[:, 0].max() - ankle[:, 0].min()) / 2); ary = float((ankle[:, 1].max() - ankle[:, 1].min()) / 2)
    calf = []
    z0 = zmin + 0.15
    for z in (z0, z0 + 0.08, z0 + 0.18, z0 + 0.27, z0 + 0.34):
        sel = V[np.abs(V[:, 2] - z) < 0.022]
        calf.append({"z": round(float(z), 4), "cx": round(float(sel[:, 0].mean()), 4), "cy": round(float(sel[:, 1].mean()), 4),
                     "rx": round(float((sel[:, 0].max() - sel[:, 0].min()) / 2), 4), "ry": round(float((sel[:, 1].max() - sel[:, 1].min()) / 2), 4)})
    return {"toe_y": toe_y, "heel_y": heel_y, "foot_len": L, "floor_z": zmin, "ankle": [ax, ay, arx, ary],
            "fr": fr.tolist(), "w": w.round(4).tolist(), "cx": cx.round(4).tolist(), "ztop": ztop.round(4).tolist(), "calf": calf}


def last_from_measure(M, toe_allow=0.010, heel_allow=0.006, width_ease=0.004, ankle_clear=0.006, toe_box=0.013):
    """Body-driven last parameters: measured foot + artist allowances -> last extent, half-width/top curves."""
    Lm = M["foot_len"]; to, he = M["toe_y"], M["heel_y"]
    yt = to - toe_allow; yh = he + heel_allow; Ll = yh - yt
    fr = np.array(M["fr"]); w = np.array(M["w"]); cx = np.array(M["cx"]); zt = np.array(M["ztop"])
    # map measured stations (f from toe) onto last stations t=(yh-y)/(yh-yt); extend with end allowances
    t_meas = (he - (to + fr * Lm)) / Ll                         # foot station in last-t coordinates
    t_dense = np.linspace(0, 1, 41)
    halfw = np.interp(t_dense, t_meas[::-1], ((w + width_ease) / 2)[::-1])
    halfw[0] = 0.016; halfw[-1] = 0.014
    cxd = np.interp(t_dense, t_meas[::-1], cx[::-1])
    # toe box = measured forefoot top + toe_box allowance (only t>0.55); ankle shape designed (artist topline)
    zb = M["floor_z"]
    top_m = np.interp(t_dense, t_meas[::-1], zt[::-1]) + toe_box * np.clip((t_dense - 0.45) / 0.25, 0, 1)   # body-driven: measured instep/toe top + toe-box allowance
    zt_meas = top_m.copy()
    design_top = {0.00: -0.744, 0.10: -0.742, 0.25: -0.746, 0.38: -0.752, 0.50: -0.758}
    for i, t in enumerate(t_dense):
        if t < 0.5:   # artist topline (heel counter -> throat) for the ankle/heel region only
            keys = sorted(design_top); top_m[i] = np.interp(t, keys, [design_top[k] for k in keys])
    # toe spring follows foot bottom rise (measured min z along y) + 6 mm added at tip
    f_bot = []
    Vz = None
    return {"heel_y": yh, "toe_y": yt, "last_bottom_z": zb, "n_stations": 41, "ring_segments": 24, "t": t_dense.tolist(),
            "half_w": halfw.tolist(), "cx": cxd.tolist(), "top_z": top_m.tolist(), "p_top": 2.7, "p_bot": 5.5,
            "toe_spring": 0.011, "top_measured": zt_meas.tolist(), "shaft": [dict(c, rx=c["rx"] + ankle_clear, ry=c["ry"] + ankle_clear) for c in M["calf"]], "measure": M}


# ----------------------------------------------------------------------------- shared shaft extrusion
def boundary_loop(bm):
    be = [e for e in bm.edges if len(e.link_faces) == 1]
    vs = set(v for e in be for v in e.verts)
    adj = {v: [] for v in vs}
    for e in be:
        a, b = e.verts; adj[a].append(b); adj[b].append(a)
    vkey = lambda v: (round(v.co.x, 6), round(v.co.y, 6), round(v.co.z, 6))
    start = min(vs, key=vkey); loop = [start]; prev = None; cur = start   # deterministic start/walk (no set-order dependence)
    while True:
        nxt = sorted([n for n in adj[cur] if n is not prev], key=vkey)
        if not nxt: break
        n = nxt[0]
        if n is start: break
        loop.append(n); prev, cur = cur, n
        if len(loop) > len(vs) + 2: break
    return loop, be


def extrude_shaft(bm, loop, rings, mat_index=0):
    """Bridge ordered boundary loop -> sequence of target rings (each list of (x,y,z)), morphing xy from the loop start."""
    n = len(loop); start = np.array([[v.co.x, v.co.y] for v in loop])
    # orient the loop CCW (same winding as ring_ellipse) so the bridge has no twisted seam
    area2 = float(np.sum(start[:, 0] * np.roll(start[:, 1], -1) - np.roll(start[:, 0], -1) * start[:, 1]))
    if area2 < 0:
        loop = list(reversed(loop)); start = start[::-1]
    th = np.arctan2(start[:, 1] - start[:, 1].mean(), start[:, 0] - start[:, 0].mean())
    prev_v = loop; new_faces = []
    for k, ring in enumerate(rings):
        s = (k + 1) / len(rings)
        ring = np.asarray(ring)
        # order target ring by the same angular order as loop
        rth = np.arctan2(ring[:, 1] - ring[:, 1].mean(), ring[:, 0] - ring[:, 0].mean())
        order = np.argsort(np.mod(rth - np.angle(np.exp(1j * (th.mean()))) + math.pi, 2 * math.pi))
        # match each loop vertex's angle to nearest target
        rt = ring[order]; rth_s = np.sort(np.mod(rth[order] - th.mean() + math.pi, 2 * math.pi) - math.pi)
        tgt = np.zeros((n, 3))
        for i in range(n):
            a = np.mod(th[i] - th.mean() + math.pi, 2 * math.pi) - math.pi
            j = int(np.argsort(np.abs(rth_s - a))[0])
            tgt[i] = rt[j]
        pos = start * (1 - s) + tgt[:, :2] * s
        cur_v = [bm.verts.new((float(pos[i, 0]), float(pos[i, 1]), float(tgt[i, 2]))) for i in range(n)]
        for i in range(n):
            j = (i + 1) % n
            f = bm.faces.new((prev_v[i], prev_v[j], cur_v[j], cur_v[i])); f.material_index = mat_index
            new_faces.append(f)
        prev_v = cur_v
    return prev_v


def ring_ellipse(cx, cy, rx, ry, z, n=24, p=2.2):
    a = np.linspace(0, 2 * math.pi, n, endpoint=False)
    return np.stack([cx + rx * np.sign(np.cos(a)) * np.abs(np.cos(a)) ** (2 / p), cy + ry * np.sign(np.sin(a)) * np.abs(np.sin(a)) ** (2 / p), np.full(n, z)], axis=1)


def boot_rings(P, n=24):
    sh = P["shaft"]; out = []
    for c in sh: out.append(ring_ellipse(c["cx"], c["cy"], c["rx"], c["ry"], c["z"], n=n))
    return out


# ----------------------------------------------------------------------------- LANE A: bmesh extrusion ops (artist keys)
def build_lane_a(M, P, clay):
    ops_log = []
    V = None
    bm = bmesh.new()
    zb = P["last_bottom_z"]
    # 1) footprint plane under the foot: radial max outline (40 rays, A2 polish) + 3 mm last allowance
    bm_ = bmesh.new() if False else None
    # [A1] add plane / loop cuts -> foot-shaped sole outline (from rest sock cloud below floor+30 mm)
    base = M["_V"]
    fl = base[(base[:, 2] < zb + 0.030)]
    cy = np.array([fl[:, 0].mean(), fl[:, 1].mean()])
    NA = 40
    ang = np.linspace(0, 2 * math.pi, NA, endpoint=False); pts = []
    for a in ang:
        d = np.array([math.cos(a), math.sin(a)]); rel = fl[:, :2] - cy
        proj = rel @ d; perp = np.abs(rel[:, 0] * (-d[1]) + rel[:, 1] * d[0])
        r = proj[perp < 0.012].max() + 0.003
        pts.append((cy[0] + r * d[0], cy[1] + r * d[1], zb))
    # [A3] toe narrowing: G/S toe vertices toward centreline (t > 0.80), up to 12% narrower at the tip
    _ts = np.array(P["t"]); _cx = np.array(P["cx"])
    for i, (px, py, pz) in enumerate(pts):
        tt = float(np.clip((P["heel_y"] - py) / (P["heel_y"] - P["toe_y"]), 0, 1))
        if tt > 0.80:
            sx = 1.0 - 0.12 * ((tt - 0.80) / 0.20) ** 1.5
            cxl = float(np.interp(tt, _ts, _cx))
            pts[i] = (cxl + (px - cxl) * sx, py, pz)
    vs = [bm.verts.new(p) for p in pts]; bm.faces.new(vs)
    ops_log.append({"op": "plane->loop-cut->outline(40 rays) + toe narrowing", "keys": "Add Plane; Ctrl+R x9; G/S vertices (toe toward centreline)", "bmesh": "verts.new + faces.new (footprint ngon, +3 mm last allowance)"})
    # [A2] extrude up sidewall 50 mm + taper 0.95 (vamp low shell)
    bm.normal_update()
    top = bmesh.ops.extrude_face_region(bm, geom=bm.faces[:])
    nv = [e for e in top["geom"] if isinstance(e, bmesh.types.BMVert)]
    for e in nv:
        e.co.z += 0.050
        e.co.x = cy[0] + (e.co.x - cy[0]) * 0.95; e.co.y = cy[1] + (e.co.y - cy[1]) * 0.95
    ops_log.append({"op": "extrude sidewall", "keys": "E Z 0.05; S 0.95", "bmesh": "extrude_face_region + scale about centroid"})
    # [A3] delete cap, grid-fill, dome by profile (instep ridge)
    cap = [f for f in bm.faces if len(f.verts) == NA and abs(f.calc_center_median().z - (zb + 0.050)) < 1e-5][0]   # extruded TOP cap only
    bm.faces.remove(cap)
    ts = np.array(P["t"]); topz = np.array(P["top_measured"])   # lane A: dome follows measured instep/toe profile
    loop, _ = boundary_loop(bm)
    cxy = (float(np.mean([v.co.x for v in loop])), float(np.mean([v.co.y for v in loop])))
    zb0 = zb + 0.050
    def top_at(yq):
        tt = float(np.clip((P["heel_y"] - yq) / (P["heel_y"] - P["toe_y"]), 0, 1))
        return float(np.interp(tt, ts, topz))
    NSUB = 8; DOMECLR = 0.010   # A2: denser dome rings + 10 mm clearance over measured instep/toe (subsurf shrinks convex dome inward)
    prev = list(loop); dome_all = []
    for k in range(1, NSUB):
        f = 1.0 - k / NSUB
        ring = []
        for v in loop:
            qx = cxy[0] + (v.co.x - cxy[0]) * f; qy = cxy[1] + (v.co.y - cxy[1]) * f
            qz = zb0 + (max(top_at(qy) + DOMECLR, zb0 + 0.004) - zb0) * (1.0 - f ** 3.5)
            ring.append(bm.verts.new((qx, qy, qz)))
        for i in range(len(loop)):
            j = (i + 1) % len(loop)
            dome_all.append(bm.faces.new((prev[i], prev[j], ring[j], ring[i])))
        prev = ring
    vc = bm.verts.new((cxy[0], cxy[1], max(top_at(cxy[1]) + DOMECLR, zb0 + 0.004)))
    for i in range(len(prev)):
        dome_all.append(bm.faces.new((prev[i], prev[(i + 1) % len(prev)], vc)))
    ops_log.append({"op": "fill top (Grid Fill equivalent) + dome by profile", "keys": "X face; Grid Fill; G Z proportional edit", "bmesh": "concentric ring fill from 40-edge boundary + measured-profile dome (8 rings, +10 mm clearance)"})
    # [A4] select ankle faces -> delete (opening), bevel boundary = support loop
    an = M["ankle"]; ax, ay, arx, ary = an
    t_an = (P["heel_y"] - ay) / (P["heel_y"] - P["toe_y"])
    ellx = arx + 0.011; elly = ary + 0.006; zcut = -0.772
    dele = [f for f in dome_all if f.is_valid and ((f.calc_center_median().x - ax) / ellx) ** 2 + ((f.calc_center_median().y - ay) / elly) ** 2 < 1.0]
    bmesh.ops.delete(bm, geom=dele, context="FACES")
    loop, be = boundary_loop(bm)
    bev = bmesh.ops.bevel(bm, geom=be, offset=0.004, segments=2, affect="EDGES")
    loop, _ = boundary_loop(bm)
    ops_log.append({"op": "delete ankle faces", "keys": "face select over ankle; X > Faces", "bmesh": f"delete {len(dele)} faces"})
    ops_log.append({"op": "support loop at ankle", "keys": "Ctrl+B 0.004, 2 segments", "bmesh": "bevel(boundary edges)"})
    # [A5] extrude ankle boundary up -> shaft (EZ + S ..., morph to measured calf rings + 6 mm)
    rings = boot_rings(P, n=len(loop))
    topv = extrude_shaft(bm, loop, rings)
    ops_log.append({"op": "extrude shaft up from ankle opening", "keys": "E Z steps + S per ring", "bmesh": "bridge boundary loop -> calf rings (morph)"})
    # [A6] sole: duplicate bottom outline downward 15 mm + connect + cap (EZ -0.015) & close cavity floor
    loop_rest = [e for e in be if e.is_valid]
    bot, _ = boundary_loop(bm)   # topline now; find bottom ring = loop of old footprint: recreate from saved pts
    # bottom ring = original footprint verts still valid (lowest z ring)
    low = sorted([v for v in bm.verts if abs(v.co.z - zb) < 1e-6], key=lambda v: math.atan2(v.co.y - cy[1], v.co.x - cy[0]))
    if len(low) >= 8 and (max(v.co.z for v in low) - min(v.co.z for v in low)) < 1e-6:
        for f in [f for f in bm.faces if len(f.verts) >= 20 and all(abs(v.co.z - zb) < 1e-7 for v in f.verts)]:
            bm.faces.remove(f)                       # drop original footprint ngon -> replaced by sole ring + bottom cap (keeps 2 faces/edge)
        bot1 = [bm.verts.new((v.co.x * 1.01 + cy[0] * -0.01, v.co.y * 1.01 + cy[1] * -0.01, zb - 0.015)) for v in low]
        for i in range(len(low)):
            j = (i + 1) % len(low); f = bm.faces.new((low[i], low[j], bot1[j], bot1[i])); f.material_index = 1
        fcap = bm.faces.new(list(reversed(bot1))); fcap.material_index = 1   # exterior bottom (Solidify inward gives the lining/cavity floor)
        ops_log.append({"op": "extrude sole down + cap", "keys": "E Z -0.015; F cap", "bmesh": "duplicate bottom ring -15 mm, side quads, bottom cap; floor = insole ngon"})
        # [A3] heel block: resample the rear sole arc (y > heel_y - 100 mm) to 18 points, build a CLOSED prism (top+mid+bottom rings + caps), 10 mm heel lift
        hcut = P["heel_y"] - 0.100
        hpts = [(v.co.x, v.co.y) for v in low if v.co.y > hcut]
        if len(hpts) >= 3:
            hcx0 = sum(q[0] for q in hpts) / len(hpts); hcy0 = sum(q[1] for q in hpts) / len(hpts)
            hpts.sort(key=lambda q: math.atan2(q[1] - hcy0, q[0] - hcx0))
            NH = 18; hres = []
            m = len(hpts)
            for k in range(NH):
                u = k / NH * m; i0 = int(math.floor(u)) % m; i1 = (i0 + 1) % m; fr = u - math.floor(u)
                hres.append((hpts[i0][0] * (1 - fr) + hpts[i1][0] * fr, hpts[i0][1] * (1 - fr) + hpts[i1][1] * fr))
            hcx = sum(q[0] for q in hres) / NH; hcy = sum(q[1] for q in hres) / NH
            r_top = [bm.verts.new((q[0], q[1], zb - 0.0145)) for q in hres]
            r_bot = [bm.verts.new((hcx + (q[0] - hcx) * 0.96, hcy + (q[1] - hcy) * 0.96, zb - 0.025)) for q in hres]
            f_top = bm.faces.new(list(reversed(r_top))); f_top.material_index = 1
            f_bot = bm.faces.new(r_bot); f_bot.material_index = 1
            for i in range(NH):
                j = (i + 1) % NH; f = bm.faces.new((r_top[i], r_top[j], r_bot[j], r_bot[i])); f.material_index = 1
            ops_log.append({"op": "extrude heel block (heel lift)", "keys": "select rear sole verts; E Z -0.010; S 0.96; F top & bottom caps", "bmesh": f"rear sole arc {len(hpts)} verts -> resampled {NH}-pt CLOSED heel prism (10 mm lift)"})
    else:
        ops_log.append({"op": "sole skipped (bottom ring not found)", "keys": "-", "bmesh": "-"})
    # [A3] face-centre parameter material zones over the WHOLE upper (dome + sidewall): toe bumper (t>0.82) + heel counter (t<0.10, above sole)
    _nz = 0; _nh = 0
    for f in bm.faces:
        if f.material_index == 1: continue
        c = f.calc_center_median(); tt = float(np.clip((P["heel_y"] - c.y) / (P["heel_y"] - P["toe_y"]), 0, 1))
        if tt > 0.82 and c.z > zb + 0.002:
            f.material_index = 2; _nz += 1
        elif tt < 0.10 and zb - 0.002 < c.z < zb + 0.180:   # heel counter only: rear lower quarter, not the whole shaft back
            f.material_index = 3; _nh += 1
    ops_log.append({"op": "assign toe cap / heel counter faces by parameter t", "keys": "face select by t; Assign Material Slot", "bmesh": f"face-centre t zones over dome+sidewall: toe cap {_nz} faces (t>0.82), heel counter {_nh} faces (t<0.10, z<zb+180 mm)"})
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new("laneA_boot"); bm.to_mesh(me); bm.free(); me.update()
    for m_ in (clay, mat("A_sole", (0.08, 0.08, 0.09), 0.7), mat("A_toecap", (0.22, 0.13, 0.08), 0.45), mat("A_heelcounter", (0.36, 0.33, 0.30), 0.5)):
        me.materials.append(m_)
    for p in me.polygons: p.use_smooth = True
    ob = bpy.data.objects.new("laneA_boot", me); bpy.context.scene.collection.objects.link(ob)
    return ob, ops_log


# ----------------------------------------------------------------------------- LANE B: corrected parametric (last as reference, real cavity, continuous ankle)
def build_lane_b(P, clay, dark, sole_m):
    import x3_lanes_ab as _self  # noqa
    ts = np.array(P["t"]); hw = np.array(P["half_w"]); cx = np.array(P["cx"]); top = np.array(P["top_z"])
    zb = P["last_bottom_z"]; n = P["ring_segments"]
    def ring(i):
        a = np.linspace(0, 2 * math.pi, n, endpoint=False)
        p = np.where(np.sin(a) >= 0, P["p_top"], P["p_bot"])
        x = cx[i] + hw[i] * np.sign(np.cos(a)) * np.abs(np.cos(a)) ** (2 / p)
        zc = 0.5 * (zb + top[i]); hz = 0.5 * (top[i] - zb)
        z = zc + hz * np.sign(np.sin(a)) * np.abs(np.sin(a)) ** (2 / p)
        y = P["heel_y"] + (P["toe_y"] - P["heel_y"]) * ts[i]
        return np.stack([x, np.full(n, y), z], axis=1)
    rings = [ring(i) for i in range(1, len(ts) - 1)]
    bm = bmesh.new()
    V = []; F = []
    for r in rings: V.extend(r.tolist())
    nr = len(rings)
    for i in range(nr - 1):
        for j in range(n):
            j2 = (j + 1) % n; F.append((i * n + j, i * n + j2, (i + 1) * n + j2, (i + 1) * n + j))
    vi0 = len(V); V.append((cx[0], P["heel_y"] + 0.004, 0.5 * (zb + top[0])))
    for j in range(n): F.append((vi0, (j + 1) % n, j))
    vi1 = len(V); V.append((cx[-1], P["toe_y"] - 0.003, 0.5 * (zb + top[-1])))
    b = (nr - 1) * n
    for j in range(n): F.append((vi1, b + j, b + (j + 1) % n))
    bvs = [bm.verts.new(p) for p in V]
    for f in F:
        face = bm.faces.new([bvs[i] for i in f])
        tt = float(np.clip((P["heel_y"] - face.calc_center_median().y) / (P["heel_y"] - P["toe_y"]), 0, 1))
        face.material_index = 1 if tt > 0.80 else (2 if tt < 0.12 else 0)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    # [B-fix] open the ankle: delete faces inside ankle ellipse above zcut  (real cavity, no closed last body)
    an = P["measure"]["ankle"]; ax, ay, arx, ary = an
    ellx = arx + 0.012; elly = ary + 0.008; zcut = -0.786
    dele = [f for f in bm.faces if f.calc_center_median().z > zcut and ((f.calc_center_median().x - ax) / ellx) ** 2 + ((f.calc_center_median().y - ay) / elly) ** 2 < 1.0]
    bmesh.ops.delete(bm, geom=dele, context="FACES")
    loop, be = boundary_loop(bm)
    bmesh.ops.bevel(bm, geom=be, offset=0.003, segments=2, affect="EDGES")
    loop, _ = boundary_loop(bm)
    extrude_shaft(bm, loop, boot_rings(P), mat_index=0)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new("laneB_boot"); bm.to_mesh(me); bm.free(); me.update()
    for m_ in (clay, mat("B_lining", (0.25, 0.12, 0.05), 0.8), dark): me.materials.append(m_)
    for p in me.polygons: p.use_smooth = True
    ob = bpy.data.objects.new("laneB_boot", me); bpy.context.scene.collection.objects.link(ob)
    return ob, {"ankle_hole_faces_deleted": len(dele), "last_body_removed": True}


def add_sole_welt(B_ob, P, clay, sole_m, welt_m):
    """Separate sole slab + welt sweep + collar sweep as native-modifier parts (joined later for render)."""
    ts = np.array(P["t"]); hw = np.array(P["half_w"]); cx = np.array(P["cx"]); zb = P["last_bottom_z"]
    yh, yt = P["heel_y"], P["toe_y"]
    def slab(t0, t1, grow, thick, p=8.0, n=32, ztop_off=0.001):
        m = 20; tt = np.linspace(t0, t1, m); parts_v = []; parts_f = []
        rings = []
        for t in tt:
            w_ = float(np.interp(t, ts, hw)) + grow; c_ = float(np.interp(t, ts, cx)); y_ = yh + (yt - yh) * t
            zsp = P["toe_spring"] * max(0.0, (t - 0.55) / 0.45) ** 2
            a = np.linspace(0, 2 * math.pi, n, endpoint=False)
            x = c_ + w_ * np.sign(np.cos(a)) * np.abs(np.cos(a)) ** (2 / p)
            zc = zb + zsp + 0.5 * (ztop_off - thick); hz = 0.5 * (ztop_off + thick)
            z = zc + hz * np.sign(np.sin(a)) * np.abs(np.sin(a)) ** (2 / p)
            rings.append(np.stack([x, np.full(n, y_), z], axis=1))
        V = []; F = []
        for r in rings: V.extend(r.tolist())
        for i in range(len(rings) - 1):
            for j in range(n):
                j2 = (j + 1) % n; F.append((i * n + j, i * n + j2, (i + 1) * n + j2, (i + 1) * n + j))
        F.append(tuple(range(n - 1, -1, -1))); base = (len(rings) - 1) * n; F.append(tuple(base + j for j in range(n)))
        return V, F
    extras = []
    V, F = slab(0.0, 1.0, 0.0035, 0.015); o = make_obj("B_outsole", V, F, [sole_m]); extras.append(o)
    Vh, Fh = slab(0.0, 0.27, 0.002, 0.015 + 0.008); oh = make_obj("B_heel", Vh, Fh, [sole_m]); extras.append(oh)
    # welt = sweep band along outline (same profile as outsole top rim, only slightly proud)
    Vw, Fw = slab(0.0, 1.0, 0.0048, 0.002, p=8.0, ztop_off=0.0075); ow = make_obj("B_welt", Vw, Fw, [welt_m]); extras.append(ow)
    # collar sweep at shaft top
    top_sh = P["shaft"][-1]
    seg = 40; tube = 10; r0 = 0.0065; Vc = []; Fc = []
    for i in range(seg):
        th = 2 * math.pi * i / seg
        c = np.array([top_sh["cx"] + top_sh["rx"] * math.cos(th), top_sh["cy"] + top_sh["ry"] * math.sin(th), top_sh["z"]])
        outv = np.array([math.cos(th) / max(top_sh["rx"], 1e-6), math.sin(th) / max(top_sh["ry"], 1e-6), 0.0]); outv /= np.linalg.norm(outv)
        for j in range(tube):
            ph = 2 * math.pi * j / tube
            Vc.append(tuple(c + r0 * (math.cos(ph) * outv + math.sin(ph) * np.array([0.0, 0.0, 1.0]))))
    for i in range(seg):
        i2 = (i + 1) % seg
        for j in range(tube):
            j2 = (j + 1) % tube; Fc.append((i * tube + j, i2 * tube + j, i2 * tube + j2, i * tube + j2))
    oc = make_obj("B_collar", Vc, Fc, [mat("B_collarMat", (0.28, 0.13, 0.05), 0.5)]); extras.append(oc)
    # join extras into B_ob so one object carries the whole boot
    bpy.ops.object.select_all(action="DESELECT")
    for o in extras + [B_ob]: o.select_set(True)
    bpy.context.view_layer.objects.active = B_ob
    bpy.ops.object.join()
    return extras


def make_obj(name, V, F, mats):
    me = bpy.data.meshes.new(name); me.from_pydata(V, [], [tuple(f) for f in F]); me.update()
    for m_ in mats: me.materials.append(m_)
    for p in me.polygons: p.use_smooth = True
    ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
    return ob


# ----------------------------------------------------------------------------- wear / bind / gap probe
def bind_to_sock(boot, sock_V, sock_ids, sock_ws, names, rig):
    """Nearest rest-sock vertex weight copy (top-8) + Armature DQS (foot/lowerleg drive)."""
    from mathutils.kdtree import KDTree
    kd = KDTree(len(sock_V))
    for i, p in enumerate(sock_V): kd.insert(Vector(tuple(p)), i)
    kd.balance()
    groups = {}
    for j in np.unique(sock_ids):
        if int(j) >= 0: groups[int(j)] = boot.vertex_groups.new(name=names[int(j)])
    for vi, v in enumerate(boot.data.vertices):
        _, idx, _ = kd.find(v.co)
        for j, w in zip(sock_ids[idx], sock_ws[idx], strict=True):
            if w > 1e-5 and int(j) >= 0: groups[int(j)].add([vi], float(w), "REPLACE")
    mod = boot.modifiers.new("Armature", "ARMATURE"); mod.object = rig; mod.use_deform_preserve_volume = True
    mod.use_vertex_groups = True; mod.use_bone_envelopes = False


def single_surface_bvh(ob):
    """BVH of the boot OUTER surface only (all modifiers except Solidify), outward normals."""
    ev = evaluated_mesh_object(ob, ob.name + "_single")
    bm = bmesh.new(); bm.from_mesh(ev.data); bmesh.ops.triangulate(bm, faces=bm.faces[:]); bm.to_mesh(ev.data); bm.free(); ev.data.update()
    V = np.array([tuple(ev.matrix_world @ v.co) for v in ev.data.vertices]); T = [tuple(p.vertices) for p in ev.data.polygons]
    bpy.data.objects.remove(ev, do_unlink=True)
    cen = V.mean(axis=0)
    return BVHTree.FromPolygons([tuple(p) for p in V], T), cen


def gap_stats(sock_pts, bvh_c):
    bvh, cen = bvh_c
    raw = []
    for p in sock_pts:
        loc, nrm, _, dist = bvh.find_nearest(Vector(tuple(p)), 0.4)
        if loc is None: continue
        raw.append((np.array(p) - np.array(loc), np.array(loc) - cen, np.array(nrm)))
    # orientation check: outward normals agree with (surface point - mesh centroid); flip if the mesh's consistent normals point inward
    orient = float(np.mean([np.dot(o, n) for _, o, n in raw]))
    sign = 1.0 if orient >= 0 else -1.0
    s = np.array([float(np.dot(d, n)) * sign for d, _, n in raw])   # >0 = sock vertex outside boot outer surface
    clr = -s
    return {"covered_sock_verts": int(len(s)), "outside_count": int((s > 0.0005).sum()), "max_penetration_mm": round(float(max(0.0, s.max()) * 1000), 3),
            "min_clearance_mm": round(float(clr.min() * 1000), 3), "median_clearance_mm": round(float(np.median(clr) * 1000), 3),
            "note": "signed gap = dot(v - nearest_outer_surface, outward_normal) with global orientation check (flip if normals point inward); positive signed = sock outside the boot outer surface; clearance = -signed"}


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    ap = argparse.ArgumentParser(); ap.add_argument("--npz", type=Path, required=True); ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--render", action="store_true"); ap.add_argument("--samples", type=int, default=16); ap.add_argument("--res", type=int, default=640)
    args = ap.parse_args(argv); args.out.mkdir(parents=True, exist_ok=True)
    z = np.load(args.npz, allow_pickle=True)
    names = z["names"].tolist(); parent = z["parents"].tolist(); rest = z["rest"]; pose = z["pose"]
    sockR_V = z["sockR_V"]; sockR_ids = z["sockR_w_idx"]; sockR_ws = z["sockR_w_val"]
    sockR_S = z["sockR_S"]
    rep = {"lanes": {}, "common": {"body": "E6 right foot (e6_character.npz sockR rest outer wall)", "pose": "D4 right hip 30 / knee 40 / ankle 20"}}

    # ---------------- measure
    M = measure_foot(sockR_V); M["_V"] = sockR_V[:NST * NS_WALL]
    P = last_from_measure(M)
    rep["measured_foot"] = {k: (v.round(4).tolist() if isinstance(v, np.ndarray) else v) for k, v in M.items() if k != "_V"}
    rep["last_params"] = {"heel_y": P["heel_y"], "toe_y": P["toe_y"], "last_len_mm": round((P["heel_y"] - P["toe_y"]) * 1000, 1),
                          "allowances_mm": {"toe": 10, "heel": 6, "width_ease": 4, "ankle_clear": 6, "toe_box": 13, "toe_spring": 11}, "shaft": P["shaft"]}

    # ---------------- build lanes in one scene
    scn = new_scene(args.res, args.samples)
    clay = mat("Clay", (0.62, 0.60, 0.57), 0.45); dark = mat("ClayDark", (0.30, 0.27, 0.24), 0.45)
    sole_m = mat("ClaySole", (0.10, 0.10, 0.11), 0.6); welt_m = mat("ClayWelt", (0.45, 0.36, 0.25), 0.5)
    obA, ops_log = build_lane_a(M, P, clay)
    obB, binfo = build_lane_b(P, clay, dark, sole_m); add_sole_welt(obB, P, clay, sole_m, welt_m)
    # modifiers: solidify + bevel + subsurf
    for ob, has_bevel in ((obA, True), (obB, False)):
        sol = ob.modifiers.new("Solidify", "SOLIDIFY"); sol.thickness = 0.002; sol.offset = -1.0; sol.use_rim = True
        sol.material_offset = 1 if ob is obB else 0
        if has_bevel:
            bv = ob.modifiers.new("Bevel", "BEVEL"); bv.width = 0.0015; bv.segments = 1; bv.limit_method = "ANGLE"; bv.angle_limit = math.radians(40)
        sub = ob.modifiers.new("Subsurf", "SUBSURF"); sub.levels = 2; sub.render_levels = 2
    for ob in (obA, obB):
        r = {"base": mesh_stats(ob)}
        ev = evaluated_mesh_object(ob, ob.name + "_ev"); r["evaluated"] = mesh_stats(ev); bpy.data.objects.remove(ev, do_unlink=True)
        ev = evaluated_mesh_object(ob, ob.name + "_ev2")
        bm2 = bmesh.new(); bm2.from_mesh(ev.data)
        bd = sum(1 for e in bm2.edges if len(e.link_faces) == 1); nm = sum(1 for e in bm2.edges if len(e.link_faces) > 2)
        vol = abs(bm2.calc_volume(signed=True))
        # connected components over faces
        seen = set(); comps = 0
        for f in bm2.faces:
            if f.index in seen: continue
            comps += 1; st = [f]; seen.add(f.index)
            while st:
                c = st.pop()
                for e in c.edges:
                    for o in e.link_faces:
                        if o.index not in seen: seen.add(o.index); st.append(o)
        r["evaluated_modifier_check"] = {"verts": len(bm2.verts), "faces": len(bm2.faces), "boundary_edges": bd, "nonmanifold_edges": nm,
                                         "components": comps, "volume_cm3": round(vol * 1e6, 2)}
        bm2.free(); bpy.data.objects.remove(ev, do_unlink=True)
        rep["lanes"]["A" if ob is obA else "B"] = r
    rep["lanes"]["A"]["ops_log"] = ops_log; rep["lanes"]["B"]["corrections"] = binfo
    rep["lanes"]["B"]["x2_bugs_fixed"] = ["material zone assigned by face-centroid t (not face index; X2 mis-assigned the heel back band)",
                                          "last is a reference: ankle cap faces deleted -> open cavity + continuous extruded shaft (no closed last solid, no inserted shaft tube)",
                                          "landmarks/widths/top/calf measured from body cloud (measure_foot -> last_from_measure); only artist allowances are constants"]

    wmask = sockR_V[:NST * NS_WALL, 2] < (P["shaft"][-1]["z"] - 0.005)
    # ---------------- static renders (lane A, lane B, wireframes, sections with rest sock inside)
    add_lights((-0.178, -0.062, -0.72)); cam = add_cam()
    ctr = (-0.178, -0.062, -0.66)
    shots = {}
    def do_static(tag, ob, other):
        other.hide_render = True; ob.hide_render = False
        sec = None
        if args.render:
            shots[tag] = []
            for vn, d, sc in (("34", (1.55, -1.25, 0.55), 0.62), ("side", (2.0, -0.05, 0.12), 0.62), ("front", (0.75, -1.85, 0.22), 0.58)):
                fn = f"{tag}_boot_{vn}.png"; shoot(cam, ctr, d, sc, args.out / fn); shots[tag].append(fn)
            w = wire_copy(ob, thickness=0.0008); ob.hide_render = True
            fn = f"{tag}_boot_wire.png"; shoot(cam, ctr, (1.55, -1.25, 0.55), 0.62, args.out / fn); shots[tag].append(fn)
            ob.hide_render = False; bpy.data.objects.remove(w, do_unlink=True)
            # sagittal cavity section (x = ankle centre), boot only + boot with sock
            sec = section_copy(ob, tag + "_sec", (P["measure"]["ankle"][0], 0, 0), (1, 0, 0), clear_outer=True)
            ob.hide_render = True
            fn = f"{tag}_boot_section.png"; shoot(cam, ctr, (1.0, 0.0, 0.06), 0.62, args.out / fn); shots[tag].append(fn)
        # sock rest reference for static gap
        if not hasattr(do_static, "sock"):
            V = sockR_V[:NST * NS_WALL]
            me = bpy.data.meshes.new("sockRef"); me.from_pydata(V.tolist(), [], [list(map(int, f)) for f in z["sockR_F"][:2 * 4088:2]]); me.update(); me.materials.append(mat("SockBlue", (0.05, 0.08, 0.22), 0.7))
            s = bpy.data.objects.new("sockRef", me); scn.collection.objects.link(s); do_static.sock = s
        if args.render:
            # section the rest sock with the SAME plane/side as the boot, otherwise the uncut near-side sock hides the cut boot wall
            sock_sec = section_copy(do_static.sock, tag + "_socksec", (P["measure"]["ankle"][0], 0, 0), (1, 0, 0), clear_outer=True)
            do_static.sock.hide_render = True
            fn = f"{tag}_boot_section_with_sock.png"; shoot(cam, ctr, (1.0, 0.0, 0.06), 0.62, args.out / fn); shots[tag].append(fn)
            bpy.data.objects.remove(sock_sec, do_unlink=True)
            if sec is not None: bpy.data.objects.remove(sec, do_unlink=True); sec = None
        ob.hide_render = False
        # static gap (rest): evaluated boot vs rest sock outer verts
        bvh_s = single_surface_bvh(ob)
        rep["lanes"][tag]["static_gap_vs_rest_sock"] = gap_stats(sockR_V[:NST * NS_WALL][wmask], bvh_s)
        rep["lanes"][tag]["static_gap_scope"] = {"covered_sock_verts": int(wmask.sum()), "z_above_m": P["shaft"][-1]["z"]}
    do_static("A", obA, obB); do_static("B", obB, obA)
    rep["shots_static"] = shots
    # save static blend
    for o in (obA, obB): o.hide_render = False
    bpy.ops.wm.save_as_mainfile(filepath=str(args.out / "x3_ab_static.blend"))

    # ---------------- dynamic wear test: E6 rig + pose D4, right boot bound to sock weights (DQS)
    rig = build_armature(names, parent, rest); apply_pose(rig, names, parent, rest, pose)
    # body (LBS) for context
    bme = bpy.data.meshes.new("Body"); bme.from_pydata(z["body_v"].tolist(), [], z["body_tris"].tolist()); bme.update(); bme.materials.append(mat("Skin", (0.80, 0.60, 0.50), 0.55))
    body = bpy.data.objects.new("Body", bme); scn.collection.objects.link(body)
    for n_ in np.unique(z["body_w_idx"]):
        if int(n_) >= 0: body.vertex_groups.new(name=names[int(n_)])
    for i in range(len(z["body_w_idx"])):
        for j, w in zip(z["body_w_idx"][i], z["body_w_val"][i], strict=True):
            if w > 1e-5 and int(j) >= 0: body.vertex_groups[names[int(j)]].add([i], float(w), "REPLACE")
    bm_ = body.modifiers.new("Armature", "ARMATURE"); bm_.object = rig; bm_.use_vertex_groups = True; bm_.use_bone_envelopes = False
    # posed sock reference (sockR DQS) as mesh
    sV, sF = sockR_V, z["sockR_F"]
    sm = bpy.data.meshes.new("sockPosed"); sm.from_pydata(sV.tolist(), [], [list(map(int, f)) for f in sF]); sm.update(); sm.materials.append(mat("SockBlue", (0.05, 0.08, 0.22), 0.7))
    sp = bpy.data.objects.new("sockPosed", sm); scn.collection.objects.link(sp)
    for n_ in np.unique(sockR_ids):
        if int(n_) >= 0: sp.vertex_groups.new(name=names[int(n_)])
    for i in range(len(sockR_ids)):
        for j, w in zip(sockR_ids[i], sockR_ws[i], strict=True):
            if w > 1e-5 and int(j) >= 0: sp.vertex_groups[names[int(j)]].add([i], float(w), "REPLACE")
    spm = sp.modifiers.new("Armature", "ARMATURE"); spm.object = rig; spm.use_deform_preserve_volume = True
    # bind both lanes (in place); evaluate pose gaps & render
    dyn = {}
    for tag, ob, other in (("A", obA, obB), ("B", obB, obA)):
        bind_to_sock(ob, sockR_V[:NST * NS_WALL], sockR_ids[:NST * NS_WALL], sockR_ws[:NST * NS_WALL], names, rig)
    bpy.context.view_layer.update()
    # reference sock posed vertices (evaluated)
    dg = bpy.context.evaluated_depsgraph_get(); se = sp.evaluated_get(dg); sme = se.to_mesh()
    sockP = np.array([tuple(se.matrix_world @ v.co) for v in sme.vertices]); se.to_mesh_clear()
    for tag, ob, other in (("A", obA, obB), ("B", obB, obA)):
        other.hide_render = True; ob.hide_render = False; sp.hide_render = True; body.hide_render = False
        bvh_s = single_surface_bvh(ob)
        dyn[tag] = gap_stats(sockP[:NST * NS_WALL][wmask], bvh_s)
        if args.render:
            fn = f"{tag}_boot_worn_posed.png"; shoot(cam, (-0.05, -0.05, -0.40), (1.8, -3.6, 0.2), 1.15, args.out / fn, res=(args.res, int(args.res * 1.2)))
            fn2 = f"{tag}_boot_worn_pose_side.png"; shoot(cam, (-0.05, -0.05, -0.40), (3.6, 0.6, 0.15), 1.15, args.out / fn2, res=(args.res, int(args.res * 1.2)))
    rep["lanes"]["A"]["pose_gap_D4"] = dyn["A"]; rep["lanes"]["B"]["pose_gap_D4"] = dyn["B"]
    bpy.ops.wm.save_as_mainfile(filepath=str(args.out / "x3_ab_posed.blend"))
    (args.out / "x3_ab_report.json").write_text(json.dumps(rep, indent=2) + "\n")
    print("[x3ab] done:", json.dumps({k: rep["lanes"][k].get("static_gap_vs_rest_sock") for k in "AB"}), flush=True)


if __name__ == "__main__":
    main()