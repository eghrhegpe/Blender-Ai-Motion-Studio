"""Native Blender property-controlled body/sock shape-key and Action probe.

Private Anny data remains local. This is an E4 open-patch transport proof, not
an independently skinned garment, complete editor or collision solver.
"""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

import bpy
import numpy as np
from mathutils import Vector
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parents[1]/"courses/skirt/variants")]
from blender_anny_binding import build, pose, sha
from probe_real_body_oracle import native_snapshot, native_oracle
from fit_pose_probe import _surface

CONTROL="calf_girth"


def linked_key(obj, rig, target, *, control=CONTROL, label="Calf +8%"):
    if obj.data.shape_keys is None:
        obj.shape_key_add(name="Basis")
    key=obj.shape_key_add(name=label)
    key.data.foreach_set("co",np.asarray(target,dtype=np.float32).ravel())
    driver=key.driver_add("value").driver
    driver.type="AVERAGE"
    var=driver.variables.new()
    var.name="amount"; var.type="SINGLE_PROP"
    var.targets[0].id=rig
    var.targets[0].data_path=f'["{control}"]'
    return key


def patch(d, rig, names):
    mesh=bpy.data.meshes.new("E4 sock patch")
    mesh.from_pydata(d["socks"][0].tolist(),[],d["sock_faces"].tolist()); mesh.update()
    obj=bpy.data.objects.new("E4SockPatch",mesh); bpy.context.collection.objects.link(obj)
    for name in names:
        obj.vertex_groups.new(name=name)
    for i,(ids,weights) in enumerate(zip(d["sock_indices"],d["sock_weights"],strict=True)):
        for j,w in zip(ids,weights,strict=True):
            if w>0:
                obj.vertex_groups[int(j)].add([i],float(w),"ADD")
    mod=obj.modifiers.new("Shared native LBS","ARMATURE")
    mod.object=rig
    mod.use_deform_preserve_volume=False
    mod.use_bone_envelopes=False
    return obj


def skin_snapshot(obj):
    ev=obj.evaluated_get(bpy.context.evaluated_depsgraph_get()); mesh=ev.to_mesh()
    try:
        mesh.calc_loop_triangles()
        return np.asarray([tuple(ev.matrix_world@v.co) for v in mesh.vertices]),[tuple(t.vertices) for t in mesh.loop_triangles]
    finally:
        ev.to_mesh_clear()


def surface_from_quads(points, quads):
    mesh=bpy.data.meshes.new("Control tessellation")
    try:
        mesh.from_pydata(points.tolist(),[],quads.tolist())
        mesh.calc_loop_triangles()
        return _surface(points,[tuple(t.vertices) for t in mesh.loop_triangles])
    finally:
        bpy.data.meshes.remove(mesh)


def stage(a, ref, data, blend):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    body,rig,_=build(ref,"neutral")
    sock=patch(data,rig,ref["bone_labels"].tolist())
    rig[CONTROL]=0.
    rig.id_properties_ui(CONTROL).update(min=0.,max=1.,soft_min=0.,soft_max=1.,description="E4 local calf radius, 0 to +8%; both body and patch respond")
    linked_key(body,rig,data["bodies"][-1])
    linked_key(sock,rig,data["socks"][-1])
    names=ref["bone_labels"].tolist(); parents=ref["bone_parents"].tolist()
    rest=ref["neutral_rest_bone_poses"]
    scene=bpy.context.scene
    for frame,i in ((1,0),(30,1),(60,0)):
        scene.frame_set(frame)
        err=pose(rig,names,parents,rest,data["poses"][i])
        if err>1e-5:
            raise ValueError("native action endpoint mismatch")
        for bone in rig.pose.bones:
            bone.rotation_mode="QUATERNION"
            # Reapply after setting rotation mode to avoid reading a stale field.
        pose(rig,names,parents,rest,data["poses"][i])
        for bone in rig.pose.bones:
            for prop in ("location","rotation_quaternion","scale"):
                bone.keyframe_insert(prop,frame=frame,group=bone.name)
    scene.frame_set(1)
    scene.frame_end=60
    # Both editable meshes remain separate; no Python handler needed on reopening.
    bpy.context.view_layer.objects.active=rig
    bpy.ops.wm.save_as_mainfile(filepath=str(blend))
    bpy.ops.wm.open_mainfile(filepath=str(blend))
    body=bpy.data.objects["AnnyBody"]; rig=bpy.data.objects["AnnyArmature"]; sock=bpy.data.objects["E4SockPatch"]
    return body,rig,sock


def verify_edit_roundtrip(body, rig, sock, blend):
    """Persist a changed slider + action, then repeat absolute edits without drift."""
    def state(value, frame):
        rig[CONTROL]=value
        rig.update_tag(); bpy.context.scene.frame_set(frame); bpy.context.view_layer.update()
        return skin_snapshot(body)[0],skin_snapshot(sock)[0]

    def identity():
        return {
            obj.name: (len(obj.data.vertices),len(obj.data.polygons),
                       tuple(m.type for m in obj.modifiers),
                       tuple(k.name for k in obj.data.shape_keys.key_blocks),
                       len(obj.data.shape_keys.animation_data.drivers))
            for obj in (body,sock)
        }

    def action_identity():
        action=rig.animation_data.action
        return (action.name,tuple(float(x) for x in action.frame_range),len(rig.data.bones))

    edited=state(.5,30)
    sig=identity(); action_sig=action_identity()
    bpy.ops.wm.save_as_mainfile(filepath=str(blend))
    bpy.ops.wm.open_mainfile(filepath=str(blend))
    body=bpy.data.objects["AnnyBody"]; rig=bpy.data.objects["AnnyArmature"]; sock=bpy.data.objects["E4SockPatch"]
    if rig[CONTROL]!=.5 or bpy.context.scene.frame_current!=30 or identity()!=sig or action_identity()!=action_sig:
        raise ValueError("edited scene state did not persist")
    got=skin_snapshot(body)[0],skin_snapshot(sock)[0]
    reopened=max(float(np.linalg.norm(a-b,axis=1).max()) for a,b in zip(edited,got,strict=True))
    if reopened>1e-6:
        raise ValueError("edited .blend round-trip drift")
    baseline=state(0.,1)
    largest=0.
    for _ in range(10):
        state(1.,30)
        current=state(0.,1)
        largest=max(largest,*(float(np.linalg.norm(a-b,axis=1).max()) for a,b in zip(baseline,current,strict=True)))
    if largest>1e-6 or identity()!=sig or action_identity()!=action_sig:
        raise ValueError("repeated absolute edits changed mesh or Action identity")
    return body,rig,sock,{"nondefault_control":.5,"frame":30,"reopen_error_m":reopened,
                          "cycles":10,"return_max_m":largest,"object_action_identity_preserved":True}


def evidence_view(out, body, sock, target):
    scene=bpy.context.scene
    scene.render.engine="BLENDER_WORKBENCH"
    shading=scene.display.shading
    shading.light="STUDIO"; shading.color_type="MATERIAL"
    shading.show_cavity=True; shading.cavity_type="BOTH"; shading.background_type="WORLD"
    if not scene.world:
        scene.world=bpy.data.worlds.new("Evidence world")
    scene.world.color=(.09,.09,.09)
    for obj,color in ((body,(.6,.65,.7,1.)),(sock,(.04,.12,.27,1.))):
        if not obj.data.materials:
            mat=bpy.data.materials.new(obj.name+" evidence")
            mat.diffuse_color=color; obj.data.materials.append(mat)
    if scene.camera is None:
        camera=bpy.data.objects.new("Evidence camera",bpy.data.cameras.new("Evidence camera"))
        scene.collection.objects.link(camera); scene.camera=camera
    camera=scene.camera
    camera.data.type="ORTHO"; camera.data.ortho_scale=.47
    camera.location=target+Vector((-1.5,-.6,.13))
    camera.rotation_euler=(target-camera.location).to_track_quat("-Z","Y").to_euler()
    scene.render.resolution_x=450; scene.render.resolution_y=450
    scene.render.resolution_percentage=100; scene.display.render_aa="8"
    scene.render.image_settings.file_format="PNG"; scene.render.filepath=str(out)
    bpy.ops.render.render(write_still=True)


def evaluate(ref,data,body,rig,sock,views=None):
    faces=[tuple(f) for f in ref["faces"]]
    names=ref["bone_labels"].tolist(); heads=ref["neutral_rest_bone_heads"]
    waist=float(heads[names.index("spine04"),2])+.000123
    rows=[]
    # Includes interleaved slider changes and nonmonotonic Action frames.
    for frame,level in ((1,0),(30,2),(60,1),(30,1),(1,2),(30,0),(60,0)):
        i=int(frame==30); value=float(data["levels"][level])
        rig[CONTROL]=value; rig.update_tag(); bpy.context.scene.frame_set(frame); bpy.context.view_layer.update()
        b,bt=native_snapshot(body,faces)
        _,oracle,changed=native_oracle(b,faces,bt,waist_z=waist,leg_z=waist-.20)
        s,st=skin_snapshot(sock)
        err_b=float(np.linalg.norm(b-data["body_expected"][level,i],axis=1).max())
        err_s=float(np.linalg.norm(s-data["sock_expected"][level,i],axis=1).max())
        if max(err_b,err_s)>1e-5:
            raise ValueError(("native driver or action mismatch",frame,level,err_b,err_s))
        row={"frame":frame,"control":value,"body_native_error_m":err_b,"sock_native_error_m":err_s,
             "native_changed_diagonals":int(changed),
             "linked":oracle.measure(_surface(s,st)),
             "stale":oracle.measure(surface_from_quads(data["stale_expected"][i],data["sock_faces"])),
             "refitted":oracle.measure(surface_from_quads(data["fitted_expected"][level,i],data["sock_faces"])),
             "linear_vs_refit_max_mm":float(np.linalg.norm(s-data["fitted_expected"][level,i],axis=1).max()*1000)}
        if not row["linked"]["clear_on_measured_samples"] or not row["refitted"]["clear_on_measured_samples"]:
            raise ValueError(("linked or refitted E4 patch regressed",frame,value,row))
        rows.append(row)
        print(frame,value,row["linked"]["inside_vertices"],row["linked"]["intersecting_triangles"],
              row["stale"]["inside_vertices"],row["stale"]["intersecting_triangles"],flush=True)
    if views is not None:
        rig[CONTROL]=1.; rig.update_tag(); bpy.context.scene.frame_set(30); bpy.context.view_layer.update()
        target=Vector(skin_snapshot(sock)[0].mean(axis=0))
        evidence_view(views/"linked.png",body,sock,target)
    # Disconnected driver negative: a real native stale garment, not just numerical.
    key=sock.data.shape_keys.key_blocks["Calf +8%"]
    key.driver_remove("value"); key.value=0.
    rig[CONTROL]=1.; rig.update_tag(); bpy.context.scene.frame_set(30); bpy.context.view_layer.update()
    stale,st=skin_snapshot(sock)
    if np.linalg.norm(stale-data["stale_expected"][1],axis=1).max()>1e-5:
        raise ValueError("disconnected garment did not reproduce the frozen stale path")
    b,bt=native_snapshot(body,faces)
    _,oracle,_=native_oracle(b,faces,bt,waist_z=waist,leg_z=waist-.20)
    disconnected=oracle.measure(_surface(stale,st))
    comparison=next(row["stale"] for row in rows if row["frame"]==30 and row["control"]==1.)
    for field in ("inside_vertices","intersecting_triangles","unknown_vertices","contact_vertices"):
        if disconnected[field]!=comparison[field]:
            raise ValueError(("native disconnected clearance mismatch",field,disconnected,comparison))
    if disconnected["inside_vertices"]<=0 or disconnected["intersecting_triangles"]<=0:
        raise ValueError("real disconnected garment no longer catches the stale fit")
    if views is not None:
        evidence_view(views/"stale.png",body,sock,target)
    return rows,disconnected


def self_test():
    """Native driver, independent objects, positive/negative and reopen control."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    rig=bpy.data.objects.new("Controller",None); bpy.context.collection.objects.link(rig)
    rig[CONTROL]=0.
    objs=[]
    for name,base in (("BodyProbe",.05),("SockProbe",.053)):
        v=np.array([[base,0,0],[base,1,0],[base,0,1]])
        mesh=bpy.data.meshes.new(name); mesh.from_pydata(v.tolist(),[],[(0,1,2)])
        obj=bpy.data.objects.new(name,mesh); bpy.context.collection.objects.link(obj)
        target=v.copy(); target[:,0]+=.008
        linked_key(obj,rig,target)
        objs.append(obj)
    with TemporaryDirectory(prefix="calf-driver-control-") as temp:
        file=Path(temp)/"control.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(file))
        bpy.ops.wm.open_mainfile(filepath=str(file))
        rig=bpy.data.objects["Controller"]
        b,s=(bpy.data.objects[n] for n in ("BodyProbe","SockProbe"))
        for value in (1.,.4,0.,.75,1.,0.):
            rig[CONTROL]=value; rig.update_tag(); bpy.context.view_layer.update()
            bv,_=skin_snapshot(b); sv,_=skin_snapshot(s)
            if (abs(bv[0,0]-(.05+.008*value))>1e-6 or
                abs(sv[0,0]-bv[0,0]-.003)>1e-6):
                raise ValueError("native saved driver failed")
        key=s.data.shape_keys.key_blocks["Calf +8%"]
        key.driver_remove("value"); key.value=0.
        rig[CONTROL]=1.; rig.update_tag(); bpy.context.view_layer.update()
        bv,_=skin_snapshot(b); sv,_=skin_snapshot(s)
        if sv[0,0]-bv[0,0]>-.0049:
            raise ValueError("disconnected garment control did not penetrate")
    print("NATIVE_DRIVER_CONTROLS 7 passed",flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("reference","slider-data","out"):
        p.add_argument("--"+name,type=Path)
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--keep-local-blend",action="store_true")
    p.add_argument("--views",action="store_true")
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if a.self_test:
        self_test(); return
    if not all((a.reference,a.slider_data,a.out)):
        p.error("--reference, --slider-data, --out required")
    a.reference=a.reference.resolve(strict=True); a.slider_data=a.slider_data.resolve(strict=True)
    ref_sha=sha(a.reference); data_sha=sha(a.slider_data)
    r=json.loads((a.slider_data.parent/"report.json").read_text())
    if (r["reference_sha256"]!=ref_sha or r["slider_data_sha256"]!=data_sha):
        p.error("frozen slider receipt mismatch")
    a.out.mkdir(parents=True,exist_ok=False)
    with np.load(a.reference,allow_pickle=False) as ref, np.load(a.slider_data,allow_pickle=False) as data:
        with TemporaryDirectory(prefix="calf-native-") as temp:
            blend=a.out/"PRIVATE-calf-avatar.blend" if a.keep_local_blend else Path(temp)/"avatar.blend"
            body,rig,sock=stage(a,ref,data,blend.resolve())
            edited=a.out/"PRIVATE-calf-avatar-edited.blend" if a.keep_local_blend else Path(temp)/"edited.blend"
            body,rig,sock,roundtrip=verify_edit_roundtrip(body,rig,sock,edited.resolve())
            rows,disconnected=evaluate(ref,data,body,rig,sock,a.out if a.views else None)
    if (sha(a.reference),sha(a.slider_data))!=(ref_sha,data_sha):
        raise ValueError("frozen inputs changed")
    (a.out/"report.json").write_text(json.dumps({"blender":bpy.app.version_string,
        "reference_sha256":ref_sha,"slider_data_sha256":data_sha,
        "scope":"E4 offset patch; no independent sock, no bone rest edit; sampled poses only",
        "frames":rows,"disconnected_driver":disconnected,"edited_roundtrip":roundtrip},indent=2,allow_nan=False)+"\n")


if __name__=="__main__":
    main()
