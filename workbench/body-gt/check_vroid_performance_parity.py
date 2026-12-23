"""Independent scene-evaluation witness, not just source FCurve matching."""
from pathlib import Path
import argparse
import bpy, numpy as np, json, sys
from mathutils import Quaternion
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from vroid_face_performance import evaluated, material_indices, original_key_map

def track_foot(s):
    out=[]
    r=bpy.data.objects["Armature"]
    for side in ("L","R"):
        out.append(evaluated(bpy.data.objects[f"V02.Boot.{side}"]))
        out.append(np.array([tuple(r.matrix_world@r.pose.bones[f"J_Bip_{side}_{part}"].head) for part in ("UpperLeg","LowerLeg","Foot","ToeBase")]))
    return np.concatenate(out,axis=0)

def main():
    p=argparse.ArgumentParser()
    for k in ("source","edited","report"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if a.report.exists():raise ValueError("refuse overwrite")
    bpy.ops.wm.open_mainfile(filepath=str(a.source))
    s=bpy.context.scene; source={}
    for fr in range(1,49):
        s.frame_set(fr);bpy.context.view_layer.update();source[fr]=track_foot(s)
    bpy.ops.wm.open_mainfile(filepath=str(a.edited))
    s=bpy.context.scene; worst=0.;hold=0.
    for fr in range(1,97):
        s.frame_set(fr);bpy.context.view_layer.update()
        err=float(np.linalg.norm(track_foot(s)-source[min(fr,48)],axis=1).max()*1000)
        if fr<=48:worst=max(worst,err)
        else:hold=max(hold,err)
    # Verify actual iris geometry moves from eye bone rotation independently of head
    # and face pose, not merely nonzero rotation curves.
    r=bpy.data.objects["Armature"];f=bpy.data.objects["Face"]
    iris=material_indices(f,("EyeIris","EyeHighlight"))
    s.frame_set(16);bpy.context.view_layer.update();p=evaluated(f)
    eyes=[r.pose.bones[f"J_Adj_{side}_FaceEye"] for side in ("L","R")]
    for b in eyes:b.rotation_quaternion=Quaternion()
    bpy.context.view_layer.update();q=evaluated(f)
    d=np.linalg.norm(p-q,axis=1)*1000
    s.frame_set(16);bpy.context.view_layer.update()
    replay=float(np.linalg.norm(evaluated(f)-p,axis=1).max()*1000)
    report={"source_48_boots_and_leg_pivots_max_mm":worst,"second_half_hold_max_mm":hold,
            "iris_eyes_only_motion_max_mm":float(d[iris].max()),"iris_vertex_count":len(iris),
            "eye_rotation_restore_mm":replay}
    print(report)
    assert worst<.001 and hold<.001 and report["iris_eyes_only_motion_max_mm"]>.1 and replay<.001
    a.report.write_text(json.dumps(report,indent=2))

if __name__=="__main__":main()
