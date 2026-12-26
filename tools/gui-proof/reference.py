"""Independent headless primitive creation on same Blender build."""
import bpy, os, runpy, pathlib, json
p=pathlib.Path(os.environ["BAMS_GUI_ROOT"])
bpy.ops.wm.read_factory_settings(use_empty=True)
def snapshot():
    obs=[]
    for o in sorted((o for o in bpy.context.scene.objects if o.type=="MESH"),key=lambda o:o.name):
        m=o.data
        obs.append(dict(name=o.name,mode=o.mode,source="object_mesh",matrix=[list(r) for r in o.matrix_world],
            location=list(o.location),scale=list(o.scale),selected=o.select_get(),
            vertices=[list(v.co) for v in m.vertices],worldVertices=[list(o.matrix_world@v.co) for v in m.vertices],
            edges=[list(e.vertices) for e in m.edges],faces=[list(f.vertices) for f in m.polygons],
            selectedVertices=[v.index for v in m.vertices if v.select],
            selectedEdges=[e.index for e in m.edges if e.select],selectedFaces=[f.index for f in m.polygons if f.select]))
    return dict(version=bpy.app.version_string,buildHash=bpy.app.build_hash.decode(),background=bpy.app.background,objects=obs)
def write(name):
    bpy.context.view_layer.update()
    (p/("expected-"+name+".json")).write_text(json.dumps(snapshot(),indent=2,allow_nan=False))
write("start")
bpy.ops.mesh.primitive_cube_add(size=2,location=(0,0,0))
write("cube")
bpy.context.object.scale=(.25,.25,.25)
write("scale")
