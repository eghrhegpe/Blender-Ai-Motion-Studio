"""Convergence gate: converged course tooling must stay a thin launcher.

Three duplicated clusters were collapsed onto one implementation:

* ``tools/audit_blend.py`` is the only Blender audit algorithm; every
  ``courses/tshirt-*/tools/audit_blend.py`` is a thin ``runpy`` launcher.
* ``tools/render_evidence.py`` is the only T-shirt evidence renderer; the
  ``courses/tshirt-{b,b2,c}/tools/render_evidence.py`` entries launch it.
* ``engine/vessel_probe.py`` owns vessel measurement and evidence assembly;
  the goblet course probes only declare a PROFILE dict.

The checks are static so they run in the Blender-free fast gate.
"""
import ast
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _tree(path):
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def _top_level_defs(path):
    return [n.name for n in _tree(path).body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]


def _assigned(path, name):
    for node in _tree(path).body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return ast.literal_eval(node.value)
    return None


def _launcher_target(path):
    source = path.read_text(encoding="utf-8")
    match = re.search(r'parents\[3\] / "tools" / "([A-Za-z0-9_]+\.py)"', source)
    return (match.group(1), "runpy.run_path(str(_TOOL), run_name=\"__main__\")" in source) if match else (None, False)


class ToolConvergenceTest(unittest.TestCase):
    def test_audit_launchers_are_thin(self):
        entries = sorted((ROOT / "courses").glob("tshirt-*/tools/audit_blend.py"))
        self.assertEqual([p.parent.parent.name for p in entries],
                         ["tshirt-b", "tshirt-b2", "tshirt-c", "tshirt-d"])
        for path in entries:
            self.assertEqual(_top_level_defs(path), [], f"{path} re-implements the audit")
            target, launches = _launcher_target(path)
            self.assertEqual(target, "audit_blend.py", path)
            self.assertTrue(launches, f"{path} does not launch the shared tool")
            self.assertNotIn("bpy", path.read_text(encoding="utf-8"))

    def test_shared_audit_keeps_both_thickness_bands(self):
        source = (ROOT / "tools/audit_blend.py").read_text(encoding="utf-8")
        self.assertIn("def thickness", source)
        self.assertIn("within_2_6mm", source)
        self.assertIn("within_1_3mm", source)

    def test_render_evidence_launchers_are_thin(self):
        entries = sorted((ROOT / "courses").glob("tshirt-*/tools/render_evidence.py"))
        self.assertEqual([p.parent.parent.name for p in entries],
                         ["tshirt-b", "tshirt-b2", "tshirt-c"])
        for path in entries:
            self.assertEqual(_top_level_defs(path), [], f"{path} re-implements rendering")
            target, launches = _launcher_target(path)
            self.assertEqual(target, "render_evidence.py", path)
            self.assertTrue(launches, f"{path} does not launch the shared renderer")
        shared = (ROOT / "tools/render_evidence.py").read_text(encoding="utf-8")
        self.assertIn("BLENDER_WORKBENCH", shared)
        self.assertIn("def setup_cam", shared)

    def test_vessel_probe_entries_only_declare_profiles(self):
        expected = {
            "goblet": {"object": "高脚花器", "control_rings": "z_levels", "radial_scan": False},
            "goblet_cavity": {"object": "高脚花器", "control_rings": "loops_compat", "radial_scan": True},
        }
        for course, profile in expected.items():
            path = ROOT / "courses" / course / "vessel_probe.py"
            self.assertEqual(_top_level_defs(path), [], f"{path} still owns measurement code")
            self.assertEqual(_assigned(path, "PROFILE"), profile, path)
            source = path.read_text(encoding="utf-8")
            self.assertIn("from engine.vessel_probe import", source)
            self.assertNotIn("BVHTree", source)
            self.assertNotIn("classify_vessel", source)

    def test_shared_vessel_harness_has_no_course_profile(self):
        path = ROOT / "engine/vessel_probe.py"
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
        names = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
        self.assertTrue({"evaluated_object", "control_loops", "build_evidence", "main"} <= names)
        self.assertNotIn("高脚花器", source)
        imports = [alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names]
        imports += [node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)]
        self.assertFalse([m for m in imports if m.split(".")[0] == "courses"], imports)
        self.assertIn("from engine import vessel_geometry as vg", source)


if __name__ == "__main__":
    unittest.main()