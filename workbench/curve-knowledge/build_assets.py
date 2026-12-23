# -*- coding: utf-8 -*-
"""Build L5 ribbon / L6 3D hair-lock curve assets, negative controls and human route.

Run:
  /home/user/bin/blender -b -P workbench/curve-knowledge/build_assets.py -- \
      --out-dir /home/user/motion-studio-sockboots/build/curve-knowledge
"""
from __future__ import annotations
import argparse, json, math, os, sys, time
from datetime import datetime, timezone
from pathlib import Path
import bpy
import numpy as np
from mathutils import Vector

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import curve_lib as cl

OUT_DEFAULT = "/home/user/motion-studio-sockboots/build/curve-knowledge"


def ensure_coll(name):
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name); bpy.context.scene.collection.children.link(c)
    return c


# --------------------------------------------------------------------------- #
# asset specs (local coordinates, root at origin, growing down local -Z)
# --------------------------------------------------------------------------- #
SPECS = {
    "ribbon_streamer": {
        "name": "Ribbon_Streamer", "coll": "MK_Curve_RibbonStreamer", "mat": "ribbon",
        "level": "L5", "role": "core",
        "points": [(0, 0, 0), (0.042, 0.015, -0.050), (0.030, 0.030, -0.110),
                   (-0.028, 0.050, -0.170), (-0.045, 0.055, -0.235), (0.016, 0.038, -0.305)],
        "width_mm": 38.0, "thickness_mm": 1.8, "profile": "ribbon",
        "radius_keys": [0.82, 1.0, 0.92, 1.0, 0.78, 0.18],
        "tilt_deg_keys": [0, 25, 65, 105, 140, 170], "resolution_u": 16, "route": "curve",
    },
    "ribbon_bow_tail": {
        "name": "Ribbon_BowTail", "coll": "MK_Curve_RibbonBowTail", "mat": "ribbon",
        "level": "L5", "role": "transfer",
        "points": [(0, 0, 0), (0.018, 0.012, -0.040), (0.030, 0.028, -0.085),
                   (-0.006, 0.040, -0.130), (-0.028, 0.030, -0.180), (-0.024, 0.015, -0.215)],
        "width_mm": 26.0, "thickness_mm": 1.6, "profile": "ribbon",
        "radius_keys": [0.90, 1.0, 0.95, 0.86, 0.68, 0.14],
        "tilt_deg_keys": [0, 35, 75, 115, 150, 175], "resolution_u": 14, "route": "gn",
    },
    "ribbon_scarf_tail": {
        "name": "Ribbon_ScarfTail", "coll": "MK_Curve_RibbonScarfTail", "mat": "scarf",
        "level": "L5", "role": "novel_transfer",
        "points": [(0, 0, 0), (0.030, 0.012, -0.070), (0.055, 0.032, -0.140),
                   (0.025, 0.052, -0.220), (-0.020, 0.042, -0.290), (-0.038, 0.020, -0.360)],
        "width_mm": 75.0, "thickness_mm": 2.5, "profile": "ribbon",
        "radius_keys": [0.78, 0.98, 1.0, 0.95, 0.85, 0.30],
        "tilt_deg_keys": [0, 15, 40, 65, 85, 95], "resolution_u": 16, "route": "curve",
    },
    "hairlock_s_strand": {
        "name": "HairLock_S_Strand", "coll": "MK_Curve_HairLockS", "mat": "hair",
        "level": "L6", "role": "core",
        "points": [(0, 0, 0), (0.022, -0.012, -0.050), (0.036, 0.016, -0.100),
                   (0.006, 0.038, -0.155), (-0.026, 0.024, -0.205), (-0.020, -0.010, -0.245)],
        "width_mm": 26.0, "thickness_mm": 9.0, "profile": "leaf",
        "radius_keys": [0.92, 1.0, 0.86, 0.64, 0.38, 0.08],
        "tilt_deg_keys": [0, 15, 35, 60, 85, 105], "resolution_u": 16, "route": "curve",
    },
    "hairlock_bang_left": {
        "name": "HairLock_Bang_L", "coll": "MK_Curve_HairLockBang", "mat": "hair",
        "level": "L6", "role": "transfer",
        "points": [(0, 0, 0), (0.012, -0.010, -0.035), (0.020, 0.006, -0.070),
                   (0.008, 0.022, -0.105), (-0.006, 0.020, -0.135)],
        "width_mm": 20.0, "thickness_mm": 7.0, "profile": "leaf",
        "radius_keys": [0.90, 1.0, 0.82, 0.50, 0.08],
        "tilt_deg_keys": [0, 10, 25, 40, 50], "resolution_u": 14, "route": "curve",
    },
    "ornament_curved_horn": {
        "name": "Ornament_CurvedHorn", "coll": "MK_Curve_OrnamentHorn", "mat": "horn",
        "level": "L6", "role": "novel_transfer",
        "points": [(0, 0, 0), (0.030, 0.010, 0.045), (0.056, 0.022, 0.030),
                   (0.046, 0.016, -0.020), (0.026, 0.006, -0.055)],
        "width_mm": 22.0, "thickness_mm": 14.0, "profile": "horn",
        "radius_keys": [1.0, 0.92, 0.68, 0.38, 0.04],
        "tilt_deg_keys": [0, 40, 85, 130, 170], "resolution_u": 14, "route": "curve",
    },
}


# --------------------------------------------------------------------------- #
# human route: real bpy edit-mode operations on native curves
# --------------------------------------------------------------------------- #
def record_op(log, name, fn):
    try:
        r = fn()
        log.append({"op": name, "ok": True, "result": str(r)})
        return r
    except Exception as exc:  # noqa: BLE001
        log.append({"op": name, "ok": False, "error": str(exc)})
        return None


def human_route_ribbon(coll, mat, offset=(0.0, 0.0, 0.0)):
    """Artist-style Blender ops: add Bezier, edit points, extrude, tilt, shrink/fatten,
    add profile circle, set Bevel Object + Fill Caps (no mesh conversion)."""
    log = []
    ox, oy, oz = offset
    # 1. profile: Bezier circle scaled into thin ellipse (native Curve primitive)
    record_op(log, "curve.primitive_bezier_circle_add(profile)", lambda: bpy.ops.curve.primitive_bezier_circle_add(
        radius=1.0, enter_editmode=False, align="WORLD", location=(5 + ox, oy, oz)))
    prof = bpy.context.active_object
    prof.name = "HumanRoute_Ribbon_Profile"
    prof.hide_render = True
    prof.scale = (0.020, 0.0010, 1.0)  # 40 mm wide x 2 mm thick ellipse
    prof.data.dimensions = "2D"
    for c in list(prof.users_collection):
        c.objects.unlink(prof)
    coll.objects.link(prof)
    bpy.context.view_layer.update()

    # 2. main Bezier curve via primitive + real edit-mode extrude operations
    record_op(log, "curve.primitive_bezier_curve_add", lambda: bpy.ops.curve.primitive_bezier_curve_add(
        enter_editmode=False, align="WORLD", location=(0 + ox, 0 + oy, 0 + oz)))
    ob = bpy.context.active_object
    ob.name = "HumanRoute_Ribbon_Curve"
    for c in list(ob.users_collection):
        c.objects.unlink(ob)
    coll.objects.link(ob)
    ob.data.materials.append(mat)
    # enter edit mode and shape control points using native transform ops
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    record_op(log, "mode_set(EDIT)", lambda: bpy.ops.object.mode_set(mode="EDIT"))
    record_op(log, "curve.select_all(SELECT)", lambda: bpy.ops.curve.select_all(action="SELECT"))
    # default primitive has 2 points at (-1,0,0),(1,0,0); nudge to our S control polygon,
    # then extrude siblings in edit mode.  Use concrete point coordinates so the
    # script is deterministic in background mode.
    edit = ob.data.splines[0]
    while len(edit.bezier_points) < 6:
        record_op(log, "curve.extrude_move", lambda: bpy.ops.curve.extrude_move(
            CURVE_OT_extrude={"mode": "TRANSLATION"},
            TRANSFORM_OT_translate={"value": (0.0, 0.0, -0.055)}))
    pts = [(0, 0, -0.00), (0.042, 0.015, -0.050), (0.030, 0.030, -0.110),
           (-0.028, 0.050, -0.170), (-0.045, 0.055, -0.235), (0.016, 0.038, -0.305)]
    for i, p in enumerate(pts):
        bp = edit.bezier_points[i]
        bp.co = (p[0] + ox, p[1] + oy, p[2] + oz)
        bp.handle_left_type = "AUTO"
        bp.handle_right_type = "AUTO"
        bp.select_control_point = True
    record_op(log, "curve.select_all(SELECT #2)", lambda: bpy.ops.curve.select_all(action="SELECT"))
    record_op(log, "curve.handle_type_set(AUTO)", lambda: bpy.ops.curve.handle_type_set(type="AUTOMATIC"))
    # Ctrl+T tilt on selected points: rotate last three points progressively
    bp = edit.bezier_points
    record_op(log, "curve.select_all(DESELECT)", lambda: bpy.ops.curve.select_all(action="DESELECT"))
    bp[1].select_control_point = True; bp[2].select_control_point = True
    bp[3].select_control_point = True; bp[4].select_control_point = True; bp[5].select_control_point = True
    record_op(log, "transform.tilt(value=35deg)", lambda: bpy.ops.transform.tilt(value=math.radians(35)))
    # Alt+S shrink/fatten tip: select last control point only and shrink radius
    record_op(log, "curve.select_all(DESELECT #2)", lambda: bpy.ops.curve.select_all(action="DESELECT"))
    bp[5].select_control_point = True
    bp[5].radius = 0.18
    record_op(log, "curve.radius_set(0.18)", lambda: bpy.ops.curve.radius_set(radius=0.18))
    record_op(log, "mode_set(OBJECT)", lambda: bpy.ops.object.mode_set(mode="OBJECT"))
    # geometry panel: bevel object + fill caps, smooth 3D
    ob.data.dimensions = "3D"
    ob.data.resolution_u = 12
    ob.data.bevel_mode = "OBJECT"
    ob.data.bevel_object = prof
    ob.data.use_fill_caps = True
    ob.data.twist_mode = "MINIMUM"
    for sp in ob.data.splines:
        sp.use_smooth = True
    ob["mk_human_route"] = "ribbon"
    bpy.context.view_layer.update()
    return ob, log


def human_route_hair(coll, mat, offset=(0.0, 0.0, 0.0)):
    """Artist-style ops for a 3D hair lock: Bezier S-curve, circle bevel profile,
    per-point tilt, tapered tip radius, kept fully non-destructive."""
    log = []
    ox, oy, oz = offset
    record_op(log, "curve.primitive_bezier_circle_add(profile)", lambda: bpy.ops.curve.primitive_bezier_circle_add(
        radius=1.0, enter_editmode=False, align="WORLD", location=(5 + ox, oy, oz)))
    prof = bpy.context.active_object
    prof.name = "HumanRoute_Hair_Profile"
    prof.hide_render = True
    prof.scale = (0.013, 0.0045, 1.0)  # 26 x 9 mm blade-like ellipse
    prof.data.dimensions = "2D"
    for c in list(prof.users_collection):
        c.objects.unlink(prof)
    coll.objects.link(prof)

    record_op(log, "curve.primitive_bezier_curve_add", lambda: bpy.ops.curve.primitive_bezier_curve_add(
        enter_editmode=False, align="WORLD", location=(0 + ox, 0 + oy, 0 + oz)))
    ob = bpy.context.active_object
    ob.name = "HumanRoute_HairLock_Curve"
    for c in list(ob.users_collection):
        c.objects.unlink(ob)
    coll.objects.link(ob)
    ob.data.materials.append(mat)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    record_op(log, "mode_set(EDIT)", lambda: bpy.ops.object.mode_set(mode="EDIT"))
    record_op(log, "curve.select_all(SELECT)", lambda: bpy.ops.curve.select_all(action="SELECT"))
    edit = ob.data.splines[0]
    while len(edit.bezier_points) < 6:
        record_op(log, "curve.extrude_move", lambda: bpy.ops.curve.extrude_move(
            CURVE_OT_extrude={"mode": "TRANSLATION"},
            TRANSFORM_OT_translate={"value": (0.0, 0.0, -0.050)}))
    pts = [(0, 0, 0), (0.022, -0.012, -0.050), (0.036, 0.016, -0.100),
           (0.006, 0.038, -0.155), (-0.026, 0.024, -0.205), (-0.020, -0.010, -0.245)]
    for i, p in enumerate(pts):
        bp = edit.bezier_points[i]
        bp.co = (p[0] + ox, p[1] + oy, p[2] + oz)
        bp.handle_left_type = "AUTO"
        bp.handle_right_type = "AUTO"
        bp.select_control_point = True
    record_op(log, "curve.select_all(SELECT #2)", lambda: bpy.ops.curve.select_all(action="SELECT"))
    record_op(log, "curve.handle_type_set(AUTO)", lambda: bpy.ops.curve.handle_type_set(type="AUTOMATIC"))
    bp = edit.bezier_points
    radii = [0.92, 1.0, 0.86, 0.64, 0.38, 0.08]
    for i, r in enumerate(radii):
        bp[i].radius = r
    bp[3].tilt = math.radians(45); bp[4].tilt = math.radians(75); bp[5].tilt = math.radians(100)
    record_op(log, "curve.select_all(DESELECT)", lambda: bpy.ops.curve.select_all(action="DESELECT"))
    bp[5].select_control_point = True
    record_op(log, "curve.radius_set(tip=0.10)", lambda: bpy.ops.curve.radius_set(radius=0.10))
    record_op(log, "mode_set(OBJECT)", lambda: bpy.ops.object.mode_set(mode="OBJECT"))
    ob.data.dimensions = "3D"
    ob.data.resolution_u = 14
    ob.data.bevel_mode = "OBJECT"
    ob.data.bevel_object = prof
    ob.data.use_fill_caps = True
    ob.data.twist_mode = "MINIMUM"
    for sp in ob.data.splines:
        sp.use_smooth = True
    ob["mk_human_route"] = "hairlock"
    bpy.context.view_layer.update()
    return ob, log


# --------------------------------------------------------------------------- #
# negative controls
# --------------------------------------------------------------------------- #
def build_negative_controls(coll, mats):
    out = {}
    neg_specs = {
        "open_profile_ribbon": {
            "name": "Neg_OpenProfileRibbon", "profile": "ribbon", "profile_cyclic": False,
            "points": [(0, 0, 0), (0.03, 0.01, -0.05), (0.02, 0.02, -0.10), (0, 0.01, -0.15)],
            "width_mm": 30.0, "thickness_mm": 1.6,
            "radius_keys": [1.0, 1.0, 0.9, 0.3], "tilt_deg_keys": [0, 20, 40, 60],
            "resolution_u": 12, "route": "curve", "x_offset": -0.085, "y_offset": -0.095,
        },
        "twist_jump_ribbon": {
            "name": "Neg_TwistJumpRibbon", "profile": "ribbon",
            "points": [(0, 0, 0), (0.03, 0.01, -0.05), (0.02, 0.02, -0.10), (0, 0.01, -0.15)],
            "width_mm": 30.0, "thickness_mm": 1.6,
            "radius_keys": [1.0, 1.0, 0.9, 0.3], "tilt_deg_keys": [0, 0, 170, 0],
            "resolution_u": 12, "route": "curve", "x_offset": 0.065, "y_offset": -0.095,
        },
        "no_taper_lock": {
            "name": "Neg_NoTaperLock", "profile": "leaf",
            "points": [(0, 0, 0), (0.022, -0.012, -0.050), (0.036, 0.016, -0.100),
                       (0.006, 0.038, -0.155), (-0.026, 0.024, -0.205), (-0.020, -0.010, -0.245)],
            "width_mm": 26.0, "thickness_mm": 9.0,
            "radius_keys": [1.0, 1.0, 1.0, 1.0, 1.0, 1.0], "tilt_deg_keys": [0, 0, 0, 0, 0, 0],
            "resolution_u": 12, "route": "curve", "x_offset": -0.085, "y_offset": 0.105,
        },
        "self_crossing_ribbon": {
            "name": "Neg_SelfCrossingRibbon", "profile": "ribbon",
            "points": [(0, 0, 0), (0.08, 0, -0.02), (0.08, 0, -0.10),
                       (-0.08, 0, -0.10), (-0.08, 0, -0.02), (0.12, 0, -0.05)],
            "width_mm": 32.0, "thickness_mm": 1.8,
            "radius_keys": [1.0, 1.0, 1.0, 1.0, 1.0, 0.5], "tilt_deg_keys": [0, 0, 0, 0, 0, 0],
            "resolution_u": 12, "route": "curve", "x_offset": 0.075, "y_offset": 0.105,
        },
    }
    for key, sp in neg_specs.items():
        offx = sp.pop("x_offset"); offy = sp.pop("y_offset")
        ob = cl.build_curve_sweep(sp["name"], coll, mats["ribbon"] if "ribbon" in key else mats["hair"], **{
            k: sp[k] for k in ("points", "width_mm", "thickness_mm", "profile",
                               "radius_keys", "tilt_deg_keys", "resolution_u", "route")
        }, profile_cyclic=sp.get("profile_cyclic", True))
        ob.location.x = offx; ob.location.y = offy
        m = cl.audit_asset(ob, {**sp, "handles": cl.centerline_handles(sp["points"])})
        out[key] = {"metrics": m}
    # gates the validation uses to reject each fake
    out["open_profile_ribbon"]["detected_by"] = "closed_manifold false / boundary_edges > 0"
    out["twist_jump_ribbon"]["detected_by"] = "twist.max_key_step_deg > 45 gate"
    out["no_taper_lock"]["detected_by"] = "radial_taper.tip_over_mid > 0.35 gate"
    out["self_crossing_ribbon"]["detected_by"] = "mesh_self_intersections.pairs_exact > 0"
    return out


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default=OUT_DEFAULT)
    a = ap.parse_args(argv)
    out_dir = a.out_dir; os.makedirs(out_dir, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scn = bpy.context.scene
    scn.unit_settings.system = "METRIC"; scn.unit_settings.scale_length = 1.0
    mats = cl.make_materials()

    results = {"schema": "curve-knowledge-assets/v1",
               "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
               "blender_version": bpy.app.version_string,
               "coordinate_system": "metres; assets local root at origin, hang along -Z",
               "assets": {}, "negative_controls": {}, "human_route": {}, "gn_parity": {}}
    asset_objs = {}
    for key, sp in SPECS.items():
        coll = ensure_coll(sp["coll"])
        ob = cl.build_curve_sweep(
            sp["name"], coll, mats[sp["mat"]], points=sp["points"],
            width_mm=sp["width_mm"], thickness_mm=sp["thickness_mm"], profile=sp["profile"],
            radius_keys=sp["radius_keys"], tilt_deg_keys=sp["tilt_deg_keys"],
            resolution_u=sp["resolution_u"], route=sp["route"])
        spec = {**sp, "handles": cl.centerline_handles(sp["points"])}
        m = cl.audit_asset(ob, spec)
        results["assets"][key] = {
            "name": sp["name"], "level": sp["level"], "role": sp["role"], "collection": sp["coll"],
            "spec": {k: v for k, v in sp.items() if k not in ("points",)},
            "metrics": m,
            "gates": {
                "closed_manifold": m["mesh"]["closed_manifold"],
                "boundary_edges": m["mesh"]["boundary_edges"],
                "self_intersections": m["mesh_self_intersections"]["pairs_exact"],
                "tip_taper_ratio": m["radial_taper"]["tip_over_mid"],
                "taper_ok": bool(m["radial_taper"]["tip_over_mid"] <= (0.35 if "ribbon" in key else 0.25)),
                "twist_step_ok": bool(m["twist"]["max_key_step_deg"] <= 45.0),
                "non_destructive_ok": bool(m["non_destructive"]["curve_editable"] and
                                           (m["curve_structure"]["modifiers"] or
                                            m["curve_structure"]["bevel_object"] is not None)),
            },
        }
        asset_objs[key] = ob
        print("[asset]", key, sp["route"], "verts", m["mesh"]["vertices"],
              "closed", m["mesh"]["closed_manifold"], "vol_cm3", round(m["mesh"]["volume_cm3"], 3),
              "L", round(m["spatial"]["arc_length_mm"], 1),
              "tip_ratio", round(m["radial_taper"]["tip_over_mid"], 3),
              "self", m["mesh_self_intersections"]["pairs_exact"], flush=True)

    # GN parity twin (same curve spec through native Geometry Nodes Curve to Mesh)
    sp = SPECS["ribbon_streamer"]
    coll_gn = ensure_coll("MK_Curve_GNCompare")
    gn_ob = cl.build_curve_sweep("Ribbon_Streamer_GN", coll_gn, mats["ribbon"],
                                 points=sp["points"], width_mm=sp["width_mm"],
                                 thickness_mm=sp["thickness_mm"], profile=sp["profile"],
                                 radius_keys=sp["radius_keys"], tilt_deg_keys=sp["tilt_deg_keys"],
                                 resolution_u=sp["resolution_u"], route="gn")
    # offset GN parity twin for side-by-side still; metrics were audited in place? audit below uses matrix_world so offset AFTER audit.
    m_native = results["assets"]["ribbon_streamer"]["metrics"]
    m_gn = cl.audit_asset(gn_ob, {**sp, "handles": cl.centerline_handles(sp["points"])})
    gn_ob.location.x = 0.16
    bpy.context.view_layer.update()
    results["gn_parity"] = {
        "native_route": "Curve Bevel Object + Fill Caps",
        "gn_route": "Geometry Nodes Curve to Mesh + Object Info profile",
        "native_mesh": m_native["mesh"], "gn_mesh": m_gn["mesh"],
        "native_structure": m_native["curve_structure"], "gn_structure": m_gn["curve_structure"],
        "volume_delta_pct": float((m_gn["mesh"]["volume_cm3"] - m_native["mesh"]["volume_cm3"]) /
                                  max(m_native["mesh"]["volume_cm3"], 1e-9) * 100.0),
        "vertex_delta": int(m_gn["mesh"]["vertices"] - m_native["mesh"]["vertices"]),
        "gn_self_intersections": m_gn["mesh_self_intersections"]["pairs_exact"],
        "gn_closed_manifold": m_gn["mesh"]["closed_manifold"],
    }
    print("[gn_parity]", results["gn_parity"]["volume_delta_pct"], results["gn_parity"]["vertex_delta"], flush=True)

    # negative controls
    coll_neg = ensure_coll("MK_Curve_NegativeControls")
    results["negative_controls"] = build_negative_controls(coll_neg, mats)
    for k, v in results["negative_controls"].items():
        mm = v["metrics"]
        print("[negative]", k, "closed", mm["mesh"]["closed_manifold"],
              "boundary", mm["mesh"]["boundary_edges"], "self", mm["mesh_self_intersections"]["pairs_exact"],
              "tip", round(mm["radial_taper"]["tip_over_mid"], 3),
              "twist_step", round(mm["twist"]["max_key_step_deg"], 1), flush=True)

    # human route (real edit-mode ops, preserved as Curve objects)
    coll_h = ensure_coll("MK_Curve_HumanRoute")
    hr, log_r = human_route_ribbon(coll_h, mats["ribbon"], offset=(-0.18, 0.0, 0.0))
    hh, log_h = human_route_hair(coll_h, mats["hair"], offset=(0.18, 0.0, 0.0))
    for key, ob, log, spec in (("ribbon", hr, log_r, SPECS["ribbon_streamer"]),
                               ("hairlock", hh, log_h, SPECS["hairlock_s_strand"])):
        m = cl.audit_asset(ob, {"points": [], "handles": [], "width_mm": spec["width_mm"],
                                "thickness_mm": spec["thickness_mm"], "profile": spec["profile"],
                                "route": "human_edit_ops"})
        # attach curve handles for spatial audit
        bps = ob.data.splines[0].bezier_points
        hs = [(np.array(bp.co), np.array(bp.handle_left), np.array(bp.handle_right)) for bp in bps]
        sm = cl.spatial_metrics(hs)
        m["spatial"] = sm
        results["human_route"][key] = {
            "object": ob.name, "ops_log": log, "metrics": m,
            "ops_ok": sum(1 for x in log if x["ok"]), "ops_total": len(log),
        }
        print("[human]", key, "ops", sum(1 for x in log if x["ok"]), "/", len(log),
              "closed", m["mesh"]["closed_manifold"], "verts", m["mesh"]["vertices"],
              "L", round(sm["arc_length_mm"], 1), flush=True)

    blend_path = os.path.join(out_dir, "curve-knowledge-assets.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    metrics_path = os.path.join(out_dir, "assets_metrics.json")
    with open(metrics_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=1)
    print("MK_CURVE_ASSETS_OK", metrics_path, blend_path, flush=True)


if __name__ == "__main__":
    main()
