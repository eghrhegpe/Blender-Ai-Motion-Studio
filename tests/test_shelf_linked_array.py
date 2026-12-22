# test-suite: manual
"""Real-Blender check: linked shelf sides, tunable array count/pitch, native replay."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from test_desk_layout import check
from test_native_replay import ROOT, invoke, ok, signature, assert_match, generate, assert_complete
from test_folding_stand import blender_command

sys.path.insert(0, str(ROOT / "courses/shelf/variants"))
from linked_route import SOURCE, linked_array_route

PROBE = r"""
import bpy, math
ob={o.name:o for o in bpy.context.scene.objects if o.type=='MESH'}
assert set(ob)=={'左侧板','右侧板','底层层板','背板'}, ob.keys()
assert len(ob)==4
assert ob['左侧板'].data.as_pointer()==ob['右侧板'].data.as_pointer()
assert len({o.data.as_pointer() for o in ob.values()})==3
def points(o):
    ev=o.evaluated_get(bpy.context.evaluated_depsgraph_get());m=ev.to_mesh()
    try:return [tuple(ev.matrix_world @ v.co) for v in m.vertices]
    finally:ev.to_mesh_clear()
def span(o,k):return max(p[k] for p in points(o))-min(p[k] for p in points(o))
def same(a,b,tol=1e-6):return len(a)==len(b) and all(math.dist(p,q)<=tol for p,q in zip(a,b))
def active(n):
    for o in bpy.context.scene.objects:o.select_set(False)
    ob[n].select_set(True);bpy.context.view_layer.objects.active=ob[n]
def centers():
    zs=sorted({round(p[2],5) for p in points(ob['底层层板'])})
    groups=[[zs[0]]]
    for z in zs[1:]:
        (groups[-1] if z-groups[-1][-1]<.1 else groups.append([]) or groups[-1]).append(z)
    return [round((g[0]+g[-1])/2,5) for g in groups]
mod=ob['底层层板'].modifiers[0]
assert mod.type=='ARRAY' and mod.count==4
assert abs(mod.constant_offset_displace.z-.32)<1e-7
assert centers()==[.11,.43,.75,1.07], centers()
before={n:points(o) for n,o in ob.items()}
lw=max(p[0] for p in before['左侧板'])-min(p[0] for p in before['左侧板'])
rw=max(p[0] for p in before['右侧板'])-min(p[0] for p in before['右侧板'])
active('左侧板');bpy.context.scene.tool_settings.transform_pivot_point='MEDIAN_POINT'
bpy.ops.object.mode_set(mode='EDIT');bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.transform.resize(value=(.95,1,1));bpy.ops.object.mode_set(mode='OBJECT')
bpy.context.view_layer.update();after={n:points(o) for n,o in ob.items()}
lw2=max(p[0] for p in after['左侧板'])-min(p[0] for p in after['左侧板'])
rw2=max(p[0] for p in after['右侧板'])-min(p[0] for p in after['右侧板'])
assert abs(lw2-.95*lw)<1e-6 and abs(rw2-.95*rw)<1e-6,(lw,lw2,rw,rw2)
assert same(after['背板'],before['背板']) and same(after['底层层板'],before['底层层板'])
# Object-mode movement only affects the selected linked side panel.
before={n:points(o) for n,o in ob.items()}
active('右侧板');bpy.ops.transform.translate(value=(0,.03,0));bpy.context.view_layer.update()
after={n:points(o) for n,o in ob.items()}
for n in ob:
    if n=='右侧板':
        assert same(before[n],after[n]) is False
        assert all(abs((q[1]-p[1])-.03)<1e-6 for p,q in zip(before[n],after[n]))
    else: assert same(before[n],after[n]), n
# Tune count and pitch on the saved native modifier without editing source geometry.
mod.count=5;mod.constant_offset_displace.z=.26;bpy.context.view_layer.update()
assert centers()==[.11,.37,.63,.89,1.15], centers()
print('SHELF_LINKED '+__import__('json').dumps(dict(centers=centers(),ok=True)))
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--blender", default=blender_command())
    args = ap.parse_args()
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    lesson = linked_array_route(source, layers=4, pitch=0.32)
    steps = [s for c in lesson["chapters"] for s in c["steps"]]
    assert len(steps) == 30
    assert sum(bool(s.get("linked")) for s in steps) == 1
    for layers, pitch in ((1, .49), (4, .49), (3, 0)):
        try:
            linked_array_route(source, layers, pitch)
        except ValueError:
            pass
        else:
            raise AssertionError((layers, pitch))

    with TemporaryDirectory(prefix="shelf-linked-") as td:
        root = Path(td)
        original = root / "original"
        original.mkdir()
        p0 = original / "shelf.json"
        p0.write_text(json.dumps(source, ensure_ascii=False), encoding="utf-8")
        ok(invoke(args.blender, ROOT / "engine/export.py", p0, cwd=original))
        assert check(p0).returncode == 0

        cand = root / "candidate"
        cand.mkdir()
        p1 = cand / "shelf.json"
        p1.write_text(json.dumps(lesson, ensure_ascii=False), encoding="utf-8")
        ok(invoke(args.blender, ROOT / "engine/export.py", p1, cwd=cand))
        result = check(p1)
        assert result.returncode == 0, result.stdout + result.stderr
        out = cand / "output/shelf"
        print(result.stdout.strip())

        proc = subprocess.run([args.blender, "-b", "-t", "2", str(out / "model.blend"),
                               "--python-exit-code", "1", "--python-expr", PROBE],
                              capture_output=True, encoding="utf-8", errors="replace", timeout=120)
        ok(proc)
        print(next(line for line in proc.stdout.splitlines() if line.startswith("SHELF_LINKED ")))

        replay, native = root / "replay.py", root / "native"
        generate(p1, replay)
        ok(invoke(args.blender, replay, "--output", native, cwd=cand))
        assert_complete(native)
        assert_match(signature(out), signature(native), "shelf linked array native replay")
        print("4-layer linked-panel shelf native replay signature matches export")


if __name__ == "__main__":
    main()