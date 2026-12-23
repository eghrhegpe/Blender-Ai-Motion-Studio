# test-suite: blender order=27
"""True Blender integration for chapter relations: only-relations chapters,
evaluated transforms, ARRAY geometry and the preserved folding-stand failure."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from toolchain import blender_command  # noqa: E402

BLENDER = blender_command()


def step(cmd, **extra):
    return {"cmd": cmd, "title": cmd, **extra}


def run_course(root, name, course):
    folder = Path(root) / name
    folder.mkdir()
    source = folder / f"{name}.json"
    source.write_text(json.dumps(course, ensure_ascii=False, indent=2), encoding="utf8")
    exported = subprocess.run(
        [BLENDER, "-b", "--factory-startup", "-t", "2", "--python-exit-code", "1",
         "--python", str(ROOT / "engine/export.py"), "--", str(source)],
        cwd=ROOT, capture_output=True, text=True, encoding="utf8", errors="replace", timeout=120)
    if exported.returncode:
        raise AssertionError(f"export failed for {name}:\n{exported.stdout}\n{exported.stderr}")
    checked = subprocess.run(
        [sys.executable, str(ROOT / "engine/check.py"), str(source)],
        cwd=ROOT, capture_output=True, text=True, encoding="utf8", errors="replace", timeout=120)
    return checked


class AssemblyRuntimeTests(unittest.TestCase):
    def test_relations_only_chapter_runs_and_enforces_16mm_contact(self):
        def course(hinge_z):
            return {"title": "关系", "chapters": [{
                "title": "装配",
                "steps": [
                    step("ADD", object="Base"), step("S X 0.18"), step("S Y 0.27"),
                    step("S Z 0.018"), step("G Z 0.018"),
                    step("ADD", object="Hinge"), step("S X 0.17"), step("S Y 0.008"),
                    step("S Z 0.008"), step("G Z " + hinge_z),
                ],
                "relations": [{"objects": ["Hinge", "Base"], "type": "contact", "tol": 0.001}],
            }]}
        with tempfile.TemporaryDirectory(prefix="assembly-runtime-") as root:
            ok = run_course(root, "contact_ok", course("0.044"))
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            bad = run_course(root, "contact_bad", course("0.06"))
            output = bad.stdout + bad.stderr
            self.assertNotEqual(bad.returncode, 0, output)
            self.assertIn("Chapter 1 relations", output)
            self.assertIn("16.00 mm", output)

    def test_rotation_and_nonuniform_scale_use_world_evaluated_geometry(self):
        course = {"title": "旋转缩放", "chapters": [{
            "title": "装配",
            "steps": [
                step("ADD", object="Bar"), step("S X 0.1"), step("S Y 0.01"),
                step("S Z 0.01"), step("R Z 90"),
                step("ADD", object="Pin"), step("S 0.01"), step("G Y 0.11"),
            ],
            "relations": [{"objects": ["Bar", "Pin"], "type": "contact", "tol": 0.001}],
        }]}
        with tempfile.TemporaryDirectory(prefix="assembly-transform-") as root:
            result = run_course(root, "rotated", course)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_array_evaluated_copies_participate_in_relation_measurement(self):
        course = {"title": "阵列评估", "chapters": [{
            "title": "装配",
            "steps": [
                step("ADD", object="Blade"), step("S X 0.08"), step("S Y 0.01"),
                step("S Z 0.01"), step("G X 0.12"), step("ARRAY RADIAL Z 6 60"),
                step("ADD", object="Pin"), step("S 0.005"),
                step("G X 0.06"), step("G Y 0.10392304845"), step("G Z 0.015"),
            ],
            "relations": [{"objects": ["Blade", "Pin"], "type": "contact", "tol": 0.001}],
        }]}
        with tempfile.TemporaryDirectory(prefix="assembly-array-") as root:
            result = run_course(root, "arrayed", course)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_preserved_before_spiral_and_fan_models_fail_at_40_and_80mm(self):
        cases = [
            ("spiral-stair", ["中柱", "台阶"], "40.00 mm"),
            ("fan-radial-array", ["轮毂", "扇叶"], "80.00 mm"),
            ("fan-shared-edit", ["轮毂", "扇叶"], "80.00 mm"),
        ]
        with tempfile.TemporaryDirectory(prefix="assembly-before-") as root:
            for cid, pair, needle in cases:
                with self.subTest(course=cid):
                    source = copy.deepcopy(json.loads(
                        (ROOT / "docs/evidence/assembly-repair/before" / f"{cid}.json").read_text(encoding="utf8")))
                    source["chapters"][-1]["relations"] = [
                        {"objects": pair, "type": "contact", "tol": 0.001}]
                    result = run_course(root, cid, source)
                    output = result.stdout + result.stderr
                    self.assertNotEqual(result.returncode, 0, output)
                    self.assertIn(needle, output)
                    self.assertIn("relations", output)

    def test_formal_chair_leg_shifted_down_16mm_is_caught_by_new_gate(self):
        source = copy.deepcopy(json.loads(
            (ROOT / "courses/chair/chair.json").read_text(encoding="utf8")))
        source["chapters"][-1]["steps"] += [
            {"cmd": "PICK 椅腿前排", "title": "负控选中椅腿"},
            {"cmd": "G Z -0.016", "title": "负控下移 16mm"},
        ]
        with tempfile.TemporaryDirectory(prefix="assembly-chair-") as root:
            result = run_course(root, "chair_shift", source)
            output = result.stdout + result.stderr
            self.assertNotEqual(result.returncode, 0, output)
            self.assertIn("Chapter 10 relations", output)
            self.assertIn("16.00 mm", output)

    def test_formal_folding_stand_exposes_16mm_float_when_contact_is_declared(self):
        source = copy.deepcopy(json.loads(
            (ROOT / "docs/evidence/assembly-repair/before/folding-stand.json").read_text(encoding="utf8")))
        source["chapters"][-1]["relations"] = [
            {"objects": ["Hinge", "Base"], "type": "contact", "tol": 0.001}]
        with tempfile.TemporaryDirectory(prefix="assembly-folding-") as root:
            result = run_course(root, "folding", source)
            output = result.stdout + result.stderr
            self.assertNotEqual(result.returncode, 0, output)
            self.assertIn("Chapter 5 relations", output)
            self.assertIn("16.00 mm", output)


if __name__ == "__main__":
    unittest.main(verbosity=2)