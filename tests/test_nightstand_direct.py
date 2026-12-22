# test-suite: manual
"""Real-Blender check that the shared generator reproduces the formal nightstand."""
import argparse
import importlib.util
import json
import math
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from test_native_replay import ROOT, invoke, ok, signature, assert_match, generate, assert_complete
from test_desk_layout import check
from test_folding_stand import blender_command, world_vertices

SOURCE = ROOT / "courses/nightstand/nightstand.json"
MODULE = ROOT / "courses/nightstand/variants/direct_route.py"


def load_route():
    spec = importlib.util.spec_from_file_location("nightstand_direct_route", MODULE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def export(blender, folder, lesson):
    folder.mkdir(parents=True)
    path = folder / "nightstand.json"
    path.write_text(json.dumps(lesson, ensure_ascii=False), encoding="utf-8")
    ok(invoke(blender, ROOT / "engine/export.py", path, cwd=folder))
    result = check(path)
    assert result.returncode == 0, result.stdout + result.stderr
    return path, folder / "output/nightstand"


def final_world(out):
    _, snaps = json.loads((out / "mesh.json").read_text(encoding="utf-8"))
    wire = json.loads((out / "wire.json").read_text(encoding="utf-8"))
    return world_vertices(snaps[-1], wire)


def same_points(left, right, tol=2e-5):
    assert len(left) == len(right), (len(left), len(right))
    used = [False] * len(right)
    for p in left:
        d, j = min((math.dist(p, q), j) for j, q in enumerate(right) if not used[j])
        assert d <= tol, (p, right[j], d)
        used[j] = True


def check_sharing(blender, model):
    code = """
import bpy
ob={o.name:o for o in bpy.context.scene.objects if o.type=='MESH'}
assert set(ob)=={'顶板','柜体','下层抽屉','上层抽屉'}
assert ob['下层抽屉'].data.as_pointer()==ob['上层抽屉'].data.as_pointer()
assert ob['下层抽屉'].data.as_pointer()!=ob['柜体'].data.as_pointer()
assert ob['顶板'].data.as_pointer()!=ob['柜体'].data.as_pointer()
assert len({o.data.as_pointer() for o in ob.values()})==3
"""
    ok(subprocess.run([blender, "-b", "-t", "2", str(model), "--python-exit-code", "1",
                       "--python-expr", code], capture_output=True, text=True, timeout=60))


PROBE = r"""
import bpy, json, math
ob={o.name:o for o in bpy.context.scene.objects if o.type=='MESH'}
assert len(ob)==4
def world(o):
    ev=o.evaluated_get(bpy.context.evaluated_depsgraph_get());m=ev.to_mesh()
    try:return [tuple(ev.matrix_world @ v.co) for v in m.vertices]
    finally:ev.to_mesh_clear()
def state():return {n:world(o) for n,o in ob.items()}
def width(p):return max(v[0] for v in p)-min(v[0] for v in p)
def close(a,b,d=(0,0,0)):
    return len(a)==len(b) and all(math.dist(tuple(x+dx for x,dx in zip(p,d)),q)<=1e-6 for p,q in zip(a,b))
def active(name):
    for o in bpy.context.scene.objects:o.select_set(False)
    ob[name].select_set(True);bpy.context.view_layer.objects.active=ob[name]
before=state()
active('下层抽屉');bpy.context.scene.tool_settings.transform_pivot_point='MEDIAN_POINT'
bpy.ops.object.mode_set(mode='EDIT');bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.transform.resize(value=(.95,1,1));bpy.ops.object.mode_set(mode='OBJECT')
bpy.context.view_layer.update();after=state()
assert abs(width(after['下层抽屉'])-.95*width(before['下层抽屉']))<=1e-6
assert abs(width(after['上层抽屉'])-.95*width(before['上层抽屉']))<=1e-6
assert close(before['柜体'],after['柜体']) and close(before['顶板'],after['顶板'])
before=state();active('上层抽屉');bpy.ops.transform.translate(value=(0,-.03,0));bpy.context.view_layer.update();after=state()
assert close(before['上层抽屉'],after['上层抽屉'],(0,-.03,0))
for n in ('下层抽屉','柜体','顶板'):assert close(before[n],after[n]),n
assert ob['下层抽屉'].data.as_pointer()==ob['上层抽屉'].data.as_pointer()
bpy.context.preferences.filepaths.save_version=0
bpy.ops.wm.save_as_mainfile(filepath=__OUTPUT__,copy=True)
print('NIGHTSTAND_DIRECT '+json.dumps(dict(drawer_width=.95*width(after['上层抽屉']),ok=True)))
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--blender", default=blender_command())
    args = ap.parse_args()
    route = load_route()
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    lesson = route.direct_route()
    steps = [s for c in lesson["chapters"] for s in c["steps"]]
    assert len(lesson["chapters"]) == 4 and len(steps) == 40
    assert sum(bool(s.get("linked")) for s in steps) == 1

    with TemporaryDirectory(prefix="nightstand-direct-") as td:
        root = Path(td)
        src_path, src_out = export(args.blender, root / "original", source)
        dir_path, dir_out = export(args.blender, root / "direct", lesson)
        print("formal:  ", check(src_path).stdout.strip())
        print("direct:  ", check(dir_path).stdout.strip())

        a, b = final_world(src_out), final_world(dir_out)
        assert set(a) == set(b) == {'顶板', '柜体', '下层抽屉', '上层抽屉'}
        for name in a:
            same_points(a[name], b[name])
        print("nightstand final world geometry matches formal within 2e-5 m for all 4 objects")
        check_sharing(args.blender, dir_out / "model.blend")

        edited = root / "edited.blend"
        proc = subprocess.run([args.blender, "-b", "-t", "2", str(dir_out / "model.blend"),
                               "--python-exit-code", "1", "--python-expr",
                               PROBE.replace('__OUTPUT__', repr(str(edited)))],
                              capture_output=True, encoding="utf-8", errors="replace", timeout=120)
        ok(proc)
        print(next(line for line in proc.stdout.splitlines() if line.startswith("NIGHTSTAND_DIRECT ")))
        check_sharing(args.blender, edited)

        replay, native = root / "replay.py", root / "native"
        generate(dir_path, replay)
        ok(invoke(args.blender, replay, "--output", native, cwd=root / "direct"))
        assert_complete(native)
        assert_match(signature(dir_out), signature(native), "nightstand direct native replay")
        print("nightstand direct route standalone native replay signature matches export")

        # Same shared generator with three drawers and a taller shell: no desk naming contract.
        tall = route.direct_route(route.nightstand_spec(cabinet_h=0.72, drawer_count=3))
        assert len(tall["chapters"]) == 4
        assert [c["title"] for c in tall["chapters"]][-1] == "安装3层联动抽屉"
        _, tall_out = export(args.blender, root / "tall-three", tall)
        w = final_world(tall_out)
        assert set(w) == {'顶板', '柜体', '下层抽屉', '中层抽屉', '上层抽屉'}
        assert all(abs(x - .36) < .001 for name in ('下层抽屉', '中层抽屉', '上层抽屉')
                   for x in [max(p[0] for p in w[name]) - min(p[0] for p in w[name])])
        print("nightstand 3-drawer variant: 5 objects, derived .36 m drawer width, check OK")


if __name__ == "__main__":
    main()