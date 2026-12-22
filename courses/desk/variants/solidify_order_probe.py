"""Native-only experiment for Solidify order and editable thickness.

blender -b -t 2 --factory-startup --python-exit-code 1 -P solidify_order_probe.py
"""
import bmesh
import bpy
import json
import sys
from pathlib import Path

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / "engine"), str(ROOT / "courses/nightstand/variants"),
                str(Path(__file__).resolve().parent)]
from solidify_reuse import open_shell, select, derive_rotated_shell
from courses._furniture_route import desk_spec
from topology_math import self_intersections

S = desk_spec()
EPS = 2e-6


def near(actual, expected):
    return np.allclose(actual, expected, rtol=0, atol=EPS)


def duplicate(ob, linked=False):
    select(ob)
    bpy.ops.object.duplicate(linked=linked)
    return bpy.context.object


def derive(cab):
    scale=(S.drawer_w/S.cabinet_w,S.drawer_d/S.cabinet_h,S.drawer_height/S.cabinet_d)
    return derive_rotated_shell(cab,"Drawer",scale,S.drawer_wall)


def handle(ob):
    select(ob)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_mode(type="FACE")
    bpy.ops.mesh.select_all(action="DESELECT")
    bm = bmesh.from_edit_mesh(ob.data)
    bm.normal_update()
    f = min((f for f in bm.faces if f.normal.y < -.99),
            key=lambda f: f.calc_center_median().y)
    f.select_set(True)
    bmesh.update_edit_mesh(ob.data)
    bpy.ops.mesh.inset(thickness=S.drawer_handle_inset, depth=0, use_even_offset=True)
    bpy.ops.mesh.extrude_region_move(TRANSFORM_OT_translate={"value": (0,-S.drawer_handle_depth,0)})
    bpy.ops.mesh.select_mode(type="EDGE")
    bpy.ops.mesh.bevel(offset=S.drawer_handle_bevel, segments=3, profile=.5, affect="EDGES")
    bpy.ops.object.mode_set(mode="OBJECT")


def read(ob):
    bpy.context.view_layer.update()
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    bm = bmesh.new()
    try:
        bm.from_mesh(me)
        bm.normal_update()
        tree = BVHTree.FromBMesh(bm)

        def hit(o, d, axis):
            p = tree.ray_cast(Vector(o), Vector(d))[0]
            return None if p is None else round(p[axis], 6)

        pts = np.asarray([tuple(v.co) for v in me.vertices])
        me.calc_loop_triangles()
        tri = np.asarray([tuple(t.vertices) for t in me.loop_triangles], dtype=int)
        faces = list(bm.faces)
        seen, todo = set(), [faces[0]]
        while todo:
            f = todo.pop()
            if f not in seen:
                seen.add(f)
                todo.extend(g for e in f.edges for g in e.link_faces if g not in seen)
        grip = pts[pts[:,1] < -.3-EPS]
        return dict(bounds=[pts.min(0).round(6).tolist(), pts.max(0).round(6).tolist()],
                    grip_span=np.ptp(grip, axis=0).round(6).tolist() if len(grip) else None,
                    VEF=[len(bm.verts),len(bm.edges),len(bm.faces)],
                    nonmanifold=sum(not e.is_manifold for e in bm.edges), connected=len(seen)==len(faces),
                    volume=round(bm.calc_volume(signed=True),9), intersections=self_intersections(pts,tri),
                    front=[hit((x,0,0),(0,-1,0),1) for x in (0,.14)],
                    outside_front=hit((0,-.5,0),(0,1,0),1),
                    floor=hit((.013,.017,.2),(0,0,-1),2),
                    side=hit((0,0,0),(1,0,0),0), back=hit((0,0,0),(0,1,0),1))
    finally:
        bm.free()
        ev.to_mesh_clear()


def full_contract(m, t, has_handle):
    assert near(m["bounds"], [[-.18,-.345 if has_handle else -.3,-.105],[.18,.3,.105]]),m
    assert m["connected"] and not m["nonmanifold"] and not m["intersections"] and m["volume"]>0,m
    assert near(m["front"],[-.30+t,-.30+t]),m
    assert near([m["floor"],m["side"],m["back"],m["outside_front"]],
                [-.105+t,.18-t,.30-t,-.345 if has_handle else -.30]),m
    if has_handle:
        assert near([m["grip_span"][0],m["grip_span"][2]],[.20,.05]),m
    else:
        assert m["VEF"] == [16,28,14],m


def main():
    assert not bpy.data.filepath, "only run in factory startup, not on a user .blend"
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    cab = open_shell((S.cabinet_w,S.cabinet_d,S.cabinet_h),(0,-1,0),S.wall,"Cabinet",True)
    cabinet_start = read(cab)
    base = derive(cab)
    for t in (.02,.024):
        base.modifiers[0].thickness = t
        m = read(base)
        full_contract(m,t,False)
        print("OPEN_SHELL",t,json.dumps(m),flush=True)
    base.modifiers[0].thickness = .02

    # Closed topology alone does not catch incorrectly offset handle surfaces.
    before = duplicate(base)
    handle(before)
    for t in (.02,.024):
        before.modifiers[0].thickness=t
        m=read(before)
        assert not m["nonmanifold"] and m["connected"] and m["intersections"]>0,m
        assert abs(m["front"][0]-(-.3+t)) > .04,m
        print("HANDLE_BEFORE_NEGATIVE",t,json.dumps(m),flush=True)

    after = duplicate(base)
    select(after)
    bpy.ops.object.modifier_apply(modifier=after.modifiers[0].name)
    handle(after)
    m=read(after)
    full_contract(m,.02,True)
    assert m["VEF"]==[36,68,34] and len(after.modifiers)==0,m
    print("HANDLE_AFTER_PASS",json.dumps(m),flush=True)

    # Alt+D shares the control mesh, not each object's modifier settings.
    shell2=duplicate(base,True)
    shell3=duplicate(base,True)
    base.modifiers[0].thickness=.024
    assert base.data==shell2.data==shell3.data
    for obj,t in zip((base,shell2,shell3),(.024,.02,.02)):
        assert near(obj.modifiers[0].thickness,t)
        full_contract(read(obj),t,False)
    print("ALT_D_MODIFIER_THICKNESS_INDEPENDENT",flush=True)

    # The completed (baked) drawers really link geometry and have independent poses.
    d2=duplicate(after,True)
    d3=duplicate(after,True)
    group=(after,d2,d3)
    for i,d in enumerate(group):
        d.location=(S.cabinet_x,S.drawer_origin_y,S.drawer_z+i*(S.drawer_height+S.drawer_gap))
    d3.location.y-=S.top_pull
    bpy.context.view_layer.update()
    assert after.data==d2.data==d3.data
    assert near(d2.location.y-d3.location.y,S.top_pull)
    assert near(d3.location.z-d2.location.z,S.drawer_height+S.drawer_gap)
    for v in after.data.vertices:
        v.co.x *= .95
    after.data.update()
    select(after)
    bpy.context.view_layer.update()
    for d in group:
        assert near(read(d)["bounds"][1][0]-read(d)["bounds"][0][0],.342)
    assert read(cab)==cabinet_start
    print("DESK_SOLIDIFY_ORDER_PASS",bpy.app.version_string,flush=True)


if __name__=="__main__":
    main()
