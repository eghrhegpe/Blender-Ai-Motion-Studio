"""Desk shell reuse oracle, measured in world space in native Blender.
Reuse the Nightstand snapshot/ray/topology vocabulary, but derive all dimensions
from DeskSpec; the reference is the *same size* original or direct desk.
Ray probes and the analytical rectangular corridor are not a full solid collision proof.
"""
import argparse
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "nightstand" / "variants"))
sys.path.insert(0, str(HERE))
from check_rotated_assembly import bounds, canonical_mesh, near, snapshot, topology
from direct_route import DeskSpec

DRAWERS = ("下层抽屉", "中层抽屉", "上层抽屉")
FIXED = ("右侧柜体", "左前桌腿", "左后桌腿", "后挡板", "桌面")
TOL = 2e-5

def objects():
    result = {o.name: o for o in bpy.context.scene.objects if o.type == "MESH"}
    assert set(result) == set(DRAWERS + FIXED), f"unexpected mesh objects: {set(result)}"
    return result

def expected_walls(spec, mode):
    if mode == "exact":
        return (spec.drawer_wall,) * 3
    return (spec.wall * spec.drawer_w / spec.cabinet_w,
            spec.wall * spec.drawer_d / spec.cabinet_h,
            spec.wall * spec.drawer_height / spec.cabinet_d)

def drawer(points, faces, center, thickness, spec, name):
    x, y, z = center
    tx, ty, tz = thickness
    left, right = x-spec.drawer_w/2, x+spec.drawer_w/2
    front, rear = y-spec.drawer_d/2, y+spec.drawer_d/2
    bottom, top = z-spec.drawer_height/2, z+spec.drawer_height/2
    lo, hi = bounds(points)
    for a,b,label in zip(lo,(left,front-spec.drawer_handle_depth,bottom),("left","front","bottom")):
        near(a,b,f"{name}: outer {label}")
    for a,b,label in zip(hi,(right,rear,top),("right","rear","top")):
        near(a,b,f"{name}: outer {label}")
    tree=BVHTree.FromPolygons([Vector(p) for p in points],faces)
    def hit(origin,direction,axis,expected,label):
        p,_,idx,_=tree.ray_cast(Vector(origin),Vector(direction),3.)
        assert p is not None and idx is not None, f"{name}: missing {label}"
        near(p[axis],expected,f"{name}: {label}")
        return p[axis]

    # Nine vertical probes, well within expected inner box, on top AND underside.
    floors=[]
    for dx in (-.28,0,.28):
        for dy in (-.28,0,.28):
            px=x+dx*spec.drawer_w; py=y+dy*spec.drawer_d
            floors.append(hit((px,py,top+.01),(0,0,-1),2,bottom+tz,"open-top cavity floor"))
            hit((px,py,bottom-.01),(0,0,1),2,bottom,"underside")

    left_inner=hit((x,y,z),(-1,0,0),0,left+tx,"left inner wall")
    right_inner=hit((x,y,z),(1,0,0),0,right-tx,"right inner wall")
    # Front rays avoid the inset handle by sampling halfway between handle and outer edge.
    px = right - spec.drawer_handle_inset / 2
    front_inner=hit((px,y,z),(0,-1,0),1,front+ty,"front inner wall")
    rear_inner=hit((px,y,z),(0,1,0),1,rear-ty,"rear inner wall")
    hit((left-.01,y,z),(1,0,0),0,left,"left exterior")
    hit((right+.01,y,z),(-1,0,0),0,right,"right exterior")
    hit((px,front-.1,z),(0,1,0),1,front,"front exterior")
    hit((px,rear+.01,z),(0,-1,0),1,rear,"rear exterior")
    hit((x,front-.1,z),(0,1,0),1,front-spec.drawer_handle_depth,"handle front")
    handle_pts=[p for p in points if p[1] < front-TOL]
    assert handle_pts,f"{name}: handle missing"
    hlo,hhi=bounds(handle_pts)
    near(hhi[0]-hlo[0],spec.drawer_w-2*spec.drawer_handle_inset,f"{name}: handle width")
    near(hhi[2]-hlo[2],spec.drawer_height-2*spec.drawer_handle_inset,f"{name}: handle height")
    return dict(walls_mm=[1000*(left_inner-left),1000*(right-right_inner),
                          1000*(front_inner-front),1000*(rear-rear_inner)],
                bottom_mm=1000*(sum(floors)/len(floors)-bottom),
                cavity_floor_probes=len(floors),body_width_mm=1000*(right-left))

def check(reference,spec,mode):
    obs=objects()
    meshes={n:snapshot(o) for n,o in obs.items()}
    topology_info={n:topology(*meshes[n],n) for n in DRAWERS}
    for n in FIXED:
        assert canonical_mesh(*meshes[n],decimals=5)==canonical_mesh(*reference[n],decimals=5),f"{n}: fixed world geometry differs"
    # Three linked drawers, two linked legs, three singles: 5 distinct meshes.
    assert len({obs[n].data.as_pointer() for n in DRAWERS})==1
    assert obs["左前桌腿"].data==obs["左后桌腿"].data
    assert len({o.data.as_pointer() for o in obs.values()})==5
    # Cabinet known cavity is rectangular and is itself immutable.
    xmin=spec.cabinet_x-spec.cavity_w/2; xmax=spec.cabinet_x+spec.cavity_w/2
    cavity_top=spec.cabinet_h-spec.wall; cavity_rear=spec.cabinet_d/2-spec.wall
    placement={}
    for n in DRAWERS:
        lo,hi=bounds(meshes[n][0])
        distances=[lo[0]-xmin,xmax-hi[0],lo[2]-spec.wall,cavity_top-hi[2],cavity_rear-hi[1]]
        assert min(distances)>TOL,f"{n}: cabinet collision/zero clearance {distances}"
        near(distances[0],spec.drawer_side_clearance,f"{n}: left gap")
        near(distances[1],spec.drawer_side_clearance,f"{n}: right gap")
        placement[n]=distances
    expected=expected_walls(spec,mode)
    measurement={}
    for n,x,y,z in spec.drawers():
        center=(x,y-(spec.top_pull if n=="上层抽屉" else 0.),z)
        measurement[n]=drawer(*meshes[n],center,expected,spec,n)
    if mode=="exact":
        # Exact same world vertex multiset and oriented face cycles, quantized
        # at 10µm. Do not conflate this with physical continuity/strength.
        assert all(canonical_mesh(*meshes[n],decimals=5)==canonical_mesh(*reference[n],decimals=5)
                   for n in DRAWERS),"exact variant world geometry signature mismatch"
    return dict(mode=mode,cabinet_width_m=spec.cabinet_w,drawers=measurement,
                cavity_clearances_m=placement,topology=topology_info,
                fixed_geometry_unchanged=True,
                exact_world_signature_equal=(mode=="exact"),mesh_data_count=5)

def edit_probe(path):
    """On reopened native mesh, world Y edits must propagate but pose must not."""
    bpy.ops.wm.open_mainfile(filepath=str(path))
    obs=objects()
    before={n:snapshot(o)[0] for n,o in obs.items()}
    old_matrix={n:o.matrix_world.copy() for n,o in obs.items()}
    def activate(o):
        for q in bpy.context.scene.objects:
            q.select_set(False)
        o.select_set(True)
        bpy.context.view_layer.objects.active=o
    def span(vertices,i):
        return max(v[i] for v in vertices)-min(v[i] for v in vertices)
    def unchanged(a,b):
        return len(a)==len(b) and all(math.dist(p,q)<TOL for p,q in zip(a,b))
    activate(obs[DRAWERS[0]])
    bpy.context.scene.tool_settings.transform_pivot_point="MEDIAN_POINT"
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.transform.resize(value=(1,.95,1),orient_type="GLOBAL")
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    after={n:snapshot(o)[0] for n,o in obs.items()}
    for n in obs:
        assert old_matrix[n]==obs[n].matrix_world,n
        if n in DRAWERS:
            near(span(after[n],1),.95*span(before[n],1),f"{n}: global Y mesh edit")
            near(span(after[n],2),span(before[n],2),f"{n}: global Z remains unchanged")
            near(span(after[n],0),span(before[n],0),f"{n}: global X remains unchanged")
        else:
            assert unchanged(before[n],after[n]),f"{n}: unexpected propagation"
    activate(obs[DRAWERS[2]])
    bpy.ops.transform.translate(value=(0,-.03,0),orient_type="GLOBAL")
    bpy.context.view_layer.update()
    for n,o in obs.items():
        expected=[(p[0],p[1]-.03,p[2]) for p in after[n]] if n==DRAWERS[2] else after[n]
        assert unchanged(expected,snapshot(o)[0]),f"{n}: incorrect object-mode translation"
    assert len({obs[n].data.as_pointer() for n in DRAWERS})==1
    return dict(global_y_scaled_depths_m=[span(after[n],1) for n in DRAWERS],
                object_pose_isolated=True)

def negatives(path,reference,spec,mode):
    # Keep original file unchanged; restore before each fault.
    def invert(o):
        p=o.matrix_world.translation
        o.matrix_world=Matrix.Translation(p)@Matrix.Rotation(math.pi,4,"Y")@Matrix.Translation(-p)@o.matrix_world
    def collide(o): o.location.x+=.02
    def thin(o):
        floor=spec.drawer_z-spec.drawer_height/2+expected_walls(spec,mode)[2]
        for v in o.data.vertices:
            p=o.matrix_world@v.co
            if abs(p.z-floor)<TOL:
                p.z-=.005
                v.co=o.matrix_world.inverted()@p
        o.data.update()
    out=[]
    for label,mutate,needle in (("wrong opening",invert,"open-top cavity floor"),
                                ("cabinet collision",collide,"cabinet collision"),
                                ("thin floor",thin,"open-top cavity floor")):
        bpy.ops.wm.open_mainfile(filepath=str(path));mutate(objects()[DRAWERS[0]])
        bpy.context.view_layer.update()
        try:
            check(reference,spec,mode)
        except AssertionError as exc:
            assert needle in str(exc), f"{label} rejected for unrelated reason {exc}"
            out.append(dict(case=label,rejected=True,reason=str(exc)))
        else:
            raise AssertionError(f"negative control passed: {label}")
    return out

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("reference",type=Path)
    ap.add_argument("candidate",type=Path)
    ap.add_argument("--cabinet-width",type=float,default=.44)
    ap.add_argument("--mode",choices=("direct","exact"),required=True)
    ap.add_argument("--self-test",action="store_true")
    ap.add_argument("--edit-probe",action="store_true")
    args=ap.parse_args(sys.argv[sys.argv.index("--")+1:])
    spec=DeskSpec(cabinet_w=args.cabinet_width)
    bpy.ops.wm.open_mainfile(filepath=str(args.reference.resolve()))
    reference={n:snapshot(o) for n,o in objects().items()}
    path=args.candidate.resolve()
    bpy.ops.wm.open_mainfile(filepath=str(path))
    res=check(reference,spec,args.mode)
    if args.self_test: res["negative_controls"]=negatives(path,reference,spec,args.mode)
    if args.edit_probe: res["edit_probe"]=edit_probe(path)
    res["blender"]=bpy.app.version_string
    print("DESK_ROTATED "+json.dumps(res,ensure_ascii=False))

if __name__=="__main__":
    main()
