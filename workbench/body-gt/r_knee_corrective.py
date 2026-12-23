"""R11: port the E8 corrective idea to the anime character (R-line) — fix the 60-deg collapse.

R10 measured the R-line knee and found the failure is *not* at 120 deg: at 60 deg the band
already compresses to s2_min 0.028 with 3.9% of triangles below 0.3 (a pinch), while 120 deg
reads 0.186 with 30 self-intersections. So the first corrective is authored at the angle that
actually breaks, not at the extreme.

Method (all Blender-native, no solver, no new engine):
  1. flex the knee to the authored angle about the skeleton hinge;
  2. add a CORRECTIVE_SMOOTH limited to a knee-band vertex group, sweep factor/iterations;
  3. un-skin the corrected pose back to rest with the LBS inverse (knee_corrective_math);
  4. store the delta as a shape key, weight it by a smoothstep ramp of the flexion angle;
  5. re-measure the same E8/E9 principal-stretch metrics — a corrective that does not move
     s2_min is not a fix, and a key that spoils 90/120 deg is not acceptable either.

Run:
    blender -b jk-girl-unified.blend --python r_knee_corrective.py -- --out out/r11 \
        [--authored 60] [--factors 0.6:6,0.9:10,0.45:12] [--only-metrics]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE)]
import knee_corrective_math as K  # noqa: E402
import r_knee_baseline as base  # noqa: E402

BAND_GROUP = "knee_corrective"


def args_from_blender() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=HERE / "out" / "r11")
    p.add_argument("--angles", default="0,30,60,90,120")
    p.add_argument("--authored", default="60", help="angle(s) the corrective is authored at (comma list)")
    p.add_argument("--ramp", choices=("plateau", "peak"), default="peak",
                   help="plateau holds the key above the authored angle; peak fades it out 30 deg later")
    p.add_argument("--factors", default="0.6:6,0.9:10,0.45:12", help="factor:iterations pairs")
    p.add_argument("--band", type=float, default=0.075)
    p.add_argument("--front-only", action="store_true",
                   help="restrict the corrective to the anterior/outer knee (E8's mask), leaving the "
                        "popliteal fold untouched")
    p.add_argument("--preserve-volume", action="store_true",
                   help="Armature modifier 'Preserve Volume' = dual-quaternion skinning (native checkbox)")
    p.add_argument("--subdivide", type=int, default=0,
                   help="apply N levels of Catmull-Clark on the body before measuring (adds knee loops)")
    p.add_argument("--smooth-delta", type=int, default=0,
                   help="Laplacian passes over the key delta inside the band (smooths a blocky corrective)")
    p.add_argument("--feather", type=float, default=0.0,
                   help="fraction of the band over which the key delta fades to zero (0 = hard edge)")
    p.add_argument("--only-metrics", action="store_true")
    p.add_argument("--render-method", default="auto",
                   help="which method row to render keyed; 'auto' prefers the composed row")
    p.add_argument("--res", type=int, default=520)
    return p.parse_args(argv)


def clear_pose(arm) -> float:
    if arm.animation_data:
        arm.animation_data_clear()
    for pbone in arm.pose.bones:
        pbone.matrix_basis.identity()
    bpy.context.view_layer.update()
    return max(float((arm.pose.bones[n].matrix.translation - Vector(arm.data.bones[n].head_local)).length)
               for n in arm.data.bones.keys())


def flex_sign_of(arm, hinge) -> float:
    """Same sign test as R10: the ankle must travel posterior and rise."""
    ankle = arm.pose.bones["J_Bip_L_Foot"]
    base.apply_flex(arm, hinge, 0.0)
    rest_ankle = np.array(ankle.matrix.translation, dtype=np.float64)
    scores = {}
    for sign in (+1.0, -1.0):
        base.apply_flex(arm, hinge, sign * 20.0)
        moved = np.array(ankle.matrix.translation, dtype=np.float64) - rest_ankle
        base.apply_flex(arm, hinge, 0.0)
        scores[sign] = float(-moved @ hinge["anterior"]) + float(moved[2])
    return max(scores, key=scores.get)


def raw_world_verts(obj) -> np.ndarray:
    """Un-evaluated world positions.

    Shape keys are stored on the raw mesh. This body carries a Geometry-Nodes modifier
    ("R3 Skin" sock shell) that displaces the evaluated mesh, so writing `evaluated rest + delta`
    into a key would bake the shell displacement in twice — measured as s1_max ~13x.
    """
    me = obj.data
    co = np.empty(len(me.vertices) * 3, dtype=np.float64)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    mv = np.array(obj.matrix_world, dtype=np.float64)
    return co @ mv[:3, :3].T + mv[:3, 3]


def smooth_field(delta: np.ndarray, verts: np.ndarray, tris: np.ndarray, passes: int) -> np.ndarray:
    """Laplacian-smooth a per-vertex field while keeping it zero outside `verts`.

    A corrective authored on 140 vertices of a 4.6k-vertex body comes out blocky: the raw CS
    delta carries a rigid chunk that pokes out of the popliteal fold. Smoothing the delta (not
    the mesh) keeps the measured pinch fixed while removing the poke.
    """
    n = int(max(tris.max(), verts.max())) + 1
    adj = [set() for _ in range(n)]
    for a, b, c in tris:
        for u, v in ((a, b), (b, c), (c, a)):
            adj[u].add(v)
            adj[v].add(u)
    inside = np.zeros(n, dtype=bool)
    inside[verts] = True
    field = np.zeros((n, 3), dtype=np.float64)
    field[verts] = delta
    for _ in range(int(passes)):
        neigh = field.copy()
        count = np.ones(n, dtype=np.float64)
        for v in verts:
            if adj[v]:
                neigh[v] = field[list(adj[v])].mean(0)
                count[v] = 1.0
        field = np.where(inside[:, None], 0.5 * field + 0.5 * neigh, 0.0)
    return field[verts]


def densify(body, levels: int) -> None:
    """Add real edge loops with a Catmull-Clark subdivision, applied to the cage.

    R11 concluded the 60-deg collapse is topology-limited (140 verts in the knee band) rather
    than mask-limited, so the honest next step is geometry: subdivide and then author the same
    corrective on the denser cage. Subdivision also interpolates the vertex groups, so the
    knee mask survives.
    """
    mod = body.modifiers.new("Densify", "SUBSURF")
    mod.subdivision_type = "CATMULL_CLARK"
    mod.levels = levels
    mod.render_levels = levels
    mod.use_limit_surface = False
    bpy.context.view_layer.update()
    with bpy.context.temp_override(object=body, active_object=body, selected_objects=[body]):
        bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.context.view_layer.update()


def to_space(points, M) -> np.ndarray:
    """(n,3) world points -> the space of matrix M (armature space lives behind a mirrored world)."""
    M = np.asarray(M, dtype=np.float64)
    return points @ M[:3, :3].T + M[:3, 3]


def anterior_tris(rest, tris, knee, anterior) -> np.ndarray:
    """Triangle centres on the anterior/outer side of the knee plane."""
    tc = rest[tris].mean(1)
    return ((tc - knee) @ np.asarray(anterior)) > 0.0


def band_mask(obj, rest, tris, knee, band_half, front_only=False, anterior=None):
    tc = rest[tris].mean(1)
    side = 1.0 if knee[0] > 0 else -1.0
    mask = (np.abs(tc[:, 2] - knee[2]) < band_half) & (tc[:, 0] * side > 0)
    if front_only:
        if anterior is None:
            raise ValueError("front_only needs the anterior direction")
        mask &= ((tc - knee) @ np.asarray(anterior)) > 0.0
    return mask, side


def vertex_weights(obj, arm, verts_idx):
    """(len(verts_idx), n_bones) armature weights for the requested vertices."""
    deform = [b.name for b in arm.data.bones]
    gi = {g.index: g.name for g in obj.vertex_groups}
    cols = {n: i for i, n in enumerate(deform)}
    W = np.zeros((len(verts_idx), len(deform)), dtype=np.float64)
    for row, vi in enumerate(verts_idx):
        for g in obj.data.vertices[int(vi)].groups:
            name = gi.get(g.group)
            if name in cols and g.weight > 0.0:
                W[row, cols[name]] = float(g.weight)
        total = W[row].sum()
        if total > 1e-9:
            W[row] /= total
    return W


def add_corrective(obj, factor, iters):
    vg = obj.vertex_groups.get(BAND_GROUP) or obj.vertex_groups.new(name=BAND_GROUP)
    mod = obj.modifiers.new("KneeCorrective", "CORRECTIVE_SMOOTH")
    mod.factor = factor
    mod.iterations = iters
    mod.scale = 1.0
    mod.rest_source = "ORCO"
    mod.smooth_type = "LENGTH_WEIGHTED"
    mod.use_only_smooth = False
    mod.vertex_group = vg.name
    mod.invert_vertex_group = False
    return mod


def remove_modifiers(obj, name):
    for mod in [m for m in obj.modifiers if m.name.startswith(name)]:
        obj.modifiers.remove(mod)


def main() -> int:
    a = args_from_blender()
    a.out.mkdir(parents=True, exist_ok=True)
    angles = [float(x) for x in a.angles.split(",") if x.strip()]
    authored_list = [float(x) for x in str(a.authored).split(",") if x.strip()]
    specs = []
    for token in a.factors.split(","):
        if token.strip():
            f, i = token.split(":")
            specs.append((float(f), int(i)))

    arm, body = base.pick()
    verts_before = len(body.data.vertices)
    if a.subdivide > 0:
        densify(body, a.subdivide)
    den = {"levels": a.subdivide, "verts_before": verts_before, "verts_after": len(body.data.vertices)}
    dqs = {"preserve_volume": False}
    if a.preserve_volume:
        for mod in body.modifiers:
            if mod.type == "ARMATURE":
                mod.use_deform_preserve_volume = True
                dqs["preserve_volume"] = True
        dqs["modifier"] = next((m.name for m in body.modifiers if m.type == "ARMATURE"), None)
    drift = clear_pose(arm)
    print(f"[r11] armature={arm.name} body={body.name} verts={len(body.data.vertices)} drift={drift*1000:.4f}mm")

    hinge = base.hinge_from_skeleton(arm)
    sign = flex_sign_of(arm, hinge)
    print(f"[r11] hinge knee={hinge['knee'].round(4)} lateral={hinge['lateral'].round(3)} flex_sign={sign:+.0f}")

    base.apply_flex(arm, hinge, 0.0)
    rest, tris = base.world_verts(body)
    raw_rest = raw_world_verts(body)
    print(f"[r11] evaluated verts={len(rest)} raw verts={len(raw_rest)}")
    assert len(rest) == len(raw_rest), "modifier stack changes vertex count; key authoring unsupported"
    # The METRIC band stays exactly the R10 definition (all 230 tris) so numbers remain
    # comparable; --front-only only narrows where the corrective is *authored*.
    band, side = band_mask(body, rest, tris, hinge["knee"], a.band)
    auth = band & anterior_tris(rest, tris, hinge["knee"], hinge["anterior"]) if a.front_only else band
    band_verts = np.unique(tris[auth])
    print(f"[r11] metric band tris={band.sum()}/{len(tris)}  authored tris={auth.sum()} verts={len(band_verts)}")

    vg = body.vertex_groups.get(BAND_GROUP) or body.vertex_groups.new(name=BAND_GROUP)
    vg.add([int(v) for v in band_verts], 1.0, "REPLACE")

    # optional spatial feather: a hard band edge makes the keyed delta jump from mm to 0
    # across one edge loop, which shows up as s1_max ~2.0 even when the pinch is fixed.
    feather = np.ones(len(band_verts), dtype=np.float64)
    if a.feather > 0:
        dist = np.abs(raw_rest[band_verts, 2] - hinge["knee"][2]) / a.band
        start = max(0.0, 1.0 - a.feather)
        feather = 1.0 - np.array([K.smoothstep((d - start) / max(1e-6, a.feather)) for d in dist])

    # skinning matrices of the authored pose, for every band vertex.
    # Everything below is done in ARMATURE space: this body's world matrix is a 180-deg
    # rotation (det +1 but axis-flipped), so skin matrices and world coordinates disagree
    # unless the points are mapped first — mixing them produced a 566 mm phantom delta.
    A = np.array(arm.matrix_world, dtype=np.float64)
    Ai = np.linalg.inv(A)
    W = vertex_weights(body, arm, band_verts)
    names = [b.name for b in arm.data.bones]
    rest_mats = np.stack([np.array(arm.data.bones[n].matrix_local, dtype=np.float64) for n in names])

    # sweep authored angle x corrective strength, keep every candidate's rest-space delta
    candidates = {}
    for authored in authored_list:
      base.apply_flex(arm, hinge, sign * authored)
      pose_mats = np.stack([np.array(arm.pose.bones[n].matrix, dtype=np.float64) for n in names])
      S = K.skin_matrices(W, pose_mats, rest_mats)
      posed_raw, _ = base.world_verts(body)
      for factor, iters in specs:
        base.apply_flex(arm, hinge, sign * authored)
        mod = add_corrective(body, factor, iters)
        posed_cs, _ = base.world_verts(body)
        remove_modifiers(body, "KneeCorrective")
        delta = K.rest_delta(to_space(posed_cs[band_verts], Ai), to_space(posed_raw[band_verts], Ai), S)
        # back to world displacement, then to a world-space delta on the raw mesh
        delta_local = delta * feather[:, None]
        if a.smooth_delta > 0:
            delta_local = smooth_field(delta_local, band_verts, tris, a.smooth_delta)
        delta_world = delta_local @ A[:3, :3].T
        recon = K.apply(S, to_space(posed_raw[band_verts], Ai) + delta)
        recon_err = float(np.linalg.norm(recon - to_space(posed_cs[band_verts], Ai), axis=1).max() * 1000.0)
        d = np.zeros_like(rest)
        d[band_verts] = delta_world
        candidates[f"a{authored:g}_f{factor:g}_i{iters}"] = d
        moved = float(np.linalg.norm(posed_cs[band_verts] - posed_raw[band_verts], axis=1).max())
        print(f"[r11] authored={authored:g} {factor:g}/{iters}: displacement {moved*1000:.2f} mm, "
              f"reconstruction error {recon_err:.3f} mm")

    # author shape keys and measure each
    if body.data.shape_keys:
        for kb in list(body.data.shape_keys.key_blocks)[1:]:
            if kb.name.startswith("R11_"):
                body.shape_key_remove(kb)
    else:
        body.shape_key_add(name="Basis")
    for tag, d in candidates.items():
        key = body.shape_key_add(name=f"R11_{tag}", from_mix=False)
        mwi = body.matrix_world.inverted()
        for i in range(len(raw_rest)):
            key.data[i].co = mwi @ Vector((raw_rest[i] + d[i]).tolist())
        key.value = 0.0

    def set_key(tag, value):
        set_keys({tag: value} if tag else {})

    def set_keys(weights: dict):
        for kb in body.data.shape_keys.key_blocks:
            if kb.name.startswith("R11_"):
                kb.value = float(weights.get(kb.name[len("R11_"):], 0.0))
        bpy.context.view_layer.update()

    def measure(weight_of):
        """weight_of(deg) -> {tag: weight}; every listed key contributes its delta."""
        out = {}
        for deg in angles:
            base.apply_flex(arm, hinge, sign * deg)
            set_keys(weight_of(deg))
            posed, t2 = base.world_verts(body)
            assert t2.shape == tris.shape
            row = base.stretch(rest, posed, tris, band)
            row["knee_band_self_intersections"] = base.band_self_intersections(posed, tris, band)
            out[str(int(deg))] = row
        base.apply_flex(arm, hinge, 0.0)
        set_keys({})
        return out

    report = {
        "schema": "r11-knee-corrective/v1",
        "mask": {"front_only": bool(a.front_only), "feather": a.feather},
        "densify": den,
        "skinning": dqs,
        "asset": {"blend": bpy.data.filepath, "armature": arm.name, "body": body.name,
                  "verts": int(len(body.data.vertices)), "tris_in_band": int(band.sum()),
                  "band_verts": int(len(band_verts)), "band_half_height_m": a.band},
        "hinge": {"knee": hinge["knee"].round(6).tolist(), "axis": hinge["lateral"].round(6).tolist(),
                  "flex_sign": sign, "authored_angle_deg": authored_list, "ramp": a.ramp},
        "pose_reset": {"max_bone_drift_mm": round(drift * 1000.0, 5), "band_side_sign": side},
        "methods": {},
    }
    def weight_at(tag, deg: float) -> float:
        authored = float(tag.split("_")[0][1:])
        w = peak_weight(deg, authored, a.ramp)
        return w

    report["methods"]["baseline"] = measure(lambda deg: {})
    for tag in candidates:
        report["methods"][tag] = measure(lambda deg, t=tag: {t: weight_at(t, deg)})
    # composed: every authored angle at once (a 60-deg key must not be steering the 120-deg pose —
    # the peak ramp already fades it out, which is what keeps the 90/120 rows identical to baseline)
    if len(candidates) > 1:
        # one key per authored angle: stacking every factor variant would triple the correction
        best_per_angle = {}
        for tag in candidates:
            angle = tag.split("_")[0]
            row = report["methods"][tag].get(str(int(float(angle[1:]))))
            if row is None:
                continue
            if angle not in best_per_angle or row["s2_min"] > report["methods"][best_per_angle[angle]][str(int(float(angle[1:])))]["s2_min"]:
                best_per_angle[angle] = tag
        report["combo_keys"] = sorted(best_per_angle.values())
        report["methods"]["combo"] = measure(
            lambda deg: {t: weight_at(t, deg) for t in report["combo_keys"] if weight_at(t, deg) > 0.0})

    b = report["methods"]["baseline"]
    print("[r11] baseline " + " ".join(f"{k}:s2min={v['s2_min']}/si={v['knee_band_self_intersections']}"
                                       for k, v in b.items()))
    for tag, rows in report["methods"].items():
        if tag == "baseline":
            continue
        print(f"[r11] {tag} " + " ".join(f"{k}:s2min={v['s2_min']}/p05={v['s2_p05']}/s1max={v['s1_max']}"
                                          f"/lt03={v['s2_lt03']}/si={v['knee_band_self_intersections']}"
                                          for k, v in rows.items()))
    (a.out / "r11_knee_corrective.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    if not a.only_metrics:
        if a.render_method != "auto":
            best = a.render_method
        elif "combo" in report["methods"]:
            best = "combo"
        else:
            best = min(candidates, key=lambda tag: _score(report, tag))
        report["best"] = best
        (a.out / "r11_knee_corrective.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        shoot(a, arm, body, hinge, sign, side, angles, set_keys, best, candidates)
    print("[r11] done ->", a.out)
    return 0


def key_weights_at(method: str, deg: float, candidates, ramp: str) -> dict:
    """Weight per shape key for one method row at one flexion angle."""
    if method == "baseline":
        return {}
    tags = list(candidates) if method == "combo" else [method]
    out = {}
    for tag in tags:
        w = peak_weight(deg, float(tag.split("_")[0][1:]), ramp)
        if w > 0.0:
            out[tag] = w
    return out


def shoot(a, arm, body, hinge, sign, side, angles, set_keys, best, candidates):
    """Baseline row (key off) and best-row (key on) under one camera and light setup.

    Other meshes (boots, sock shell, skirt) are hidden: this evidence is about the body's knee
    surface, and the boot cuff otherwise dominates the silhouette.
    """
    hidden = [o for o in bpy.data.objects if o.type == "MESH" and o is not body and not o.hide_render]
    for ob in hidden:
        ob.hide_render = True
    apply = lambda deg: base.apply_flex(arm, hinge, sign * deg)  # noqa: E731
    base.render_shots(arm, body, hinge["knee"], side, a.out, angles, sign, a.res, apply,
                      prefix="r11_base", before_shot=lambda deg: set_keys({}))
    base.render_shots(arm, body, hinge["knee"], side, a.out, angles, sign, a.res, apply,
                      prefix="r11_keyed", before_shot=lambda deg: set_keys(key_weights_at(best, deg, candidates, a.ramp)))
    for ob in hidden:
        ob.hide_render = False


def peak_weight(deg: float, authored: float, mode: str = "peak", fade: float = 30.0) -> float:
    """Key weight as a function of flexion.

    Off below authored-20 deg, 1 at the authored angle. `plateau` keeps it at 1 above that
    (right for angles beyond the authored one), `peak` fades it back to 0 over the next
    `fade` degrees so a 60-deg correction is not still steering the 120-deg pose.
    """
    window = max(1.0, authored - 20.0)
    if deg <= window:
        return 0.0
    w = K.ramp(deg - window, authored - window)
    if mode == "peak" and deg > authored:
        w *= 1.0 - K.ramp(deg - authored, fade)
    return max(0.0, min(1.0, w))


def _score(report, tag):
    rows = report["methods"].get(tag, {})
    if not rows:
        return 1e9
    worst = min(float(r["s2_min"]) for r in rows.values())
    pinches = sum(int(r["s2_lt03"] > 0) for r in rows.values())
    si = sum(int(r["knee_band_self_intersections"]) for r in rows.values())
    return (-worst) + 0.5 * pinches + 0.001 * si


if __name__ == "__main__":
    raise SystemExit(main())