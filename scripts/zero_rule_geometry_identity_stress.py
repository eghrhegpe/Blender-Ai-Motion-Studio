#!/usr/bin/env python3
"""Sixth-round zero-rule geometric structure-identity counterfactual stress.

Questions attacked without adding rules or changing thresholds:
  1. Welded / boolean-union / one-piece modeling: does structure identity survive
     when object/component boundaries disappear?
  2. Topology-preserving representation changes: retriangulate, subdivide,
     voxel remesh of individual parts.
  3. Global posture: body-frame co-rotated gravity vs fixed world gravity,
     plus yaw control, slanted supports and suspended structure.
  4. Real structure vs mesh fragments: duplicate faces, near decorations,
     segmented bearing/legs, tiny-gap tolerance band.

All output stays name-free, course-ID-free, zero-training, shadow-only and
blocking=False.  Existing detector thresholds are not modified.

    python3 scripts/zero_rule_geometry_identity_stress.py --base-root /tmp/zero_round4 --write
"""
import argparse
import copy
import hashlib
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "scripts"))
from zero_rule_shadow import analyze_parts, load_output_parts  # noqa: E402
from zero_rule_experiment import DETECTOR_SOURCES, FORBIDDEN_TOKENS, export_course  # noqa: E402
from zero_rule_stress import (  # noqa: E402
    _box_part, retriangulate, rot_matrix, subdivide, transform_parts)
from zero_rule_topology_stress import structural_fixture  # noqa: E402
from zero_rule_blind_stress import ALL_COURSES, STRUCTURAL_CODES  # noqa: E402
from toolchain import find_blender  # noqa: E402

STRUCTURAL_REAL = ("chair", "desk", "nightstand", "lamp", "shelf")
VALID_STATES = ("pass", "fail", "uncertain", "not_applicable")
FIXTURE_ORIGIN = (-1.0, -1.0, 0.0)
FIXTURE_RES = 0.1


def _by_code(result):
    return {s["code"]: s for s in result["suggestions"]}


def _states(result):
    return {s["code"]: s["status"] for s in result["suggestions"]}


def _source_index(result, label):
    if not label:
        return None
    for row in result.get("component_map", []):
        if row["label"] == label:
            # A single merged object with disconnected islands is a round-5
            # control: compare its component order to independent source parts.
            if result.get("parts") == 1 and row.get("component_count", 1) > 1:
                return row.get("component_index")
            return row.get("source_part_index")
    if label.startswith("part_"):
        try:
            return int(label.split("_")[1]) - 1
        except ValueError:
            return None
    return None


def role_signature(result):
    """Rotation-invariant structural signature in source-part indices.

    It deliberately excludes world-space AABBs so that a rigid body rotation
    can be compared; support/bearing grouping and relation classes remain.
    """
    by = _by_code(result)
    ss = by["support_structure"]["evidence"]
    bearing_label = by["bearing_surface"]["evidence"].get("selected")
    support_groups = []
    for row in ss.get("supports", []):
        members = row.get("members") or [row["part"]]
        support_groups.append(tuple(sorted(
            x for x in (_source_index(result, m) for m in members) if x is not None)))
    gaps = []
    for g in by["part_connection"]["evidence"].get("gaps", []):
        gaps.append((g.get("relation"), round(float(g.get("gap_ratio", 0.0)), 2)))
    return {
        "states": {c: _states(result).get(c) for c in STRUCTURAL_CODES},
        "bearing": _source_index(result, bearing_label) if bearing_label else None,
        "bearing_group": sorted(x for x in (
            _source_index(result, l) for l in ss.get("bearing_group", [])) if x is not None),
        "supports": sorted(support_groups),
        "auxiliary": sorted(x for x in (
            _source_index(result, l) for l in ss.get("auxiliary_parts", [])) if x is not None),
        "relations": sorted(gaps),
    }


def _changes(a, b):
    keys = sorted(set(a) | set(b))
    return [k for k in keys if a.get(k) != b.get(k)]


def _cells_from_part(part, origin=FIXTURE_ORIGIN, res=FIXTURE_RES):
    vs = part["vertices"]
    lo = [min(v[k] for v in vs) for k in range(3)]
    hi = [max(v[k] for v in vs) for k in range(3)]
    ranges = [range(round((lo[k] - origin[k]) / res),
                     round((hi[k] - origin[k]) / res)) for k in range(3)]
    return {(i, j, k) for i in ranges[0] for j in ranges[1] for k in ranges[2]}


def voxel_mesh(name, cells, origin=FIXTURE_ORIGIN, res=FIXTURE_RES):
    """Closed manifold boundary of an occupied grid (boolean-union/weld proxy)."""
    verts, vid, tris = [], {}, []

    def vertex(p):
        key = tuple(round(c, 6) for c in p)
        if key not in vid:
            vid[key] = len(verts)
            verts.append([origin[0] + p[0] * res, origin[1] + p[1] * res,
                          origin[2] + p[2] * res])
        return vid[key]

    dirs = [
        ((1, 0, 0), [(1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)]),
        ((-1, 0, 0), [(0, 0, 0), (0, 0, 1), (0, 1, 1), (0, 1, 0)]),
        ((0, 1, 0), [(0, 1, 0), (0, 1, 1), (1, 1, 1), (1, 1, 0)]),
        ((0, -1, 0), [(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)]),
        ((0, 0, 1), [(0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]),
        ((0, 0, -1), [(0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 0, 0)]),
    ]
    for i, j, k in cells:
        for (di, dj, dk), corners in dirs:
            if (i + di, j + dj, k + dk) in cells:
                continue
            ids = [vertex((i + c[0], j + c[1], k + c[2])) for c in corners]
            tris.extend([[ids[0], ids[1], ids[2]], [ids[0], ids[2], ids[3]]])
    return {"name": name, "vertices": verts, "triangles": tris}


def merge_parts_no_weld(parts):
    verts, tris = [], []
    for p in parts:
        off = len(verts)
        verts.extend([list(v) for v in p["vertices"]])
        tris.extend([[int(t[0]) + off, int(t[1]) + off, int(t[2]) + off]
                     for t in p["triangles"]])
    return [{"name": "merged_not_welded", "vertices": verts, "triangles": tris}]


def welded_assembly_experiment():
    base = structural_fixture()
    base_res = analyze_parts(base)
    base_role = role_signature(base_res)
    cells = [_cells_from_part(p) for p in base]
    base_states = _states(base_res)
    rows = []

    def add(case, parts, expected_role_preserved, note=""):
        res = analyze_parts(parts)
        role = role_signature(res)
        structural_status = {c: _states(res).get(c) for c in STRUCTURAL_CODES}
        applicable = sum(1 for v in structural_status.values() if v != "not_applicable")
        role_same = role == base_role
        rows.append({
            "case": case, "expected_role_preserved": expected_role_preserved,
            "role_preserved": bool(role_same),
            "passed": bool(role_same == expected_role_preserved),
            "parts": res["parts"], "analyzed_parts": res.get("analyzed_parts"),
            "structural_status": structural_status,
            "structural_codes_not_applicable": len(STRUCTURAL_CODES) - applicable,
            "states": role["states"], "bearing": role["bearing"],
            "supports": role["supports"], "changes": _changes(base_role, role),
            "note": note,
        })

    add("independent_assembly", copy.deepcopy(base), True, "baseline 4 disconnected components")
    add("object_merged_not_welded", merge_parts_no_weld(base), True,
        "one Blender object, still 4 triangle-connected islands (round-5 control)")
    add("welded_union_all", [voxel_mesh("welded_table", set().union(*cells))], True,
        "voxel boolean union: one connected watertight mesh, same structural shape")
    add("welded_bearing_with_left_support", [
        voxel_mesh("welded_bearing_left_beam", cells[0] | cells[1] | cells[3]),
        voxel_mesh("right_leg", cells[2]),
    ], True, "partial weld: tabletop + left leg + beam become one component")
    welded = next(r for r in rows if r["case"] == "welded_union_all")
    partial = next(r for r in rows if r["case"] == "welded_bearing_with_left_support")
    return {
        "rows": rows,
        "role_preserved_rows": sum(1 for r in rows if r["role_preserved"]),
        "welded_single_component_analyzed_parts": welded["analyzed_parts"],
        "welded_structural_na_count": welded["structural_codes_not_applicable"],
        "partial_weld_structural_na_count": partial["structural_codes_not_applicable"],
        "welded_structure_identity_recovered": welded["role_preserved"],
        "fixture_states": base_states,
        "fixture_triangle_counts": {"independent": sum(len(p["triangles"]) for p in base),
                                    "welded_union": len(voxel_mesh(
                                        "welded_table", set().union(*cells))["triangles"])},
    }


def topology_representation_invariance(base_root):
    cases = [("synthetic_table", structural_fixture())]
    for c in STRUCTURAL_REAL:
        cases.append((c, load_output_parts(base_root / c / "output" / c)))
    rows = []
    for name, parts in cases:
        base_res = analyze_parts(parts)
        base_role = role_signature(base_res)
        base_wall = _by_code(base_res)["local_wall_thickness"]["status"]
        base_tris = sum(len(p["triangles"]) for p in parts)
        ops = [
            ("retriangulate_triangle_centroid_fan", retriangulate(parts)),
            ("subdivide_each_triangle_1_to_4", subdivide(parts)),
        ]
        if name == "synthetic_table":
            individual = [voxel_mesh(f"voxel_{p['name']}", _cells_from_part(p))
                          for p in parts]
            ops.append(("voxel_remesh_parts_res_0.1", individual))
        for op_name, vparts in ops:
            t0 = time.perf_counter()
            res = analyze_parts(vparts)
            dt = (time.perf_counter() - t0) * 1000.0
            role = role_signature(res)
            wall_status = _by_code(res)["local_wall_thickness"]["status"]
            same = role == base_role and wall_status == base_wall
            rows.append({
                "case": name, "operation": op_name, "passed": bool(same),
                "role_preserved": bool(role == base_role),
                "wall_status": wall_status, "base_wall_status": base_wall,
                "triangles_before": base_tris,
                "triangles_after": sum(len(p["triangles"]) for p in vparts),
                "analyzed_parts_before": base_res.get("analyzed_parts"),
                "analyzed_parts_after": res.get("analyzed_parts"),
                "elapsed_ms": round(dt, 3),
                "changes": _changes(base_role, role),
            })
    passed = sum(1 for r in rows if r["passed"])
    return {"rows": rows, "passed": passed, "total": len(rows)}


def _slanted_leg(name, xb, y, angle, width=0.15):
    hw = width / 2.0
    szi = hw * abs(math.sin(angle))
    length = (1.0 - 2.0 * szi) / math.cos(angle)
    direction = np.array([math.sin(angle), 0.0, math.cos(angle)])
    side = np.array([math.cos(angle), 0.0, -math.sin(angle)])
    yy = np.array([0.0, 1.0, 0.0])
    bottom = np.array([xb, y, szi])
    top = bottom + length * direction
    verts = []
    for base in (bottom, top):
        for ss in (-1, 1):
            for sy in (-1, 1):
                verts.append((base + ss * hw * side + sy * hw * yy).tolist())
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1),
             (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    tris = []
    for a, b, c, d in faces:
        tris.extend([[a, b, c], [a, c, d]])
    return {"name": name, "vertices": verts, "triangles": tris}


def suspended_board_parts():
    """A horizontal board hanging from two cables attached to a top anchor."""
    board = _box_part("board", (-1.0, -0.5, 0.4), (1.0, 0.5, 0.6))
    cable1 = _box_part("cable1", (-0.55, -0.05, 0.6), (-0.45, 0.05, 1.4))
    cable2 = _box_part("cable2", (0.45, -0.05, 0.6), (0.55, 0.05, 1.4))
    anchor = _box_part("anchor", (-1.0, -0.2, 1.4), (1.0, 0.2, 1.6))
    return [board, cable1, cable2, anchor]


def slanted_table_parts():
    """Plate with four 18-degree slanted legs touching both ground and plate."""
    plate = _box_part("plate", (-1.0, -1.0, 1.0), (1.0, 1.0, 1.2))
    ang = math.radians(18)
    legs = [_slanted_leg("sl1", -0.85, -0.85, ang),
            _slanted_leg("sr1", 0.85, -0.85, -ang),
            _slanted_leg("sl2", -0.85, 0.85, ang),
            _slanted_leg("sr2", 0.85, 0.85, -ang)]
    return [plate] + legs


def posture_experiment(base_root):
    cases = [("synthetic_table", structural_fixture())]
    for c in STRUCTURAL_REAL:
        cases.append((c, load_output_parts(base_root / c / "output" / c)))
    rotations = [("rx45", 45, 0, 0), ("ry45", 0, 45, 0), ("rz90", 0, 0, 90)]
    rows = []
    for name, parts in cases:
        base_res = analyze_parts(parts)
        base_role = role_signature(base_res)
        for rname, rx, ry, rz in rotations:
            R = rot_matrix(rx=math.radians(rx), ry=math.radians(ry), rz=math.radians(rz))
            rot_parts = transform_parts(parts, matrix=R)
            up_body = tuple(float(x) for x in (R @ np.array([0.0, 0.0, 1.0])))
            body_res = analyze_parts(rot_parts, up=up_body)
            body_role = role_signature(body_res)
            fixed_res = analyze_parts(rot_parts, up=(0.0, 0.0, 1.0))
            fixed_role = role_signature(fixed_res)
            tilt = rname != "rz90"
            rows.append({
                "case": name, "rotation": rname, "tilt_relative_to_world_up": tilt,
                "co_rotated_up": list(up_body),
                "co_rotated_role_preserved": bool(body_role == base_role),
                "co_rotated_changes": _changes(base_role, body_role),
                "fixed_world_up_role_preserved": bool(fixed_role == base_role),
                "fixed_world_up_changes": _changes(base_role, fixed_role),
                "fixed_world_up_bearing": fixed_role["bearing"],
                "base_bearing": base_role["bearing"],
                "fixed_world_up_structural_status": {
                    c: fixed_role["states"].get(c) for c in STRUCTURAL_CODES},
                "base_structural_status": {
                    c: base_role["states"].get(c) for c in STRUCTURAL_CODES},
            })
    co_passed = sum(1 for r in rows if r["co_rotated_role_preserved"])
    yaw_rows = [r for r in rows if r["rotation"] == "rz90"]
    yaw_passed = sum(1 for r in yaw_rows if r["fixed_world_up_role_preserved"])
    tilt_rows = [r for r in rows if r["tilt_relative_to_world_up"]]
    tilt_preserved = sum(1 for r in tilt_rows if r["fixed_world_up_role_preserved"])
    tilt_na = sum(1 for r in tilt_rows if all(
        r["fixed_world_up_structural_status"].get(c) == "not_applicable"
        for c in STRUCTURAL_CODES))
    tilt_wrong_bearing = sum(1 for r in tilt_rows
                             if r["fixed_world_up_bearing"] is not None
                             and r["fixed_world_up_bearing"] != r["base_bearing"])

    # Suspended structure: a horizontal board hangs from two cables attached to
    # a top anchor.  Currently grounding assumes load-bearing parts reach ground.
    hang_res = analyze_parts(suspended_board_parts())
    hang_states = _states(hang_res)

    # Slanted supports: four legs tilted 18 degrees still touch board and ground.
    slant_res = analyze_parts(slanted_table_parts())
    slant_by = _by_code(slant_res)
    slant_relations = [g["relation"] for g in
                       slant_by["part_connection"]["evidence"].get("gaps", [])]
    slanted_ok = (all(slant_by[c]["status"] == "pass" for c in STRUCTURAL_CODES)
                  and slant_relations and all(x == "touching" for x in slant_relations))
    return {
        "rows": rows,
        "co_rotated_passed": co_passed, "co_rotated_total": len(rows),
        "fixed_world_tilt_preserved": tilt_preserved,
        "fixed_world_tilt_total": len(tilt_rows),
        "fixed_world_tilt_all_not_applicable": tilt_na,
        "fixed_world_tilt_wrong_bearing": tilt_wrong_bearing,
        "yaw_fixed_world_passed": yaw_passed, "yaw_fixed_world_total": len(yaw_rows),
        "gravity_frame_note": (
            "共转 up 检验体坐标固有语义；固定世界 up 检验重力相对支撑。"
            "当前分析器只有一个坐标系，不能同时分别报告两者。"),
        "hanging_structure": {
            "states": hang_states,
            "structural_status": {c: hang_states.get(c) for c in STRUCTURAL_CODES},
            "suspension_recognized_as_supported": all(
                hang_states.get(c) == "pass" for c in STRUCTURAL_CODES),
            "limitation": "支撑模型只寻找承载面下方接地支撑，不含上方悬挂受拉构件；无独立下方支撑时显式标记 not_applicable 而不是 fail",
        },
        "slanted_supports": {
            "states": _states(slant_res),
            "relations": slant_relations,
            "passed": bool(slanted_ok),
            "note": "倾斜但精确接触承载面与地面的支撑腿仍可识别",
        },
    }


def _duplicate_faces(parts):
    out = []
    for p in parts:
        q = copy.deepcopy(p)
        q["triangles"] = q["triangles"] + [list(t) for t in q["triangles"]]
        out.append(q)
    return out


def _split_bearing_tiles(plate, nx=2, ny=2):
    vs = plate["vertices"]
    x0, x1 = min(v[0] for v in vs), max(v[0] for v in vs)
    y0, y1 = min(v[1] for v in vs), max(v[1] for v in vs)
    z0, z1 = min(v[2] for v in vs), max(v[2] for v in vs)
    xs = [x0 + (x1 - x0) * i / nx for i in range(nx + 1)]
    ys = [y0 + (y1 - y0) * i / ny for i in range(ny + 1)]
    tiles = []
    for i in range(nx):
        for j in range(ny):
            tiles.append(_box_part(f"tile_{i}_{j}", (xs[i], ys[j], z0),
                                   (xs[i + 1], ys[j + 1], z1)))
    return tiles


def _split_leg_segments(leg, n=4):
    vs = leg["vertices"]
    z0, z1 = min(v[2] for v in vs), max(v[2] for v in vs)
    xs = [min(v[0] for v in vs), max(v[0] for v in vs)]
    ys = [min(v[1] for v in vs), max(v[1] for v in vs)]
    out = []
    for i in range(n):
        za = z0 + (z1 - z0) * i / n
        zb = z0 + (z1 - z0) * (i + 1) / n
        out.append(_box_part(f"legseg_{i}", (xs[0], ys[0], za), (xs[1], ys[1], zb)))
    return out


def fragment_experiment():
    base = structural_fixture()
    base_res = analyze_parts(base)
    base_role = role_signature(base_res)
    rows = []

    # 1) duplicate faces: structural role must stay, topology trust should drop
    dup_res = analyze_parts(_duplicate_faces(base))
    dup_role = role_signature(dup_res)
    dup_by = _by_code(dup_res)
    nm_edges = sum((m.get("mesh_topology") or {}).get("non_manifold_edges", 0)
                   for m in dup_res["metrics"])
    rows.append({
        "case": "duplicate_faces_all_parts", "expected_role_preserved": True,
        "role_preserved": bool(dup_role == base_role),
        "passed": bool(dup_role == base_role
                      and dup_by["local_wall_thickness"]["status"] == "uncertain"),
        "structural_status": {c: dup_role["states"].get(c) for c in STRUCTURAL_CODES},
        "wall_status": dup_by["local_wall_thickness"]["status"],
        "non_manifold_edges": nm_edges,
        "note": "重复面保持结构角色，但壁厚拓扑显式降为 uncertain，可信度下降",
    })

    # 2) near decorative cube sitting on the tabletop (not grounded, not far auxiliary)
    decor = copy.deepcopy(base) + [_box_part("decor_on_top", (-0.1, -0.1, 1.2), (0.1, 0.1, 1.35))]
    decor_res = analyze_parts(decor)
    decor_by = _by_code(decor_res)
    decor_role = role_signature(decor_res)
    rows.append({
        "case": "decorative_cube_on_tabletop", "expected_role_preserved": True,
        "role_preserved": bool(decor_role == base_role),
        "passed": bool(decor_role == base_role),
        "structural_status": {c: decor_role["states"].get(c) for c in STRUCTURAL_CODES},
        "auxiliary_parts": decor_by["support_structure"]["evidence"].get("auxiliary_parts", []),
        "note": "近处装饰未接地，不进入支撑组",
    })

    # 3) far decorative object: still isolated as auxiliary
    far = _box_part("decor_far", (10.0, 0.0, 0.0), (10.1, 0.1, 0.1))
    far_res = analyze_parts(copy.deepcopy(base) + [far])
    far_by = _by_code(far_res)
    far_role = role_signature(far_res)
    rows.append({
        "case": "decorative_far_object", "expected_role_preserved": True,
        "role_preserved": bool(
            all(far_role["states"].get(c) == base_role["states"].get(c)
                for c in STRUCTURAL_CODES)
            and far_role["bearing"] == base_role["bearing"]
            and far_role["supports"] == base_role["supports"]),
        "passed": bool(len(far_by["support_structure"]["evidence"].get("auxiliary_parts", [])) == 1
                       and _states(far_res).get("part_connection") == "pass"),
        "structural_status": {c: far_role["states"].get(c) for c in STRUCTURAL_CODES},
        "auxiliary_parts": far_by["support_structure"]["evidence"].get("auxiliary_parts", []),
        "note": "远处装饰进入 auxiliary_parts 隔离，不计入地面/支撑",
    })

    # 4) segmented bearing into 4 coplanar tiles (beam remains larger single plate)
    tiles = _split_bearing_tiles(base[0], 2, 2)
    seg_parts = tiles + copy.deepcopy(base[1:])
    seg_res = analyze_parts(seg_parts)
    seg_by = _by_code(seg_res)
    seg_role = role_signature(seg_res)
    seg_ss = seg_by["support_structure"]["evidence"]
    seg_semantic_ok = bool(
        seg_role["bearing"] == 0
        and seg_role["states"].get("bearing_surface") == "pass"
        and len(seg_ss.get("bearing_group", [])) == 4
        and len(seg_ss.get("supports", [])) == 1
        and len((seg_ss.get("supports") or [{}])[0].get("members", [])) == 3
        and all(seg_role["states"].get(c) == "pass" for c in STRUCTURAL_CODES))
    rows.append({
        "case": "segmented_bearing_4_tiles_with_beam", "expected_role_preserved": True,
        "role_preserved": bool(seg_semantic_ok),
        "passed": bool(seg_semantic_ok),
        "structural_status": {c: seg_role["states"].get(c) for c in STRUCTURAL_CODES},
        "bearing_selected": seg_by["bearing_surface"]["evidence"].get("selected"),
        "bearing_group": seg_ss.get("bearing_group"),
        "support_groups": seg_ss.get("supports"),
        "changes": [k for k in _changes(base_role, seg_role)
                    if k in ("states", "bearing")],
        "note": "4 块分段桌面单块小于横梁，但合成承载面总面积更大；主承载面选为 4 块合成组（tile source index 独立重编号，结构角色语义保持）",
    })

    # 4b) segmented bearing without competing beam: composite bearing grouping works
    seg_no_beam_parts = tiles + copy.deepcopy(base[1:3])
    seg_no_beam_res = analyze_parts(seg_no_beam_parts)
    seg_no_beam_by = _by_code(seg_no_beam_res)
    seg_no_beam_role = role_signature(seg_no_beam_res)
    ss_nb = seg_no_beam_by["support_structure"]["evidence"]
    composite_size = len(ss_nb.get("bearing_group", []))
    rows.append({
        "case": "segmented_bearing_4_tiles_without_beam", "expected_role_preserved": True,
        "role_preserved": bool(composite_size == 4),
        "passed": bool(composite_size == 4
                      and all(seg_no_beam_role["states"].get(c) == "pass"
                              for c in STRUCTURAL_CODES)),
        "structural_status": {c: seg_no_beam_role["states"].get(c) for c in STRUCTURAL_CODES},
        "bearing_selected": seg_no_beam_by["bearing_surface"]["evidence"].get("selected"),
        "bearing_group": ss_nb.get("bearing_group"),
        "note": "无更大竞争水平单板时，合成承载面分组可形成",
    })

    # 5) segmented support leg into 4 stacked touching segments
    legsegs = _split_leg_segments(base[1], 4)
    parsed = [base[0]] + legsegs + copy.deepcopy(base[2:])
    leg_res = analyze_parts(parsed)
    leg_by = _by_code(leg_res)
    leg_role = role_signature(leg_res)
    leg_ss = leg_by["support_structure"]["evidence"]
    leg_ok = (all(leg_role["states"].get(c) == "pass" for c in STRUCTURAL_CODES)
              and leg_role["bearing"] == base_role["bearing"]
              and len(leg_role["supports"]) == len(base_role["supports"]))
    rows.append({
        "case": "segmented_left_leg_4_touching_segments", "expected_role_preserved": True,
        "role_preserved": bool(leg_ok),
        "passed": bool(leg_ok),
        "structural_status": {c: leg_role["states"].get(c) for c in STRUCTURAL_CODES},
        "support_groups": leg_ss.get("supports"),
        "bearing_selected": leg_by["bearing_surface"]["evidence"].get("selected"),
        "note": "堆叠接触分段保持同一支撑组；成员数量变化但角色保持",
    })

    # 6) tiny-gap tolerance band between whole support assembly and bearing
    gap_rows = []
    contact_tol = _by_code(base_res)["part_connection"]["evidence"]["contact_tolerance"]
    for delta in (0.0, 0.001, 0.01, 0.02, 0.028, 0.029, 0.03, 0.05):
        mod = copy.deepcopy(base)
        for idx in (1, 2, 3):
            mod[idx] = transform_parts([mod[idx]], translate=(0.0, 0.0, -delta))[0]
        res = analyze_parts(mod)
        conn = _by_code(res)["part_connection"]
        gaps = conn["evidence"].get("gaps", [])
        gap = gaps[0] if gaps else {}
        relation = gap.get("relation")
        if delta <= contact_tol:
            expected_ok = conn["status"] == "pass" and relation == "touching"
        else:
            expected_ok = conn["status"] == "fail" and relation == "near_gap"
        row = {
            "delta_m": delta, "delta_ratio_to_contact_tol": round(delta / contact_tol, 3),
            "contact_tolerance": contact_tol, "relation": relation,
            "gap_m": gap.get("gap_m"), "gap_ratio": gap.get("gap_ratio"),
            "part_connection_status": conn["status"], "passed": bool(expected_ok),
        }
        gap_rows.append(row)
        rows.append({
            "case": f"tiny_gap_{delta}", "expected_role_preserved": delta <= contact_tol,
            "role_preserved": bool(conn["status"] == "pass"),
            "passed": bool(expected_ok),
            "structural_status": {c: _states(res).get(c) for c in STRUCTURAL_CODES},
            "gap_detail": row,
            "note": "几何容差带；非课程专属阈值",
        })

    passed = sum(1 for r in rows if r["passed"])
    return {
        "rows": rows, "gap_sweep": gap_rows,
        "passed": passed, "total": len(rows),
        "duplicate_face_wall_trust_degraded": (
            dup_by["local_wall_thickness"]["status"] == "uncertain" and nm_edges > 0),
        "segmented_bearing_role_preserved": rows[3]["role_preserved"],
        "tiny_gap_transition_ok": all(r["passed"] for r in gap_rows),
        "contact_tolerance": contact_tol,
        "role_preservation_rate": round(
            sum(1 for r in rows if r["role_preserved"]
                and not r["case"].startswith("tiny_gap_")) /
            max(1, sum(1 for r in rows if not r["case"].startswith("tiny_gap_"))), 4),
    }


def render_markdown(report):
    G1 = report["welded_assembly"]
    G2 = report["topology_representation"]
    G3 = report["posture_and_gravity"]
    G4 = report["fragments_and_decision"]
    lines = [
        "# Zero-rule round-6 geometric structure identity / 零规则第六轮几何结构身份反事实实验",
        "",
        "目标：第六轮不新增缺陷规则、不改阈值、不升级阻断，用反事实实验检查“几何连通性 ≠ 结构身份”后的边界："
        "焊接/布尔并集、拓扑变更、整体旋转/悬挂/倾斜支撑、碎片与装饰件。所有结果仍为 `mode=shadow, blocking=false`、"
        "零训练、无课程 ID/对象名/课程专属阈值。",
        "",
        "## 1. 焊接装配 / 布尔并集 / 一体化建模",
        "",
        f"对象合并（不焊接）控制组保留角色；但真正焊接后单个连通分量使结构检查失效："
        f"`welded_union_all` 分析分量 **{G1['welded_single_component_analyzed_parts']}**，"
        f"4 项结构检查中 **{G1['welded_structural_na_count']}** 项变成 `not_applicable`。"
        f"部分焊接：{G1['partial_weld_structural_na_count']} 项 `not_applicable`。",
        "",
        "| 用例 | 预期保持角色 | 实际保持 | 结果 | parts | 分析分量 | 结构状态 | 变化键 |",
        "|---|:--:|:--:|:--:|---:|---:|---|---|",
    ]
    for r in G1["rows"]:
        st = ", ".join(f"{k}={v}" for k, v in r["structural_status"].items())
        lines.append(f"| {r['case']} | {r['expected_role_preserved']} | {r['role_preserved']} | "
                     f"{'PASS' if r['passed'] else 'FAIL'} | {r['parts']} | {r['analyzed_parts']} | "
                     f"{st} | {','.join(r['changes']) or '-'} |")
    lines += [
        "",
        "结论：第五轮的“对象组织不变性”只跨过 Blender 对象边界；连通分量仍被当作单一结构部件。"
        "焊接/布尔并集后 tabletop、支撑和横梁共享顶点，整张桌子变成一个部件，`horizontal_plate` 判据无法再选出桌面，"
        "结构角色整体丢失。这是第六轮最明确的限制，不建议用阈值或课程规则绕过。",
        "",
        "## 2. 拓扑变化但外形不变",
        "",
        f"通过：**{G2['passed']}/{G2['total']}**。重三角化、1→4 细分、部件级体素重网格没有改变结构角色与壁厚状态。",
        "",
        "| 模型 | 操作 | 结果 | 三角面变化 | 分析分量 | 耗时 ms | 壁厚状态（同基线） | 变化键 |",
        "|---|---|:--:|---|---:|---:|---|---|",
    ]
    for r in G2["rows"]:
        lines.append(f"| {r['case']} | {r['operation']} | {'PASS' if r['passed'] else 'FAIL'} | "
                     f"{r['triangles_before']}→{r['triangles_after']} | "
                     f"{r['analyzed_parts_before']}→{r['analyzed_parts_after']} | {r['elapsed_ms']} | "
                     f"{r['wall_status']} | {','.join(r['changes']) or '-'} |")
    lines += [
        "",
        "结论：只要连通分量与对象边界仍在，三角化/细分等拓扑表示变化不改变角色结论；体素重网格如果各自保持部件边界也稳定。"
        "表中耗时仅为单次参照（lamp 三角面增至 3–4 倍时约 0.6s），本轮不做性能优化或门禁。"
        "与第 1 组对照，真正的瓶颈是连通分量与结构部件的错位，而不是三角面拓扑本身。",
        "",
        "## 3. 空间姿态：整体旋转、重力方向、倾斜支撑与悬挂",
        "",
        f"姿态反转共性：**随物体共同旋转 up** 的体坐标语义通过 **{G3['co_rotated_passed']}/{G3['co_rotated_total']}**；"
        f"固定世界 up 倾斜时固有结构保持 **{G3['fixed_world_tilt_preserved']}/{G3['fixed_world_tilt_total']}**，"
        f"其中 {G3['fixed_world_tilt_all_not_applicable']} 个变成全结构 `not_applicable`，"
        f"{G3['fixed_world_tilt_wrong_bearing']} 个仍选出承载面但角色/承载面对象已错。"
        f"固定世界 up 的水平 yaw 控制通过 **{G3['yaw_fixed_world_passed']}/{G3['yaw_fixed_world_total']}**。",
        "",
        "| 模型 | 旋转 | 共转 up 保持角色 | 固定 up 保持角色 | 固定 up 承载面 | 固定 up 结构状态 |",
        "|---|---|:--:|:--:|---|---|",
    ]
    for r in G3["rows"]:
        st = ", ".join(f"{k}={v}" for k, v in r["fixed_world_up_structural_status"].items())
        lines.append(f"| {r['case']} | {r['rotation']} | {r['co_rotated_role_preserved']} | "
                     f"{r['fixed_world_up_role_preserved']} | {r['fixed_world_up_bearing']} | {st} |")
    lines += [
        "",
        f"重力与固有结构必须分开看：{G3['gravity_frame_note']}"
        "固定世界 up 下倾斜桌子的“承载能力下降”本身可能是诚实的重力评价，"
        "但 synthetic_table 的 rx45 把桌面错认成横梁（bearing=3），其余多数变成全结构不适用，"
        "说明当前缺少与重力无关的固有结构关系层。",
        "",
        f"- 悬挂结构：结构状态 `{G3['hanging_structure']['structural_status']}`；"
        f"识别为受支撑={G3['hanging_structure']['suspension_recognized_as_supported']}；"
        f"边界：{G3['hanging_structure']['limitation']}。",
        f"- 倾斜支撑：状态 `{G3['slanted_supports']['states']}`；接触关系 `{G3['slanted_supports']['relations']}`；"
        f"通过={G3['slanted_supports']['passed']}。倾斜但真正接触板/地面的腿仍可由精确三角面接触识别。",
        "",
        "## 4. 真实结构与网格碎片 / 装饰 / 分段部件",
        "",
        f"通过：**{G4['passed']}/{G4['total']}**；结构角色保持率（不含间隙扫描）**{G4['role_preservation_rate']}**。"
        "重复面不改变结构角色但让壁厚拓扑可信度降为 `uncertain`；分段承载面暴露了一个真实角色选择盲点。",
        "",
        "| 用例 | 角色保持 | 结果 | 结构状态 | 备注 |",
        "|---|:--:|:--:|---|---|",
    ]
    for r in G4["rows"]:
        if r["case"].startswith("tiny_gap_"):
            continue
        lines.append(f"| {r['case']} | {r['role_preserved']} | {'PASS' if r['passed'] else 'FAIL'} | "
                     f"{', '.join(f'{k}={v}' for k,v in r['structural_status'].items())} | {r.get('note','')} |")
    lines += [
        "",
        "### 微小间隙容差带",
        "",
        f"contact_tolerance = **{G4['contact_tolerance']}**（随 scene_span 缩放）。"
        f"间隙扫描通过：**{G4['tiny_gap_transition_ok']}**；小于容差判为 touching/pass，大于容差判为 near_gap/fail，"
        "这是几何容差带而不是针对课程调阈值。",
        "",
        "| gap m | gap / contact_tol | 关系 | gap_ratio | part_connection | 通过 |",
        "|---:|---:|---|---:|---|---|",
    ]
    for r in G4["gap_sweep"]:
        lines.append(f"| {r['delta_m']} | {r['delta_ratio_to_contact_tol']} | {r['relation']} | "
                     f"{r['gap_ratio']} | {r['part_connection_status']} | {'PASS' if r['passed'] else 'FAIL'} |")
    lines += [
        "",
        "## 发现与边界",
        "",
        f"1. **已具备**：对象组织不变性（第五轮）、拓扑表示不变性（第六轮 {G2['passed']}/{G2['total']}）、"
        f"共转 up 下结构角色保持（{G3['co_rotated_passed']}/{G3['co_rotated_total']}），精确接触对倾斜支撑仍成立；"
        f"碎片与分段反事实 {G4['passed']}/{G4['total']}（含 4 块合成承载面胜过单块更大横梁）。",
        f"2. **明确限制**：焊接/布尔并集使单连通网格失去部件级结构角色；"
        f"固定世界 up 无法区分固有结构与重力承载（倾斜保持率 {G3['fixed_world_tilt_preserved']}/{G3['fixed_world_tilt_total']}），"
        "悬挂结构也不在当前下方支撑模型内。",
        "3. **可信度边界**：重复面使壁厚拓扑显式降为 `uncertain`；微小间隙按随尺度容差带处理，未通过课程规则消除。",
        "4. **未做**：未实现焊接网格的结构分割、未引入体坐标/世界重力双帧、未做大规模性能重构、未调阈值、未升级阻断、未推断设计意图。",
        "",
        "复现：",
        "",
        "```bash",
        f"python3 scripts/zero_rule_geometry_identity_stress.py --base-root {report['base_root']} --write",
        "python3 -m unittest tests.test_zero_rule_round6 tests.test_zero_rule_round5",
        "python3 run_tests.py --fast",
        "```",
    ]
    return "\n".join(lines).rstrip("\n") + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-root", default="/tmp/zero_round4")
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    base_root = Path(args.base_root)
    missing = [c for c in ALL_COURSES
               if not (base_root / c / "output" / c / "mesh.json").exists()]
    if missing:
        print(f"missing exports {missing}; exporting via Blender...", file=sys.stderr)
        blender = find_blender()
        base_root.mkdir(parents=True, exist_ok=True)
        for c in missing:
            export_course(blender, ROOT / "courses" / c / f"{c}.json", base_root)
    hashed = list(DETECTOR_SOURCES) + ["scripts/zero_rule_shadow.py",
                                       "scripts/zero_rule_geometry_identity_stress.py"]
    code_hashes = {}
    for rel in hashed:
        fp = ROOT / rel
        if fp.exists():
            code_hashes[rel] = hashlib.sha256(fp.read_bytes()).hexdigest()
    detector_text = "\n".join((ROOT / rel).read_text(encoding="utf-8")
                              for rel in DETECTOR_SOURCES if (ROOT / rel).exists())
    report = {
        "schema": 1,
        "purpose": "zero-rule round-6 geometric structure identity counterfactual stress",
        "training": "none", "mode": "shadow", "blocking": False,
        "base_root": str(base_root),
        "tested_code_sha256": code_hashes,
        "forbidden_token_hits": [t for t in FORBIDDEN_TOKENS if t in detector_text],
        "valid_states": list(VALID_STATES),
        "welded_assembly": welded_assembly_experiment(),
        "topology_representation": topology_representation_invariance(base_root),
        "posture_and_gravity": posture_experiment(base_root),
        "fragments_and_decision": fragment_experiment(),
    }
    if args.write:
        (ROOT / "docs/archive/zero-rule-line/zero-rule-geometry-identity-stress.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        (ROOT / "docs/archive/zero-rule-line/zero-rule-geometry-identity-stress.md").write_text(
            render_markdown(report), encoding="utf-8")
    G1 = report["welded_assembly"]
    G2 = report["topology_representation"]
    G3 = report["posture_and_gravity"]
    G4 = report["fragments_and_decision"]
    print(f"welded role recovered={G1['welded_structure_identity_recovered']} "
          f"(structural n/a {G1['welded_structural_na_count']}/4); "
          f"topology {G2['passed']}/{G2['total']}; "
          f"co-rotated {G3['co_rotated_passed']}/{G3['co_rotated_total']}; "
          f"fixed-tilt preserved {G3['fixed_world_tilt_preserved']}/{G3['fixed_world_tilt_total']}; "
          f"yaw {G3['yaw_fixed_world_passed']}/{G3['yaw_fixed_world_total']}; "
          f"fragments {G4['passed']}/{G4['total']}; "
          f"forbidden {len(report['forbidden_token_hits'])}")


if __name__ == "__main__":
    main()
