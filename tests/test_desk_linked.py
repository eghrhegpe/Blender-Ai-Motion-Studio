# test-suite: manual
"""Real Blender comparison of two independent shared-mesh groups in the desk."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from test_native_replay import ROOT, invoke, ok, signature, assert_match, generate, assert_complete
from test_desk_layout import assembly
from toolchain import blender_command
from viewer_split import compile_course_steps

sys.path.insert(0, str(ROOT / "courses/desk/variants"))
from linked_route import SOURCE, linked_route

# Native exercise runs on a disposable copy, not on the course's saved model.
PROBE = r"""
import bpy, json, math, sys
groups = [('下层抽屉','中层抽屉','上层抽屉'), ('左前桌腿','左后桌腿')]
linked = {linked}
objects = {{o.name:o for o in bpy.context.scene.objects if o.type=='MESH'}}
assert len(objects)==8
def identity():
    a,b=({{objects[n].data.as_pointer() for n in g}} for g in groups)
    assert len(a)==(1 if linked else 3) and len(b)==(1 if linked else 2)
    assert a.isdisjoint(b)
identity()
def geometry(o):
    ev=o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m=ev.to_mesh()
    try:return [tuple(ev.matrix_world @ v.co) for v in m.vertices]
    finally:ev.to_mesh_clear()
def state():return {{n:geometry(o) for n,o in objects.items()}}
def width(points):return max(v[0] for v in points)-min(v[0] for v in points)
def close(a,b,d=(0,0,0)):
    return len(a)==len(b) and all(math.dist(tuple(x+dx for x,dx in zip(p,d)),q)<=1e-6 for p,q in zip(a,b))
def activate(o):
    for p in bpy.context.scene.objects:p.select_set(False)
    o.select_set(True);bpy.context.view_layer.objects.active=o
def edit_width(name, group):
    before=state()
    activate(objects[name]);bpy.context.scene.tool_settings.transform_pivot_point='MEDIAN_POINT'
    bpy.ops.object.mode_set(mode='EDIT');bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.transform.resize(value=(.95,1,1))
    bpy.ops.object.mode_set(mode='OBJECT');bpy.context.view_layer.update()
    after=state()
    for n in objects:
        if n==name or (linked and n in group):
            assert abs(width(after[n])-.95*width(before[n]))<=1e-6,n
            assert not close(before[n],after[n]),n
        else:assert close(before[n],after[n]),n
    identity()
    return [round(width(after[n]),6) for n in group]
drawers=edit_width(groups[0][0],groups[0])
legs=edit_width(groups[1][1],groups[1])
for name in (groups[0][2], groups[1][1]):
    before=state()
    activate(objects[name])
    bpy.ops.transform.translate(value=(0,-.03,0));bpy.context.view_layer.update()
    after=state()
    assert all(close(before[n],after[n],(0,-.03,0) if n==name else (0,0,0)) for n in objects)
identity()
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath={output!r},copy=True)
print('DESK_LINKED '+json.dumps(dict(drawers=drawers,legs=legs,linked=linked)))
"""


def check_reopened(blender, model, linked):
    code = f"""
import bpy
ob=bpy.data.objects
a={{ob[n].data.as_pointer() for n in ('下层抽屉','中层抽屉','上层抽屉')}}
b={{ob[n].data.as_pointer() for n in ('左前桌腿','左后桌腿')}}
assert len(a)=={1 if linked else 3} and len(b)=={1 if linked else 2} and a.isdisjoint(b)
"""
    ok(subprocess.run([blender, "-b", "-t", "2", str(model), "--python-exit-code", "1",
                       "--python-expr", code], capture_output=True, text=True, timeout=60))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--blender", default=blender_command())
    ap.add_argument("--evidence", type=Path)
    args = ap.parse_args()
    if args.evidence:
        args.evidence.mkdir(parents=True, exist_ok=False)
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    variant=linked_route(source)
    a,b=(compile_course_steps(json.dumps(x,ensure_ascii=False).encode(),"desk")["steps"] for x in (source,variant))
    changes=[(x["keys"],y["keys"]) for x,y in zip(a,b) if x["keys"] != y["keys"]]
    assert len(a)==len(b)==64 and len(changes)==3
    assert all(x.startswith("Shift+D") and y.startswith("Alt+D") for x,y in changes)
    with TemporaryDirectory(prefix="desk-linked-") as td:
        root=Path(td)
        outputs=[]
        for linked,lesson in ((False,source),(True,variant)):
            folder=root/("linked" if linked else "duplicate");folder.mkdir()
            path=folder/SOURCE.name
            path.write_text(json.dumps(lesson,ensure_ascii=False),encoding="utf-8")
            ok(invoke(args.blender,ROOT/"engine/export.py",path,cwd=folder))
            out=folder/"output/desk"
            subprocess.run([sys.executable,str(ROOT/"engine/check.py"),str(path)],cwd=ROOT,check=True,timeout=120)
            assembly(out)
            outputs.append(out)
            # Independently reopen initial source output; actual Alt+D already shares meshes.
            check_reopened(args.blender,out/"model.blend",linked)
            model=out/"model.blend"
            if linked:
                replay,native=folder/"replay.py",folder/"native"
                generate(path,replay);ok(invoke(args.blender,replay,"--output",native,cwd=folder))
                assert_complete(native)
                assert_match(signature(out),signature(native),"desk linked standalone replay")
                model=native/"model.blend"
                check_reopened(args.blender,model,True)
            edited=(args.evidence or folder)/("linked.blend" if linked else "duplicate.blend")
            proc=subprocess.run([args.blender,"-b","-t","2",str(model),"--python-exit-code","1",
                                 "--python-expr",PROBE.format(linked=linked,output=str(edited))],
                                capture_output=True,encoding="utf-8",errors="replace",timeout=120)
            ok(proc)
            print(next(line for line in proc.stdout.splitlines() if line.startswith("DESK_LINKED ")),flush=True)
            check_reopened(args.blender,edited,linked)
        assert_match(signature(outputs[0]),signature(outputs[1]),"desk regular and linked routes")
        print("64 steps identical; two native linked groups confirmed after save/reopen")


if __name__=="__main__":
    main()
