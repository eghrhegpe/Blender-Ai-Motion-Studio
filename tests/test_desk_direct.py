# test-suite: manual
"""Real-Blender check of the direct-dimension, cabinet-derived desk route (A/B/C)."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from test_native_replay import ROOT, invoke, ok, signature, assert_match, generate, assert_complete
from test_desk_layout import assembly, check
from test_folding_stand import blender_command, world_vertices
from test_native_replay import point
from test_desk_linked import PROBE

sys.path.insert(0, str(ROOT / "courses/desk/variants"))
from direct_route import DeskSpec, direct_route

SOURCE = ROOT / "courses/desk/variants/legacy_64/desk.json"
FORMAL = ROOT / "courses/desk/desk.json"
DIRECT_GROUPS = [("下层抽屉", "中层抽屉", "上层抽屉"), ("左前桌腿", "左后桌腿")]


def export(blender, folder, lesson):
    folder.mkdir(parents=True)
    path = folder / "desk.json"
    path.write_text(json.dumps(lesson, ensure_ascii=False), encoding="utf-8")
    ok(invoke(blender, ROOT / "engine/export.py", path, cwd=folder))
    result = check(path)
    assert result.returncode == 0, result.stdout + result.stderr
    out = folder / "output/desk"
    assembly(out)
    return path, out


def final_world(out):
    _, snaps = json.loads((out / "mesh.json").read_text(encoding="utf-8"))
    wire = json.loads((out / "wire.json").read_text(encoding="utf-8"))
    return world_vertices(snaps[-1], wire)


def same_points(left, right, tol=2e-5):
    assert len(left) == len(right), (len(left), len(right))
    used = [False] * len(right)
    for p in left:
        choices = [(math.dist(p, q), j) for j, q in enumerate(right) if not used[j]]
        d, j = min(choices)
        assert d <= tol, (p, right[j], d)
        used[j] = True


def check_mesh_sharing(blender, model, expected_groups, expected_count):
    expected_data = expected_count - sum(len(g) - 1 for g in expected_groups)
    code = f"""
import bpy
ob={{o.name:o for o in bpy.context.scene.objects if o.type=='MESH'}}
assert len(ob)=={expected_count}
groups={expected_groups!r}
shapes=[{{ob[n].data.as_pointer() for n in g}} for g in groups]
assert all(len(s)==1 for s in shapes), shapes
assert len({{next(iter(s)) for s in shapes}})==len(groups)
assert len({{o.data.as_pointer() for o in ob.values()}})=={expected_data}
"""
    ok(subprocess.run([blender, "-b", "-t", "2", str(model), "--python-exit-code", "1",
                       "--python-expr", code], capture_output=True, text=True, timeout=60))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--blender", default=blender_command())
    args = ap.parse_args()
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    formal = json.loads(FORMAL.read_text(encoding="utf-8"))
    lesson = direct_route()
    assert formal["title"] == "抽屉办公桌 · 真实尺寸直建"
    assert formal["number"] == "03"
    assert {k: v for k, v in formal.items() if k not in ("title", "number")} == lesson, \
        "formal desk.json must track direct_route()"
    steps = [s for c in lesson["chapters"] for s in c["steps"]]
    assert len(lesson["chapters"]) == 6 and len(steps) == 57
    assert sum(bool(s.get("linked")) for s in steps) == 3
    assert sum(s["cmd"] == "APPLY" for s in steps) == 0
    assert "S 0.5" not in [s["cmd"] for s in steps]
    assert len([s for c in source["chapters"] for s in c["steps"]]) == 64

    with TemporaryDirectory(prefix="desk-direct-") as td:
        root = Path(td)
        src_path, src_out = export(args.blender, root / "original", source)
        dir_path, dir_out = export(args.blender, root / "direct", lesson)
        print("original:", check(src_path).stdout.strip())
        print("direct:  ", check(dir_path).stdout.strip())

        a, b = final_world(src_out), final_world(dir_out)
        assert set(a) == set(b) == {'右侧柜体', '下层抽屉', '中层抽屉', '上层抽屉',
                                    '左前桌腿', '左后桌腿', '后挡板', '桌面'}
        for name in a:
            same_points(a[name], b[name])
        print("final world geometry matches original within 2e-5 m for all 8 objects")

        check_mesh_sharing(args.blender, dir_out / "model.blend", DIRECT_GROUPS, 8)

        # Edit shared drawer mesh width by 5% and move only the top drawer; save/reopen.
        edited = root / "direct-edited.blend"
        proc = subprocess.run([args.blender, "-b", "-t", "2", str(dir_out / "model.blend"),
                               "--python-exit-code", "1", "--python-expr",
                               PROBE.format(linked=True, output=str(edited))],
                              capture_output=True, encoding="utf-8", errors="replace", timeout=120)
        ok(proc)
        print(next(line for line in proc.stdout.splitlines() if line.startswith("DESK_LINKED ")))
        check_mesh_sharing(args.blender, edited, DIRECT_GROUPS, 8)

        # Standalone native replay proves the generated script reproduces the same export.
        replay, native = root / "replay.py", root / "native"
        generate(dir_path, replay)
        ok(invoke(args.blender, replay, "--output", native, cwd=root / "direct"))
        assert_complete(native)
        assert_match(signature(dir_out), signature(native), "direct desk native replay")
        print("direct route standalone native replay signature matches export")

        # C: change one shell parameter; drawer width must be derived, not hard-coded.
        spec = DeskSpec(cabinet_w=0.50)
        assert abs(spec.cavity_w - 0.44) < 1e-9
        assert abs(spec.drawer_w - 0.42) < 1e-9
        wide = direct_route(spec)
        _, wide_out = export(args.blender, root / "wide-shell", wide)
        w = final_world(wide_out)
        drawer_xs = [p[0] for p in w["下层抽屉"]]
        width = max(drawer_xs) - min(drawer_xs)
        assert abs(width - (0.42 + 0.045 * 0 - 0.045 * 0)) < 2e-4, width
        # The handle protrusion adds no X width; 0.42 is the body width.
        print(f"wide shell (0.50 m) derived drawer body width: {width:.4f} m (expected 0.42)")
        check_mesh_sharing(args.blender, wide_out / "model.blend", DIRECT_GROUPS, 8)


if __name__ == "__main__":
    main()