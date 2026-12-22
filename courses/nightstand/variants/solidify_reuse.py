#!/usr/bin/env python3
"""Native Blender open-shell reuse experiment. No course, engine or DSL mutation.

blender -b --factory-startup --python-exit-code 1 --python solidify_reuse.py
Optional: append -- --save /absolute/new-path.blend
"""
import bpy
import bmesh
import json
import math
import sys
from pathlib import Path
from mathutils import Vector
from mathutils.bvhtree import BVHTree

EPS = 1e-6

def select(ob):
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob

def cube(dims, name):
    bpy.ops.mesh.primitive_cube_add(size=2)
    ob = bpy.context.object
    ob.name = name
    ob.scale = tuple(s/2 for s in dims)
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    return ob

def open_shell(dims, opening, thickness, name, even=True):
    ob = cube(dims, name)
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.normal_update()
    faces = [f for f in bm.faces if f.normal.dot(Vector(opening)) > .99]
    assert len(faces) == 1
    bmesh.ops.delete(bm, geom=faces, context="FACES_ONLY")
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()
    mod = ob.modifiers.new("wall", "SOLIDIFY")
    mod.thickness = thickness
    mod.offset = -1
    mod.use_even_offset = even
    bpy.context.view_layer.update()
    return ob

def derive_rotated_shell(cabinet, name, scale, thickness):
    """Independent native shell copy; rotate before resizing in world axes."""

    select(cabinet)
    bpy.ops.object.duplicate(linked=False)
    drawer = bpy.context.object
    drawer.name = name
    bpy.ops.transform.rotate(value=-math.pi/2,orient_axis="X",orient_type="GLOBAL",
                             constraint_axis=(True,False,False))
    bpy.ops.transform.resize(value=scale,orient_type="GLOBAL")
    bpy.ops.object.transform_apply(location=False,rotation=True,scale=True)
    drawer.modifiers[0].thickness = thickness
    bpy.context.view_layer.update()
    return drawer

def derive_drawer(cabinet, name):
    return derive_rotated_shell(cabinet, name, (.36/.44,.34/.50,.21/.40), .02)


def evaluate(ob):
    bpy.context.view_layer.update()
    ev=ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me=ev.to_mesh()
    b=bmesh.new()
    try:
        b.from_mesh(me)
        b.transform(ob.matrix_world)
        b.normal_update()
        values=[tuple(v.co) for v in b.verts]
        lo=[min(v[i] for v in values) for i in range(3)]
        hi=[max(v[i] for v in values) for i in range(3)]
        return dict(dims=[hi[i]-lo[i] for i in range(3)],
                    axes=[sorted(set(round(v[i],5) for v in values)) for i in range(3)],
                    V=len(b.verts),E=len(b.edges),F=len(b.faces),
                    nonmanifold=sum(not e.is_manifold for e in b.edges),
                    volume=b.calc_volume(signed=True))
    finally:
        b.free()
        ev.to_mesh_clear()

def opening_depth(ob, direction):
    """First surface from the intended opening, measured inward from outer plane."""
    ev=ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me=ev.to_mesh()
    b=bmesh.new()
    try:
        b.from_mesh(me)
        b.transform(ob.matrix_world)
        axis=Vector(direction)
        plane=max(v.co.dot(axis) for v in b.verts)
        center=Vector([(min(v.co[i] for v in b.verts)+max(v.co[i] for v in b.verts))/2
                       for i in range(3)])
        origin=center+axis*(plane+.01-center.dot(axis))
        hit=BVHTree.FromBMesh(b).ray_cast(origin,-axis,2.)[0]
        assert hit is not None, "missing inner floor/back"
        return plane-hit.dot(axis)
    finally:
        b.free()
        ev.to_mesh_clear()


def close_vec(actual,expected):
    return len(actual)==len(expected) and all(abs(a-b)<=EPS for a,b in zip(actual,expected))

def exact_shell(result,dims,axes,expected_volume):
    assert close_vec(result["dims"],dims),result
    assert all(close_vec(a,e) for a,e in zip(result["axes"],axes)),result
    assert [result[x] for x in ("V","E","F","nonmanifold")]==[16,28,14,0],result
    assert abs(result["volume"]-expected_volume)<=EPS,result

def main():
    tail=sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
    destination=None
    if tail:
        if len(tail)!=2 or tail[0]!="--save":
            raise SystemExit("usage: -- --save /absolute/new-path.blend")
        destination=Path(tail[1]).resolve()
        if destination.suffix!=".blend" or destination.exists() or not destination.parent.is_dir():
            raise SystemExit("choose a new .blend filename in an existing directory")
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    cabinet_axes=[[-.22,-.19,.19,.22],[-.2,.17,.2],[-.25,-.22,.22,.25]]
    drawer_axes=[[-.18,-.16,.16,.18],[-.17,-.15,.15,.17],[-.105,-.085,.105]]
    expected_cabinet_volume=.44*.40*.50-.38*.37*.44
    expected_drawer_volume=.36*.34*.21-.32*.30*.19
    sources=[]
    for even in (False,True):
        label="even" if even else "default"
        c=open_shell((.44,.40,.50),(0,-1,0),.03,"cabinet_"+label,even)
        baseline=evaluate(c)
        d=derive_drawer(c,"drawer_"+label)
        cabinet=evaluate(c);drawer=evaluate(d)
        cabinet_depth=opening_depth(c,(0,-1,0))
        drawer_depth=opening_depth(d,(0,0,1))
        assert cabinet_depth>.2 and drawer_depth>.1, "opening points the wrong way"
        cabinet["opening_depth_m"]=cabinet_depth
        drawer["opening_depth_m"]=drawer_depth
        assert baseline=={k:v for k,v in cabinet.items() if k!="opening_depth_m"}, "drawer changes must not alter source cabinet"
        assert c.data!=d.data and len(c.data.polygons)==len(d.data.polygons)==5
        assert math.isclose(c.modifiers[0].thickness,.03,abs_tol=EPS)
        assert math.isclose(d.modifiers[0].thickness,.02,abs_tol=EPS)
        if even:
            exact_shell(cabinet,[.44,.40,.50],cabinet_axes,expected_cabinet_volume)
            exact_shell(drawer,[.36,.34,.21],drawer_axes,expected_drawer_volume)
            assert abs(cabinet_depth-.37)<EPS
            assert abs(drawer_depth-.19)<EPS
            bad=d.copy()
            bpy.context.collection.objects.link(bad)
            bad.rotation_euler.y=math.pi
            bpy.context.view_layer.update()
            assert close_vec(evaluate(bad)["dims"],drawer["dims"])
            assert opening_depth(bad,(0,0,1))<EPS, "upside-down shell was accepted"
            bpy.data.objects.remove(bad,do_unlink=True)
        else:
            # Negative control: stock defaults are NOT constant-thickness.
            assert close_vec(cabinet["dims"],[.44,.40,.50])
            assert close_vec(drawer["dims"],[.36,.34,.21])
            assert any(not close_vec(a,e) for a,e in zip(cabinet["axes"],cabinet_axes))
            assert any(not close_vec(a,e) for a,e in zip(drawer["axes"],drawer_axes))
            assert abs(cabinet["volume"]-expected_cabinet_volume)>.001
            assert abs(drawer["volume"]-expected_drawer_volume)>.001
        print("SHELL_REUSE",json.dumps(dict(blender=bpy.app.version_string,even_offset=even,cabinet=cabinet,drawer=drawer)),flush=True)
        sources.append((c,d))
    # Demonstration only: show non-overlapping models in saved scene.
    for i,(c,d) in enumerate(sources):
        c.location=(i*.8-.4,0,.25)
        d.location=(i*.8-.4,-.50,.105)
    if destination:
        bpy.ops.wm.save_as_mainfile(filepath=str(destination))
    print("SHELL_REUSE_PASS",flush=True)

if __name__=="__main__":
    main()
