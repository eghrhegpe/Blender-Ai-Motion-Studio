# test-suite: blender order=6
"""Stress coverage for generic PIVOT / BEND / MODAPPLY primitives.

Cases: non-origin cursor, object-mode and edit-mode transforms, object transforms,
negative angles, X/Y/Z bend axes, consecutive bends, pivot restoration, and
MODAPPLY guard/application. Runs the real Blender exporter + geometry checker.
"""
import argparse
import json
import math
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
from toolchain import BLENDER_ENV, blender_command


def run(cmd):
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=300)


def step(cmd, **kw):
    return dict(cmd=cmd, title=cmd, **kw)


def export_check(args, path):
    exp = run([args.blender, "-b", "--factory-startup", "-t", "2", "--python-exit-code", "1",
               "--python", ROOT / "engine/export.py", "--", path])
    assert exp.returncode == 0, exp.stdout + exp.stderr
    chk = run([sys.executable, ROOT / "engine/check.py", path])
    assert chk.returncode == 0 and "geometry OK" in chk.stdout, chk.stdout + chk.stderr
    return chk.stdout


def strip(name, extra):
    return [step("PLANE", object=name), step("TAB"), step("ALL"), step("R X 90"),
            step("S X 0.5"), step("S Z 0.34"), step("G X 0.5"), step("G Z 0.34"),
            step("CUT 5", near=[0, 0, 1], axis="X"), step("EXIT"), *extra]


def write_course(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--blender", default=blender_command(),
                     help=f"defaults to {BLENDER_ENV} or the standard install")
    args = cli.parse_args()
    with TemporaryDirectory(prefix="primitives-stress-") as tmp:
        tmp = Path(tmp)

        # 1. Origin-cursor transforms, pivot restoration, bend axes/signs, stacked bends,
        #    and bends after object location/rotation.
        chapters = [
            dict(title="median restore", steps=[
                step("ADD", object="BoxMedian"), step("PIVOT CURSOR"), step("PIVOT MEDIAN"),
                step("TAB"), step("VERT", near=[[1, 1, 1], [1, 1, -1]], expect={"verts": 2}),
                step("S 2"), step("EXIT")],
                expect={"BoxMedian": {"size": [2, 2, 4], "center": [0, 0, 0], "tol": 1e-3}}),
            dict(title="object pivot", steps=[
                step("ADD", object="BoxS"), step("G X 1"), step("PIVOT CURSOR"),
                step("S 2"), step("PIVOT MEDIAN")],
                expect={"BoxS": {"size": [4, 4, 4], "center": [2, 0, 0], "tol": 1e-3,
                                  "topology": {"components": 1, "boundaries": 0, "euler": 2, "nonmanifold_edges": 0}}}),
            dict(title="object rotate pivot", steps=[
                step("ADD", object="BoxR"), step("G X 1"), step("PIVOT CURSOR"),
                step("R Z 90"), step("PIVOT MEDIAN")],
                expect={"BoxR": {"size": [2, 2, 2], "center": [0, 1, 0], "tol": 1e-3}}),
            dict(title="edit pivot", steps=[
                step("ADD", object="BoxEditS"), step("G X 1"), step("PIVOT CURSOR"),
                step("TAB"), step("ALL"), step("S 2"), step("PIVOT MEDIAN"), step("EXIT")],
                expect={"BoxEditS": {"size": [4, 4, 4], "center": [2, 0, 0], "tol": 1e-3}}),
            dict(title="edit rotate pivot", steps=[
                step("ADD", object="BoxEditR"), step("G X 1"), step("PIVOT CURSOR"),
                step("TAB"), step("ALL"), step("R Z 90"), step("PIVOT MEDIAN"), step("EXIT")],
                expect={"BoxEditR": {"size": [2, 2, 2], "center": [0, 1, 0], "tol": 1e-3}}),
        ]
        expect_geom = {
            "ArcX": ([1.0, 0.4329, 0.4329], [0.5, 0.2165, 0.2165]),
            "ArcY": (None, [0.5, 0.0, -0.0671]),
            "ArcZ": ([0.6366, 0.6366, 0.68], [0.3183, 0.3183, 0.34]),
            "ArcZNeg": ([0.3183, 0.6366, 0.68], [0.1592, -0.3183, 0.34]),
            "ArcXY": ([0.3183, 0.6366, 0.6366], [0.1592, 0.3183, 0.1146]),
            "ArcXform": ([0.4775, 0.594, 0.68], [0.4204, 0.297, 0.54]),
        }
        box_main = tmp / "boxes" / "boxes.json"
        write_course(box_main, dict(title="轴心与对象变换", chapters=chapters))
        assert "geometry OK" in export_check(args, box_main)

        bend_cases = [
            ("ArcX", [step("BEND X 90"), step("MODAPPLY")]),
            ("ArcY", [step("BEND Y 90"), step("MODAPPLY")]),
            ("ArcZ", [step("BEND Z 90"), step("MODAPPLY")]),
            ("ArcZNeg", [step("BEND Z -180"), step("MODAPPLY")]),
            ("ArcXY", [step("BEND Z 180"), step("BEND X 90"), step("MODAPPLY")]),
            ("ArcXform", [step("G X 0.5"), step("G Z 0.2"), step("R Z 30"),
                          step("BEND Z 180"), step("MODAPPLY")]),
        ]
        bend_chapters = []
        for idx, (name, extra) in enumerate(bend_cases):
            size, center = expect_geom[name]
            spec = {"center": center, "tol": 2e-3,
                    "topology": {"components": 1, "boundaries": 1, "euler": 1, "nonmanifold_edges": 0}}
            if size is not None:
                spec["size"] = size
            bend_chapters.append(dict(title=name, steps=strip(name, extra), expect={name: spec}))
            if idx + 1 < len(bend_cases):
                bend_chapters.append(dict(title=f"move {name} away", steps=[
                    step(f"PICK {name}"), step("G Z -50")]))
        bend_main = tmp / "bends" / "bends.json"
        write_course(bend_main, dict(title="弯曲压力", chapters=bend_chapters))
        assert "geometry OK" in export_check(args, bend_main)
        model = bend_main.parent / "output" / "bends" / "model.blend"
        mods = run([args.blender, "-b", str(model), "--python-exit-code", "1", "--python-expr",
                    "import bpy; bad=[o.name for o in bpy.data.objects if o.type=='MESH' and len(o.modifiers)]; "
                    "assert not bad, bad"])
        assert mods.returncode == 0, mods.stdout + mods.stderr

        # 2. Non-origin 3D cursor: initial scene cursor is 2,3,4; ADD places primitives there.
        #    Expected centers follow C + (P - C) for scaling and C + R(P - C) for rotation.
        near = tmp / "near" / "near.json"
        nsteps = [
            dict(title="cursor median restore", steps=[
                step("ADD", object="CurRestore"), step("PIVOT CURSOR"), step("PIVOT MEDIAN"),
                step("TAB"), step("VERT", near=[[1, 1, 1], [1, 1, -1]], expect={"verts": 2}),
                step("S 2"), step("EXIT")],
                expect={"CurRestore": {"size": [2, 2, 4], "center": [2, 3, 4], "tol": 1e-3}}),
            dict(title="cursor object scale", steps=[
                step("ADD", object="CurObjS"), step("G X 1"), step("PIVOT CURSOR"),
                step("S 2"), step("PIVOT MEDIAN")],
                expect={"CurObjS": {"size": [4, 4, 4], "center": [4, 3, 4], "tol": 1e-3}}),
            dict(title="cursor object rotate", steps=[
                step("ADD", object="CurObjR"), step("G X 1"), step("PIVOT CURSOR"),
                step("R Z 90"), step("PIVOT MEDIAN")],
                expect={"CurObjR": {"size": [2, 2, 2], "center": [2, 4, 4], "tol": 1e-3}}),
            dict(title="cursor edit scale", steps=[
                step("ADD", object="CurEditS"), step("G X 1"), step("PIVOT CURSOR"),
                step("TAB"), step("ALL"), step("S 2"), step("PIVOT MEDIAN"), step("EXIT")],
                expect={"CurEditS": {"size": [4, 4, 4], "center": [4, 3, 4], "tol": 1e-3}}),
            dict(title="cursor edit rotate", steps=[
                step("ADD", object="CurEditR"), step("G X 1"), step("PIVOT CURSOR"),
                step("TAB"), step("ALL"), step("R Z 90"), step("PIVOT MEDIAN"), step("EXIT")],
                expect={"CurEditR": {"size": [2, 2, 2], "center": [2, 4, 4], "tol": 1e-3}}),
            dict(title="cursor median object rotate", steps=[
                step("ADD", object="CurObjMedian"), step("G X 1"), step("PIVOT CURSOR"),
                step("PIVOT MEDIAN"), step("R Z 90")],
                expect={"CurObjMedian": {"size": [2, 2, 2], "center": [3, 3, 4], "tol": 1e-3}}),
        ]
        # Signed, non-origin rotation around every world axis. Off-axis centers
        # disambiguate +45 from -45 even when the cube has symmetric extents.
        for axis_index, axis in enumerate("XYZ"):
            radial = (axis_index + 1) % 3
            normal = (axis_index + 2) % 3
            for mode in ("object", "edit"):
                for angle in (45, -45):
                    name = f"Signed{axis}{mode}{'Pos' if angle > 0 else 'Neg'}"
                    center = [2., 3., 4.]
                    center[radial] += math.cos(math.radians(angle))
                    center[normal] += math.sin(math.radians(angle))
                    steps = [step("ADD", object=name), step(f"G {'XYZ'[radial]} 1")]
                    if mode == "edit":
                        steps += [step("TAB"), step("ALL")]
                    steps += [step("PIVOT CURSOR"), step(f"R {axis} {angle}"),
                              step("PIVOT MEDIAN")]
                    if mode == "edit":
                        steps += [step("EXIT")]
                    nsteps.append(dict(title=name, steps=steps,
                                       expect={name: {"center": center, "tol": 1e-3}}))
        write_course(near, dict(title="非原点游标", cursor=[2, 3, 4], chapters=nsteps))
        export_check(args, near)

        # 3. Guard rails and schema validation.
        bad_mod = tmp / "bad_mod" / "bad_mod.json"
        write_course(bad_mod, dict(title="无修改器", chapters=[dict(title="x", steps=[step("ADD"), step("MODAPPLY")])]))
        exp = run([args.blender, "-b", "--factory-startup", "-t", "2", "--python-exit-code", "1",
                   "--python", ROOT / "engine/export.py", "--", bad_mod])
        assert exp.returncode != 0 and "MODAPPLY needs a modifier" in exp.stdout + exp.stderr, exp.stdout + exp.stderr
        bad_cur = tmp / "bad_cursor" / "bad_cursor.json"
        write_course(bad_cur, dict(title="坏游标", cursor=[0, 0, "x"],
                                   chapters=[dict(title="x", steps=[step("ADD")])]))
        exp = run([args.blender, "-b", "--factory-startup", "-t", "2", "--python-exit-code", "1",
                   "--python", ROOT / "engine/export.py", "--", bad_cur])
        assert exp.returncode != 0 and "cursor must contain three finite coordinates" in exp.stdout + exp.stderr, exp.stdout + exp.stderr
        print("primitive stress OK: object/edit pivot, non-origin cursor, 3 bend axes, negative angle, "
              "stacked bends, transformed bend, MODAPPLY guard")


if __name__ == "__main__":
    main()
