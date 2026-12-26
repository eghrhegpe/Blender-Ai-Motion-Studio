"""Read-only observer inside real Blender session; never performs model edits."""
import bpy, bmesh, json, os, time, pathlib
P=pathlib.Path(os.environ["BAMS_GUI_ROOT"])
nonce=os.environ["BAMS_GUI_NONCE"]
bpy.ops.wm.read_factory_settings(use_empty=True)

def state():
    window=bpy.context.window_manager.windows[0]
    area=next(a for a in window.screen.areas if a.type=="VIEW_3D")
    region=next(r for r in area.regions if r.type=="WINDOW")
    rows=[]
    for o in sorted((o for o in bpy.context.scene.objects if o.type=="MESH"),key=lambda o:o.name):
        if o.mode=="EDIT":
            bm=bmesh.from_edit_mesh(o.data)
            bm.verts.ensure_lookup_table(); bm.verts.index_update()
            bm.edges.ensure_lookup_table(); bm.edges.index_update()
            bm.faces.ensure_lookup_table(); bm.faces.index_update()
            verts=list(bm.verts); edges=list(bm.edges); faces=list(bm.faces)
            face_vertices=lambda f:[v.index for v in f.verts]
            edge_vertices=lambda e:[v.index for v in e.verts]
            src="edit_bmesh"
        else:
            verts=list(o.data.vertices); edges=list(o.data.edges); faces=list(o.data.polygons)
            face_vertices=lambda f:list(f.vertices)
            edge_vertices=lambda e:list(e.vertices)
            src="object_mesh"
        rows.append(dict(name=o.name,mode=o.mode,source=src,
            matrix=[list(r) for r in o.matrix_world], location=list(o.location),
            scale=list(o.scale), selected=o.select_get(),
            vertices=[list(v.co) for v in verts],
            worldVertices=[list(o.matrix_world@v.co) for v in verts],
            edges=[edge_vertices(e) for e in edges],
            faces=[face_vertices(f) for f in faces],
            selectedVertices=[v.index for v in verts if v.select],
            selectedEdges=[e.index for e in edges if e.select],
            selectedFaces=[f.index for f in faces if f.select]))
    return dict(version=bpy.app.version_string, buildHash=bpy.app.build_hash.decode(),
        background=bpy.app.background, nonce=nonce, monoNs=time.monotonic_ns(),
        active=bpy.context.view_layer.objects.active.name if bpy.context.view_layer.objects.active else None,
        meshSelectMode=list(bpy.context.tool_settings.mesh_select_mode), objects=rows,
        viewportCenter=[region.x+region.width//2,window.height-(region.y+region.height//2)],
        windowSize=[window.width,window.height])

def write(name,value):
    path=P/name; tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value,indent=2,allow_nan=False)); tmp.replace(path)

def tick():
    try:
        request=P/"request.json"
        if request.exists():
            cmd=json.loads(request.read_text())
            request.unlink()
            if cmd["nonce"]!=nonce: raise RuntimeError("nonce mismatch")
            if cmd["op"]=="snapshot": write(cmd["id"]+".json",state())
            elif cmd["op"]=="save":
                bpy.ops.wm.save_as_mainfile(filepath=str(P/"actual.blend"))
                write(cmd["id"]+".json",state())
                bpy.ops.wm.quit_blender(); return None
            else: raise RuntimeError("unknown operation")
        return .10
    except Exception as e:
        write("observer-error.json",dict(error=repr(e)))
        bpy.ops.wm.quit_blender(); return None

bpy.app.timers.register(tick,first_interval=.2)
