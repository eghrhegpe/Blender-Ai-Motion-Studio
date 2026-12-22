"""Real Blender acceptance for the formal FILL goblet and retained cavity baseline."""
import argparse
import copy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from toolchain import BLENDER_ENV, blender_command


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=300)


def export_lesson(args, lesson_path, check=True):
    exported = run([args.blender, "-b", "--factory-startup", "-t", "2",
                    "--python-exit-code", "1", "--python", ROOT / "engine/export.py", "--", lesson_path])
    assert exported.returncode == 0, exported.stdout + exported.stderr
    if not check:
        return ""
    checked = run([sys.executable, ROOT / "engine/check.py", lesson_path])
    assert checked.returncode == 0 and "geometry OK" in checked.stdout, checked.stdout + checked.stderr
    return checked.stdout


def probe(args, lesson_path, evidence_path, package):
    model = lesson_path.parent / "output" / lesson_path.stem / "model.blend"
    probed = run([args.blender, "-b", model, "--python-exit-code", "1",
                  "--python", ROOT / package / "vessel_probe.py", "--", evidence_path])
    assert probed.returncode == 0 and evidence_path.exists(), probed.stdout + probed.stderr
    return run([sys.executable, ROOT / package / "vessel_evidence.py", evidence_path])


def assert_fill_summary(accepted):
    assert accepted["closed"] and accepted["genus"] == 0 and accepted["euler"] == 2
    assert accepted["self_intersections"] == 0
    assert 0.005 <= accepted["inner_floor_z"] <= 0.04
    assert -0.005 <= accepted["underside_z"] <= 0.005
    assert accepted["cavity_depth"] > 1.80
    assert 0.70 <= accepted["cavity_volume_m3"] <= 1.05
    assert 0.010 <= accepted["min_wall_thickness_m"] <= 0.030
    assert 0.010 <= accepted["min_wall_thickness_sampled_m"] <= 0.030
    assert accepted["min_wall_thickness_m"] <= accepted["min_wall_thickness_sampled_m"]
    assert accepted["control_rings"] >= 12
    assert len(accepted["control_profile"]) == 8
    assert accepted["stem_waist_ratio"] <= 0.20
    assert 0.40 <= accepted["foot_flat_radius_15mm"] <= 0.50
    assert accepted["foot_flat_radius_2mm"] <= 0.06
    assert accepted["foot_height_sag_mm"] <= 15
    assert 1.82 <= accepted["overall_m"]["height"] <= 1.91
    assert 0.56 <= accepted["overall_m"]["max_radius"] <= 0.61


def assert_cavity_summary(accepted):
    assert accepted["schema"] == 2
    assert accepted["closed"] and accepted["connected_components"] == 1
    assert accepted["orientation_consistent"] and accepted["genus"] == 0 and accepted["euler"] == 2
    assert accepted["self_intersections"] == 0
    assert 1.02 <= accepted["inner_floor_z"] <= 1.06
    assert accepted["underside_z"] <= 0.005
    assert accepted["cavity_depth"] > 0.80
    assert 0.35 <= accepted["cavity_volume_m3"] <= 0.80
    assert accepted["cavity_boundary_loops"] == 1 and accepted["cavity_cap_faces"] == 1
    assert accepted["cavity_crosscheck_rel_diff"] <= 0.02
    assert 0.008 <= accepted["wall_true_min_m"] <= 0.025
    assert accepted["wall_true_min_m"] <= accepted["wall_face_center_nearest_m"]
    assert 0.012 <= accepted["wall_face_center_nearest_m"] <= 0.04
    assert 0.012 <= accepted["wall_normal_ray_min_m"] <= 0.04
    assert accepted["control_loops"] >= 15 and accepted["control_loop_order_is_path"] is True
    assert len(accepted["control_profile"]) == 10
    assert accepted["stem_waist_ratio"] <= 0.20
    assert 0.35 <= accepted["foot_flat_radius_15mm"] <= 0.46
    assert accepted["foot_flat_radius_2mm"] <= 0.06
    assert accepted["foot_flat_radius_5mm"] <= 0.20


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--blender", default=blender_command(),
                     help=f"defaults to {BLENDER_ENV} or the standard install")
    args = cli.parse_args()
    with TemporaryDirectory(prefix="goblet-intent-") as root:
        root = Path(root)

        # 1. Formal 35-step FILL lesson: chapter expects and evaluated thin shell pass.
        formal = json.loads((ROOT / "courses/goblet/goblet.json").read_text(encoding="utf-8"))
        assert sum(len(c["steps"]) for c in formal["chapters"]) == 35
        fixed = root / "fill" / "goblet.json"
        fixed.parent.mkdir()
        fixed.write_text(json.dumps(formal, ensure_ascii=False), encoding="utf-8")
        out = export_lesson(args, fixed)
        assert "35 steps; 207 pause points; geometry OK" in out, out
        summary = probe(args, fixed, fixed.parent / "probe.json", "courses/goblet")
        assert summary.returncode == 0, summary.stderr
        accepted = json.loads(summary.stdout)
        assert_fill_summary(accepted)
        print("fill-formal", "accepted", json.dumps(accepted, ensure_ascii=False))

        # 1b. Negative: a 3 mm exact wall in the probe JSON must be rejected.
        thin = json.loads((fixed.parent / "probe.json").read_text(encoding="utf-8"))
        thin["wall"]["true_min"]["distance"] = 0.003
        thin_path = fixed.parent / "thin-probe.json"
        thin_path.write_text(json.dumps(thin, ensure_ascii=False), encoding="utf-8")
        checked = run([sys.executable, ROOT / "courses/goblet/vessel_evidence.py", thin_path])
        assert checked.returncode != 0 and "exact minimum wall" in checked.stderr, checked.stdout + checked.stderr
        print("fill-thin-wall", "rejected")

        # 2. Negative: remove FILL from the same lesson. The bottom ring stays open;
        #    the evaluated tube is no longer a closed container with a sealed floor.
        no_fill = copy.deepcopy(formal)
        steps = no_fill["chapters"][3]["steps"]
        before = len(steps)
        no_fill["chapters"][3]["steps"] = [s for s in steps if s["cmd"] != "FILL"]
        assert len(no_fill["chapters"][3]["steps"]) == before - 1
        no_fill_path = root / "no_fill" / "goblet.json"
        no_fill_path.parent.mkdir()
        no_fill_path.write_text(json.dumps(no_fill, ensure_ascii=False), encoding="utf-8")
        export_lesson(args, no_fill_path, check=False)
        rejected = probe(args, no_fill_path, no_fill_path.parent / "probe.json", "courses/goblet")
        assert rejected.returncode != 0 and any(
            word in rejected.stderr for word in ("closed", "genus", "floor", "boundary", "ray")), \
            rejected.stdout + rejected.stderr
        print("fill-without-FILL", "rejected")

        # 3. Retained 44-step cavity baseline still passes its full vessel evidence.
        cavity = json.loads((ROOT / "courses/goblet_cavity/goblet_cavity.json").read_text(encoding="utf-8"))
        assert sum(len(c["steps"]) for c in cavity["chapters"]) == 44
        baseline = root / "cavity" / "goblet_cavity.json"
        baseline.parent.mkdir()
        baseline.write_text(json.dumps(cavity, ensure_ascii=False), encoding="utf-8")
        out = export_lesson(args, baseline)
        assert "44 steps; 228 pause points; geometry OK" in out, out
        summary = probe(args, baseline, baseline.parent / "probe.json", "courses/goblet_cavity")
        assert summary.returncode == 0, summary.stderr
        accepted_cavity = json.loads(summary.stdout)
        assert_cavity_summary(accepted_cavity)
        print("cavity-baseline", "accepted", json.dumps(accepted_cavity, ensure_ascii=False))

        # 4. Negative: cavity baseline without its cup-cavity chapter (closed solid cap).
        solid = copy.deepcopy(cavity)
        assert solid["chapters"][3]["title"] == "挖出杯腔"
        del solid["chapters"][3]
        solid_path = root / "solid" / "goblet_cavity.json"
        solid_path.parent.mkdir()
        solid_path.write_text(json.dumps(solid, ensure_ascii=False), encoding="utf-8")
        export_lesson(args, solid_path, check=False)
        rejected = probe(args, solid_path, solid_path.parent / "probe.json", "courses/goblet_cavity")
        assert rejected.returncode != 0 and "cavity" in rejected.stderr, rejected.stdout + rejected.stderr
        print("solid-without-cavity", "rejected")

        # 5. Negative retained 28-step open-tube draft.
        tube = root / "tube" / "goblet_cavity.json"
        tube.parent.mkdir()
        tube.write_text((ROOT / "courses/goblet_cavity/fixtures/open_tube.json").read_text(encoding="utf-8"),
                        encoding="utf-8")
        export_lesson(args, tube, check=False)
        rejected = probe(args, tube, tube.parent / "probe.json", "courses/goblet_cavity")
        assert rejected.returncode != 0 and ("genus" in rejected.stderr or "closed" in rejected.stderr), \
            rejected.stdout + rejected.stderr
        print("open-tube-draft", "rejected")


if __name__ == "__main__":
    main()
