# test-suite: unit order=42
"""Tests for the ecosystem dependency audit and geometry independent-judge bench."""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
import sys
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import dependency_cooperation_audit as dep_audit  # noqa: E402


class DependencyCooperationAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = dep_audit.scan(ROOT)

    def test_scanner_classifies_local_and_external_imports(self):
        report = self.report
        self.assertGreaterEqual(report["python"]["python_files"], 500)
        self.assertEqual(report["python"]["parse_failures"], [])
        names = {row["module"] for row in report["external_dependencies"]}
        self.assertIn("numpy", names)
        self.assertIn("bpy", names)
        for local in ("body_sdf", "course_common", "geometry_math", "anny"):
            if local == "anny":
                continue
            self.assertNotIn(local, names)
        rows = {row["module"]: row for row in report["external_dependencies"]}
        self.assertGreaterEqual(rows["numpy"]["files"], 100)
        self.assertIn("engine", rows["numpy"]["areas"])
        self.assertEqual(rows["bpy"]["declared_groups"], [])
        self.assertTrue(rows["bpy"]["blender_bundled"])
        self.assertIn("runtime", rows["PIL"]["declared_groups"])
        self.assertIn("dev", rows["playwright"]["declared_groups"])
        self.assertIn("body-sdf", rows["trimesh"]["declared_groups"])

    def test_geometry_math_importers_resolve_package_imports(self):
        report = self.report
        importers = report["python"]["geometry_math_importers"]
        self.assertIn("engine/geometry_math.py", {r["path"] for r in report["watched"]["geometry_kernel"]})
        self.assertIn("engine/vessel_geometry.py", importers)
        self.assertIn("engine/geometry_intent.py", importers)
        self.assertGreaterEqual(len(importers), 10)

    def test_engine_js_has_no_npm_or_cdn_dependency(self):
        report = self.report
        js = report["javascript"]
        self.assertFalse(js["package_json"])
        self.assertFalse(js["node_modules"])
        self.assertEqual(js["third_party_specifiers"], [])
        self.assertEqual(js["urls"], [])
        self.assertEqual(dep_audit.checks(report), [])

    def test_exit_register_covers_watched_modules_and_four_questions(self):
        data, errors = dep_audit.load_exit_register(ROOT)
        self.assertEqual(errors, [])
        ids = {m["id"] for m in data["modules"]}
        self.assertEqual(ids, set(dep_audit.WATCHED))
        for module in data["modules"]:
            for field in dep_audit.EXIT_FIELDS:
                self.assertTrue(module.get(field), f"{module['id']} missing {field}")

    def test_cli_json_shape(self):
        report = self.report
        for key in ("schema", "python", "external_dependencies", "javascript", "watched"):
            self.assertIn(key, report)
        self.assertIn("gl_calls", report["watched"]["browser_viewer"][0])


@unittest.skipUnless(importlib.util.find_spec("trimesh") and importlib.util.find_spec("scipy"),
                     "needs optional trimesh + scipy oracle dependencies")
class GeometryJudgeBenchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tools import geometry_judge_bench as bench
        cls.bench = bench
        cls.out = bench.run(n_pairs=6, seed=7, skip_meshlab=True)

    def test_point_triangle_matches_trimesh(self):
        self.assertEqual(self.out["point_triangle"]["mismatches_over_1e-9"], [])
        self.assertLessEqual(self.out["point_triangle"]["max_distance_error"], 1e-9)

    def test_random_triangle_distance_and_intersection_match_oracle(self):
        rp = self.out["random_pairs"]
        self.assertEqual(rp["distance_mismatches"], [])
        self.assertEqual(rp["boolean_mismatches"], [])
        self.assertLessEqual(rp["max_distance_error"], 1e-6)

    def test_crafted_controls(self):
        by_name = {item["name"]: item for item in self.out["crafted"]}
        self.assertTrue(by_name["cross_edge_face"]["gm_intersects"])
        self.assertAlmostEqual(by_name["cross_edge_face"]["oracle_distance"], 0.0, places=9)
        self.assertEqual(by_name["coplanar_overlap"]["gm_kind"], "coplanar_overlap")
        self.assertTrue(by_name["coplanar_overlap"]["gm_intersects"])
        self.assertFalse(by_name["near_miss_1e-5"]["gm_intersects"])
        self.assertAlmostEqual(by_name["near_miss_1e-5"]["gm_distance"], 1e-5, places=9)
        for item in self.out["crafted"]:
            self.assertLessEqual(item["distance_error"], 1e-7, item["name"])

    def test_bvh_patch_matches_oracle(self):
        b = self.out["bvh_patch"]
        self.assertEqual(b["pair_queries"], 64)
        self.assertLessEqual(b["distance_error"], 1e-7)
        self.assertLess(b["candidates"], b["pair_queries"])

    @unittest.skipUnless(importlib.util.find_spec("pymeshlab"), "needs optional pymeshlab judge")
    def test_meshlab_blind_spots_are_explicit(self):
        cases = self.bench.crafted_cases()
        hits, error = self.bench.meshlab_self_intersections(cases)
        self.assertIsNone(error)
        by_name = {case["name"]: hit for case, hit in zip(cases, hits)}
        self.assertTrue(by_name["cross_edge_face"])
        self.assertFalse(by_name["coplanar_overlap"])
        self.assertFalse(by_name["vertex_touch_nonplanar"])


if __name__ == "__main__":
    unittest.main()
