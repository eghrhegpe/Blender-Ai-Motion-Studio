# test-suite: blender order=26
"""Exact world-space regression for course cursor/median pivot transforms.

The course top-level ``cursor`` is the same initial primitive location used by
the sock/boot experiments.  G/S/R are checked in both object and edit modes;
G is translation-invariant with respect to pivot, but its teaching axis guide
must still be drawn at the active cursor pivot.  Native replay must reproduce
the preview exporter's world vertices.
"""
import json
import math
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
from toolchain import blender_command

CURSOR = np.array([0.3, 0.4, 0.5], dtype=float)
AXES = {"X": 0, "Y": 1, "Z": 2}


def step(cmd, **extra):
    row = {"cmd": cmd, "title": cmd}
    row.update(extra)
    return row


def rotation_matrix(axis, degrees):
    a = math.radians(degrees)
    c, s = math.cos(a), math.sin(a)
    if axis == "X":
        return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
    if axis == "Y":
        return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def make_case(name, mode, operation, axis, value, median_restore=False):
    steps = [step("ADD", object=name), step("G X 0.1"), step("PIVOT CURSOR")]
    if median_restore:
        steps.append(step("PIVOT MEDIAN"))
    if mode == "edit":
        steps += [step("TAB"), step("ALL")]
    steps.append(step(f"{operation} {axis} {value}"))
    if mode == "edit":
        steps.append(step("EXIT"))
    return name, steps


def expected_points(steps):
    points = np.array([[x, y, z] for x in (-1.0, 1.0)
                       for y in (-1.0, 1.0) for z in (-1.0, 1.0)], dtype=float) + CURSOR
    pivot = CURSOR.copy()
    for row in steps:
        parts = row["cmd"].split()
        op = parts[0]
        if op == "G":
            axis, value = parts[1], float(parts[-1])
            points[:, AXES[axis]] += value
        elif op == "S":
            axis, value = parts[1], float(parts[-1])
            scale = np.ones(3)
            scale[AXES[axis]] = value
            points = pivot + (points - pivot) * scale
        elif op == "R":
            axis, value = parts[1], float(parts[-1])
            points = pivot + (points - pivot) @ rotation_matrix(axis, value).T
        elif op == "PIVOT":
            pivot = CURSOR.copy() if parts[1] == "CURSOR" else points.mean(axis=0)
    return points


def unique_world_vertices(mesh_json, object_name):
    meshes, snapshots = mesh_json
    final = snapshots[-1]
    entry = next(row for row in final if row[4] == object_name)
    key, location, rotation, scale, _ = entry
    local = np.asarray([row[:3] for row in meshes[key]], dtype=float)
    local = np.unique(np.round(local, 9), axis=0)
    # Blender's default XYZ Euler matrix is Rz @ Ry @ Rx, matching engine/film.py.
    x, y, z = np.asarray(rotation, dtype=float)
    rx = rotation_matrix("X", math.degrees(x))
    ry = rotation_matrix("Y", math.degrees(y))
    rz = rotation_matrix("Z", math.degrees(z))
    rot = rz @ ry @ rx
    return local * np.asarray(scale) @ rot.T + np.asarray(location)


def symmetric_max_distance(a, b):
    def nearest_max(x, y):
        distances = np.linalg.norm(x[:, None, :] - y[None, :, :], axis=2)
        return float(distances.min(axis=1).max())
    return max(nearest_max(a, b), nearest_max(b, a))


def run(cmd, timeout=300):
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                         encoding="utf-8", errors="replace", timeout=timeout)


def film_guide_errors(course_path):
    code = r'''
import json, sys
import numpy as np
sys.path.insert(0, "engine")
import film
course = json.load(open(sys.argv[-1], encoding="utf-8"))
cursor = np.array(course["cursor"], dtype=float)
errors = []
for i, st in enumerate(film.S):
    if st["op"] != "G" or film._cursor_pivots[i] is None:
        continue
    center = film.guide_center(i, [np.zeros((1, 3))])
    if not np.allclose(center, cursor, atol=1e-6, rtol=0):
        errors.append((i, list(center), list(cursor)))
print(json.dumps(errors))
'''
    result = run([sys.executable, "-c", code, "--", str(course_path)])
    assert result.returncode == 0, result.stdout + result.stderr
    errors = json.loads(result.stdout.strip().splitlines()[-1])
    assert not errors, f"G guide does not use active cursor: {errors}"


def main():
    cases = []
    for mode in ("object", "edit"):
        for op, axis, value in (("G", "Y", "0.2"), ("S", "X", "2"), ("R", "Z", "90")):
            cases.append(make_case(f"{op}_{mode}", mode, op, axis, value))
    cases.append(make_case("R_median_object", "object", "R", "Z", "90", True))
    cases.append(make_case("S_median_edit", "edit", "S", "X", "2", True))

    with TemporaryDirectory(prefix="cursor-pivot-exact-") as tmp:
        tmp = Path(tmp)
        course_path = tmp / "cursor-pivot-exact.json"
        course_path.write_text(json.dumps({
            "title": "cursor pivot exact",
            "cursor": CURSOR.tolist(),
            "chapters": [{"title": name, "steps": steps} for name, steps in cases],
        }, ensure_ascii=False), encoding="utf-8")

        export = run([blender_command(), "-b", "--factory-startup", "-t", "2",
                     "--python-exit-code", "1", "--python", ROOT / "engine/export.py",
                     "--", course_path])
        assert export.returncode == 0, export.stdout + export.stderr
        check = run([sys.executable, ROOT / "engine/check.py", course_path])
        assert check.returncode == 0 and "geometry OK" in check.stdout, check.stdout + check.stderr

        output = course_path.parent / "output" / course_path.stem
        mesh_json = json.loads((output / "mesh.json").read_text(encoding="utf-8"))
        worst = 0.0
        for name, steps in cases:
            actual = unique_world_vertices(mesh_json, name)
            expected = expected_points(steps)
            err = symmetric_max_distance(actual, expected)
            worst = max(worst, err)
            assert err < 1e-6, f"{name}: world-vertex error {err:.3g} m"
        film_guide_errors(course_path)

        replay_py = tmp / "native_replay.py"
        replay = run([sys.executable, ROOT / "engine/native_replay.py",
                      course_path, "--out", replay_py])
        assert replay.returncode == 0, replay.stdout + replay.stderr
        replay_dir = tmp / "native"
        native = run([blender_command(), "-b", "--factory-startup", "-t", "2",
                      "--python-exit-code", "1", "--python", replay_py,
                      "--", "--output", replay_dir])
        assert native.returncode == 0, native.stdout + native.stderr
        native_json = json.loads((replay_dir / "mesh.json").read_text(encoding="utf-8"))
        native_worst = 0.0
        for name, steps in cases:
            actual = unique_world_vertices(native_json, name)
            expected = expected_points(steps)
            err = symmetric_max_distance(actual, expected)
            native_worst = max(native_worst, err)
            assert err < 1e-6, f"native {name}: world-vertex error {err:.3g} m"

        print(f"cursor pivot exact OK: preview worst={worst:.3g} m, "
              f"native worst={native_worst:.3g} m, G cursor guides consistent")


if __name__ == "__main__":
    main()
