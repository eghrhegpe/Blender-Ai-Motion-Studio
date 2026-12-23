"""Reproduce upper-course affine staging as an explicit negative control."""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"courses/skirt/variants"),str(Path(__file__).resolve().parent)]
from engine.geometry_structure import boundary_loops
from engine.geometry_math import triangles_intersect
from run_real_skirt_drive import setup
from blender_anny_binding import pose, measured, sha
from probe_real_body_oracle import native_snapshot, native_oracle
from fit_pose_probe import _surface


def append(path, names, collection):
    with bpy.data.libraries.load(str(path), link=False) as (src,dst):
        if not set(names)<=set(src.objects):
            raise ValueError("missing components")
        dst.objects=list(names)
    for obj in dst.objects:
        collection.objects.link(obj)
    bpy.context.view_layer.update()
    return dst.objects


def mesh(ob):
    e=ob.evaluated_get(bpy.context.evaluated_depsgraph_get()); m=e.to_mesh()
    try:
        m.calc_loop_triangles()
        return [tuple(e.matrix_world@p.co) for p in m.vertices],[tuple(t.vertices) for t in m.loop_triangles],[tuple(f.vertices) for f in m.polygons]
    finally:
        e.to_mesh_clear()


def loops(ob):
    mod=next(m for m in ob.modifiers if m.type=="SOLIDIFY")
    was=mod.show_viewport; mod.show_viewport=False
    try:
        bpy.context.view_layer.update(); v,_,f=mesh(ob)
        c=boundary_loops(len(v),f)
        if len(c)!=4 or any(not x["closed"] for x in c):
            raise ValueError("shirt openings changed")
        centers=sorted((np.mean([v[i] for i in x["vertex_list"]],axis=0) for x in c),key=lambda x:x[2])
        return centers[0],max(centers[1:3],key=lambda x:x[0]),centers[3]
    finally:
        mod.show_viewport=was; bpy.context.view_layer.update()


def surf(ob):
    v,t,_=mesh(ob)
    return _surface(v,t)


def pairs(first,second):
    _,a,A=first; _,b,B=second
    return sum(triangles_intersect(a[i],b[j]) for i,j in A.overlap(B))


def identity(ob):
    return (len(ob.data.vertices),len(ob.data.polygons),tuple(x.name if x else "" for x in ob.data.materials),tuple(m.type for m in ob.modifiers))


def check_receipt(path,course):
    receipt=json.loads((path.parent/"replay.json").read_text())
    sources={name:ROOT/"engine"/name for name in ("scene.py","mesh_ops.py","snapshot_rows.py","export.py")}
    sources[course+".json"]=ROOT/"courses"/course/(course+".json")
    if receipt.get("course")!=course or receipt.get("blender")!=bpy.app.version_string or receipt.get("inputs_sha256")!={k:sha(v) for k,v in sources.items()}:
        raise ValueError(("replay receipt mismatch",course))


def main():
    ref,skirt,tpath,bpath=map(Path,sys.argv[sys.argv.index("--")+1:])
    ref=ref.resolve(strict=True);skirt=skirt.resolve(strict=True);tpath=tpath.resolve(strict=True);bpath=bpath.resolve(strict=True)
    inputs={str(v):sha(v) for v in (ref,skirt,tpath,bpath)}
    if json.loads((ref.parent/"report.json").read_text())["reference_sha256"]!=inputs[str(ref)]:
        raise ValueError("reference receipt mismatch")
    for path,course in ((skirt,"skirt"),(tpath,"tshirt-d"),(bpath,"bow")):
        check_receipt(path,course)
    with np.load(ref,allow_pickle=False) as d:
        body,rig,waist,_=setup(SimpleNamespace(baseline=skirt),d,"neutral")
        ns=d["bone_labels"].tolist(); ps=d["bone_parents"].tolist()
        heads=d["neutral_rest_bone_heads"]; rest=d["neutral_rest_bone_poses"]; xyz=d["neutral_rest_vertices"]
        coll=bpy.data.collections.new("Upper staging rejected"); bpy.context.scene.collection.children.link(coll)
        shirt,=append(tpath,["衣身"],coll)
        bow=append(bpath,["蝴蝶结","束带","飘带"],coll)
        originals=[identity(o) for o in (shirt,*bow)]
        hem,cuff,neck=loops(shirt)
        a,b=[heads[ns.index(n)] for n in ("upperarm01.R","lowerarm01.R")]
        arm=a+.56*(b-a); neck_z=float(heads[ns.index("neck01"),2]-.022)
        cx=xyz[(abs(xyz[:,2]-.4)<.03)&(abs(xyz[:,0])<.15),1]
        yy=float((cx.min()+cx.max())/2)
        shirt.matrix_world=Matrix.Translation((0,yy,waist+.014))@Matrix.Diagonal((float(arm[0]/cuff[0]),.9,float((neck_z-waist-.014)/(neck[2]-hem[2])),1.))@Matrix.Translation((0,-float(hem[1]),-float(hem[2])))@shirt.matrix_world
        bpy.context.view_layer.update(); fitted_cuff=loops(shirt)[1]
        z=float(heads[ns.index("clavicle.L"),2]-.012)
        v,t,_=mesh(shirt); tree=BVHTree.FromPolygons(v,t,all_triangles=True)
        hit,_,_,_=tree.ray_cast(Vector((0,-1,z)),Vector((0,1,0)),2)
        if hit is None:
            raise ValueError("mount ray missed")
        rad=.0575/1.4875; back=max(p[1] for o in bow for p in mesh(o)[0])
        kit=Matrix.Translation((0,float(hit.y-back*rad-.002),z))@Matrix.Scale(rad,4)
        for o in bow:
            o.matrix_world=kit@o.matrix_world
        bpy.context.view_layer.update()
        if [identity(o) for o in (shirt,*bow)]!=originals:
            raise ValueError("source identities changed")
        faces=[tuple(f) for f in d["faces"]];rows={}
        for i in (0,1,3):
            pose(rig,ns,ps,rest,d["neutral_pose_bone_poses"][i]); v,t=native_snapshot(body,faces)
            _,oracle,_=native_oracle(v,faces,t,waist_z=waist,leg_z=waist-.2)
            shirt_surface=surf(shirt)
            rows[str(d["pose_labels"][i])]=dict(body_native_error=measured(body,d["neutral_pose_vertices"][i])["max_m"],
                shirt_body=oracle.measure(shirt_surface),bow_shirt_triangle_pairs={o.name:pairs(shirt_surface,surf(o)) for o in bow})
        if any(v["shirt_body"]["intersecting_triangles"]<=0 or sum(v["bow_shirt_triangle_pairs"].values())<=0 for v in rows.values()):
            raise ValueError("upper staging negative failed to discriminate")
        if any(sha(Path(k))!=v for k,v in inputs.items()):
            raise ValueError("source changed")
        print(json.dumps(dict(cuff_offset_mm=float(np.linalg.norm(fitted_cuff-arm)*1000),front_center_m=list(hit),
                              bow_width_m=.115,nominal_ray_margin_m=.002,source_identity_preserved=True,poses=rows),
                         ensure_ascii=False,allow_nan=False))


if __name__=="__main__":
    main()
