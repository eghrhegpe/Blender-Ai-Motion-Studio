# test-suite: blender order=22
"""L3 intent experiment gate: five styling intents -> control rings -> real lesson.

Pure checks verify that the committed target/lesson are reproducible from
``vessel_intent.json`` through adaptive curvature sampling and the existing
``plan_vessel`` planner (no hand-edited ring list).  The default mode also
exports ``goblet_intent.json`` in real Blender, runs ``engine/check.py`` and
measures the evaluated outer silhouette against the intent surface.
"""
import copy
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent.parent
VARIANTS = ROOT / "courses/goblet/variants"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "engine"))
from toolchain import blender_command  # noqa: E402


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, VARIANTS / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def pure_tests():
    mod = load("intent_planner_pure", "plan_vessel_intent.py")
    intent = read_json(VARIANTS / "vessel_intent.json")
    spec = intent["intent"]
    target = read_json(VARIANTS / "vessel_target_intent.json")
    contracts = read_json(VARIANTS / "intent_contracts.json")
    lesson = read_json(VARIANTS / "goblet_intent.json")
    evidence = read_json(VARIANTS / "intent_evidence.json")

    # 1. Intent declares five styling blocks and no control-ring list or operations.
    for key in ("proportion", "foot", "stem", "belly", "rim"):
        assert key in spec, f"intent missing styling block {key}"
    def all_keys(node):
        if isinstance(node, dict):
            for key, value in node.items():
                yield key
                yield from all_keys(value)
        elif isinstance(node, list):
            for item in node:
                yield from all_keys(item)

    spec_keys = set(all_keys(spec))
    assert not ({"rings", "ring_z", "radii"} & spec_keys), "intent must not enumerate control rings"
    for forbidden in ("cmd", "steps", "near", "expect"):
        assert forbidden not in json.dumps(spec), f"intent leaks operation field {forbidden}"

    # 2. Adaptive curvature sampling decides the ring set; heights sit on the 0.01 m command grid.
    surface = mod.IntentSurface(spec)
    rings = mod.adaptive_rings(surface, spec["sampling"]["chord_tol"], spec["sampling"]["min_dz"])
    assert len(rings) == 15, rings
    assert rings == [round(z, 2) for z in rings]
    declared_z = [r["z"] for ch in target["chapters"] if ch["kind"] == "profile" for r in ch["rings"]]
    declared_r = [r["radius"] for ch in target["chapters"] if ch["kind"] == "profile" for r in ch["rings"]]
    assert declared_z == rings, (declared_z, rings)
    rebuilt = mod.build_target(intent, spec, surface, declared_z, declared_r)
    assert rebuilt == target, "vessel_target_intent.json drifted from build_target()"

    # 3. Existing planner regenerates the committed lesson; prose audit passes.
    planner = load("intent_planner_base", "plan_vessel.py")
    assert planner.plan(target, contracts) == lesson
    assert sum(len(ch["steps"]) for ch in lesson["chapters"]) == 39

    # 4. Evidence: ring decisions, compensated radii, converged error.
    decided = evidence["decided"]
    assert decided["ring_count"] == len(rings) == 15
    assert decided["max_radius_ring_z"] == surface.z_belly
    assert decided["rings_per_chapter"] == [3, 4, 8]
    assert evidence["final"]["max_abs_error"] <= evidence["final"]["accept_tol"]
    assert evidence["final"]["geometry_check"] == "OK"
    errs = [it["max_abs_error"] for it in evidence["iterations"]]
    assert errs == sorted(errs, reverse=True), errs
    # Subdivision compensation visibly moves control rings away from intent targets.
    assert max(declared_r) > spec["proportion"]["max_radius"] + 0.01
    print("pure intent tests: OK (5 intents -> 15 rings -> 39 steps, compensated profile, "
          f"error {errs[0]} -> {errs[-1]})")


def blender_tests():
    mod = load("intent_planner_blender", "plan_vessel_intent.py")
    intent = read_json(VARIANTS / "vessel_intent.json")
    spec = intent["intent"]
    lesson = read_json(VARIANTS / "goblet_intent.json")
    blender = blender_command()
    with TemporaryDirectory(prefix="goblet-intent-") as td:
        path = Path(td) / "goblet_intent.json"
        path.write_text(json.dumps(lesson, ensure_ascii=False), encoding="utf-8")
        exported = subprocess.run(
            [blender, "-b", "--factory-startup", "-t", "2", "--python-exit-code", "1",
             "--python", str(ROOT / "engine/export.py"), "--", str(path)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
        assert exported.returncode == 0, exported.stdout + exported.stderr
        checked = subprocess.run(
            [sys.executable, str(ROOT / "engine/check.py"), str(path)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        assert checked.returncode == 0 and "geometry OK" in checked.stdout, checked.stdout + checked.stderr
        surface = mod.IntentSurface(spec)
        rows = mod.silhouette_errors(surface, path, intent["object"], sorted(set(surface.dense_samples())))
        stats = mod.summarize(rows)
        assert stats["max_abs_error"] <= float(spec["sampling"]["accept_tol"]), stats
        print(f"intent blender test: OK ({checked.stdout.strip().splitlines()[-1]}; "
              f"silhouette max err {stats['max_abs_error']} m, rms {stats['rms_error']} m)")


if __name__ == "__main__":
    pure_tests()
    if "--no-blender" not in sys.argv:
        blender_tests()