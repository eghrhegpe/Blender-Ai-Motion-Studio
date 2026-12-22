# test-suite: blender order=17
"""End-to-end gate for the composite target experiment.

The target JSON declares only the desired geometry/placement (no operations).
plan_composite.py derives steps, near anchors, edge counts and the pose frame.
This test verifies:
  * planner output matches the committed lesson
  * planner reacts to changed targets and rejects unreachable ring fractions
  * real Blender export -> engine/check.py (frame, waist.at, rays, ribbons)
  * native replay in a fresh directory matches the export
  * eight semantic mutants are rejected (wrong rotation axis/angle, offset,
    cursor pivot, missing support ring, ridge removed/moved, notch depth)
  * an A/B geometry comparison: moving only the local thickness ring changes Y
    curvature while leaving the X/Z silhouette untouched.
"""
import copy
import importlib.util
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
import test_native_replay as nr

VARIANTS = ROOT / "courses/bow/variants"


def load_planner():
    spec = importlib.util.spec_from_file_location("bow_plan_composite", VARIANTS / "plan_composite.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(cmd, timeout=300):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)


def write_lesson(root, stem, lesson):
    case = root / stem
    case.mkdir(parents=True)
    path = case / f"{stem}.json"
    path.write_text(json.dumps(lesson, ensure_ascii=False), encoding="utf-8")
    return case, path


def export(blender, path):
    result = run([blender, "-b", "--factory-startup", "-t", "2", "--python-exit-code", "1",
                  "--python", ROOT / "engine/export.py", "--", path])
    assert result.returncode == 0, result.stdout + result.stderr


def check(path):
    return run([sys.executable, ROOT / "engine/check.py", path])


def all_keys(value):
    if isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from all_keys(v)
    elif isinstance(value, list):
        for item in value:
            yield from all_keys(item)


def find_step(lesson, chapter, predicate):
    hit = [s for s in lesson["chapters"][chapter]["steps"] if predicate(s)]
    assert len(hit) == 1, (chapter, len(hit), hit[:3])
    return hit[0]


def mutate_angle(lesson):
    for s in lesson["chapters"][4]["steps"]:
        if s["cmd"] == "R Y 22":
            s["cmd"] = "R Y -22"


def mutate_axis(lesson):
    for s in lesson["chapters"][4]["steps"]:
        if s["cmd"] == "R Y 22":
            s["cmd"] = "R X 22"


def mutate_offset(lesson):
    steps = lesson["chapters"][4]["steps"]
    pivot = next(i for i, s in enumerate(steps) if s["cmd"] == "PIVOT CURSOR")
    step = next(s for s in steps[pivot:] if s["cmd"] == "G X 0.35")
    step["cmd"] = "G X 0.15"


def mutate_cursor(lesson):
    lesson["cursor"] = [0, 0, 0]


def mutate_missing_ring(lesson):
    steps = lesson["chapters"][1]["steps"]
    lesson["chapters"][1]["steps"] = [
        s for s in steps if s.get("title") not in ("左翼静止支撑环", "选中左翼静止支撑环")]


def mutate_ridge_removed(lesson):
    step = find_step(lesson, 1, lambda s: s["cmd"] == "S Y 1.6")
    step["cmd"] = "S Y 1"


def mutate_ridge_side(lesson):
    steps = lesson["chapters"][1]["steps"]
    scale = next(s for s in steps if s["cmd"] == "S Y 1.6")
    steps.remove(scale)
    j = next(i for i, s in enumerate(steps) if s.get("title") == "选中右翼静止支撑环")
    steps.insert(j + 1, {"cmd": "S Y 1.6", "title": "右翼错误增厚"})


def mutate_notch(lesson):
    step = find_step(lesson, 4, lambda s: s["cmd"] == "G Z 0.08")
    step["cmd"] = "G Z 0.16"


MUTANTS = (
    ("angle", mutate_angle, "Chapter 5 蝴蝶结 size"),
    ("axis", mutate_axis, "Chapter 5 蝴蝶结 size"),
    ("offset", mutate_offset, "Chapter 5 蝴蝶结 center"),
    ("cursor", mutate_cursor, "Chapter 1 蝴蝶结 center"),
    ("missing_ring", mutate_missing_ring, "CUT expected 60 new edges"),
    ("ridge_removed", mutate_ridge_removed, "Chapter 2 蝴蝶结 size"),
    ("ridge_side", mutate_ridge_side, "Chapter 5 蝴蝶结 ray 左翼局部增厚"),
    ("notch", mutate_notch, "Chapter 5 飘带右 notch depth"),
)


def rot_matrix(rot):
    x, y, z = rot
    cx, sx = math.cos(x), math.sin(x)
    cy, sy = math.cos(y), math.sin(y)
    cz, sz = math.cos(z), math.sin(z)
    return (np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]) @
            np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]) @
            np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]]))


def final_frame_vertices(case, stem, name, frame):
    out = case / "output" / stem
    wire = json.loads((out / "wire.json").read_text(encoding="utf-8"))
    snaps = json.loads((out / "mesh.json").read_text(encoding="utf-8"))[1]
    row = next(r for r in snaps[-1] if r[4] == name)
    key, loc, rot, scale, _ = row
    world = np.array(wire[key][0], float) * np.array(scale) @ rot_matrix(rot).T + np.array(loc)
    return (world - np.array(frame["origin"])) @ np.array(frame["axes"]).T


def main():
    blender = blender_command()
    planner = load_planner()
    target = planner.load_target()
    assert not ({"cmd", "steps", "near", "expect"} & set(all_keys(target))), \
        "target JSON must stay declarative (no operation fields)"
    generated = planner.plan(target, planner.load_contracts())
    committed = json.loads((VARIANTS / "bow_composite.json").read_text(encoding="utf-8"))
    assert generated == committed, "bow_composite.json is stale; run plan_composite.py"
    steps = sum(len(c["steps"]) for c in generated["chapters"])
    assert steps == 149, steps

    # 1. Planner reacts to a changed declarative target (not hard-coded to one lesson).
    alt = copy.deepcopy(target)
    alt["wing"]["left"]["span"] = 1.7
    alt["wing"]["right"]["half_height"] = 0.62
    alt["wing"]["right"]["supports"][0]["push"] = 0.74
    alt_lesson = planner.plan(alt, {})
    assert alt_lesson != generated
    alt_cut = find_step(alt_lesson, 1, lambda s: s["cmd"] == "CUT" and "右翼外圈支撑线" in s.get("title", ""))
    base_cut = find_step(generated, 1, lambda s: s["cmd"] == "CUT" and "右翼外圈支撑线" in s.get("title", ""))
    assert alt_cut["near"][0] != base_cut["near"][0]
    bad = copy.deepcopy(target)
    bad["wing"]["left"]["static_rings"][0]["frac"] = 0.3
    try:
        planner.plan(bad, {})
        raise AssertionError("non-dyadic ring fraction should be rejected")
    except ValueError as exc:
        assert "not reachable by midpoint loop cuts" in str(exc), exc

    frame = planner.pose_frame(target)
    with TemporaryDirectory(prefix="bow-composite-") as tmp:
        root = Path(tmp)
        case, path = write_lesson(root / "variants", "bow-composite", generated)
        export(blender, path)
        chk = check(path)
        assert chk.returncode == 0 and "geometry OK" in chk.stdout, chk.stdout + chk.stderr
        replay_script = case / "bow-composite_replay.py"
        nr.generate(path, replay_script)
        clean = root / "bow-composite-clean"
        clean.mkdir()
        replay_out = root / "bow-composite-replay"
        rr = nr.invoke(blender, replay_script, "--output", replay_out, cwd=clean)
        assert rr.returncode == 0, rr.stdout
        nr.assert_complete(replay_out)
        nr.assert_match(nr.signature(case / "output" / "bow-composite"), nr.signature(replay_out),
                        "bow_composite native replay")
        print(json.dumps({
            "variant": "bow_composite", "steps": steps,
            "check": chk.stdout.strip().splitlines()[-1], "native_replay": "matched",
            "frame_origin": [round(v, 4) for v in frame["origin"]],
            "frame_axes": [[round(v, 4) for v in row] for row in frame["axes"]],
        }, ensure_ascii=False))

        ridge_case = None
        for label, mutate, expected in MUTANTS:
            lesson = copy.deepcopy(committed)
            mutate(lesson)
            stem = label.replace("_", "-") + "-mutant"
            mcase, mpath = write_lesson(root / "mutants", stem, lesson)
            export(blender, mpath)
            mchk = check(mpath)
            assert mchk.returncode != 0 and expected in mchk.stderr, mchk.stdout + mchk.stderr
            if label == "ridge_removed":
                ridge_case = (mcase, stem)
            print(json.dumps({"mutant": label, "rejected": True, "expected": expected}, ensure_ascii=False))

        # 2. A/B geometry evidence: only Y changes; X/Z silhouette is byte-identical in frame.
        pos = final_frame_vertices(case, "bow-composite", "蝴蝶结", frame)
        abl = final_frame_vertices(ridge_case[0], ridge_case[1], "蝴蝶结", frame)
        assert pos.shape == abl.shape == (1570, 3), (pos.shape, abl.shape)
        delta = np.abs(pos - abl)
        assert delta[:, 0].max() <= 1e-6 and delta[:, 2].max() <= 1e-6, delta.max(0)
        assert delta[:, 1].max() > 0.05, delta.max(0)
        assert int((delta[:, 1] > 0.01).sum()) >= 200
        box_pos = pos.max(0) - pos.min(0)
        box_abl = abl.max(0) - abl.min(0)
        assert abs(box_pos[0] - box_abl[0]) <= 1e-6 and abs(box_pos[2] - box_abl[2]) <= 1e-6
        print(json.dumps({
            "ablation": "ridge_removed", "vertices": int(len(pos)),
            "max_abs_delta_xyz": [round(float(v), 4) for v in delta.max(0)],
            "vertices_delta_y_gt_1cm": int((delta[:, 1] > 0.01).sum()),
            "bbox_xyz_full": [round(float(v), 4) for v in box_pos],
            "bbox_xyz_ablated": [round(float(v), 4) for v in box_abl],
        }, ensure_ascii=False))
    print("composite target exported, checked and natively replayed; "
          "8 semantic mutants rejected; local ridge only changes Y while X/Z silhouette is unchanged")


if __name__ == "__main__":
    main()