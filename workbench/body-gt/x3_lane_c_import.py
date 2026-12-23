import bpy, json
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath="/home/user/sockboots-data/r-screen/repos/lochara/characters/r2-vroid-cc0/build/r2-vroid-cc0.raw.glb")
out={}
for o in bpy.context.scene.objects:
    if o.type=='MESH':
        me=o.data; zs=[(o.matrix_world @ v.co).z for v in me.vertices]
        out[o.name]={'v':len(me.vertices),'f':len(me.polygons),'mats':[m.name if m else None for m in me.materials],'z':[round(min(zs),3),round(max(zs),3)]}
print("OBJ:",json.dumps(out,ensure_ascii=False)[:1500])
print("IMAGES:",[(i.name,i.size[:],i.filepath) for i in bpy.data.images][:10])
bpy.ops.wm.save_as_mainfile(filepath="/home/user/motion-studio-body-review/workbench/body-gt/out/e6/x3/C/vrm_e.blend")
