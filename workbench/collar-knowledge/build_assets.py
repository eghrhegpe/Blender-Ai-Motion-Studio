# -*- coding: utf-8 -*-
"""L7 folded-collar knowledge: three assets + four negative controls + one human route.

Assets
  Collar_Shirt   open-front shirt collar   (closed fold section swept on a garment-measured collar line)
  Collar_Sailor  wide tapered sailor flap  (same section, per-point radii = wider back flap)
  Cuff_Sleeve    sleeve cuff               (same section on a limb frame; only the frame and tilt change)

Negative controls (must fail exactly one gate each)
  NC_FlatStand   stand 1.5 mm      -> stand_ok False
  NC_SunkCollar  bias -9 mm        -> fit_ok False (root-outside penetration)
  NC_Overfold    drop -12 mm       -> self_intersections > 0
  NC_OpenSheet   open profile      -> closed_manifold False

Human route
  mesh circle (no cap) -> edit-mode extrude/scale/move rings -> SOLIDIFY left unapplied.

Run:
  /home/user/bin/blender -b -P workbench/collar-knowledge/build_assets.py -- \
      --out-dir /home/user/motion-studio-sockboots/build/collar-knowledge
"""
from __future__ import annotations
import argparse, json, math, os, sys
from datetime import datetime, timezone
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

HERE = Path(__file__).resolve().parent
for p in (HERE, HERE.parent / "modeling-knowledge", HERE.parent / "curve-knowledge"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import collar_lib as clb
import curve_lib as cl
import mk_lib as mk

CHAR = "/home/user/motion-studio-sockboots/build/round5/jk-girl-unified.blend"
OUT_DEFAULT = "/home/user/motion-studio-sockboots/build/collar-knowledge"

# --- collar line measurement parameters (metres) --------------------------------
COLLAR_Z0 = 1.326
COLLAR_CLEARANCE_MM = 6.0
FRONT_GAP_DEG = 72.0
CUFF_CENTER = (0.205, 0.0, 1.257)
CUFF_AXIS = (1.0, 0.0, 0.0)
CUFF_RADIUS_MM = 63.0      # kept only as the nominal radius reported in the doc
CUFF_TILT_DEG = 90.0

SPECS = {
    "collar_shirt": dict(
        name="Collar_Shirt", kind="open", section=dict(stand_mm=12.0, fold_mm=7.0, fall_mm=26.0,
                                                       drop_mm=18.0, thickness_mm=1.4),
        lean_deg=12.0, clearance_mm=COLLAR_CLEARANCE_MM, resolution_u=16,
        radius_profile=[0.55, 0.72, 0.88] + [1.0] * 8 + [0.88, 0.72, 0.55],
        mat="cotton_white",
        role="shirt collar: stand + roll + fall, open at the placket",
    ),
    "collar_sailor": dict(
        name="Collar_Sailor", kind="open", section=dict(stand_mm=9.0, fold_mm=6.0, fall_mm=34.0,
                                                        drop_mm=12.0, thickness_mm=1.4),
        lean_deg=16.0, clearance_mm=COLLAR_CLEARANCE_MM + 1.0, resolution_u=16,
        radius_profile=[0.50, 0.66, 0.84, 0.98] + [1.28] * 6 + [0.98, 0.84, 0.66, 0.50],
        mat="navy_wool",
        role="sailor flap: same section, wider/flatter fall at the back",
    ),
    "cuff_sleeve": dict(
        name="Cuff_Sleeve", kind="closed_circle", section=dict(stand_mm=10.0, fold_mm=5.0,
                                                               fall_mm=14.0, drop_mm=7.0,
                                                               thickness_mm=1.2),
        lean_deg=8.0, clearance_mm=0.0, resolution_u=12, radius_profile=[1.0] * 16,
        tilt_deg=90.0, mat="cotton_white",
        role="turned sleeve cuff: same section, reference frame is the arm axis",
    ),
}


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def ensure_coll(name):
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(c)
    return c


def build_materials():
    return {
        "cotton_white": mk.make_material("MK_Collar_CottonWhite", (0.855, 0.855, 0.875),
                                         roughness=0.74),
        "navy_wool": mk.make_material("MK_Collar_NavyWool", (0.055, 0.075, 0.145),
                                      roughness=0.82),
        "control": mk.make_material("MK_Collar_Control", (0.72, 0.13, 0.11), roughness=0.55),
        "human": mk.make_material("MK_Collar_HumanRoute", (0.30, 0.32, 0.44), roughness=0.68),
    }


def collar_line(n=24):
    loop, info = clb.ring_loop(COLLAR_Z0, n=n, clearance_mm=COLLAR_CLEARANCE_MM)
    return loop, info


def build_one(key, coll, mats, loop, info, profiles_coll):
    sp = SPECS[key]
    sec = dict(sp["section"])
    sec["clearance_mm"] = sp["clearance_mm"]
    if sp["kind"] == "open":
        pts = clb.open_front(loop, gap_deg=FRONT_GAP_DEG, resample=len(sp["radius_profile"]))
        cyclic = False
    else:
        # NOTE: a *fitted* (non-circular) loop was tried and rejected -- see
        # docs/COLLAR-KNOWLEDGE.md 8.3.  On a path whose radius varies by ~20 mm the sweep
        # frame rotates, so the fold's fall side dives into the sleeve: 200 pairs at REST
        # vs 0 for the plain circle.  The circle stays as the shipped reference frame.
        pts = clb.circle_loop(CUFF_CENTER, CUFF_AXIS, CUFF_RADIUS_MM,
                              n=len(sp["radius_profile"]))
        cuff_loop_info = None
        cyclic = True
    tilts = [sp.get("tilt_deg", 0.0)] * len(pts)
    ob, prof = clb.build_collar(sp["name"], coll, mats[sp["mat"]], loop_points=pts,
                                radius_keys=sp["radius_profile"], tilt_deg_keys=tilts,
                                resolution_u=sp["resolution_u"], lean_deg=sp["lean_deg"],
                                cyclic=cyclic, profiles_coll=profiles_coll, **sec)
    ob["mk_collar_role"] = sp["role"]
    ob["mk_reference_frame"] = ("vertical neck line measured from Tops"
                                if sp["kind"] == "open" else "arm axis X=0.252 m")
    bpy.context.view_layer.update()
    frame = (dict(center=CUFF_CENTER, up=CUFF_AXIS) if sp["kind"] == "closed_circle"
             else dict(center=(0.0, 0.0, COLLAR_Z0), up=(0.0, 0.0, 1.0)))
    metrics = clb.audit_collar(ob, sec, loop_points=pts, frame=frame, limit=200,
                               body_host=bpy.data.objects.get("Tops"))
    metrics["spec"] = {"section": sec, "lean_deg": sp["lean_deg"], "cyclic": cyclic,
                       "loop_info": (cuff_loop_info if sp["kind"] == "closed_circle" else None),
                       "front_gap_deg": FRONT_GAP_DEG if sp["kind"] == "open" else None,
                       "radius_profile": sp["radius_profile"], "tilt_deg": sp.get("tilt_deg", 0.0),
                       "material": sp["mat"], "role": sp["role"]}
    metrics["gates"] = clb.collar_gates(metrics)
    metrics["collar_line"] = {k: v for k, v in info.items() if k != "surface"}
    print(f"[asset] {ob.name} topo={metrics['topology']} self={metrics['self_intersections']['pairs_exact']}",
          flush=True)
    print("        fit", {k: (v["exact_pairs"], v.get("exact_outside_root", {}).get("pairs_exact"),
                              v["min_mm"]) for k, v in metrics["fit"].items()},
          "gates", metrics["gates"], flush=True)
    return ob, metrics


# --------------------------------------------------------------------------- #
# negative controls
# --------------------------------------------------------------------------- #
def build_negatives(loop, coll, mats, profiles_coll):
    out = {}
    base_pts = clb.open_front(loop, gap_deg=FRONT_GAP_DEG, resample=14)
    radii = SPECS["collar_shirt"]["radius_profile"]

    cases = {
        "NC_FlatStand": dict(
            pts=base_pts, cyclic=False, sec=dict(stand_mm=1.5, fold_mm=2.0, fall_mm=18.0,
                                                 drop_mm=6.0, thickness_mm=1.2),
            clearance_mm=COLLAR_CLEARANCE_MM, lean_deg=10.0, expect="stand too low -> no standing band",
            profile=None),
        "NC_SunkCollar": dict(
            pts=base_pts, cyclic=False, sec=dict(stand_mm=12.0, fold_mm=7.0, fall_mm=22.0,
                                                 drop_mm=9.0, thickness_mm=1.4),
            clearance_mm=-9.0, lean_deg=12.0, expect="collar line pushed into the garment",
            profile=None),
        "NC_Overfold": dict(
            pts=base_pts, cyclic=False, sec=dict(stand_mm=12.0, fold_mm=9.0, fall_mm=20.0,
                                                 drop_mm=-12.0, thickness_mm=1.4),
            clearance_mm=COLLAR_CLEARANCE_MM, lean_deg=12.0, expect="fall curled back through the stand",
            profile=None),
        "NC_OpenSheet": dict(
            pts=base_pts, cyclic=False, sec=dict(stand_mm=12.0, fold_mm=7.0, fall_mm=22.0,
                                                 drop_mm=9.0, thickness_mm=1.4),
            clearance_mm=COLLAR_CLEARANCE_MM, lean_deg=12.0,
            expect="open section -> sheet with boundary, no closed volume",
            profile="open"),
    }
    offsets = [(-1.95, -0.05, 0.05), (-1.55, -0.05, 0.05), (-1.15, -0.05, 0.05), (-0.75, -0.05, 0.05)]
    for idx, (name, c) in enumerate(cases.items()):
        sec = dict(c["sec"])
        sec["clearance_mm"] = c["clearance_mm"]
        prof = None
        if c["profile"] == "open":
            path = clb.fold_path(sec["stand_mm"], sec["fold_mm"], sec["fall_mm"],
                                 sec["drop_mm"], samples=7, lean_deg=c["lean_deg"])
            prof = cl.make_profile_object(f"{name}_OpenProfile", profiles_coll, "ribbon",
                                          0.012, 0.0014, cyclic=False, n=max(4, len(path)))
            # overwrite the profile polyline with the raw (unclosed) fold path
            cu = prof.data
            while cu.splines:
                cu.splines.remove(cu.splines[0])
            spl = cu.splines.new("POLY")
            spl.points.add(len(path) - 1)
            for i, (x, y) in enumerate(path):
                spl.points[i].co = (x, y, 0.0, 1.0)
            spl.use_cyclic_u = False
            spl.use_smooth = True
        ob, _p = clb.build_collar(name, coll, mats["control"], loop_points=c["pts"],
                                  radius_keys=radii, tilt_deg_keys=[0.0] * len(c["pts"]),
                                  resolution_u=16, lean_deg=c["lean_deg"], cyclic=c["cyclic"],
                                  profiles_coll=profiles_coll, profile_object=prof, **sec)
        bpy.context.view_layer.update()
        m = clb.audit_collar(ob, sec, loop_points=c["pts"],
                             body_host=bpy.data.objects.get("Tops"))
        g = clb.collar_gates(m)
        ob.location = offsets[idx % len(offsets)]  # contact-sheet layout for one evidence shot
        bpy.context.view_layer.update()
        out[name] = {"expectation": c["expect"],
                     "fails": [k for k, v in g.items() if not v],
                     "gates": g, "metrics": m["topology"],
                     "self_intersections": m["self_intersections"]["pairs_exact"],
                     "fit": {k: (v["exact_pairs"],
                                 v.get("exact_outside_root", {}).get("pairs_exact"))
                             for k, v in m["fit"].items()},
                     "stand_span_mm_min": m["section"]["stand_span_mm_min"],
                     "spec": {"section": sec, "clearance_mm": c["clearance_mm"]}}
        print(f"[negative] {name} fails={out[name]['fails']} self={out[name]['self_intersections']}",
              "fit", out[name]["fit"], flush=True)
    return out


# --------------------------------------------------------------------------- #
# human route: mesh circle -> extrude rings -> SOLIDIFY (unapplied)
# --------------------------------------------------------------------------- #
def build_human_route(loop, coll, mats):
    """The route an artist actually takes, executed with real bpy.ops operators.

    circle (no cap) -> scale/snap onto the neck -> extrude the stand up -> extrude
    the fall out and down -> SOLIDIFY left unapplied.  The result is a *circular*
    approximation of the measured collar line, which is exactly the trade-off this
    comparison is meant to expose.
    """
    sec = SPECS["collar_shirt"]["section"]
    n_cap = 24
    r_meas = np.asarray([math.hypot(p[0], p[1]) for p in loop])
    r_mean = float(r_meas.mean())
    z_mean = float(np.mean([p[2] for p in loop]))

    bpy.ops.object.select_all(action="DESELECT")
    bpy.ops.mesh.primitive_circle_add(vertices=n_cap, radius=1.0, fill_type="NOTHING",
                                      location=(0.0, 0.0, 0.0))
    ob = bpy.context.active_object
    ob.name = "Collar_HumanRoute"
    for c in list(ob.users_collection):
        c.objects.unlink(ob)
    coll.objects.link(ob)
    ob.data.materials.append(mats["human"])

    # snap the unit circle onto the measured neck radius / height (artist: G, S)
    for v in ob.data.vertices:
        v.co = Vector((v.co.x * r_mean, v.co.y * r_mean, z_mean))

    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.delete(type="ONLY_FACE")          # open boundary loop, no cap
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.extrude_edges_move(TRANSFORM_OT_translate={
        "value": (0.0, 0.0, sec["stand_mm"] * 0.001)})   # stand up
    bpy.ops.transform.resize(value=(1.05, 1.05, 1.0), orient_type="GLOBAL")
    bpy.ops.mesh.extrude_edges_move(TRANSFORM_OT_translate={
        "value": (0.0, 0.0, -(sec["stand_mm"] + sec["fall_mm"] * 0.55) * 0.001)})  # fall out+down
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.ops.object.shade_smooth()
    mk.add_solidify(ob, sec["thickness_mm"] * 0.001, offset=1.0, apply=False)
    bpy.context.view_layer.update()

    # sheet topology before the modifier, evaluated shell after it
    sheet = {"vertices": len(ob.data.vertices), "edges": len(ob.data.edges),
             "faces": len(ob.data.polygons),
             "boundary_edges": sum(1 for e in ob.data.edges if len(e.vertices) == 2 and
                                   sum(1 for p in ob.data.polygons if e.key[0] in p.vertices and
                                       e.key[1] in p.vertices) == 1)}
    m = clb.audit_collar(ob, dict(sec, clearance_mm=COLLAR_CLEARANCE_MM), loop_points=loop,
                         body_host=bpy.data.objects.get("Tops"))
    dev = float(np.max(np.abs(r_meas - r_mean))) * 1000.0
    info = {"object": ob.name,
            "op_route": ["mesh.primitive_circle_add(vertices=24, fill_type='NOTHING')",
                         "vertex snap to measured mean neck radius/height",
                         "mesh.delete(ONLY_FACE)",
                         "mesh.extrude_edges_move(+stand)",
                         "transform.resize(1.05)",
                         "mesh.extrude_edges_move(-(stand+0.55*fall))",
                         "SOLIDIFY(thickness, apply=False)"],
            "collar_sheet": sheet,
            "evaluated_shell": m["topology"],
            "self_intersections": m["self_intersections"]["pairs_exact"],
            "section": m["section"],
            "radius_used_mm": round(r_mean / 0.001, 2),
            "max_radius_deviation_mm": round(dev, 2),
            "fit": {k: (v["exact_pairs"],
                        v.get("exact_outside_root", {}).get("pairs_exact"),
                        v["min_mm"]) for k, v in m["fit"].items()},
            "non_destructive": m["non_destructive"]}
    print("[human]", info["collar_sheet"], "shell", info["evaluated_shell"],
          "dev_mm", info["max_radius_deviation_mm"], "fit", info["fit"], flush=True)
    return ob, info


# --------------------------------------------------------------------------- #
def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--character", default=CHAR)
    ap.add_argument("--out-dir", default=OUT_DEFAULT)
    a = ap.parse_args(argv)
    os.makedirs(a.out_dir, exist_ok=True)

    bpy.ops.wm.open_mainfile(filepath=a.character)
    rig = bpy.data.objects["Armature"]
    rig.data.pose_position = "REST"
    bpy.context.scene.frame_set(1)
    bpy.context.view_layer.update()

    mats = build_materials()
    profiles = ensure_coll("MK_Collar_Profiles")
    profiles.hide_render = True
    coll_assets = ensure_coll("MK_Collar_Assets")
    coll_human = ensure_coll("MK_Collar_HumanRoute")
    coll_neg = ensure_coll("MK_Collar_NegativeControls")

    loop, info = collar_line()
    results = {"schema": "collar-knowledge/v1",
               "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
               "character": a.character, "collar_line": {k: v for k, v in info.items() if k != "surface"},
               "assets": {}, "negatives": {}, "human_route": {}}
    for key in SPECS:
        ob, m = build_one(key, coll_assets, mats, loop, info, profiles)
        results["assets"][key] = m
    results["negatives"] = build_negatives(loop, coll_neg, mats, profiles)
    _human, hinfo = build_human_route(loop, coll_human, mats)
    results["human_route"] = hinfo

    blend = os.path.join(a.out_dir, "collar-knowledge-assets.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend)
    js = os.path.join(a.out_dir, "collar_metrics.json")
    with open(js, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=1)
    print("MK_COLLAR_BUILD_OK", js, blend, flush=True)


if __name__ == "__main__":
    main()