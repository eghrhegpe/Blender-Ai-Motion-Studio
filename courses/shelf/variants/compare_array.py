"""Native Blender control, runs on an isolated loaded .blend; never saves it."""
import bpy
import json
from pathlib import Path
import sys

scenario, output = sys.argv[sys.argv.index("--")+1:]
BOARD="底层层板"
source=bpy.data.objects[BOARD]


def activate(obj):
    for item in bpy.context.scene.objects:item.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active=obj


def shelves():
    return [o for o in bpy.context.scene.objects if o.type=="MESH" and o.name.endswith("层板")]


def evaluated_parts(objects):
    deps=bpy.context.evaluated_depsgraph_get()
    parts=[]
    for obj in objects:
        ev=obj.evaluated_get(deps);mesh=ev.to_mesh()
        points=[tuple(ev.matrix_world @ v.co) for v in mesh.vertices]
        adj=[[] for _ in points]
        for e in mesh.edges:
            a,b=e.vertices;adj[a].append(b);adj[b].append(a)
        left=set(range(len(points)))
        while left:
            queue=[left.pop()];part=[]
            while queue:
                i=queue.pop();part.append(points[i])
                for j in adj[i]:
                    if j in left:left.remove(j);queue.append(j)
            parts.append(part)
        ev.to_mesh_clear()
    return parts


def bounds(objects):
    result=[]
    for part in evaluated_parts(objects):
        lo=[min(p[k] for p in part) for k in range(3)]
        hi=[max(p[k] for p in part) for k in range(3)]
        result.append((tuple(round((a+b)/2,5) for a,b in zip(lo,hi)),
                       tuple(round(b-a,5) for a,b in zip(lo,hi))))
    return sorted(result)


def resize_source(factor):
    activate(source);bpy.context.scene.tool_settings.transform_pivot_point="MEDIAN_POINT"
    bpy.ops.object.mode_set(mode="EDIT");bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.transform.resize(value=(1.,1.,factor))
    bpy.ops.object.mode_set(mode="OBJECT");bpy.context.view_layer.update()


def check_centers(parts,heights,thickness):
    assert len(parts)==len(heights),parts
    assert [c[2] for c,_ in parts]==heights,parts
    assert all(c[:2]==(0.,0.) and s[:2]==(.76,.28) for c,s in parts),parts
    assert [s[2] for _,s in parts]==thickness,parts


midpoints={};parameters={}
if scenario in ("array","relative"):
    m=source.modifiers[0]
    assert m.type=="ARRAY" and m.fit_type=="FIXED_COUNT" and m.count==3
    assert not m.use_relative_offset and m.use_constant_offset and not m.use_object_offset and not m.use_merge_vertices
    assert abs(m.constant_offset_displace.z-.49)<1e-6
    if scenario=="relative":
        m.use_constant_offset=False;m.use_relative_offset=True
        m.relative_offset_displace=(0,0,24.5)
        bpy.context.view_layer.update()

fixed=[bpy.data.objects[n] for n in ("左侧板","右侧板","背板")]
fixed_before=bounds(fixed)
before=bounds(shelves());check_centers(before,[.11,.6,1.09],[.02]*3)

if scenario=="array":
    original=[v.co.copy() for v in source.data.vertices]
    for u in (.25,.5,.75):
        resize_source(1+.2*u)
        midpoints[str(u)]=[p for part in evaluated_parts(shelves()) for p in part]
        for vertex,co in zip(source.data.vertices,original):vertex.co=co
        source.data.update();bpy.context.view_layer.update()

resize_source(1.2)
after=bounds(shelves())
if scenario=="duplicate":
    check_centers(after,[.11,.6,1.09],[.024,.02,.02])
elif scenario=="relative":
    check_centers(after,[.11,.698,1.286],[.024]*3)
else:
    check_centers(after,[.11,.6,1.09],[.024]*3)
    # Spacing and count edits independently influence the evaluated copies.
    m.constant_offset_displace=(0,0,.44);bpy.context.view_layer.update()
    spaced=bounds(shelves());check_centers(spaced,[.11,.55,.99],[.024]*3)
    parameters["spacing_44cm"]=[c[2] for c,_ in spaced]
    m.count=2;bpy.context.view_layer.update()
    fewer=bounds(shelves());check_centers(fewer,[.11,.55],[.024]*2)
    parameters["count_2"]=[c[2] for c,_ in fewer]
    m.count=4;bpy.context.view_layer.update()
    outside=bounds(shelves());assert outside[-1][0][2]+outside[-1][1][2]/2>1.2
    parameters["count_4_without_adjustment"]=[c[2] for c,_ in outside]
    m.constant_offset_displace=(0,0,.32);bpy.context.view_layer.update()
    four=bounds(shelves());check_centers(four,[.11,.43,.75,1.07],[.024]*4)
    parameters["count_4_pitch_32cm"]=[c[2] for c,_ in four]
assert bounds(fixed)==fixed_before
result=dict(object_count=len(shelves()),mesh_data_blocks=len({o.data.as_pointer() for o in shelves()}),
    after=after,midpoints=midpoints,parameters=parameters)
Path(output).write_text(json.dumps(result),encoding="utf-8")
