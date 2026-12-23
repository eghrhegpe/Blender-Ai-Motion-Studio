import sys, importlib.util, pathlib, json, time, collections, hashlib
import bpy, bmesh
args=sys.argv[sys.argv.index('--')+1:]
UPSTREAM=pathlib.Path(args.pop(0)).resolve()
ROOT=pathlib.Path(args.pop(0)); ROOT.mkdir(parents=True,exist_ok=True)
spec=importlib.util.spec_from_file_location("blender_chronicle_test",UPSTREAM/"__init__.py",submodule_search_locations=[str(UPSTREAM)])
mod=importlib.util.module_from_spec(spec);sys.modules[spec.name]=mod;spec.loader.exec_module(mod)
bpy.ops.wm.read_factory_settings(use_empty=True)
mod.register()
from blender_chronicle_test import runtime, state, playback, storage
mode=args[0];name=args[1]
context=bpy.context
settings=context.scene.chronicle_settings
settings.geometry_checkpoints=True
def mesh_signature(obj):
    st=state.capture_mesh_state(obj,99999)
    canonical=dict(vertices=st["vertices"],edges=sorted(tuple(sorted(e)) for e in st["edges"]),faces=sorted(tuple(p) for p in st["faces"]))
    return dict(exact=st["digest"],canonical=hashlib.sha256(json.dumps(canonical,sort_keys=True).encode()).hexdigest(),counts=[len(st[x]) for x in ("vertices","edges","faces")],location=list(obj.location),scale=list(obj.scale),
                modifiers=[[m.type,getattr(m,"thickness",None),getattr(m,"offset",None)] for m in obj.modifiers],mode=obj.mode)
def scene_sig():
    return {ob.name:mesh_signature(ob) for ob in context.scene.objects if ob.type=="MESH"}
def call(op,**kwargs):
    if name=="undo":return op("EXEC_DEFAULT",True,**kwargs)
    return op(**kwargs)
if mode=="digest":
    call(bpy.ops.mesh.primitive_cube_add)
    ob=context.object; old=state.capture_mesh_state(ob,1000)
    ob.data.vertices[0].co.x+=10;ob.data.update()
    state.apply_mesh_state(context,old)
    new=state.capture_mesh_state(ob,1000)
    print("DIGEST",json.dumps({k:[old[k],new[k]] for k in old if old[k]!=new[k]}))
elif mode=="record":
    rows=[];t=time.perf_counter();session=runtime.start(context); start=time.perf_counter()-t
    def step(label,fn):
        n=len(session["events"]);t=time.perf_counter();fn();context.view_layer.update();act=time.perf_counter()-t
        t=time.perf_counter();runtime.poll(context,force_state=True);runtime.commit_pending_state();dt=time.perf_counter()-t
        recent=session["events"][n:]
        rows.append(dict(label=label,action_ms=act*1000,capture_ms=dt*1000,history=[o.bl_idname for o in context.window_manager.operators],events=[e["type"]+(":"+e["idname"] if "idname" in e else "") for e in recent],meshes=sum(len(e.get("meshes",[])) for e in recent),signatures=scene_sig()))
    step("sink:PLANE",lambda:call(bpy.ops.mesh.primitive_plane_add))
    step("sink:S X .280",lambda:call(bpy.ops.transform.resize,value=(.280,1,1)))
    step("sink:S Y .225",lambda:call(bpy.ops.transform.resize,value=(1,.225,1)))
    step("sink:G Z .900",lambda:call(bpy.ops.transform.translate,value=(0,0,.900)))
    step("sink:APPLY",lambda:call(bpy.ops.object.transform_apply,location=False,rotation=False,scale=True))
    step("sink:TAB",lambda:call(bpy.ops.object.mode_set,mode="EDIT"))
    def select_bmesh():
        ob=context.object;bm=bmesh.from_edit_mesh(ob.data);bm.verts.ensure_lookup_table()
        for f in bm.faces:f.select=False
        for e in bm.edges:e.select=False
        for v in bm.verts:v.select=False
        bm.verts[0].select=True
        bmesh.update_edit_mesh(ob.data)
    step("BMesh select",select_bmesh)
    def direct_bmesh():
        ob=context.object;bm=bmesh.from_edit_mesh(ob.data);bm.verts.ensure_lookup_table();bm.verts[0].co.z-=.025;bmesh.update_edit_mesh(ob.data)
    step("BMesh vertex coordinate",direct_bmesh)
    step("EXIT",lambda:call(bpy.ops.object.mode_set,mode="OBJECT"))
    def add_solid():
        m=context.object.modifiers.new("Solid","SOLIDIFY");m.thickness=.0012;m.offset=-1
    step("RNA modifier Solidify",add_solid)
    def direct_rna():
        context.object.data.vertices[1].co.z-=.010;context.object.data.update()
    step("RNA vertex coordinate",direct_rna)
    t=time.perf_counter();session=runtime.stop(context);stop=time.perf_counter()-t
    p=ROOT/(name+".chronicle.json")
    if p.exists(): raise FileExistsError(p)
    storage.export_session(str(p),session)
    embedded=len(bpy.data.texts[context.scene.chronicle_session_text].as_string().encode())
    report=dict(mode=name,recording_bytes=p.stat().st_size,compact_json_bytes=len(json.dumps(session,separators=(",",":")).encode()),embedded_bytes=embedded,events=dict(collections.Counter(e["type"] for e in session["events"])),mesh_blobs=len(session["mesh_blobs"]),warnings=session["warnings"],start_ms=start*1000,stop_ms=stop*1000,rows=rows,final=scene_sig())
    (ROOT/(name+".record.json")).write_text(json.dumps(report,indent=2))
    print("RECORD",json.dumps(report))
elif mode=="play":
    src=ROOT/(name+".chronicle.json");report=json.loads((ROOT/(name+".record.json")).read_text())
    session=storage.import_session(str(src)); use=args[2]=="yes"
    t=time.perf_counter();result=playback.play(context,session,restore_baseline=True,use_checkpoints=use);elapsed=time.perf_counter()-t
    print("REPLAY",json.dumps(dict(mode=name,use_checkpoints=use,time_ms=elapsed*1000,result=result,original=report["final"],actual=scene_sig(),exact_match=scene_sig()==report["final"])))
mod.unregister()
