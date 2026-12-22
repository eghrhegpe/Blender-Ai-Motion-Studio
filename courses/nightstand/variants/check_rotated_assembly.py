"""Native Blender assembly oracle for a rotated-copy nightstand variant.

Read a reference and candidate without saving either:
  blender -b --factory-startup --python-exit-code 1 --python check_rotated_assembly.py -- \
      stock/model.blend variant/model.blend --mode direct --linked --self-test

The cabinet is the unchanged rectangular reference shell. Clearance is therefore
an analytical containment check against its known opening, not a general
collision solver. Cavity ray probes supplement (but do not constitute a full
self-intersection proof for) closed-manifold and orientation checks.
"""
import argparse
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

CABINET, LOWER, UPPER, TOP = "柜体", "下层抽屉", "上层抽屉", "顶板"
FIXED = (CABINET, TOP)
NAMES = {CABINET, LOWER, UPPER, TOP}
TOL = 2e-5
DIRECT = (.03 * .36/.44, .03 * .34/.50, .03 * .21/.40)


def near(actual, expected, label, tol=TOL):
    assert abs(actual - expected) <= tol, f"{label}: {actual:.6f} != {expected:.6f}"


def snapshot(obj):
    deps = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(deps)
    mesh = ev.to_mesh()
    try:
        points = [tuple(ev.matrix_world @ v.co) for v in mesh.vertices]
        faces = [tuple(p.vertices) for p in mesh.polygons]
    finally:
        ev.to_mesh_clear()
    return points, faces


def canonical_mesh(points, faces, decimals=6):
    def cycle(face):
        values = [tuple(round(c, decimals) for c in points[i]) for i in face]
        # Vertex/polygon enumeration may vary, but preserve winding.
        return min(tuple(values[i:] + values[:i]) for i in range(len(values)))
    return sorted(tuple(round(c, decimals) for c in p) for p in points), sorted(cycle(f) for f in faces)


def bounds(points):
    return tuple(min(p[i] for p in points) for i in range(3)), tuple(max(p[i] for p in points) for i in range(3))


def topology(points, faces, name):
    bm = bmesh.new()
    try:
        verts = [bm.verts.new(p) for p in points]
        for f in faces:
            bm.faces.new([verts[i] for i in f])
        assert all(e.is_manifold and e.is_contiguous for e in bm.edges), f"{name}: nonmanifold or winding"
        assert all(f.calc_area() > 1e-10 for f in bm.faces), f"{name}: degenerate face"
        visited, remaining = set(), [verts[0]]
        while remaining:
            v = remaining.pop()
            if v in visited:
                continue
            visited.add(v)
            remaining.extend(e.other_vert(v) for e in v.link_edges)
        assert len(visited) == len(verts), f"{name}: disconnected mesh"
        assert len(verts) - len(bm.edges) + len(bm.faces) == 2, f"{name}: Euler characteristic"
        volume = bm.calc_volume(signed=True)
        assert volume > 0, f"{name}: nonpositive signed volume"
        return dict(vertices=len(verts), edges=len(bm.edges), faces=len(faces), signed_volume_m3=volume)
    finally:
        bm.free()


def drawer_geometry(points, faces, expected, center, name):
    xw, yw, zt = expected
    x, y, z = center
    front, back, bottom, top = y-.17, y+.17, z-.105, z+.105
    lo, hi = bounds(points)
    for axis, (a, b) in enumerate(zip(lo, (x-.18, front-.045, bottom))):
        near(a, b, f"{name}: minimum axis {axis}")
    for axis, (a, b) in enumerate(zip(hi, (x+.18, back, top))):
        near(a, b, f"{name}: maximum axis {axis}")

    tree = BVHTree.FromPolygons([Vector(p) for p in points], faces)
    def hit(origin, direction, axis, value, label):
        loc, _, index, _ = tree.ray_cast(Vector(origin), Vector(direction), 1.0)
        assert loc is not None and index is not None, f"{name}: missing {label}"
        near(loc[axis], value, f"{name}: {label}")
        return float(loc[axis])

    # Nine distinct vertical rays must reach the cavity floor, not the rim or
    # a closed top. At these positions, the underside must still be present.
    floors = []
    for xx in (x-.10, x, x+.10):
        for yy in (y-.10, y, y+.10):
            floors.append(hit((xx, yy, top+.01), (0,0,-1), 2, bottom+zt, "open-top cavity floor"))
            hit((xx, yy, bottom-.01), (0,0,1), 2, bottom, "underside")
    # Opposing inside/outside samples directly measure each wall, bypassing
    # the protruding central handle on the front.
    left = hit((x,y,z), (-1,0,0), 0, x-.18+xw, "left inner wall")
    right = hit((x,y,z), (1,0,0), 0, x+.18-xw, "right inner wall")
    fore = hit((x+.14,y,z), (0,-1,0), 1, front+yw, "front inner wall")
    rear = hit((x+.14,y,z), (0,1,0), 1, back-yw, "rear inner wall")
    hit((x-.19,y,z), (1,0,0), 0, x-.18, "left exterior")
    hit((x+.19,y,z), (-1,0,0), 0, x+.18, "right exterior")
    hit((x+.14,front-.06,z), (0,1,0), 1, front, "front exterior")
    hit((x+.14,back+.01,z), (0,-1,0), 1, back, "rear exterior")
    handle_points = [p for p in points if p[1] < front-TOL]
    assert handle_points, f"{name}: missing handle"
    hlo, hhi = bounds(handle_points)
    for a, b, label in ((hlo[0],x-.1,"left"),(hhi[0],x+.1,"right"),
                        (hlo[2],z-.025,"bottom"),(hhi[2],z+.025,"top")):
        near(a,b,f"{name}: handle {label}")
    hit((x,front-.06,z), (0,1,0), 1, front-.045, "handle face")
    cap = [p for p in handle_points if abs(p[1]-(front-.045)) <= TOL]
    assert cap, f"{name}: missing front cap"
    clo, chi = bounds(cap)
    near(chi[0]-clo[0], .185, f"{name}: beveled handle face width")
    near(chi[2]-clo[2], .035, f"{name}: beveled handle face height")
    return dict(width_m=hi[0]-lo[0], box_depth_m=back-front, height_m=hi[2]-lo[2],
                handle_extension_m=front-lo[1], handle_width_m=hhi[0]-hlo[0],
                handle_height_m=hhi[2]-hlo[2],
                handle_cap_m=[chi[0]-clo[0],chi[2]-clo[2]],
                walls_m=[left-lo[0],hi[0]-right,fore-front,back-rear],
                bottom_m=sum(floors)/len(floors)-bottom, cavity_floor_probes=len(floors))


def actual_objects():
    objects = {o.name:o for o in bpy.context.scene.objects if o.type=="MESH"}
    assert set(objects)==NAMES, f"unexpected mesh objects: {set(objects)}"
    return objects


def check(reference, *, mode, linked):
    objects = actual_objects()
    meshes = {n:snapshot(o) for n,o in objects.items()}
    topology_results = {n:topology(*m,n) for n,m in meshes.items()}
    for n in FIXED:
        assert canonical_mesh(*meshes[n]) == canonical_mesh(*reference[n]), f"{n}: fixed geometry changed"
    assert objects[LOWER].data != objects[CABINET].data, "drawer sharing cabinet mesh"
    assert objects[UPPER].data != objects[CABINET].data, "drawer sharing cabinet mesh"
    assert (objects[LOWER].data == objects[UPPER].data) == linked, "unexpected drawer data sharing"

    # Cabinet wall opening follows the immutable reference: x ±.19, z .03–.47,
    # back wall starts at y .17. All drawer geometry must fit in this rectangular
    # free-space corridor, including the outward-projecting handle.
    intervals = {n:bounds(meshes[n][0]) for n in (LOWER, UPPER)}
    gaps = {}
    for n,(lo,hi) in intervals.items():
        gap = [lo[0]+.19, .19-hi[0], lo[2]-.03, .47-hi[2], .17-hi[1]]
        assert min(gap)>TOL, f"{n}: cabinet collision / zero clearance {gap}"
        gaps[n] = gap
    near(intervals[UPPER][0][2]-intervals[LOWER][1][2], .01, "inter-drawer gap")
    near(intervals[LOWER][0][1]-intervals[UPPER][0][1], .14, "upper extension")
    near(gaps[LOWER][2], .005, "lower bottom clearance")
    near(gaps[UPPER][3], .005, "upper top clearance")
    near(gaps[LOWER][4], .03, "lower back clearance")
    for n in (LOWER,UPPER):
        near(gaps[n][0], .01, f"{n}: left clearance")
        near(gaps[n][1], .01, f"{n}: right clearance")
    expected = (.02,.02,.02) if mode=="exact" else DIRECT
    dims = {n:drawer_geometry(*meshes[n],expected,center,n) for n,center in (
        (LOWER,(0.,-.03,.14)), (UPPER,(0.,-.17,.36)))}
    exact_match = None
    if mode == "exact":
        # Compare vertex multiplicity and oriented face cycles in world space,
        # not Blender's local axes or enumeration. 10 µm quantized signature.
        exact_match = all(canonical_mesh(*meshes[n], decimals=5) ==
                          canonical_mesh(*reference[n], decimals=5) for n in NAMES)
        assert exact_match, "exact route changed the world geometry signature"
    return dict(mode=mode, linked=linked, fixed_geometry_unchanged=True,
                exact_world_facets_match_10um=exact_match,
                topology=topology_results, drawers=dims,
                cabinet_clearance_m=gaps, interdrawer_gap_m=intervals[UPPER][0][2]-intervals[LOWER][1][2],
                upper_extension_m=intervals[LOWER][0][1]-intervals[UPPER][0][1])


def self_test(path, reference, mode, linked):
    # Reopen candidate each time; no save or mutation of the supplied asset.
    tests = []
    def wrong_rotation(o):
        o.matrix_world = Matrix.Translation(o.matrix_world.translation) @ Matrix.Rotation(math.pi,4,'Y') @ Matrix.Translation(-o.matrix_world.translation) @ o.matrix_world
    def overlap(o):
        o.location.x += .02
    def thin(o):
        # Move the cavity floor towards the exterior (preserve all AABBs).
        # Keep mesh identity intact; linked drawers deliberately share the fault.
        inv = o.matrix_world.inverted()
        thickness = .02 if mode=="exact" else DIRECT[2]
        floor = .035 + thickness
        for v in o.data.vertices:
            p = o.matrix_world @ v.co
            if abs(p.z-floor)<TOL:
                p.z -= .006
                v.co = inv @ p
        o.data.update()
    cases = (("wrong-opening-rotation",wrong_rotation,"open-top cavity floor"),
             ("cabinet-overlap",overlap,"cabinet collision"),
             ("thin-floor",thin,"open-top cavity floor"))
    for label,mutate,reason in cases:
        bpy.ops.wm.open_mainfile(filepath=str(path))
        mutate(bpy.data.objects[LOWER])
        bpy.context.view_layer.update()
        try:
            check(reference,mode=mode,linked=linked)
        except AssertionError as exc:
            assert reason in str(exc), f"{label}: rejected by unrelated check: {exc}"
            tests.append(dict(case=label,rejected=True,reason=str(exc)))
        else:
            raise AssertionError(f"negative control passed: {label}")
    return tests


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("reference",type=Path)
    ap.add_argument("candidate",type=Path)
    ap.add_argument("--mode",choices=("direct","exact"),required=True)
    ap.add_argument("--linked",action="store_true")
    ap.add_argument("--self-test",action="store_true")
    ap.add_argument("--json",type=Path)
    args=ap.parse_args(sys.argv[sys.argv.index("--")+1:])
    ref, cand=args.reference.resolve(),args.candidate.resolve()
    bpy.ops.wm.open_mainfile(filepath=str(ref))
    reference={n:snapshot(o) for n,o in actual_objects().items()}
    bpy.ops.wm.open_mainfile(filepath=str(cand))
    result=check(reference, mode=args.mode, linked=args.linked)
    if args.self_test:
        result["negative_controls"]=self_test(cand,reference,args.mode,args.linked)
    result["blender"]=bpy.app.version_string
    payload=json.dumps(result,ensure_ascii=False)
    if args.json:
        with args.json.open("x",encoding="utf-8") as f:
            f.write(payload+"\n")
    print("ROTATED_ASSEMBLY "+payload)


if __name__=="__main__":
    main()
