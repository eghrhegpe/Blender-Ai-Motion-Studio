"""Assemble a native lower-body proof from the same neutral source and E5-D tube.

This is a private research .blend, not a production fit or a complete outfit.
The short open-ended shirt/bow and the boot shaft are not layered into it.
"""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np
from mathutils import Vector

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parents[1]/"courses/skirt/variants")]
from blender_anny_binding import pose, measured, sha
from run_real_skirt_drive import setup
from real_body_rig import install
from fit_verify import capture as fit_capture, _seam_pairs
from stride_quality import capture, measure, MAIN, WAIST
from probe_real_body_oracle import native_oracle, native_snapshot, self_pairs
from fit_pose_probe import _surface
from probe_calf_avatar import skin_snapshot
from probe_native_e5d import attach_tube

PARTS=(MAIN,WAIST,"Character01_Sock")


def key_pose(rig,names,parents,rest,target,frame):
    scene=bpy.context.scene
    scene.frame_set(frame)
    for bone in rig.pose.bones:
        bone.rotation_mode="QUATERNION"
    if pose(rig,names,parents,rest,target)>1e-5:
        raise ValueError("source pose mismatch")
    for bone in rig.pose.bones:
        for prop in ("location","rotation_quaternion","scale"):
            bone.keyframe_insert(prop,frame=frame,group=bone.name)


def surface(obj):
    v,t=skin_snapshot(obj)
    return _surface(v,t)


def signatures():
    sig={}
    for n in PARTS:
        o=bpy.data.objects[n]
        sig[n]={"vertices":len(o.data.vertices),"quads":[tuple(f.vertices) for f in o.data.polygons],
                "material_indices":[f.material_index for f in o.data.polygons],"modifiers":[m.type for m in o.modifiers],
                "groups":[g.name for g in o.vertex_groups]}
    return sig


def evidence_view(path, body, sock, waist, angle):
    sc=bpy.context.scene; sc.render.engine="BLENDER_WORKBENCH"
    sh=sc.display.shading; sh.light="STUDIO"; sh.color_type="MATERIAL"; sh.show_cavity=True
    sh.cavity_type="BOTH"; sh.background_type="WORLD"; sc.display.render_aa="8"
    if not sc.world: sc.world=bpy.data.worlds.new("Evidence")
    sc.world.color=(.09,.09,.09)
    for obj,col in ((body,(.62,.65,.67,1.)),(sock,(.12,.19,.28,1.))):
        if not obj.data.materials:
            mat=bpy.data.materials.new(obj.name+" evidence")
            mat.diffuse_color=col;obj.data.materials.append(mat)
    camdata=bpy.data.cameras.new("AssemblyEvidence")
    cam=bpy.data.objects.new("AssemblyEvidence",camdata);sc.collection.objects.link(cam);sc.camera=cam
    camdata.type="ORTHO";camdata.ortho_scale=1.06
    target=Vector((0,0,waist-.47))
    cam.location=target+Vector(angle)*2.
    cam.rotation_euler=(target-cam.location).to_track_quat("-Z","Y").to_euler()
    sc.render.resolution_x=540;sc.render.resolution_y=720;sc.render.resolution_percentage=100
    sc.render.image_settings.file_format="PNG";sc.render.filepath=str(path.resolve())
    bpy.ops.render.render(write_still=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("reference","baseline","tube-dir","out"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--keep-local-blend",action="store_true")
    p.add_argument("--views",action="store_true")
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    a.reference=a.reference.resolve(strict=True);a.baseline=a.baseline.resolve(strict=True)
    reference_sha=sha(a.reference);baseline_sha=sha(a.baseline)
    if json.loads((a.reference.parent/"report.json").read_text())["reference_sha256"]!=reference_sha:
        p.error("reference receipt mismatch")
    r=json.loads((a.tube_dir/"report.json").read_text())
    if r["reference_sha256"]!=reference_sha or any(sha(a.tube_dir/name)!=r["files_sha256"][name] for name in ("body.npz","sock.npz")):
        p.error("tube source mismatch")
    motion=r.get("assets",{}).get("sock",{}).get("offline_dqs_max_motion_mm",[])
    if r.get("leg_delta")!=0. or len(motion)!=4 or motion[2]<50. or motion[3]>.01:
        p.error("expected neutral, same-side-tested tube with opposite-side control")
    replay=json.loads((a.baseline.parent/"replay.json").read_text())
    root=HERE.parents[1]
    sources={name:root/"engine"/name for name in ("scene.py","mesh_ops.py","snapshot_rows.py","export.py")}
    sources["skirt.json"]=root/"courses/skirt/skirt.json"
    if replay.get("course")!="skirt" or replay.get("blender")!=bpy.app.version_string or replay.get("inputs_sha256")!={k:sha(v) for k,v in sources.items()}:
        p.error("skirt replay receipt mismatch")
    a.out.mkdir(parents=True,exist_ok=False)
    with np.load(a.reference,allow_pickle=False) as ref, np.load(a.tube_dir/"body.npz",allow_pickle=False) as tube_body, np.load(a.tube_dir/"sock.npz",allow_pickle=False) as tube:
        for field in ("neutral_rest_vertices","neutral_rest_bone_poses","faces","bone_labels","bone_parents","vertex_bone_weights","vertex_bone_indices"):
            if not (np.array_equal(tube_body[field],ref[field]) if ref[field].dtype.kind not in "fc" else
                    np.allclose(tube_body[field],ref[field],rtol=0.,atol=1e-8)):
                raise ValueError(("garment rest/reference mismatch",field))
        names=ref["bone_labels"].tolist();parents=ref["bone_parents"].tolist();rest=ref["neutral_rest_bone_poses"]
        labels=ref["pose_labels"].tolist();targets=ref["neutral_pose_bone_poses"]
        goal=ref["neutral_pose_vertices"];faces=[tuple(f) for f in ref["faces"]]
        body,rig,waist,_=setup(a,ref,"neutral")
        pose(rig,names,parents,rest,targets[labels.index("standing")])
        before=capture()
        fit=fit_capture();pairs=_seam_pairs(fit[MAIN],fit[WAIST])
        install(rig,names,parents)
        sock=attach_tube("Character01_Sock",tube,rig,names)
        # Native keyframes: same single source armature drives both garments.
        frames={1:(targets[0],goal[0],"standing"),20:(targets[1],goal[1],"left30"),
                40:(targets[3],goal[3],"right50"),
                60:(tube_body["poses"][2],tube_body["body_eval"][2],"tube_combo"),
                80:(targets[0],goal[0],"return")}
        for frame,(target,_,_) in frames.items():
            key_pose(rig,names,parents,rest,target,frame)
        sc=bpy.context.scene;sc.frame_start=1;sc.frame_end=80;sc.frame_set(1)
        sig=signatures()
        with TemporaryDirectory(prefix="character01-") as temp:
            blend=(a.out/"PRIVATE-character01.blend" if a.keep_local_blend else Path(temp)/"character01.blend").resolve()
            bpy.ops.wm.save_as_mainfile(filepath=str(blend))
            bpy.ops.wm.open_mainfile(filepath=str(blend))
            rig=bpy.data.objects["AnnyArmature"];body=bpy.data.objects["AnnyBody"]
            sock=bpy.data.objects["Character01_Sock"];sc=bpy.context.scene
            rows=[]
            for f in (80,20,40,60,1,80):
                sc.frame_set(f)
                if signatures()!=sig:
                    raise ValueError("assembly object identity drift")
                target,expected,label=frames[f]
                error=measured(body,expected)["max_m"]
                if error>1e-5:
                    raise ValueError(("body replay drift",f,error))
                b,bt=native_snapshot(body,faces)
                _,oracle,flips=native_oracle(b,faces,bt,waist_z=waist,leg_z=waist-.20)
                q=measure(before)
                current=capture()["parts"]
                seam=max(np.linalg.norm(np.asarray(current[MAIN]["points"][i])-current[WAIST]["points"][j]) for i,j in pairs.items())*1000
                if seam>.002 or not q["invariant_pass"]:
                    raise ValueError(("waist or structural drift",f,seam))
                surfaces={name:surface(bpy.data.objects[name]) for name in PARTS}
                readings={name:oracle.measure(s) for name,s in surfaces.items()}
                # Count native triangles of the skirt crossing the sock. Garment
                # adjacency/intentional waistband junction handled separately.
                skirt_v,skirt_ts,skirt_tree=surfaces[MAIN]
                sock_v,sock_ts,sock_tree=surfaces["Character01_Sock"]
                from engine.geometry_math import triangles_intersect
                crossing={i for i,j in skirt_tree.overlap(sock_tree) if triangles_intersect(skirt_ts[i],sock_ts[j])}
                row={"frame":f,"pose":label,"body_native_error_m":error,"waist_seam_gap_mm":float(seam),
                     "native_body_diagonal_changes":int(flips),"body_nonadjacent_self":self_pairs(oracle),
                     "skirt_sock_intersecting_skirt_triangles":len(crossing),"clearance":readings,"skirt_quality":q}
                rows.append(row)
                print(f,label,seam,{k:(v["inside_vertices"],v["intersecting_triangles"]) for k,v in readings.items()},len(crossing),flush=True)
                if a.views and f in (1,20,60):
                    evidence_view(a.out/f"{label}.png",body,sock,waist,(.8,-1.,.04))
    if (reference_sha,baseline_sha)!=(sha(a.reference),sha(a.baseline)):
        raise ValueError("frozen source changed")
    (a.out/"report.json").write_text(json.dumps({"schema":1,"blender":bpy.app.version_string,
        "reference_sha256":reference_sha,"baseline_sha256":baseline_sha,"tube_sha256":r["files_sha256"]["sock.npz"],
        "scope":"one independent E5-D sock tube + two-piece skirt, fixed pelvis hip/knee action, explicit known failed poses; no production clearance",
        "rows":rows},indent=2,allow_nan=False)+"\n")


if __name__=="__main__":
    main()
