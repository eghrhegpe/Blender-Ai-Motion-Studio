"""Real Blender acceptance for the goblet lesson (chapter expects + vessel intent evidence)."""
import argparse
import copy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "engine"))
from toolchain import BLENDER_ENV, blender_command


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=300)


def export_and_check(args, lesson_path):
    exported = run([args.blender, "-b", "--factory-startup", "-t", "2",
                    "--python-exit-code", "1", "--python", ROOT / "engine/export.py", "--", lesson_path])
    assert exported.returncode == 0, exported.stdout + exported.stderr
    checked = run([sys.executable, ROOT / "engine/check.py", lesson_path])
    assert checked.returncode == 0 and "geometry OK" in checked.stdout, checked.stdout + checked.stderr
    return checked.stdout


def probe(args, lesson_path, evidence_path):
    model = lesson_path.parent / "output" / lesson_path.stem / "model.blend"
    probed = run([args.blender, "-b", model, "--python-exit-code", "1",
                  "--python", ROOT / "courses/goblet/vessel_probe.py", "--", evidence_path])
    assert probed.returncode == 0 and evidence_path.exists(), probed.stdout + probed.stderr
    return run([sys.executable, ROOT / "courses/goblet/vessel_evidence.py", evidence_path])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--blender", default=blender_command(),
                     help=f"defaults to {BLENDER_ENV} or the standard install")
    args = cli.parse_args()
    course = ROOT / "courses/goblet/goblet.json"
    lesson = json.loads(course.read_text(encoding="utf-8"))
    assert sum(len(c["steps"]) for c in lesson["chapters"]) == 44
    with TemporaryDirectory(prefix="goblet-intent-") as root:
        root = Path(root)

        # 1. The delivered 44-step lesson: chapter expects pass and the evaluated vessel
        #    is a closed genus-0 solid with a sealed inner floor and no self-intersections.
        fixed = root / "fixed" / "goblet.json"
        fixed.parent.mkdir()
        fixed.write_text(json.dumps(lesson, ensure_ascii=False), encoding="utf-8")
        out = export_and_check(args, fixed)
        assert "44 steps; 228 pause points; geometry OK" in out, out
        summary = probe(args, fixed, fixed.parent / "probe.json")
        assert summary.returncode == 0, summary.stderr
        accepted = json.loads(summary.stdout)
        assert accepted["closed"] and accepted["genus"] == 0 and accepted["euler"] == 2
        assert accepted["connected_components"] == 1
        assert accepted["orientation_consistent"] is True
        assert accepted["self_intersections"] == 0
        assert 1.02 <= accepted["inner_floor_z"] <= 1.06
        assert accepted["underside_z"] <= 0.005
        assert accepted["cavity_depth"] > 0.80
        assert 0.50 <= accepted["cavity_volume_m3"] <= 0.65
        assert accepted["cavity_crosscheck_rel_diff"] <= 0.02
        assert accepted["cavity_boundary_loops"] == 1
        assert accepted["cavity_cap_faces"] == 1
        assert 0.012 <= accepted["wall_face_center_nearest_m"] <= 0.04
        assert 0.012 <= accepted["wall_normal_ray_min_m"] <= 0.04
        assert 0.008 <= accepted["wall_true_min_m"] <= 0.025
        assert accepted["wall_true_min_m"] <= accepted["wall_face_center_nearest_m"]
        assert accepted["control_loops"] >= 15
        assert accepted["control_loop_order_is_path"] is True
        assert len(accepted["control_profile"]) == 10
        assert accepted["stem_waist_ratio"] <= 0.20
        assert 0.35 <= accepted["foot_flat_radius_15mm"] <= 0.46
        assert accepted["foot_flat_radius_2mm"] <= 0.06   # not a truly flat foot
        assert accepted["foot_flat_radius_5mm"] <= 0.20
        print("fixed", "accepted", json.dumps(accepted, ensure_ascii=False))

        # 2. Negative: stop before carving the cup cavity. The mesh is still a closed
        #    manifold, yet the top-center ray hits the top cap, not a cavity floor.
        solid = copy.deepcopy(lesson)
        assert solid["chapters"][3]["title"] == "挖出杯腔"
        del solid["chapters"][3]
        solid_path = root / "solid" / "goblet.json"
        solid_path.parent.mkdir()
        solid_path.write_text(json.dumps(solid, ensure_ascii=False), encoding="utf-8")
        exported = run([args.blender, "-b", "--factory-startup", "-t", "2",
                        "--python-exit-code", "1", "--python", ROOT / "engine/export.py", "--", solid_path])
        assert exported.returncode == 0, exported.stdout + exported.stderr
        rejected = probe(args, solid_path, solid_path.parent / "probe.json")
        assert rejected.returncode != 0 and ("cavity" in rejected.stderr or "inner floor" in rejected.stderr), \
            rejected.stdout + rejected.stderr
        print("solid-without-cavity", "rejected")

        # 3. Negative: the rejected 28-step open-tube draft. Applied subdivision/solidify
        #    produced boundary=0 and non-manifold=0, but genus=1 and no inner floor.
        tube = root / "tube" / "goblet.json"
        tube.parent.mkdir()
        tube.write_text((ROOT / "courses/goblet/fixtures/open_tube.json").read_text(encoding="utf-8"),
                        encoding="utf-8")
        exported = run([args.blender, "-b", "--factory-startup", "-t", "2",
                        "--python-exit-code", "1", "--python", ROOT / "engine/export.py", "--", tube])
        assert exported.returncode == 0, exported.stdout + exported.stderr
        rejected = probe(args, tube, tube.parent / "probe.json")
        assert rejected.returncode != 0 and ("genus" in rejected.stderr or "closed" in rejected.stderr), \
            rejected.stdout + rejected.stderr
        print("open-tube-draft", "rejected")


if __name__ == "__main__":
    main()