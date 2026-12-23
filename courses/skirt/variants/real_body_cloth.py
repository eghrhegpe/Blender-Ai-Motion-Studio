"""Native cloth on the frozen real-body trajectory (local research only)."""
from math import isfinite

import bpy
import numpy as np
from mathutils import Matrix
from fit_geometry import _points, _rings
import drape_cloth as dc
from probe_anny_reference import world_poses
import blender_anny_binding as binding
from real_body_clearance import BodyClearance
import stride_quality
from cloth_shape_metrics import compare_hem

def angle(frame,motion):
    knots=((1,0.),(14,0.),(24,30.),(32,50.),(38,50.),(56,0.),(68,0.))
    t=next((a+(b-a)*dc._smooth((frame-lo)/(hi-lo)) for (lo,a),(hi,b) in zip(knots,knots[1:]) if lo<=frame<=hi),None)
    if t is None:
        raise ValueError("frame outside trajectory")
    if motion=="standing":
        return (0.,0.)
    if motion=="left":
        return (t,-.28*t)
    if motion=="right":
        return (-.28*t,t)
    raise ValueError(motion)


def install(data,shape,motion,body,rig,collision=True,*,bending=.25):
    if not isfinite(bending) or not 0 <= bending <= 10000:
        raise ValueError("angular bending stiffness outside Blender range")
    scene=bpy.context.scene; garment=scene.objects["Skirt_Main"]
    names=data["bone_labels"].tolist(); parents=data["bone_parents"].tolist()
    rest=data[shape+"_rest_bone_poses"]
    chains=[[names.index(p+"."+s) for p in ("upperleg01","lowerleg01","foot")] for s in ("L","R")]
    hips=[c[0] for c in chains]
    for i in hips:
        rig.pose.bones[names[i]].rotation_mode="QUATERNION"
    labels=data["pose_labels"].tolist()
    expected=data[shape+"_pose_bone_poses"]; expected_v=data[shape+"_pose_vertices"]
    goals={1:"standing",32:"left50" if motion=="left" else "right50" if motion=="right" else "standing",68:"standing"}
    if motion=="left":
        goals[24]="left30"
    for f in range(1,69):
        target=world_poses(rest,chains,parents,angle(f,motion),1)
        if f in goals:
            i=labels.index(goals[f])
            if np.max(abs(target-expected[i]))>3e-6:
                raise ValueError("trajectory pose receipt mismatch")
        for i in hips:
            p=parents[i]; b=rig.pose.bones[names[i]]
            ref=Matrix(target[p])@Matrix(rest[p]).inverted()@Matrix(rest[i])
            b.matrix_basis=ref.inverted()@Matrix(target[i])
            for prop in ("location","rotation_quaternion","scale"):
                b.keyframe_insert(prop,frame=f)
    endpoint={}
    for f,label in goals.items():
        scene.frame_set(f)
        m=binding.measured(body,expected_v[labels.index(label)])
        if m["max_m"]>1e-5:
            raise RuntimeError(("body endpoint mismatch",label,m))
        endpoint[str(f)]=m
    scene.frame_set(1)
    if collision:
        body.modifiers.new("Actual Anny collider","COLLISION")
        body.collision.thickness_outer=.003
        body.collision.thickness_inner=.001
        body.collision.cloth_friction=4.
    _,top=_rings(garment,_points(garment))
    if len(top["vertex_list"])!=32:
        raise ValueError("unexpected waist topology")
    sim=bpy.data.objects.new("Real cloth cage",garment.data.copy())
    scene.collection.objects.link(sim); sim.matrix_world=garment.matrix_world.copy()
    sim.hide_render=True; sim.display_type="WIRE"
    pin=sim.vertex_groups.new(name="DrapePin32")
    pin.add(list(top["vertex_list"]),1.,"REPLACE")
    scene.render.fps=dc.FPS; scene.render.fps_base=1.
    scene.frame_start=1; scene.frame_end=68
    cloth=sim.modifiers.new("Real-body native cloth","CLOTH")
    cloth.settings.vertex_group_mass=pin.name
    cloth.settings.bending_model="ANGULAR"
    for k,v in dict(quality=16,mass=.12,air_damping=2.,pin_stiffness=50.,tension_stiffness=25.,compression_stiffness=20.,shear_stiffness=12.,bending_stiffness=bending).items():
        setattr(cloth.settings,k,v)
    for k,v in dict(use_collision=collision,use_self_collision=True,collision_quality=6,distance_min=.002,self_distance_min=.001,friction=4.,self_friction=4.).items():
        setattr(cloth.collision_settings,k,v)
    cloth.point_cache.frame_start=1; cloth.point_cache.frame_end=68; cloth.point_cache.use_disk_cache=False
    return sim,garment,endpoint

def advance(scene,sim,garment,f):
    scene.frame_set(f)
    ev=sim.evaluated_get(bpy.context.evaluated_depsgraph_get()); mesh=ev.to_mesh()
    try:
        if len(mesh.vertices)!=len(garment.data.vertices) or len(mesh.vertices)!=288:
            raise ValueError("cloth cage correspondence")
        co=np.empty(288*3,dtype=np.float32)
        mesh.vertices.foreach_get("co",co)
        if not np.isfinite(co).all():
            raise ValueError("nonfinite cloth cage")
        garment.data.vertices.foreach_set("co",co)
    finally:
        ev.to_mesh_clear()
    garment.data.update(); bpy.context.view_layer.update()

def measured_body_xyz(body):
    ev=body.evaluated_get(bpy.context.evaluated_depsgraph_get()); mesh=ev.to_mesh()
    try:
        return np.asarray([tuple(ev.matrix_world@v.co) for v in mesh.vertices])
    finally:
        ev.to_mesh_clear()

def run_case(args,data,shape,setup,render):
    result={}
    standing={}
    teachers={}
    teacher_identity=None
    bending=getattr(args,"cloth_bending",.25)
    save_teacher=getattr(args,"cloth_teacher",False)
    # Deliberately fixed split: left trajectory on neutral, right trajectory on weight_med.
    moving="left" if shape=="neutral" else "right"
    routes=[("standing",True),(moving,True)]
    if shape=="neutral" and not getattr(args,"cloth_no_negative",False):
        routes.append((moving,False))
    for motion,collision in routes:
        route=motion if collision else motion+"-no-collision"
        body,rig,waist,_=setup(args,data,shape)
        base=stride_quality.capture()
        sim,garment,endpoint=install(data,shape,motion,body,rig,collision=collision,bending=bending)
        part=base["parts"]["Skirt_Main"]
        rest=np.asarray(part["points"])
        top=np.asarray(part["top"],dtype=int)
        center=rest[top].mean(axis=0)
        hem=sorted(part["bottom"], key=lambda i: np.arctan2(rest[i,1]-center[1],rest[i,0]-center[0]))
        if save_teacher and collision:
            if teacher_identity is None:
                teacher_identity=(rest,top,hem)
            elif not (np.array_equal(rest,teacher_identity[0]) and
                      np.array_equal(top,teacher_identity[1]) and hem==teacher_identity[2]):
                raise ValueError("standing and moving teacher reference cages differ")
        frames=[]
        sampled=(1,14,24,32,38,56,68)
        rows={}
        for f in range(1,69):
            advance(bpy.context.scene,sim,garment,f)
            if f not in sampled and not (save_teacher and collision):
                continue
            pts=np.asarray([tuple(garment.matrix_world@v.co) for v in garment.data.vertices])
            if save_teacher and collision:
                frames.append(pts)
            if f not in sampled:
                continue
            oracle=BodyClearance(measured_body_xyz(body),data["faces"].tolist(),waist_z=waist,leg_z=waist-.20)
            q=stride_quality.measure(base)
            if motion=="standing":
                standing[f]=pts
            delta=np.linalg.norm(pts-standing[f],axis=1)
            row={"clearance":oracle.measure_skirt(),"quality":q,
                 "matched_standing_hem":compare_hem(standing[f],pts,hem),
                 "initial_rest_hem":compare_hem(rest,pts,hem),
                 "matched_standing_cage_delta_mm":{"max":float(delta.max()*1000),
                 "p95":float(np.percentile(delta,95)*1000)}}
            rows[str(f)]=row
            m=row["clearance"]["Skirt_Main"]
            print(shape,"cloth",route,f,m["inside_vertices"],m["intersecting_triangles"],m["inside_depth_mm"],q["warnings"],flush=True)
            if args.views and shape=="weight_med" and motion=="right" and f==32:
                render(args.out/f"cloth-{shape}-right50.png",waist)
        result[route]={"endpoint_native":endpoint,"collision_enabled":collision,
                       "bending_model":"ANGULAR","bending_stiffness":bending,"frames":rows}
        if save_teacher and collision:
            teachers["standing" if motion=="standing" else "moving"]=np.asarray(frames)
    if save_teacher:
        rest,top,hem=teacher_identity
        np.savez_compressed(args.out/f"cloth-teacher-{shape}.npz",
                            frames=np.arange(1,69),rest=rest,top=top,hem=hem,
                            bending_stiffness=bending,**teachers)
    return result
