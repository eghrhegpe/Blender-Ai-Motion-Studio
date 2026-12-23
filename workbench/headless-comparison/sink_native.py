"""Standalone native Blender sink model. No course engine/runtime required.
exec(..., {'__name__':'__main__','BAMS_OUTPUT':'/absolute/output'}) is supported.
Creates one isolated object without modifying existing geometry.
"""
import bpy,bmesh,json,os,time,math
from pathlib import Path
from mathutils import Vector
T=time.perf_counter
output = globals().get("BAMS_OUTPUT", os.environ.get("BAMS_OUTPUT"))
if not output: raise RuntimeError("Set BAMS_OUTPUT to a new isolated output directory")
out=Path(output)
if (out/"model.blend").exists(): raise FileExistsError(out/"model.blend")
out.mkdir(parents=True,exist_ok=True)
ctx=bpy.context
scene=ctx.scene
if ctx.mode!="OBJECT": raise RuntimeError("native sink test requires object mode")
prev_active=ctx.view_layer.objects.active
prev_selected=list(ctx.selected_objects)
prev_sel_mode=tuple(ctx.tool_settings.mesh_select_mode)
prev_pivot=ctx.tool_settings.transform_pivot_point
stats={}
t0=T()
def mark(name,ts): stats[name]=round(T()-ts,6)
def bm(): return bmesh.from_edit_mesh(obj.data)
def select_edges(edges):
    ctx.tool_settings.mesh_select_mode=(False,True,False)
    m=bm()
    for f in m.faces:f.select_set(False)
    for e in m.edges:e.select_set(False)
    for v in m.verts:v.select_set(False)
    for e in edges:e.select_set(True)
    m.select_flush_mode()
    bmesh.update_edit_mesh(obj.data)
def snap():
    if ctx.mode=="EDIT_MESH":
        obj.update_from_editmode()
    deps=ctx.evaluated_depsgraph_get()
    ev=obj.evaluated_get(deps)
    me=ev.to_mesh()
    try:
        w=[ev.matrix_world@v.co for v in me.vertices]
        em=bmesh.new()
        em.from_mesh(me)
        bad=sum(not e.is_manifold for e in em.edges)
        boundaries=sum(e.is_boundary for e in em.edges)
        nverts=len(me.vertices); nfaces=len(me.polygons); nedges=len(me.edges)
        em.free()
        mn=[min(v[i] for v in w) for i in range(3)]
        mx=[max(v[i] for v in w) for i in range(3)]
        return dict(vertices=nverts, faces=nfaces, edges=nedges, boundary_edges=boundaries, nonmanifold_including_boundary=bad, euler=nverts-nedges+nfaces, mins=mn,maxs=mx,size=[a-b for a,b in zip(mx,mn)])
    finally:ev.to_mesh_clear()
def checkpoint(name,ts):
    a=T(); r=snap();mark(name+"_evaluation",a);mark(name,ts);return r
def scale_xy(s): bpy.ops.transform.resize(value=(s,s,1), orient_type="GLOBAL", constraint_axis=(True,True,False))
def extrude(dz,s):
    bpy.ops.mesh.extrude_region_move(TRANSFORM_OT_translate=dict(value=(0,0,dz),orient_type="GLOBAL"))
    scale_xy(s)
checkpoints={}
try:
    # Create native plane ring in isolated collection; dimensions applied to vertices.
    start=T()
    for x in prev_selected:x.select_set(False)
    col=bpy.data.collections.new("ABC_Native_Sink")
    scene.collection.children.link(col)
    mesh=bpy.data.meshes.new("ABC_Sink_cage")
    mesh.from_pydata([(-.280,-.225,0),(.280,-.225,0),(.280,.225,0),(-.280,.225,0)],[],[(0,1,2,3)])
    mesh.update()
    obj=bpy.data.objects.new("ABC_Native_Sink",mesh)
    col.objects.link(obj)
    obj.location.z=.9
    obj.select_set(True)
    ctx.view_layer.objects.active=obj
    ctx.tool_settings.transform_pivot_point="MEDIAN_POINT"
    ctx.tool_settings.mesh_select_mode=(True,False,False)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.bevel(offset=.025,segments=3,affect="VERTICES")
    m=bm();long=[e for e in m.edges if e.calc_length()>.1]
    assert len(long)==4,len(long)
    select_edges(long)
    bpy.ops.mesh.subdivide(number_cuts=9,smoothness=0)
    m=bm();assert len(m.verts)==52,len(m.verts)
    ctx.tool_settings.mesh_select_mode=(False,False,True)
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.inset(thickness=.014,use_boundary=True,use_even_offset=True)
    bpy.ops.mesh.delete(type="ONLY_FACE")
    m=bm()
    border=[e for e in m.edges if e.is_boundary]
    comps=[]
    pending=set(border)
    while pending:
        e=pending.pop(); c=[e]; queue=[e]
        while queue:
            for v in queue.pop().verts:
                for n in v.link_edges:
                    if n in pending:
                        pending.remove(n);c.append(n);queue.append(n)
        comps.append(c)
    assert len(comps)==2,[len(c) for c in comps]
    inner=min(comps,key=lambda c:sum(e.calc_length() for e in c))
    assert len(inner)==52,len(inner)
    select_edges(inner)
    checkpoints['rim']=checkpoint('rim',start)
    start=T()
    for dz,s in [(-.045,.929),(-.075,.85),(-.045,.82),(-.012,.8),(-.003,.8)]:extrude(dz,s)
    checkpoints['bowl']=checkpoint('bowl',start)
    start=T()
    bpy.ops.transform.tosphere(value=.20)
    for dz,s,f in [(-.002,.9,.35),(-.002,.9,.55),(-.002,.85,.80),(-.004,.551,1)]:
        extrude(dz,s)
        bpy.ops.transform.tosphere(value=f)
    m=bm();drain=[v.co.copy() for v in m.verts if v.select]
    c=sum(drain,Vector((0,0,0)))/len(drain)
    radii=[(v-c).length for v in drain]
    angles=sorted(math.atan2(v.y-c.y,v.x-c.x) for v in drain)
    gaps=[b-a for a,b in zip(angles,angles[1:])]+[angles[0]+2*math.pi-angles[-1]]
    drain_stats=dict(verts=len(drain),radius_min=min(radii),radius_max=max(radii),diameter=2*sum(radii)/len(radii),angular_max_gap_deg=math.degrees(max(gaps)))
    bpy.ops.object.mode_set(mode="OBJECT")
    checkpoints['drain']=checkpoint('drain',start)
    start=T()
    mod=obj.modifiers.new("Steel sheet 1.2 mm","SOLIDIFY")
    mod.thickness=.0012
    mod.offset=-1
    mod.use_rim=True
    for poly in mesh.polygons:poly.use_smooth=True
    mat=bpy.data.materials.new("ABC Brushed steel")
    mat.diffuse_color=(.72,.76,.8,1);mat.use_nodes=True
    bsdf=mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value=(.62,.68,.73,1)
    bsdf.inputs["Metallic"].default_value=.9
    bsdf.inputs["Roughness"].default_value=.29
    mesh.materials.append(mat)
    ctx.view_layer.update()
    checkpoints['solid']=checkpoint('solid',start)
    from mathutils.bvhtree import BVHTree
    start=T()
    ev=obj.evaluated_get(ctx.evaluated_depsgraph_get())
    em=ev.to_mesh()
    try:
        coords=[ev.matrix_world@v.co for v in em.vertices]
        bvh=BVHTree.FromPolygons(coords,[list(p.vertices) for p in em.polygons])
        ray=bvh.ray_cast(Vector((0,0,1.0)),Vector((0,0,-1.0)))
        drain_stats['center_ray_clear']=ray[0] is None
    finally:ev.to_mesh_clear()
    mark('ray_check',start)
    stats['model_elapsed_before_save']=round(T()-t0,6)
    start=T()
    bpy.ops.wm.save_as_mainfile(filepath=str(out/"model.blend"),copy=True)
    mark('save',start)
    report=dict(blender=bpy.app.version_string,cage=dict(vertices=len(mesh.vertices),faces=len(mesh.polygons),edges=len(mesh.edges)),solidify=dict(thickness=mod.thickness,offset=mod.offset),checkpoints=checkpoints,drain=drain_stats,timing=stats,total_seconds=round(T()-t0,6),object=obj.name,collection=col.name)
    (out/"metrics.json").write_text(json.dumps(report,indent=2))
    print("SINK_NATIVE_REPORT",json.dumps(report,ensure_ascii=False))
finally:
    if ctx.mode=="EDIT_MESH":bpy.ops.object.mode_set(mode="OBJECT")
    ctx.tool_settings.mesh_select_mode=prev_sel_mode
    ctx.tool_settings.transform_pivot_point=prev_pivot
    for x in ctx.selected_objects:x.select_set(False)
    for x in prev_selected:
        if x.name in ctx.view_layer.objects:x.select_set(True)
    ctx.view_layer.objects.active=prev_active
