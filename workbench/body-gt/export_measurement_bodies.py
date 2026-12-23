"""Read native rest meshes, not the visible clothing bounds. Run inside Blender."""
import argparse
import hashlib
from pathlib import Path
import sys
import bpy
import numpy as np

V03_SHA="138498284b142dfea67b9e888fa49bb6c521082f0ba7ba8b5b8893a330127781"

def save(out,v,f,rig,meta):
    ns=[x.name for x in rig.data.bones]
    j=np.array([tuple(rig.matrix_world@x.head_local) for x in rig.data.bones])
    tails=np.array([tuple(rig.matrix_world@x.tail_local) for x in rig.data.bones])
    np.savez(out,v=v,f=f,names=ns,j=j,tails=tails,meta=meta)

def vroid(source,out):
    assert hashlib.sha256(source.read_bytes()).hexdigest()==V03_SHA
    bpy.ops.wm.open_mainfile(filepath=str(source))
    b=bpy.data.objects["Body"];face=bpy.data.objects["Face"];rig=bpy.data.objects["Armature"]
    assert "Skin" in b.data.materials[0].name and "SKIN" in face.data.materials[7].name
    assert bpy.context.scene.unit_settings.scale_length==1
    rig.data.pose_position="REST";bpy.context.view_layer.update()
    vs=[];fs=[]
    for obj,slot in ((b,0),(face,7)):
        m=obj.data;m.calc_loop_triangles()
        v=np.array([tuple(obj.matrix_world@v.co) for v in m.vertices])
        t=np.array([tuple(t.vertices) for t in m.loop_triangles if m.polygons[t.polygon_index].material_index==slot])
        idx,inv=np.unique(t,return_inverse=True)
        fs.append(inv.reshape(-1,3)+sum(len(x) for x in vs));vs.append(v[idx])
    save(out,np.concatenate(vs),np.concatenate(fs),rig,"V03 skin slots; rest; "+V03_SHA)

def mpfb(out):
    bpy.ops.wm.read_homefile(use_empty=True)
    assert "FINISHED" in bpy.ops.mpfb.create_human()
    b=bpy.data.objects["Human"];bpy.context.view_layer.objects.active=b;b.select_set(True)
    assert "FINISHED" in bpy.ops.mpfb.add_standard_rig()
    rig=next(o for o in bpy.data.objects if o.type=="ARMATURE")
    rig.data.pose_position="REST";bpy.context.view_layer.update()
    ev=b.evaluated_get(bpy.context.evaluated_depsgraph_get());m=ev.to_mesh()
    try:
        m.calc_loop_triangles()
        v=np.array([tuple(ev.matrix_world@x.co) for x in m.vertices])
        f=np.array([tuple(t.vertices) for t in m.loop_triangles])
    finally:ev.to_mesh_clear()
    save(out,v,f,rig,"MPFB default, masked evaluated rest; 2.0.18")

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--vroid",type=Path);p.add_argument("--mpfb",action="store_true")
    p.add_argument("--out",type=Path,required=True);a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if bool(a.vroid)==a.mpfb: p.error("choose exactly one model")
    if a.vroid:vroid(a.vroid,a.out)
    else:mpfb(a.out)
