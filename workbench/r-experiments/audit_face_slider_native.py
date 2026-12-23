"""Independent V06 avatar check of signed face sliders and expression mixes.

Run: blender -b V06-character-performance.blend -t 2 --python-exit-code 1
     -P workbench/r-experiments/audit_face_slider_native.py -- --out build/face-native
The source is never written. The output blend is a separate neutral test scene
in the -Y study convention; original animation actions are not replayed here.
"""
from pathlib import Path
import argparse
import hashlib
import json
import math
import sys

import bpy
import numpy as np
from mathutils import Matrix

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "body-gt"))
import probe_face_sliders as S
from vroid_face_performance import original_key_map, sig_keys
from PIL import Image, ImageDraw

SOURCE_SHA = "9fe4bf72a55993b4d9f81b913cd66637d14f885c72253e3f59b477d591ba115e"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    source = Path(bpy.data.filepath)
    if hashlib.sha256(source.read_bytes()).hexdigest() != SOURCE_SHA:
        raise ValueError("This independent check is pinned to V06, not the R2a source")
    face = bpy.data.objects["Face"]
    rig = bpy.data.objects["Armature"]
    source_keys = original_key_map(face)
    original_hash = sig_keys(face)
    for o in (rig, face, face.data.shape_keys):
        if o.animation_data:
            o.animation_data_clear()
    rig.data.pose_position = "REST"
    # V06 looks +Y, R2a probes look -Y, rotate every root as a proper rotation.
    R = Matrix.Rotation(math.pi, 4, "Z")
    for o in bpy.context.scene.objects:
        if o.parent is None and o.type not in {"LIGHT", "CAMERA"}:
            o.matrix_world = R @ o.matrix_world
    S.set_key_values(face, {})
    bpy.context.view_layer.update()
    W = S.world_verts(face)
    _, neutral_error = S.check_native_preset(face, {}, W)
    lm = S.F.face_landmarks(face)
    masks = S.F.build_face_masks(face, lm)
    eyes = S.build_eye_groups(face, W, lm)
    d = {**S.make_face_key_deltas(face, W, masks), **S.make_eye_key_deltas(W, eyes)}
    for name, delta in d.items():
        S.add_key(face, name, W + delta)
    # Only these original expression identities were previously verified on V06.
    expressions = {"Neutral": {}, "Joy": {source_keys[3].name: .65}, "Blink": {source_keys[13].name: 1.}}
    for i in (3, 13):
        key = source_keys[i]
        d[key.name] = np.array([tuple(face.matrix_world @ v.co) for v in key.data]) - W

    def expected(values):
        return W + sum((d[k]*v for k,v in values.items()), np.zeros_like(W))

    def measure(values):
        actual, error = S.check_native_preset(face, values, expected(values))
        return actual, error

    results = {}
    for name, values in {**S.FACE_PRESETS, **S.EYE_PRESETS}.items():
        clamped = {k: min(1., max(0.,v)) for k,v in values.items()}
        old, _ = measure(clamped)
        fixed, err = measure(values)
        results[name] = {
            "clamped_parameters": {k: [v,clamped[k]] for k,v in values.items() if v != clamped[k]},
            "old_vs_intended_max_mm": float(np.linalg.norm(old-expected(values),axis=1).max()*1000),
            "fixed_vs_intended_max_mm": err,
            "old_jaw_mm": S.F.face_metrics(old, masks["skin_ids"], masks["eye_z"])["jaw_width_mm"],
            "fixed_jaw_mm": S.F.face_metrics(fixed, masks["skin_ids"], masks["eye_z"])["jaw_width_mm"],
            "old_eye": S.eye_metrics(old, eyes), "fixed_eye": S.eye_metrics(fixed, eyes),
        }
    combos = {}
    for f_name, f_values in S.FACE_PRESETS.items():
        for e_name, e_values in S.EYE_PRESETS.items():
            for exp_name, exp_values in expressions.items():
                _, err = measure({**f_values, **e_values, **exp_values})
                combos[f"{f_name}/{e_name}/{exp_name}"] = err
    # Data integrity: original 57 coordinates, in order, remain exactly identical.
    h=hashlib.sha256()
    for key in list(face.data.shape_keys.key_blocks)[:57]:
        a=np.empty(len(key.data)*3,dtype=np.float32)
        key.data.foreach_get("co",a)
        h.update(a.tobytes())
    assert h.hexdigest()==original_hash
    columns=[]
    cam=S.F.setup_render(target_z=1.46,ortho=.36)
    bpy.context.scene.cycles.samples=6
    for i,(title, values) in enumerate([
        ("SharpV",S.FACE_PRESETS["SharpV"]),
        ("WideDroop",S.EYE_PRESETS["WideDroop"]),
        ("BigRound + Blink",{**S.EYE_PRESETS["BigRound"],**expressions["Blink"]}),
    ]):
        for mode, p in (("Old: clamped",{k:min(1.,max(0.,v)) for k,v in values.items()}),("Fixed",values)):
            measure(p)
            path=out/f"{i}-{mode.split(':')[0]}.png"
            S.render_single_front(cam,path)
            columns.append((f"{title} | {mode}",path))
    # Keep an unmodified full-blink reference beside the widened-eye mix.
    measure(expressions["Blink"])
    blink_path=out/"baseline-blink.png"
    S.render_single_front(cam,blink_path)
    # Composition experiment: deform the expression endpoint with the same
    # frozen eye-region weights, instead of adding a deformed rest and an
    # undeformed blink displacement. Diagnostic only; no corrective is retained.
    blink_name = source_keys[13].name
    eye_values = S.EYE_PRESETS["BigRound"]
    blink_endpoint_d = S.make_eye_key_deltas(W+d[blink_name], eyes)
    correction = sum((v*(blink_endpoint_d[k]-d[k]) for k,v in eye_values.items()), np.zeros_like(W))
    corrective_name = "Audit_BigRoundBlinkCorrection"
    S.add_key(face, corrective_name, W+correction)
    d[corrective_name] = correction
    _, correction_error = measure({**eye_values, **expressions["Blink"], corrective_name: 1.0})
    corrected_path = out/"biground-blink-composed.png"
    S.render_single_front(cam, corrected_path)
    measure({})
    face.shape_key_remove(face.data.shape_keys.key_blocks[corrective_name])
    del d[corrective_name]
    columns.extend([("Original eyes | Blink",blink_path),("BigRound | composed Blink",corrected_path)])
    cell=360
    sheet=Image.new("RGB",(2*cell,4*(cell+28)),(24,27,34))
    draw=ImageDraw.Draw(sheet)
    for i,(name,path) in enumerate(columns):
        x=(i%2)*cell; y=(i//2)*(cell+28)
        draw.text((x+5,y+5),name,fill=(240,240,240))
        sheet.paste(Image.open(path).convert("RGB").resize((cell,cell)),(x,y+28))
    sheet.save(out/"native-before-after.webp",quality=88)
    measure({})
    blend=out/"V09-face-sliders.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend))
    bpy.ops.wm.open_mainfile(filepath=str(blend))
    face=bpy.data.objects["Face"]
    reopened={}
    for name, values in {**S.EYE_PRESETS,**S.FACE_PRESETS,"Neutral":{}}.items():
        _, err=measure(values)
        reopened[name]=err
    doc={
        "schema":"native-face-slider-audit/v1","source_sha256":SOURCE_SHA,
        "blender":bpy.app.version_string,"vertices":len(W),"original_keys":57,
        "total_keys":len(face.data.shape_keys.key_blocks),"original_key_coordinates_unchanged":True,
        "neutral_max_error_mm":neutral_error,"presets":results,
        "combined_face_eye_expression_max_error_mm":combos,
        "reopened_max_error_mm":reopened,
        "experimental_biground_blink_composition":{
            "native_evaluated_max_diff_mm":correction_error,
            "max_corrective_mm":float(np.linalg.norm(correction,axis=1).max()*1000),
            "retained_in_blend":False,
        },
        "limitations":["Pinned V06 rest test, not exact R2a output or animated performance.",
                       "Vertex equality proves commanded geometry, not eyelid contact or artistic quality.",
                       "No GLB/VRM runtime expression binding or signed-slider range portability verified."],
    }
    (out/"native-audit.json").write_text(json.dumps(doc,indent=2)+"\n",encoding="utf-8")
    print("V09_NATIVE_OK",json.dumps({"presets":{k:[v["old_vs_intended_max_mm"],v["fixed_vs_intended_max_mm"]] for k,v in results.items()},"combos":len(combos),"max_combo":max(combos.values()),"max_reopen":max(reopened.values())}))
if __name__=="__main__": main()
