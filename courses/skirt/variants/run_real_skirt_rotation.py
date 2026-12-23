"""Research-only LBS rotation fit from matched real Cloth, with native pose replay."""
import argparse
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Matrix
sys.path.insert(0,str(Path(__file__).resolve().parent))

from run_real_skirt_drive import (BodyClearance, MAIN, WAIST, capture, measured, measure,
                                  pose, render, setup, sha)
from fit_geometry import _points, _rings
from real_body_rotation import deform, fit, pose_angles

LEFT = (1, 2)
RIGHT = (0, 3)
CAP_DEG = 35.


def coordinates(obj, evaluated=False):
    if not evaluated:
        return np.asarray([tuple(p) for p in _points(obj)])
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return np.asarray([tuple(ev.matrix_world@p.co) for p in ev.data.vertices])


def layout(points, top):
    """Use each fitted body's seam dimensions; never reuse neutral's absolute pivot."""
    ring = points[top]
    low, high = ring.min(axis=0), ring.max(axis=0)
    center = (low+high)/2
    radii = (high-low)[:2]/2
    theta = (np.arange(4)+.5)*np.pi/2
    xy = np.column_stack((np.cos(theta), np.sin(theta)))
    axes = np.column_stack((xy[:,1], -xy[:,0], np.zeros(4)))
    pivots = np.column_stack((center[:2]+xy*radii, np.full(4,center[2])))
    uv = points[:,:2]-center[:2]
    u = np.arctan2(uv[:,1],uv[:,0])/(np.pi/2)-.5
    left = np.floor(u).astype(int)
    fraction = u-left
    ratio = np.clip((low[2]-points[:,2]-.035)/.22,0.,1.)
    fraction = fraction*fraction*(3.-2.*fraction)
    ratio = ratio*ratio*(3.-2.*ratio)
    w = np.zeros((len(points),4))
    rows = np.arange(len(points))
    w[rows,left%4] = (1.-fraction)*ratio
    w[rows,(left+1)%4] = fraction*ratio
    w[top,:] = 0.
    return w,pivots,axes


def install(scene, garment, w, pivots):
    rig = bpy.data.objects.new("Fitted Skirt Rotation", bpy.data.armatures.new("Skirt Sectors"))
    scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    rig.show_in_front = True
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        b = rig.data.edit_bones.new("Waist")
        b.head,b.tail = (0,0,0),(0,0,.12)
        for i,p in enumerate(pivots):
            sector = rig.data.edit_bones.new(f"Sector_{i}")
            sector.head,sector.tail = p,p+[0,0,-.22]
            sector.parent = b
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    for obj in (garment,scene.objects[WAIST]):
        waist = obj.vertex_groups.new(name="Waist")
        sectors = [obj.vertex_groups.new(name=f"Sector_{i}") for i in range(4)]
        weights = w if obj == garment else np.zeros((len(obj.data.vertices),4))
        for i,row in enumerate(weights):
            waist.add([i], max(0.,1.-float(row.sum())), "REPLACE")
            for group,weight in zip(sectors,row,strict=True):
                if weight > 0.:
                    group.add([i],float(weight),"REPLACE")
        mod = obj.modifiers.new("Independent rotation control","ARMATURE")
        mod.object = rig
        mod.use_bone_envelopes = False
        obj.modifiers.move(len(obj.modifiers)-1,0)
    bpy.context.view_layer.update()
    return rig


def apply_angles(rig, radians, axes, frame=None):
    for i,(a,axis) in enumerate(zip(radians,axes,strict=True)):
        pb = rig.pose.bones[f"Sector_{i}"]
        rest = pb.bone.matrix_local.to_3x3()
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = (rest.inverted() @ Matrix.Rotation(a,3,axis) @ rest).to_quaternion()
        if frame is not None:
            pb.keyframe_insert("rotation_quaternion", frame=frame,group=pb.name)
    bpy.context.view_layer.update()


def cage(obj):
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = ev.to_mesh()
    try:
        return np.asarray([tuple(ev.matrix_world@p.co) for p in mesh.vertices])
    finally:
        ev.to_mesh_clear()


def compare_native(garment, rig, points, w, pivots, axes, radians):
    # Disable fabrication modifiers temporarily to compare Blender's native cage LBS.
    fabrication = [m for m in garment.modifiers if m.type != "ARMATURE" and m.show_viewport]
    for m in fabrication:
        m.show_viewport = False
    try:
        bpy.context.view_layer.update()
        actual = cage(garment)
        ideal = deform(points,w,pivots,axes,radians)
        error = float(np.linalg.norm(actual-ideal,axis=1).max())
        if error > 1e-5:
            raise ValueError(("native rotation cage mismatch",error))
        return error,actual
    finally:
        for m in fabrication:
            m.show_viewport = True
        bpy.context.view_layer.update()


def experiment(a):
    data = np.load(a.reference,allow_pickle=False)
    reference_sha, baseline_sha = sha(a.reference), sha(a.baseline)
    receipt=json.loads((a.reference.parent/"report.json").read_text())
    if receipt["reference_sha256"] != reference_sha:
        raise ValueError("reference receipt mismatch")
    replay=json.loads((a.baseline.parent/"replay.json").read_text())
    here=Path(__file__).resolve().parent
    srcs={n:here.parents[2]/"engine"/n for n in ("scene.py","mesh_ops.py","snapshot_rows.py","export.py")}
    srcs["skirt.json"]=here.parent/"skirt.json"
    if (replay.get("course")!="skirt" or replay.get("blender")!=bpy.app.version_string
            or replay.get("inputs_sha256")!={k:sha(v) for k,v in srcs.items()}):
        raise ValueError("baseline replay receipt mismatch")
    names, parents, labels = (data[k].tolist() for k in ("bone_labels","bone_parents","pose_labels"))
    faces = data["faces"].tolist()
    palette = {"standing":(0.,0.),"left30":(30.,0.),"left50":(50.,0.),"right50":(0.,50.)}
    report={"schema":1,"blender":bpy.app.version_string,"teacher_sha256":sha(a.teacher),
            "reference_sha256":reference_sha,"baseline_sha256":baseline_sha,"cases":{}}
    trained = None
    a.out.mkdir(parents=True,exist_ok=False)
    for shape in ("neutral","weight_med"):
        body,rig,waist,_ = setup(a,data,shape)
        scene = bpy.context.scene
        garment = scene.objects[MAIN]
        points = coordinates(garment)
        _,ring = _rings(garment,_points(garment))
        top = ring["vertex_list"]
        weights,pivots,axes = layout(points,top)
        if trained is None:
            with np.load(a.teacher,allow_pickle=False) as teach:
                if (not np.array_equal(teach["frames"],np.arange(1,69))
                        or not np.array_equal(np.sort(teach["top"]),np.sort(top))
                        or not np.allclose(teach["rest"],points,rtol=0.,atol=1e-7)):
                    raise ValueError("teacher geometry receipt mismatch")
                delta = teach["moving"][31]-teach["standing"][31]
            # Learn two left-sector rotations only. Other body and right-side pose are held out.
            trained = report["fit"] = fit(points,weights[:,LEFT],pivots[list(LEFT)],axes[list(LEFT)],
                                          delta,cap_deg=CAP_DEG)
        rest,poses,targets = (data[shape+"_"+k] for k in ("rest_bone_poses","pose_bone_poses","pose_vertices"))
        standing = labels.index("standing")
        pose(rig,names,parents,rest,poses[standing])
        base = capture()
        skirt_rig=install(scene,garment,weights,pivots)
        rows=report["cases"][shape]={}
        for label in ("standing","left30","left50","right50","return"):
            ref = "standing" if label=="return" else label
            i = labels.index(ref)
            pose(rig,names,parents,rest,poses[i])
            native = measured(body,targets[i])
            if native["max_m"] > 1e-5:
                raise ValueError(("source replay mismatch",shape,label,native))
            l,r = palette[ref]
            radians=np.zeros(4)
            radians[list(LEFT)]=pose_angles(trained["radians"],l)
            radians[list(RIGHT)]=pose_angles(trained["radians"],r)
            apply_angles(skirt_rig,radians,axes)
            error,actual = compare_native(garment,skirt_rig,points,weights,pivots,axes,radians)
            displacement=np.linalg.norm(actual-points,axis=1)
            pinned_mm=float(displacement[top].max()*1000.)
            if pinned_mm>0.001 or (ref=="standing" and displacement.max()>1e-6):
                raise ValueError(("seam or zero pose drift",shape,label,pinned_mm,displacement.max()))
            q=measure(base)
            oracle=BodyClearance(targets[i],faces,waist_z=waist,leg_z=waist-.20)
            m=oracle.measure_skirt()
            rows[label]={"clearance":m,"quality":q,"native_cage_max_m":error,"pin_max_mm":pinned_mm,
                         "max_displacement_mm":float(displacement.max()*1000.)}
            print(shape,label,m[MAIN]["inside_vertices"],m[MAIN]["intersecting_triangles"],
                  m[MAIN]["inside_depth_mm"],q["warnings"],flush=True)
            if a.views and shape=="weight_med" and label=="right50":
                render(a.out/"rotation-weight_med-right50.png",waist)
        (a.out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    if (sha(a.reference)!=reference_sha or sha(a.baseline)!=baseline_sha
            or sha(a.teacher)!=report["teacher_sha256"]):
        raise ValueError("modified frozen input")
    report["inputs_unchanged"]=True
    (a.out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("reference","baseline","out","teacher"):
        p.add_argument("--"+name,type=lambda p: Path(p).resolve(),required=True)
    p.add_argument("--views",action="store_true")
    experiment(p.parse_args(sys.argv[sys.argv.index("--")+1:]))
