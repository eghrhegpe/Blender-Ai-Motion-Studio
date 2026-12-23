"""Reconstruct native Blender LBS from a frozen Anny reference (local-only assets).

No fit iteration, nearest-neighbour weight transfer, model redistribution or
production-engine dependency.  Native Blender output is checked by stable vertex ID.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Matrix


def build(data,shape, *, matrix_tolerance=3e-6):
    vertices=data[f"{shape}_rest_vertices"]
    faces=data["faces"]
    names=data["bone_labels"].tolist()
    parent=data["bone_parents"].tolist()
    rest=data[f"{shape}_rest_bone_poses"]
    weights=data["vertex_bone_weights"]
    indices=data["vertex_bone_indices"]
    mesh=bpy.data.meshes.new("AnnyReferenceMesh")
    mesh.from_pydata(vertices.tolist(),[],faces.tolist()); mesh.update()
    body=bpy.data.objects.new("AnnyBody",mesh); bpy.context.collection.objects.link(body)
    rigdata=bpy.data.armatures.new("AnnySourceBind")
    rig=bpy.data.objects.new("AnnyArmature",rigdata); bpy.context.collection.objects.link(rig)
    bpy.context.view_layer.objects.active=rig
    rig.select_set(True); bpy.ops.object.mode_set(mode="EDIT")
    for n,m in zip(names,rest,strict=True):
        b=rigdata.edit_bones.new(n)
        # The source matrix defines the local +Y axis and roll. Display
        # length is arbitrary and does not affect the source skin transform.
        b.head=m[:3,3].tolist()
        b.tail=(m[:3,3]+m[:3,1]*.035).tolist()
        b.align_roll(m[:3,2].tolist())
    for i,k in enumerate(parent):
        if k>=0 and k!=i:
            rigdata.edit_bones[names[i]].parent=rigdata.edit_bones[names[k]]
    bpy.ops.object.mode_set(mode="OBJECT")
    err=max(float(np.max(np.abs(np.array(rigdata.bones[n].matrix_local)-r))) for n,r in zip(names,rest))
    if err>matrix_tolerance:
        raise RuntimeError(f"rest bone matrix mismatch {err:g}")
    for n in names: body.vertex_groups.new(name=n)
    for i,(ids,ws) in enumerate(zip(indices,weights,strict=True)):
        summed={}
        for j,w in zip(ids,ws,strict=True):
            if w>0: summed[int(j)]=summed.get(int(j),0.)+float(w)
        for j,w in summed.items(): body.vertex_groups[j].add([i],w,"REPLACE")
    mod=body.modifiers.new("SourceLBS","ARMATURE"); mod.object=rig
    mod.use_deform_preserve_volume=False; mod.use_vertex_groups=True; mod.use_bone_envelopes=False
    if len(body.data.vertices)!=len(vertices) or [tuple(p.vertices) for p in body.data.polygons]!=[tuple(q) for q in faces]:
        raise RuntimeError("vertex order or polygon topology changed")
    return body,rig,err


def pose(rig,names,parent,rest,target):
    for i,name in enumerate(names):
        p=parent[i]
        local_rest=Matrix(rest[i])
        if p>=0 and p!=i:
            reference=Matrix(target[p]) @ Matrix(rest[p]).inverted() @ local_rest
        else: reference=local_rest
        rig.pose.bones[name].matrix_basis=reference.inverted()@Matrix(target[i])
    bpy.context.view_layer.update()
    return max(float(np.max(np.abs(np.array(rig.pose.bones[n].matrix)-t))) for n,t in zip(names,target))


def measured(body,expected):
    dg=bpy.context.evaluated_depsgraph_get(); obj=body.evaluated_get(dg)
    mesh=obj.to_mesh()
    try:
        xyz=np.asarray([tuple(obj.matrix_world@v.co) for v in mesh.vertices])
        if xyz.shape!=expected.shape:raise RuntimeError("evaluated vertex count changed")
        dist=np.linalg.norm(xyz-expected,axis=1)
    finally: obj.to_mesh_clear()
    return {"max_m":float(dist.max()),"mean_m":float(dist.mean()),"p95_m":float(np.percentile(dist,95))}


def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reference",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    ref=args.reference.resolve(strict=True)
    receipt=json.loads((ref.parent/"report.json").read_text())
    if sha(ref)!=receipt["reference_sha256"]:p.error("reference receipt mismatch")
    if args.out.exists():p.error("new output directory required")
    args.out.mkdir(parents=True)
    data=np.load(ref,allow_pickle=False)
    names=data["bone_labels"].tolist(); parent=data["bone_parents"].tolist()
    labels=data["pose_labels"].tolist()
    rows={}
    for shape in ("neutral","weight_med"):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        body,rig,re=build(data,shape); rest=data[f"{shape}_rest_bone_poses"]
        targets=data[f"{shape}_pose_bone_poses"]; expected=data[f"{shape}_pose_vertices"]
        row={"rest_matrix_max_abs_error":re,"poses":{}}
        for label,target,goal in zip(labels,targets,expected,strict=True):
            me=pose(rig,names,parent,rest,target)
            m=measured(body,goal); m["pose_matrix_max_abs_error"]=me
            row["poses"][label]=m
            print(shape,label,m,flush=True)
        # Negative control: the zero pose cannot satisfy the held-out pose.
        pose(rig,names,parent,rest,targets[0])
        row["wrong_pose_control"]=measured(body,expected[-1])
        file=args.out/f"{shape}-local-reference.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(file.resolve()))
        bpy.ops.wm.open_mainfile(filepath=str(file.resolve()))
        body=bpy.data.objects["AnnyBody"]; rig=bpy.data.objects["AnnyArmature"]
        row["reopen_pose_matrix_max_abs_error"]=pose(rig,names,parent,rest,targets[-1])
        row["reopen_pose"]=measured(body,expected[-1])
        rows[shape]=row
    report={"blender":bpy.app.version_string,"reference_sha256":sha(ref),
            "scope":"native Blender LBS oracle only; not production deformation quality or asset license",
            "variants":rows}
    (args.out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    if any(any(x["max_m"]>1e-5 or x["pose_matrix_max_abs_error"]>1e-5 for x in v["poses"].values())
           or v["reopen_pose"]["max_m"]>1e-5 or v["wrong_pose_control"]["max_m"]<.1 for v in rows.values()):
        raise RuntimeError("source LBS equivalence not established; inspect report")


if __name__=="__main__":main()
