# test-suite: blender order=21
"""Target-driven planner experiment for the FILL goblet skeleton.

`vessel_target.json` declares only a 13-ring lathe profile and chapter prose;
`plan_vessel.py` derives every command (S / G Z / E Z / S XY factors), the
bottom-boundary LOOP anchor and the control-mesh contracts.  This gate checks:

  * the base target regenerates the formal 35-step goblet lesson field-for-field
  * targets declare goals only and invalid profiles are rejected
  * a proportion-shifted squat variant exports in real Blender and passes check.py
  * three semantic mutants of the variant are rejected by frozen contracts
  * segments are pinned to 32 (executor CIRC is fixed at 32 vertices)
  * stale / wrong prose numbers are rejected by the teaching-number audit
"""
import copy
import importlib.util
import json
import math
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
from toolchain import blender_command

VARIANTS = ROOT / "courses/goblet/variants"


def load_planner():
    spec = importlib.util.spec_from_file_location("vessel_plan", VARIANTS / "plan_vessel.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def run(cmd, timeout=120):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)


def walk_keys(node):
    if isinstance(node, dict):
        for key, value in node.items():
            yield key
            yield from walk_keys(value)
    elif isinstance(node, list):
        for item in node:
            yield from walk_keys(item)


def pure_tests():
    planner = load_planner()
    contracts = read_json(VARIANTS / "vessel_contracts.json")
    base_target = read_json(VARIANTS / "vessel_target.json")
    squat_target = read_json(VARIANTS / "vessel_target_squat.json")

    # 1. Base target reproduces the formal goblet lesson field-for-field.
    lesson = planner.plan(base_target, contracts)
    formal = read_json(ROOT / "courses/goblet/goblet.json")
    assert lesson == formal, "planner output drifted from the formal goblet lesson"
    committed = read_json(VARIANTS / "goblet_parametric.json")
    assert committed == lesson, "committed goblet_parametric.json needs regeneration"
    assert sum(len(ch["steps"]) for ch in lesson["chapters"]) == 35

    # A stale mapping cannot silently erase or shift narration when a title changes.
    stale = copy.deepcopy(base_target)
    stale["chapters"][0]["narration"]["不存在的标题"] = stale["chapters"][0]["narration"].pop(
        lesson["chapters"][0]["steps"][0]["title"]
    )
    try:
        planner.plan(stale, contracts)
    except ValueError as exc:
        assert "narration must cover" in str(exc), str(exc)
    else:
        raise AssertionError("planner accepted a stale narration title")

    # 2. Targets contain no operation fields; planner rejects operation fields and bad profiles.
    for name, target in (("base", base_target), ("squat", squat_target)):
        bad = {"cmd", "steps", "near", "expect"} & set(walk_keys(target))
        assert not bad, f"{name} target leaks operation fields: {sorted(bad)}"
    assert sum(len(ch["steps"]) for ch in planner.plan(squat_target, contracts)["chapters"]) == 35
    assert planner.plan(squat_target, contracts) == read_json(VARIANTS / "goblet_squat.json")

    leaked = copy.deepcopy(base_target)
    leaked["chapters"][0]["rings"][0]["cmd"] = "S 99"
    try:
        planner.plan(leaked, contracts)
    except ValueError as exc:
        assert "operation field" in str(exc)
    else:
        raise AssertionError("planner accepted an operation field in the target")

    flat = copy.deepcopy(base_target)
    flat["chapters"][0]["rings"][2]["z"] = flat["chapters"][0]["rings"][1]["z"]
    try:
        planner.plan(flat, contracts)
    except ValueError as exc:
        assert "must increase" in str(exc)
    else:
        raise AssertionError("planner accepted a non-increasing ring z")

    unknown = copy.deepcopy(base_target)
    unknown["chapters"][1]["kind"] = "twist"
    try:
        planner.plan(unknown, contracts)
    except ValueError as exc:
        assert "unknown kind" in str(exc)
    else:
        raise AssertionError("planner accepted an unknown chapter kind")

    try:
        planner.plan({**copy.deepcopy(base_target), "name": "missing"}, contracts)
    except ValueError as exc:
        assert "no frozen contracts" in str(exc)
    else:
        raise AssertionError("planner accepted a target without frozen contracts")

    # 3. Changing only the target profile changes derived factors and contracts, not code.
    wider = copy.deepcopy(squat_target)
    wider["chapters"][2]["rings"][2]["radius"] = 0.56          # belly 0.53 -> 0.56
    changed = planner.plan(wider, contracts, check_teaching=False)
    belly_cmd = changed["chapters"][2]["steps"][5]["cmd"]
    base_cmd = planner.plan(squat_target, contracts)["chapters"][2]["steps"][5]["cmd"]
    assert belly_cmd != base_cmd, (belly_cmd, base_cmd)
    assert changed["chapters"][2]["expect"]["矮腹高脚花器"]["size"] != \
        planner.plan(squat_target, contracts)["chapters"][2]["expect"]["矮腹高脚花器"]["size"]
    # 4. Segments are pinned to 32 until engine/export.py CIRC supports others.
    assert base_target.get("segments", 32) == 32
    for bad_segments in (24, 48):
        odd = copy.deepcopy(base_target)
        odd["segments"] = bad_segments
        try:
            planner.plan(odd, contracts)
        except ValueError as exc:
            assert "segments must be 32" in str(exc), str(exc)
        else:
            raise AssertionError(f"planner accepted segments={bad_segments} while executor is fixed at 32")

    # 5. Teaching prose is audited against realised numbers; stale +0.04 m writing fails.
    stale = copy.deepcopy(base_target)
    stale["chapters"][0]["prep"] = stale["chapters"][0]["prep"].replace("{z0:.2f}", "0.06")
    try:
        planner.plan(stale, contracts)
    except ValueError as exc:
        assert "teaching numbers inconsistent" in str(exc) and "z=0.06" in str(exc), str(exc)
    else:
        raise AssertionError("planner accepted prose height z=0.06 for a ring at z=0.02")

    wrong_belly = copy.deepcopy(base_target)
    wrong_belly["chapters"][2]["prep"] = wrong_belly["chapters"][2]["prep"].replace("{r9:.3f}", "0.63")
    try:
        planner.plan(wrong_belly, contracts)
    except ValueError as exc:
        assert "teaching numbers inconsistent" in str(exc) and "0.63" in str(exc), str(exc)
    else:
        raise AssertionError("planner accepted belly radius 0.63 m")

    bad_placeholder = copy.deepcopy(base_target)
    bad_placeholder["chapters"][0]["prep"] += " {no_such_field}"
    try:
        planner.plan(bad_placeholder, contracts)
    except ValueError as exc:
        assert "placeholder" in str(exc), str(exc)
    else:
        raise AssertionError("planner accepted an unresolved prose placeholder")

    print("pure planner tests: OK (base == formal with narration, stale narration rejected, 4 rejections, target reactivity, "
          "segments=32 lock, teaching-number audit)")


def export_and_check(blender, lesson, root, name):
    case = root / name
    case.mkdir()
    path = case / f"{name}.json"
    path.write_text(json.dumps(lesson, ensure_ascii=False), encoding="utf-8")
    exported = run([blender, "-b", "--factory-startup", "-t", "2", "--python-exit-code", "1",
                    "--python", ROOT / "engine/export.py", "--", path])
    assert exported.returncode == 0, exported.stdout + exported.stderr
    checked = run([sys.executable, ROOT / "engine/check.py", path])
    return checked


def check_finished_foot_radius(mesh_path, lesson):
    """Check a rounded finished radius, not the pre-modifier control rings."""
    claim = re.search(r"成品杯脚半径约 (\d+) 厘米", lesson["chapters"][-1]["result"])
    assert claim, "missing evaluated foot radius claim"
    meshes, snapshots = read_json(mesh_path)
    key, location, rotation, scale, _ = next(
        row for row in snapshots[-1] if row[-1] == "高脚花器")
    assert not any(rotation), "finished foot check expects the upright formal lesson"
    sx, sy, sz = scale
    lx, ly, lz = location
    assert abs(lx) < 1e-6 and abs(ly) < 1e-6, "finished foot check expects a centered vessel"
    radius = max(math.hypot(x * sx, y * sy)
                 for x, y, z, *_ in meshes[key] if z * sz + lz <= .13)
    assert round(radius * 100) == int(claim[1]), (radius, claim[0])
    print(f"evaluated foot radius: {radius:.6f} m, matches course prose")


def blender_tests():
    blender = blender_command()
    lesson = read_json(VARIANTS / "goblet_squat.json")
    results = []
    with TemporaryDirectory(prefix="goblet-parametric-") as td:
        root = Path(td)
        formal = read_json(ROOT / "courses/goblet/goblet.json")
        checked = export_and_check(blender, formal, root, "goblet")
        assert checked.returncode == 0 and "geometry OK" in checked.stdout, checked.stdout + checked.stderr
        check_finished_foot_radius(root / "goblet/output/goblet/mesh.json", formal)
        results.append({"case": "goblet", "verdict": checked.stdout.strip().splitlines()[-1]})

        ok = export_and_check(blender, lesson, root, "squat")
        assert ok.returncode == 0 and "geometry OK" in ok.stdout, ok.stdout + ok.stderr
        results.append({"case": "goblet_squat", "verdict": ok.stdout.strip().splitlines()[-1]})

        mutants = []
        belly = copy.deepcopy(lesson)
        step = next(s for s in belly["chapters"][2]["steps"] if s["cmd"] == "S XY 1.104")
        step["cmd"] = "S XY 0.95"
        mutants.append(("belly_shrunk", belly, ("Chapter 3", "size")))

        no_fill = copy.deepcopy(lesson)
        no_fill["chapters"][3]["steps"] = [
            s for s in no_fill["chapters"][3]["steps"] if s["cmd"] != "FILL"]
        mutants.append(("no_fill", no_fill, ("Chapter 4", "ray")))

        thick = copy.deepcopy(lesson)
        wall = next(s for s in thick["chapters"][4]["steps"] if s["cmd"].startswith("SOLID"))
        wall["cmd"] = "SOLID 0.05 -1"
        mutants.append(("wall_too_thick", thick, ("Chapter 5", "size")))

        for name, mutant, needles in mutants:
            checked = export_and_check(blender, mutant, root, name)
            output = checked.stdout + checked.stderr
            assert checked.returncode != 0, f"{name} unexpectedly passed"
            for needle in needles:
                assert needle in output, f"{name}: missing {needle!r} in {output}"
            last = next((line for line in reversed(output.splitlines()) if "Error" in line or "!=" in line),
                        output.strip().splitlines()[-1])
            results.append({"case": name, "rejected": last.strip()[:160]})
    for row in results:
        print(json.dumps(row, ensure_ascii=False))


def main():
    pure_tests()
    if "--no-blender" in sys.argv:
        return
    blender_tests()


if __name__ == "__main__":
    main()