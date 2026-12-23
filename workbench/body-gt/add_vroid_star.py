"""Add previously validated seven-part star to an already-open V05/V06 source.
Only star geometry/materials are added; original pose position, Action and
frame are restored. Known-placement transfer is gated by actual rest intersections.
"""
import json, math, sys
from pathlib import Path
import bpy
import numpy as np
from mathutils import Matrix,Vector

def add_star(repo, placement_json, *, validate=True):
    repo=Path(repo).resolve(); folder=repo/'workbench/modeling-knowledge'
    sys.path[:0]=[str(folder),str(repo)]
    import mk_lib as mk
    from wear_assets import apply_transform,STAR_PARTS
    from engine.geometry_math import triangles_intersect
    if any(name in bpy.data.objects for name in STAR_PARTS):
        raise RuntimeError("Target already contains Star_ objects; refuse duplicate insertion")
    source=json.loads(Path(placement_json).read_text())
    p=source['placement']; origin=np.array(p['origin']);n=np.array(p['normal']);n/=np.linalg.norm(n)
    up=np.array([0.,0.,1.]);y=up-n*np.dot(up,n);y/=np.linalg.norm(y);x=np.cross(y,n)
    R=np.column_stack([x,y,n]);M=Matrix((*[tuple(R[i])+(float(origin[i]),) for i in range(3)],(0.,0.,0.,1.)))
    from build_assets import build_proc_star
    rig=bpy.data.objects['Armature']; s=bpy.context.scene;oldpose=rig.data.pose_position;oldframe=s.frame_current
    oldaction=rig.animation_data.action if rig.animation_data else None
    rig.data.pose_position='REST';bpy.context.view_layer.update()
    coll=mk.ensure_collection('V06 Star Hairclip')
    star=build_proc_star(coll,mk.palette());parts=[star['main'],star['enamel'],star['stud']]+star['clip_parts']
    for o in parts:
        apply_transform(o);o.matrix_world=M@o.matrix_world;apply_transform(o)
        mk.bind_rigid(o,rig,{'J_Bip_C_Head':1.});o.parent=rig;o.matrix_parent_inverse=rig.matrix_world.inverted()
    bpy.context.view_layer.update()
    report={'parts':[o.name for o in parts],'rest_counts':{}}
    if validate:
        existing=[bpy.data.objects[n] for n in ('V03 Layered Hair','Face','Body')]
        vtrees={o.name:(*mk.evaluated_geometry(o),) for o in existing}
        bvhs={nm:mk.bvh_from(v,t) for nm,(v,t) in vtrees.items()}
        for o in parts:
            av,at=mk.evaluated_geometry(o);a_bvh=mk.bvh_from(av,at)
            row={}
            for n,(v,t) in vtrees.items():
                row[n]=sum(bool(triangles_intersect(av[at[i]],v[t[j]])) for i,j in a_bvh.overlap(bvhs[n]))
            report['rest_counts'][o.name]=row
    rig.data.pose_position=oldpose;s.frame_set(oldframe);bpy.context.view_layer.update()
    if rig.animation_data and rig.animation_data.action!=oldaction: raise RuntimeError('Unexpected Action change')
    if any(cnt for row in report['rest_counts'].values() for cnt in row.values()):
        raise RuntimeError(f'Starting hair/face/body differs; placement no longer collision-free: {report}')
    return report

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--repo',type=Path,required=True);p.add_argument('--placement',type=Path,required=True);p.add_argument('--base',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);assert not a.output.exists() and a.base.resolve()!=a.output.resolve()
    bpy.ops.wm.open_mainfile(filepath=str(a.base))
    r=add_star(a.repo,a.placement);print('STAR_TRANSFER_OK',json.dumps(r),flush=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(a.output),compress=True)
