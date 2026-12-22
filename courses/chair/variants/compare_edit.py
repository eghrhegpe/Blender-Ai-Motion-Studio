"""Blender-only control: edit a single leg in independent, linked and mirrored routes.

Runs on a fresh background process with an exported .blend, never saves it.
"""
import bpy
import json
import sys
from pathlib import Path

scenario, output = sys.argv[sys.argv.index("--")+1:]


def activate(obj):
    for item in bpy.context.scene.objects:
        item.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def leg_objects():
    return [o for o in bpy.context.scene.objects if o.type=="MESH" and o.name.startswith("椅腿")]


def part_bounds(objects):
    depsgraph=bpy.context.evaluated_depsgraph_get()
    result=[]
    for obj in objects:
        ev=obj.evaluated_get(depsgraph)
        mesh=ev.to_mesh()
        points=[ev.matrix_world @ v.co for v in mesh.vertices]
        adjacency=[[] for _ in points]
        for e in mesh.edges:
            a,b=e.vertices
            adjacency[a].append(b);adjacency[b].append(a)
        remaining=set(range(len(points)))
        while remaining:
            queue=[remaining.pop()]
            part=[]
            while queue:
                i=queue.pop();part.append(points[i])
                for j in adjacency[i]:
                    if j in remaining:
                        remaining.remove(j);queue.append(j)
            lo=[min(p[k] for p in part) for k in range(3)]
            hi=[max(p[k] for p in part) for k in range(3)]
            center=tuple(round((a+b)/2,5) for a,b in zip(lo,hi))
            size=tuple(round(b-a,5) for a,b in zip(lo,hi))
            result.append((center,size))
        ev.to_mesh_clear()
    return sorted(result)


def native_linked_controls(source):
    # Construct exactly the same four centers with real linked duplication
    # rather than manually assigning a common data block.
    for obj in leg_objects():
        if obj!=source:
            bpy.data.objects.remove(obj,do_unlink=True)
    activate(source)
    for axis,distance in ((0,-1.6),(1,-1.6),(0,1.6)):
        bpy.ops.object.duplicate(linked=True)
        bpy.context.object.location[axis]+=distance
    bpy.context.view_layer.update()


source=bpy.data.objects[{"mirror":"椅腿组","paired-linked":"椅腿后排"}.get(scenario,"椅腿右后")]
if scenario=="paired-linked":
    other=bpy.data.objects["椅腿前排"]
    assert len(leg_objects())==2 and source.data==other.data
    assert source.modifiers[0].type==other.modifiers[0].type=="MIRROR"
    assert source.modifiers[0].as_pointer()!=other.modifiers[0].as_pointer()
if scenario=="linked":
    native_linked_controls(source)
if scenario=="mirror":
    assert len(source.data.vertices)==8
    modifier=source.modifiers[0]
    assert modifier.type=="MIRROR" and list(modifier.use_axis)==[True,True,False]
    assert not modifier.use_mirror_merge
    assert tuple(source.location)==(0,0,0)

before=part_bounds(leg_objects())
fixed=[bpy.data.objects[n] for n in ("坐面","靠背")]
fixed_before=part_bounds(fixed)
expected_centers=sorted((x,y,.5) for x in (-.8,.8) for y in (-.8,.8))
assert [c for c,_ in before]==expected_centers,before
assert all(size==(.2,.2,1.) for _,size in before),before
def resize_source(factor):
    activate(source)
    bpy.context.scene.tool_settings.transform_pivot_point="MEDIAN_POINT"
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.transform.resize(value=(factor,factor,1.0))
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()


midpoints={}
if scenario=="mirror":
    original=[v.co.copy() for v in source.data.vertices]
    for u in (.25,.5,.75):
        resize_source(1+.2*u)
        evaluated=source.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh=evaluated.to_mesh()
        midpoints[str(u)]=[list(evaluated.matrix_world @ v.co) for v in mesh.vertices]
        evaluated.to_mesh_clear()
        # Reset only this in-memory experiment before the next real edit.
        for v,co in zip(source.data.vertices,original):v.co=co
        source.data.update()
        bpy.context.view_layer.update()
resize_source(1.2)

after=part_bounds(leg_objects())
assert [c for c,_ in after]==expected_centers,after
assert part_bounds(fixed)==fixed_before
assert all(size in ((.2,.2,1.),(.24,.24,1.)) for _,size in after),after
changed=sum(size==(.24,.24,1.) for _,size in after)
# Distinguish shared mesh data from independently editable object transforms.
mesh_data_blocks=len({o.data.as_pointer() for o in leg_objects()})
result=dict(changed=changed,leg_parts=len(after),mesh_data_blocks=mesh_data_blocks,
            object_count=len(leg_objects()),after_widths=[size[0] for _,size in after],
            midpoints=midpoints)
if scenario=="paired-linked":
    # Object transforms belong to each row, even when the base mesh is shared.
    untouched=part_bounds([other]); prior=part_bounds([source]); source.location.y+=.1
    bpy.context.view_layer.update()
    moved=part_bounds([source]); assert part_bounds([other])==untouched
    assert moved==sorted(((c[0],round(c[1]+.1,5),c[2]),size) for c,size in prior),moved
    assert part_bounds(fixed)==fixed_before
    result["object_motion_independent"]=True
Path(output).write_text(json.dumps(result),encoding="utf-8")
