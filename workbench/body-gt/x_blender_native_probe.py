"""X1 (30-min exploration): mature-workflow vs E6 baseline, native-Blender comparison probe.

Loads out/e6/char/e6_character.npz and renders TWO outfits side by side in the same scene / same pose:
  E6 baseline : double-wall sock, surface-interp skirt weights, boot calf shaft only, skirt single wall
  Native-B    : single outer sock wall + Solidify(2 mm, inward, rim) + Armature(DQS)
  Native-C    : skirt weights = torso-dominant gradient (leg share 0 -> 0.45 at hem, symmetric L/R blend) + Solidify 1.5 mm
  Native-C2   : boot = calf shaft + foot upper derived from the single sock shell below the shaft (Solidify 1.2 mm outward)
No geometry is regenerated in NumPy; all edits are Blender modifiers / weight rules on the existing E6 meshes.

Run: blender -b -t 4 --factory-startup --python-exit-code 1 -P workbench/body-gt/x_blender_native_probe.py -- \
        --npz workbench/body-gt/out/e6/char/e6_character.npz --out workbench/body-gt/out/e6/x1
"""
import argparse
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from e6_blender_character import build_armature, apply_pose  # noqa: E402


def make_mesh(name, V, F, names, ids, ws, rig, mats, fmat=None, dqs=True, smooth=True, weights=None):
    """weights=(ids,ws) overrides ids/ws (already top-8 compressed)."""
    Fl = [list(map(int, f)) for f in F]
    me = bpy.data.meshes.new(name); me.from_pydata(V.tolist(), [], Fl); me.update()
    for m in mats: me.materials.append(m)
    if fmat is not None:
        for poly, mi in zip(me.polygons, fmat):
            poly.material_index = int(mi)
    ob = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(ob)
    w_ids, w_ws = (ids, ws) if weights is None else weights
    for n in np.unique(w_ids):
        if int(n) >= 0:
            ob.vertex_groups.new(name=names[int(n)])
    for i in range(len(w_ids)):
        for j, w in zip(w_ids[i], w_ws[i], strict=True):
            if w > 1e-5 and int(j) >= 0:
                ob.vertex_groups[names[int(j)]].add([i], float(w), "REPLACE")
    mod = ob.modifiers.new("Armature", "ARMATURE"); mod.object = rig
    mod.use_deform_preserve_volume = bool(dqs); mod.use_vertex_groups = True; mod.use_bone_envelopes = False
    if smooth:
        for p_ in me.polygons: p_.use_smooth = True
    return ob


def compress_top8(W, k=8):
    """W: (n, nbones) dense -> (idx (n,k), val (n,k)) with -1 padding."""
    n, nb = W.shape
    idx = np.full((n, k), -1, dtype=np.int64); val = np.zeros((n, k), dtype=np.float32)
    for i in range(n):
        nz = np.nonzero(W[i] > 1e-5)[0]
        if len(nz) > k:
            nz = nz[np.argsort(-W[i, nz])[:k]]
            w = W[i, nz] / W[i, nz].sum()
        else:
            w = W[i, nz]
        idx[i, :len(nz)] = nz; val[i, :len(nz)] = w
    return idx, val


def dense_w(ids, ws, nb):
    W = np.zeros((len(ids), nb), dtype=np.float64)
    for i in range(len(ids)):
        for j, w in zip(ids[i], ws[i], strict=True):
            if w > 1e-6 and int(j) >= 0:
                W[i, int(j)] += float(w)
    return W


def eval_verts(ob):
    dg = bpy.context.evaluated_depsgraph_get(); eo = ob.evaluated_get(dg); em = eo.to_mesh()
    try:
        v = np.asarray([tuple(eo.matrix_world @ vv.co) for vv in em.vertices], dtype=np.float64)
        f = [tuple(p.vertices) for p in em.polygons]
    finally:
        eo.to_mesh_clear()
    return v, f


def skirt_pokes(body_V, skirt_V, skirt_F):
    """Body verts in the skirt's vertical band whose outward horizontal ray misses the skirt surface."""
    tris = []
    for f in skirt_F:
        if len(f) == 3: tris.append(tuple(f))
        else:
            tris.append((f[0], f[1], f[2])); tris.append((f[0], f[2], f[3]))
    bvh = BVHTree.FromPolygons([tuple(p) for p in skirt_V], tris)
    zlo, zhi = skirt_V[:, 2].min() + 0.012, skirt_V[:, 2].max() - 0.008
    r = np.hypot(body_V[:, 0], body_V[:, 1])
    sel = (body_V[:, 2] > zlo) & (body_V[:, 2] < zhi) & (r < 0.17) & (r > 0.02)
    poke = []
    for p in body_V[sel]:
        d = Vector((p[0], p[1], 0.0)); d.normalize()
        hit = bvh.ray_cast(Vector((float(p[0]), float(p[1]), float(p[2]))), d, 0.5)
        if hit[0] is None:
            poke.append(p)
    return int(sel.sum()), int(len(poke))


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    ap = argparse.ArgumentParser(); ap.add_argument("--npz", type=Path, required=True); ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--samples", type=int, default=24); ap.add_argument("--res", type=int, default=720)
    ap.add_argument("--render", action="store_true"); ap.add_argument("--only-native", action="store_true")
    args = ap.parse_args(argv); args.out.mkdir(parents=True, exist_ok=True)
    z = np.load(args.npz, allow_pickle=True)
    names = z["names"].tolist(); parent = z["parents"].tolist(); rest = z["rest"]; pose = z["pose"]; nb = len(names)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    rig = build_armature(names, parent, rest); apply_pose(rig, names, parent, rest, pose)
    scn = bpy.context.scene
    scn.render.engine = "CYCLES"; scn.cycles.device = "CPU"; scn.cycles.samples = args.samples; scn.cycles.use_denoising = True
    scn.render.resolution_x = args.res; scn.render.resolution_y = int(args.res * 1.25)
    world = bpy.data.worlds.new("W"); scn.world = world; world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.86, 0.88, 0.92, 1.0); world.node_tree.nodes["Background"].inputs[1].default_value = 0.55
    try: scn.view_settings.view_transform = "AgX"
    except Exception: pass

    def mat(name, rgb, rough=0.6, metal=0.0):
        m = bpy.data.materials.new(name); m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]; b.inputs["Base Color"].default_value = (*rgb, 1.0); b.inputs["Roughness"].default_value = rough
        if "Metallic" in b.inputs: b.inputs["Metallic"].default_value = metal
        return m

    M = {"skin": mat("Skin", (0.80, 0.60, 0.50), 0.55), "sock": mat("SockNavy", (0.028, 0.045, 0.135), 0.8), "white": mat("White", (0.82, 0.82, 0.80), 0.8),
         "boot": mat("BootBrown", (0.055, 0.032, 0.02), 0.42), "lining": mat("Lining", (0.02, 0.018, 0.015), 0.8),
         "skirt": mat("SkirtNavy", (0.03, 0.045, 0.14), 0.85), "sole": mat("SoleRubber", (0.012, 0.012, 0.014), 0.7), "floor": mat("Floor", (0.55, 0.57, 0.61), 0.9)}
    spec = {"sockR": [M["sock"], M["white"], M["sock"]], "sockL": [M["sock"], M["white"], M["sock"]],
            "bootR": [M["boot"], M["white"], M["lining"]], "bootL": [M["boot"], M["white"], M["lining"]],
            "skirt": [M["skirt"], M["white"], M["skirt"]]}

    # ---- body (LBS as E6) ----
    me = bpy.data.meshes.new("Body"); me.from_pydata(z["body_v"].tolist(), [], z["body_tris"].tolist()); me.update(); me.materials.append(M["skin"])
    body = bpy.data.objects.new("Body", me); scn.collection.objects.link(body)
    for n in np.unique(z["body_w_idx"]):
        if int(n) >= 0: body.vertex_groups.new(name=names[int(n)])
    for i in range(len(z["body_w_idx"])):
        for j, w in zip(z["body_w_idx"][i], z["body_w_val"][i], strict=True):
            if w > 1e-5 and int(j) >= 0: body.vertex_groups[names[int(j)]].add([i], float(w), "REPLACE")
    mod = body.modifiers.new("Armature", "ARMATURE"); mod.object = rig; mod.use_vertex_groups = True; mod.use_bone_envelopes = False

    # ---- E6 baseline objects (as e6_blender_character) ----
    base = {}
    for k, mats in spec.items():
        base[k] = make_mesh("e6_" + k, z[f"{k}_V"], z[f"{k}_F"], names, z[f"{k}_w_idx"], z[f"{k}_w_val"], rig, mats, z[f"{k}_fmat"], dqs=True)
    bodyV, _ = eval_verts(body)

    # ---- Native-B: single outer wall sock + Solidify ----
    nat = {}; rep = {"route_B_sock": {}, "route_C_skirt": {}, "route_C2_boot": {}}
    for k in ("sockR", "sockL"):
        F = z[f"{k}_F"]; fmat = z[f"{k}_fmat"]
        nwall = 2 * 4088  # 8176 wall quads (even=outer, odd=inner), 56 cuff rims, then 56 outer + 56 inner cap tris
        outer_q = np.arange(0, nwall, 2)
        cap_out = np.arange(nwall + 56, nwall + 56 + 56)
        used_faces = np.concatenate([outer_q, cap_out])
        V = z[f"{k}_V"]
        used_v = np.unique(np.concatenate([F[i] for i in used_faces]))
        remap = -np.ones(len(V), dtype=np.int64); remap[used_v] = np.arange(len(used_v))
        V1 = V[used_v]; F1 = [[int(remap[v]) for v in F[i]] for i in used_faces]; fm1 = fmat[used_faces]
        wi = z[f"{k}_w_idx"][used_v]; wv = z[f"{k}_w_val"][used_v]
        ob = make_mesh(f"{k}_single", V1, F1, names, wi, wv, rig, spec[k], fm1, dqs=True)
        sol = ob.modifiers.new("Solidify", "SOLIDIFY"); sol.thickness = 0.002; sol.offset = -1.0; sol.use_rim = True
        sol.use_even_offset = False; sol.material_offset = 2; sol.material_offset_rim = 2
        nat[k + "_single"] = ob
        ev, ef = eval_verts(ob)
        # native outer wall vs E6 stored outer wall (first 4144 verts of sockR_V/ S) -- Solidify keeps original verts first
        n_out = int((remap[used_v] < 4144).sum())
        err = float(np.linalg.norm(ev[:n_out] - z[f"{k}_S"][used_v[remap[used_v] < 4144]], axis=1).max() * 1000)
        rep["route_B_sock"][k] = {"E6_verts": int(len(V)), "E6_faces": int(len(F)), "single_verts": int(len(V1)), "single_faces": int(len(F1)),
                                  "modifier_eval_verts": int(len(ev)), "modifier_eval_faces": int(len(ef)),
                                  "outer_wall_err_vs_E6_mm": round(err, 4), "solidify_mm": 2.0}

    # ---- Native-C: skirt weights (torso-dominant gradient) + Solidify ----
    Vsk = z["skirt_V"]; Fsk = z["skirt_F"]; fmsk = z["skirt_fmat"]
    W = dense_w(z["skirt_w_idx"], z["skirt_w_val"], nb); W /= np.maximum(W.sum(1, keepdims=True), 1e-9)
    zmax, zmin = Vsk[:, 2].max(), Vsk[:, 2].min()
    t = (zmax - Vsk[:, 2]) / (zmax - zmin)                      # 0 waist -> 1 hem
    s = np.clip((t - 0.25) / 0.65, 0, 1); leg_share = 0.45 * (3 * s ** 2 - 2 * s ** 3)
    torso_idx = [i for i, n in enumerate(names) if n.startswith("spine") or n in ("pelvis.L", "pelvis.R")]
    legL_idx = [i for i, n in enumerate(names) if n.endswith(".L") and n.startswith(("upperleg", "lowerleg", "foot", "toe"))]
    legR_idx = [i for i, n in enumerate(names) if n.endswith(".R") and n.startswith(("upperleg", "lowerleg", "foot", "toe"))]
    def norm_rows(Mx):
        ssum = Mx.sum(1, keepdims=True); return np.where(ssum > 1e-6, Mx / np.maximum(ssum, 1e-9), 0.0)
    Wt = norm_rows(W[:, torso_idx]); Wl = W[:, legL_idx].copy(); Wr = W[:, legR_idx].copy()
    # damp shin/foot share inside skirt leg part (skirt should mostly follow thigh)
    for Mx, idx in ((Wl, legL_idx), (Wr, legR_idx)):
        for c, gi in enumerate(idx):
            if names[gi].startswith(("lowerleg", "foot", "toe")): Mx[:, c] *= 0.40
    Wl = norm_rows(Wl); Wl[Wl.sum(1) == 0, 0] = 1.0; Wr = norm_rows(Wr); Wr[Wr.sum(1) == 0, 0] = 1.0
    fl = 0.5 * (1.0 + np.tanh(Vsk[:, 0] / 0.05))                # left leg = +x side
    Wnew = np.zeros((len(Vsk), nb))
    Wnew[:, torso_idx] = (1 - leg_share)[:, None] * Wt
    Wnew[:, legL_idx] = (leg_share * fl)[:, None] * Wl
    Wnew[:, legR_idx] = (leg_share * (1 - fl))[:, None] * Wr
    Wnew /= Wnew.sum(1, keepdims=True)
    idx_n, val_n = compress_top8(Wnew)
    # ---- Native-C fit: rest-pose clearance pass == Shrinkwrap(Outside) on the rest body (margin 4 mm) ----
    bx = np.concatenate([np.asarray(f) for f in z["body_tris"]])
    btris = bx.reshape(-1, 3)
    bvh_rest = BVHTree.FromPolygons([tuple(v) for v in z["body_v"]], [tuple(int(i) for i in t) for t in btris])
    top_ring = Vsk[:, 2] > zmax - 1e-4
    cx, cy = float(Vsk[top_ring, 0].mean()), float(Vsk[top_ring, 1].mean())
    Vfit = Vsk.copy(); pushed = 0; push_max = 0.0; margin = 0.004
    for i, p in enumerate(Vsk):
        dx, dy = p[0] - cx, p[1] - cy; r = math.hypot(dx, dy)
        if r < 1e-6: continue
        ux, uy = dx / r, dy / r
        hit = bvh_rest.ray_cast(Vector((cx + 0.5 * ux, cy + 0.5 * uy, float(p[2]))), Vector((-ux, -uy, 0.0)), 1.0)
        if hit[0] is None: continue
        rb = math.hypot(hit[0].x - cx, hit[0].y - cy)
        if rb > 0.22: continue            # ignore arms / non-torso hits
        if r < rb + margin:
            d = (rb + margin) - r; pushed += 1; push_max = max(push_max, d)
            Vfit[i] = (cx + (rb + margin) * ux, cy + (rb + margin) * uy, p[2])
    rep["route_C_skirt"]["rest_fit"] = {"method": "ray from axis on rest body (Shrinkwrap OUTSIDE equivalent)", "margin_mm": margin * 1000,
                                        "verts_pushed": pushed, "max_push_mm": round(push_max * 1000, 2), "axis_xy": [round(cx, 4), round(cy, 4)]}
    sk_new = make_mesh("skirt_v2", Vfit, Fsk, names, idx_n, val_n, rig, spec["skirt"], fmsk, dqs=True)
    sol = sk_new.modifiers.new("Solidify", "SOLIDIFY"); sol.thickness = 0.0015; sol.offset = -1.0; sol.use_rim = True
    sol.material_offset = 0; sol.material_offset_rim = 1
    nat["skirt_v2"] = sk_new
    rep["route_C_skirt"].update({"weights": "torso-dominant; leg_share 0 at waist -> 0.45 at hem (smoothstep t 0.25..0.90); left/right leg = tanh(x/0.05) cross-fade; lowerleg/foot x0.40; top-8",
                                 "solidify_mm": 1.5, "leg_share_at_t": {f"{x:.2f}": round(float(0.45 * (3 * np.clip((x - 0.25) / 0.65, 0, 1) ** 2 - 2 * np.clip((x - 0.25) / 0.65, 0, 1) ** 3)), 3) for x in (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)}})

    # ---- Native-C2: complete boot = calf shaft + foot upper wrapping the sock foot (Solidify outward) ----
    for k in ("bootR", "bootL"):
        sk = "sockR" if k.endswith("R") else "sockL"
        Vb = z[f"{k}_V"]; zb = Vb[:, 2]
        single = nat[sk + "_single"]; V1 = np.asarray([tuple(v.co) for v in single.data.vertices]); F1 = [tuple(p.vertices) for p in single.data.polygons]
        # sock outer faces that live below the shaft's lower rim (+ overlap) -> foot cover
        cut = float(zb.min()) + 0.045
        fsel = [i for i, f in enumerate(F1) if max(V1[v][2] for v in f) < cut]
        used = np.unique(np.concatenate([F1[i] for i in fsel])); remap = -np.ones(len(V1), dtype=np.int64); remap[used] = np.arange(len(used))
        Vs = V1[used]; Fs = [[int(remap[v]) for v in F1[i]] for i in fsel]
        wi1 = z[sk + "_w_idx"]; wv1 = z[sk + "_w_val"]
        # weights of single sock were built on compacted V (used_v); rebuild mapping from compacted single index to npz index
        # (single V1 order == npz used_v order) -> recover via coordinate match
        Vn = z[sk + "_V"]; d2 = ((Vn[None, :, :] - Vs[:, None, :]) ** 2).sum(-1); npz_idx = d2.argmin(1)
        assert d2[np.arange(len(Vs)), npz_idx].max() < 1e-12
        # smooth away toes (boot last look): Laplacian-style smooth on the foot shell, clamp sole flat at zmin
        zsmin = float(Vs[:, 2].min())
        # 1) numpy Laplacian smooth (erases toes -> boot-last look; boundary verts pinned)
        nV = len(Vs); adj = [set() for _ in range(nV)]
        for f in Fs:
            for a in f:
                for b_ in f:
                    if a != b_: adj[a].add(b_)
        is_b = np.zeros(nV, bool)
        for f in Fs:
            for a in f: is_b[a] = True
        is_b = np.array([len(adj[i]) < 4 or Vs[i][2] > cut - 0.012 for i in range(nV)])
        S = Vs.copy()
        for _ in range(10):
            Sn = S.copy()
            for i in range(nV):
                if is_b[i] or not adj[i]: continue
                nb = list(adj[i]); Sn[i] = 0.25 * S[i] + 0.75 * np.mean(S[nb], axis=0)
            S = Sn
        # 2) shrinkwrap-outside equivalent: keep every shoe vert >= 4 mm outside the sock shell along the sock normal
        bvh_sock = BVHTree.FromPolygons([tuple(v) for v in V1], F1)
        pushed_b = 0
        for i in range(nV):
            loc, nrm, _, _ = bvh_sock.find_nearest(Vector(tuple(S[i])), 0.05)
            if loc is None: continue
            sd = float(np.dot(S[i] - np.array(loc), np.array(nrm)))
            if sd < 0.004:
                S[i] = np.array(loc) + np.array(nrm) * 0.004; pushed_b += 1
        Vs = S
        ob = make_mesh(f"{k}_shoe", Vs, Fs, names, wi1[npz_idx], wv1[npz_idx], rig, [M["boot"], M["white"], M["boot"]], None, dqs=True)
        sol = ob.modifiers.new("Solidify", "SOLIDIFY"); sol.thickness = 0.002; sol.offset = 1.0; sol.use_rim = True; sol.material_offset = 0; sol.material_offset_rim = 0
        nat[k + "_shoe"] = ob
        # sole: faces near the ground -> flat slab 10 mm thick, dark rubber
        fsole = [i for i, f in enumerate(Fs) if max(Vs[v][2] for v in f) < zsmin + 0.030]
        used2 = np.unique(np.concatenate([Fs[i] for i in fsole])); rm2 = -np.ones(len(Vs), dtype=np.int64); rm2[used2] = np.arange(len(used2))
        V2 = Vs[used2].copy(); V2[:, 2] = zsmin + 0.002
        F2 = [[int(rm2[v]) for v in Fs[i]] for i in fsole]
        sole = make_mesh(f"{k}_sole", V2, F2, names, wi1[npz_idx[used2]], wv1[npz_idx[used2]], rig, [M["sole"], M["sole"], M["sole"]], None, dqs=True)
        ss = sole.modifiers.new("Solidify", "SOLIDIFY"); ss.thickness = 0.012; ss.offset = 1.0; ss.use_rim = True; ss.use_flip_normals = True
        nat[k + "_sole"] = sole
        rep["route_C2_boot"][k] = {"shaft_z": [round(float(zb.min()), 4), round(float(zb.max()), 4)], "shoe_cut_z": round(cut, 4),
                                   "shoe_verts": int(len(Vs)), "shoe_faces": int(len(Fs)), "smooth_iter": 10, "shrinkwrap_margin_mm": 4.0, "verts_pushed": pushed_b, "solidify_mm": 2.0, "offset": "outward",
                                   "sole_faces": int(len(F2)), "sole_mm": 12.0}

    # ---- geometry pokes (posed, native) ----
    skirtV_new, skirtF_new = eval_verts(nat["skirt_v2"])  # includes solidified inner shell; pokes use full set
    skirtV_old, skirtF_old = eval_verts(base["skirt"])
    nsel, poke_new = skirt_pokes(bodyV, skirtV_new, skirtF_new)
    _, poke_old = skirt_pokes(bodyV, skirtV_old, skirtF_old)
    rep["skirt_pokes"] = {"body_verts_in_band": nsel, "E6_baseline_poke": poke_old, "native_C_poke": poke_new}
    print("[x1] pokes:", rep["skirt_pokes"], flush=True)

    # ---- floor / lights / camera ----
    zmin_b = float(z["body_v"][:, 2].min())
    fm = bpy.data.meshes.new("Floor"); fm.from_pydata([(-3, -3, zmin_b - 0.002), (3, -3, zmin_b - 0.002), (3, 3, zmin_b - 0.002), (-3, 3, zmin_b - 0.002)], [], [(0, 1, 2, 3)]); fm.update(); fm.materials.append(M["floor"])
    floor = bpy.data.objects.new("Floor", fm); scn.collection.objects.link(floor)
    sun_d = bpy.data.lights.new("Sun", "SUN"); sun_d.energy = 1.7; sun_d.angle = math.radians(10)
    sun = bpy.data.objects.new("Sun", sun_d); scn.collection.objects.link(sun); sun.rotation_euler = (math.radians(52), 0, math.radians(35))
    fill_d = bpy.data.lights.new("Fill", "AREA"); fill_d.energy = 70; fill_d.size = 3.5
    fill = bpy.data.objects.new("Fill", fill_d); scn.collection.objects.link(fill); fill.location = (-2.8, -2.8, 0.8)
    fill.rotation_euler = (Vector((0, 0, -0.2)) - fill.location).to_track_quat("-Z", "Y").to_euler()
    cam_d = bpy.data.cameras.new("Cam"); cam = bpy.data.objects.new("Cam", cam_d); scn.collection.objects.link(cam); scn.camera = cam; cam_d.type = "ORTHO"

    def set_vis(native):
        for k, o in base.items():
            o.hide_render = native and k in ("skirt",)
            if native and k in ("sockR", "sockL"): o.hide_render = True
        for k, o in nat.items():
            o.hide_render = not native
    views = [("back", Vector((-0.02, 0.0, -0.20)), Vector((-1.8, 4.0, 0.18)), 1.18),
             ("front", Vector((-0.02, 0.0, -0.20)), Vector((1.8, -4.0, 0.18)), 1.18),
             ("boots", Vector((-0.03, 0.0, -0.62)), Vector((2.2, -3.4, 0.05)), 0.66),
             ("hem", Vector((-0.02, -0.01, -0.02)), Vector((2.4, 3.2, 0.30)), 0.62)]
    shots = []
    if args.render:
        for vn, ctr, loc, scale in views:
            variants = (("native", True),) if args.only_native else (("e6", False), ("native", True))
            for tag, native in variants:
                set_vis(native)
                cam_d.ortho_scale = scale; cam.location = ctr + loc; cam.rotation_euler = (ctr - cam.location).to_track_quat("-Z", "Y").to_euler()
                fn = f"x1_{vn}_{tag}.png"; scn.render.filepath = str(args.out / fn); bpy.ops.render.render(write_still=True); shots.append(fn)
    rep["shots"] = shots; rep["samples"] = args.samples; rep["res"] = args.res
    rep["objects_eval_counts"] = {o.name: len(o.data.polygons) for o in scn.objects if o.type == "MESH"}
    (args.out / "x_native_report.json").write_text(json.dumps(rep, indent=2) + "\n")
    print("[x1] report:", json.dumps(rep)[:1500], flush=True)


if __name__ == "__main__":
    main()