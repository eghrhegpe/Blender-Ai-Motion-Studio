# test-suite: course
"""Regression contract for the formal D lesson (C method + B2 styling).

Runs the real Blender exporter/checker, audits the evaluated mesh, and verifies
that a clean native replay reproduces the same surface.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
from toolchain import BLENDER_ENV, blender_command


def run(cmd, cwd=ROOT):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=300)


def export_and_check(args, lesson_path):
    exported = run([args.blender, "-b", "--factory-startup", "-t", "2",
                    "--python-exit-code", "1", "--python", ROOT / "engine/export.py", "--", lesson_path])
    assert exported.returncode == 0, exported.stdout + exported.stderr
    checked = run([sys.executable, ROOT / "engine/check.py", lesson_path])
    assert checked.returncode == 0 and "geometry OK" in checked.stdout, checked.stdout + checked.stderr
    return checked.stdout


def audit(args, model, out, tag="D"):
    result = run([args.blender, "-b", "--factory-startup", "--python-exit-code", "1",
                  "--python", ROOT / "courses/tshirt-d/tools/audit_blend.py", "--", model, out, tag])
    assert result.returncode == 0 and out.exists(), result.stdout + result.stderr
    return json.loads(out.read_text(encoding="utf-8"))


HAUSDORFF = r'''
import bpy, sys
from mathutils.kdtree import KDTree
a, b = sys.argv[-2], sys.argv[-1]
def verts(path):
    bpy.ops.wm.open_mainfile(filepath=path)
    dg = bpy.context.evaluated_depsgraph_get()
    rows = []
    for ob in bpy.data.objects:
        if ob.type != 'MESH':
            continue
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        rows += [ob.matrix_world @ v.co for v in me.vertices]
        ev.to_mesh_clear()
    return rows
va, vb = verts(a), verts(b)
assert len(va) == len(vb), (len(va), len(vb))
def one_way(src, dst):
    kd = KDTree(len(dst))
    for i, v in enumerate(dst):
        kd.insert(v, i)
    kd.balance()
    ds = [kd.find(v)[2] for v in src]
    return max(ds), sum(ds) / len(ds)
m1, mean1 = one_way(va, vb)
m2, mean2 = one_way(vb, va)
print('HAUSDORFF', max(m1, m2), max(mean1, mean2))
'''


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--blender", default=blender_command(),
                     help=f"defaults to {BLENDER_ENV} or the standard install")
    args = cli.parse_args()
    course = ROOT / "courses/tshirt-d/tshirt-d.json"
    data = json.loads(course.read_text(encoding="utf-8"))
    chapters = data["chapters"]
    steps = [s for c in chapters for s in c["steps"]]
    cmds = [s["cmd"] for s in steps]

    # 1. Accepted D budget and inherited contracts (no T-shirt-specific macro).
    assert [len(c["steps"]) for c in chapters] == [9, 7, 17, 11, 4, 1]
    assert len(steps) == 49 and data.get("material") == "fabric"
    assert "BEND Z 180" in cmds and "MODAPPLY" in cmds
    assert "PIVOT CURSOR" in cmds and "PIVOT MEDIAN" in cmds
    assert "ALL" not in cmds  # TAB already selects the freshly added mesh
    assert "SOLIDIFY 0.003" in cmds
    ch1, ch3, ch4 = chapters[0]["steps"], chapters[2]["steps"], chapters[3]["steps"]
    assert all(not s["cmd"].startswith("VERT") for s in chapters[1]["steps"])
    assert all(s["cmd"].split()[0] != "VERT" for s in ch1)
    vert = [s for s in steps if s["cmd"].split()[0] == "VERT"]
    assert len(vert) == 2 and [s["expect"]["verts"] for s in vert] == [4, 2]
    assert all(not s["cmd"].startswith("G X") for s in ch3)  # no manual midline compensation
    assert len([s for s in ch4 if s["cmd"].split()[0] == "E"]) == 3
    tokens = []
    for s in steps:
        tokens += [x for x in s["cmd"].split()[1:] if re.fullmatch(r"-?\d+(?:\.\d+)?", x)]
    assert sum(map(len, tokens)) == 135 <= 140
    for c in chapters[2:]:
        expect = c["expect"]["衣身"]
        assert "Y" not in expect.get("symmetric", [])
        assert set(expect["topology"]) == {"components", "boundaries", "euler", "nonmanifold_edges"}
    assert chapters[4]["expect"]["衣身"]["topology"] == {
        "components": 1, "boundaries": 4, "euler": -2, "nonmanifold_edges": 0}
    assert chapters[5]["expect"]["衣身"]["topology"] == {
        "components": 1, "boundaries": 0, "euler": -4, "nonmanifold_edges": 0}
    assert chapters[5]["expect"]["衣身"]["symmetric"] == ["X"]

    with TemporaryDirectory(prefix="tshirt-d-") as root:
        root = Path(root)
        lesson = root / "tshirt-d" / "tshirt-d.json"
        lesson.parent.mkdir()
        lesson.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

        # 2. Real exporter + chapter/topology checks: 49 steps, 240 pauses.
        out = export_and_check(args, lesson)
        assert "49 steps; 240 pause points; geometry OK" in out, out
        model = lesson.parent / "output" / "tshirt-d" / "model.blend"

        # 3. Evaluated geometry: B2 styling quality and four openings before Solidify.
        report = audit(args, model, root / "audit.json")
        body = report["objects"]["衣身"]
        assert body["components"] == 1 and body["euler"] == -4
        assert body["nonmanifold_edges"] == 0 and body["loose_edges"] == 0
        assert body["self_intersections_nonadjacent"] == 0
        assert body["verts"] == 3468 and body["faces"] == 3472
        assert all(abs(a - b) < 0.002 for a, b in zip(body["bbox"]["size"], [0.8816, 0.305, 0.6964]))
        assert 0.00282 <= body["thickness"]["median"] <= 0.00292
        assert body["thickness"]["within_2_6mm"] >= 0.75
        pre = body["pre_solidify"]
        assert pre["components"] == 1 and pre["euler"] == -2
        assert pre["nonmanifold_edges"] == 0 and pre["self_intersections_nonadjacent"] == 0
        assert pre["boundary_loops"] == 4
        assert sorted(loop["edges"] for loop in pre["loops"]) == [24, 24, 48, 48]
        assert all(loop["deg_ok"] for loop in pre["loops"])
        assert not report["cross_object_overlaps"]

        # 4. Native replay from a clean Blender process must match the preview surface.
        script = root / "native.py"
        gen = run([sys.executable, ROOT / "engine/native_replay.py", course, "--out", script])
        assert gen.returncode == 0, gen.stdout + gen.stderr
        replay_dir = root / "replay"
        replay = run([args.blender, "-b", "-t", "2", "--factory-startup", "--python-exit-code", "1",
                      "--python", script, "--", "--output", replay_dir], cwd=root)
        assert replay.returncode == 0, replay.stdout + replay.stderr
        helper = root / "hausdorff.py"
        helper.write_text(HAUSDORFF, encoding="utf-8")
        cmp = run([args.blender, "-b", "--factory-startup", "--python-exit-code", "1",
                   "--python", helper, "--", model, replay_dir / "model.blend"])
        assert cmp.returncode == 0 and "HAUSDORFF" in cmp.stdout, cmp.stdout + cmp.stderr
        line = next(line for line in cmp.stdout.splitlines() if line.startswith("HAUSDORFF"))
        _, worst, mean = line.split()
        assert float(worst) < 1e-5, cmp.stdout
        print("D contract OK: 49 steps, 240 pauses, 4 openings -> 1 shell, Euler -4, "
              f"replay Hausdorff {worst} m")


if __name__ == "__main__":
    main()
