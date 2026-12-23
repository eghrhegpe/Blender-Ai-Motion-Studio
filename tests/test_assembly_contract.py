# test-suite: unit
"""Declarative cross-object relations: surface distance, schema and cache scope."""
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "engine"
sys.path.insert(0, str(ENGINE))
import assembly_contract as ac  # noqa: E402


def box(x0, x1, y0, y1, z0, z1):
    verts = [[x, y, z] for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
    tris = [[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5],
            [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6],
            [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]]
    return verts, tris


def shifted(x, y, z, size=1.0):
    return box(x, x + size, y, y + size, z, z + size)


class AssemblySchemaTests(unittest.TestCase):
    def test_accepts_the_three_surface_relations(self):
        rows = [
            {"objects": ["A", "B"], "type": "contact", "tol": 0.001},
            {"objects": ["A", "B"], "type": "gap", "min": 0.005, "max": 0.035},
            {"objects": ["A", "B"], "type": "clearance", "min": 0.002},
        ]
        ac.validate_relations(rows)

    def test_rejects_malformed_relations(self):
        bad = [
            None, [], {},
            [{"objects": ["A"], "type": "contact", "tol": 0.001}],
            [{"objects": ["A", "A"], "type": "contact", "tol": 0.001}],
            [{"objects": ["A", ""], "type": "contact", "tol": 0.001}],
            [{"objects": ["A", "B"], "type": "overlap", "tol": 0.001}],
            [{"objects": ["A", "B"], "type": "contact"}],
            [{"objects": ["A", "B"], "type": "contact", "tol": 0}],
            [{"objects": ["A", "B"], "type": "contact", "tol": -0.001}],
            [{"objects": ["A", "B"], "type": "contact", "tol": float("nan")}],
            [{"objects": ["A", "B"], "type": "contact", "tol": float("inf")}],
            [{"objects": ["A", "B"], "type": "contact", "tol": True}],
            [{"objects": ["A", "B"], "type": "contact", "tol": 0.001, "max": 0.1}],
            [{"objects": ["A", "B"], "type": "gap", "min": 0.01}],
            [{"objects": ["A", "B"], "type": "gap", "min": -0.001, "max": 0.01}],
            [{"objects": ["A", "B"], "type": "gap", "min": 0.01, "max": 0.01}],
            [{"objects": ["A", "B"], "type": "gap", "min": 0.01, "max": float("inf")}],
            [{"objects": ["A", "B"], "type": "clearance", "min": 0}],
            [{"objects": ["A", "B"], "type": "clearance", "min": 0.002, "tol": 0.001}],
        ]
        for relation in bad:
            with self.subTest(relation=relation):
                with self.assertRaises(ValueError):
                    ac.validate_relations(relation)


class SurfaceDistanceTests(unittest.TestCase):
    def test_face_edge_and_vertex_contact_pass(self):
        meshes = {
            "A": box(0, 1, 0, 1, 0, 1),
            "Face": box(1, 2, 0, 1, 0, 1),
            "Edge": box(1, 2, 0, 1, 1, 2),
            "Vertex": box(1, 2, 1, 2, 1, 2),
        }
        rows = ac.measure_relations([
            {"objects": ["A", "Face"], "type": "contact", "tol": 0.001},
            {"objects": ["A", "Edge"], "type": "contact", "tol": 0.001},
            {"objects": ["A", "Vertex"], "type": "contact", "tol": 0.001},
        ], meshes)
        self.assertEqual([row["ok"] for row in rows], [True, True, True])
        self.assertEqual([row["distance"] for row in rows], [0.0, 0.0, 0.0])

    def test_contact_boundary_passes_and_floating_16mm_fails(self):
        meshes = {
            "A": box(0, 1, 0, 1, 0, 1),
            "Boundary": box(0, 1, 0, 1, 1.001, 2),
            "Floating": box(0, 1, 0, 1, 1.016, 2),
        }
        boundary = ac.measure_relations(
            [{"objects": ["A", "Boundary"], "type": "contact", "tol": 0.001}], meshes)[0]
        self.assertTrue(boundary["ok"])
        self.assertAlmostEqual(boundary["distance"], 0.001, places=9)
        floating = ac.measure_relations(
            [{"objects": ["A", "Floating"], "type": "contact", "tol": 0.001}], meshes)[0]
        self.assertFalse(floating["ok"])
        self.assertAlmostEqual(floating["distance"], 0.016, places=9)
        self.assertIn("16.00 mm", floating["message"])

    def test_gap_range_and_clearance_are_surface_only(self):
        meshes = {
            "A": box(0, 1, 0, 1, 0, 1),
            "Gap10": box(0, 1, 0, 1, 1.010, 2),
            "Gap40": box(0, 1, 0, 1, 1.040, 2),
            "Clear2": box(0, 1, 0, 1, 1.002, 2),
            "Inner": box(0.25, 0.75, 0.25, 0.75, 0.25, 0.75),
        }
        gap = ac.measure_relations([
            {"objects": ["A", "Gap10"], "type": "gap", "min": 0.005, "max": 0.035},
            {"objects": ["A", "Gap40"], "type": "gap", "min": 0.005, "max": 0.035},
        ], meshes)
        self.assertTrue(gap[0]["ok"])
        self.assertFalse(gap[1]["ok"])
        self.assertAlmostEqual(gap[0]["distance"], 0.01, places=9)
        clear = ac.measure_relations([
            {"objects": ["A", "Gap10"], "type": "clearance", "min": 0.01},
            {"objects": ["A", "Clear2"], "type": "clearance", "min": 0.005},
            {"objects": ["A", "Inner"], "type": "clearance", "min": 0.1},
        ], meshes)
        self.assertEqual([row["ok"] for row in clear], [True, False, True])
        # A closed nested solid has positive surface distance; this relation does not
        # claim the solid volume is disjoint or penetration-free.
        self.assertEqual(clear[2]["metric"], "surface_distance")
        self.assertAlmostEqual(clear[2]["distance"], 0.25, places=9)
        self.assertNotIn("penetration", clear[2])

    def test_missing_empty_and_nonfinite_meshes_fail_clearly(self):
        good = box(0, 1, 0, 1, 0, 1)
        bad_meshes = [
            ({"A": good}, ["Ghost"]),
            ({"A": good, "B": ([], [])}, ["B"]),
            ({"A": good, "B": (good[0], [])}, ["B"]),
            ({"A": good, "B": ([[float("nan"), 0, 0]] + good[0][1:], good[1])}, ["B"]),
        ]
        for meshes, pair in bad_meshes:
            with self.subTest(pair=pair):
                with self.assertRaises(ValueError):
                    ac.measure_relations(
                        [{"objects": pair, "type": "contact", "tol": 0.001}], meshes)

    def test_bvh_is_built_once_per_object_and_only_declared_pairs_run(self):
        meshes = {
            "A": box(0, 1, 0, 1, 0, 1),
            "B": box(1, 2, 0, 1, 0, 1),
            "C": box(2, 3, 0, 1, 0, 1),
            "Unused": box(10, 11, 0, 1, 0, 1),
        }
        original = ac.TriangleBVH
        calls = []

        def counting(tris):
            calls.append(len(tris))
            return original(tris)

        ac.TriangleBVH = counting
        try:
            rows = ac.measure_relations([
                {"objects": ["A", "B"], "type": "contact", "tol": 0.001},
                {"objects": ["B", "C"], "type": "contact", "tol": 0.001},
            ], meshes)
        finally:
            ac.TriangleBVH = original
        self.assertEqual(len(calls), 3)
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(row["candidates"] > 0 for row in rows))
        self.assertNotIn("Unused", {name for row in rows for name in row["objects"]})

    def test_evaluated_composite_mesh_is_measured_as_one_object(self):
        # Mimics an ARRAY-evaluated mesh: one object containing two disjoint copies.
        first = box(0.1, 0.3, -0.1, 0.1, -0.01, 0.01)
        second = box(-0.3, -0.1, -0.1, 0.1, -0.01, 0.01)
        verts = first[0] + second[0]
        tris = first[1] + [[a + 8, b + 8, c + 8] for a, b, c in second[1]]
        hub = box(-0.05, 0.05, -0.05, 0.05, -0.03, 0.03)
        rows = ac.measure_relations(
            [{"objects": ["Blades", "Hub"], "type": "gap", "min": 0.04, "max": 0.06}],
            {"Blades": (verts, tris), "Hub": hub})
        self.assertTrue(rows[0]["ok"])
        self.assertAlmostEqual(rows[0]["distance"], 0.05, places=9)


class EnforceTests(unittest.TestCase):
    def test_check_relations_raises_with_chapter_and_relation_context(self):
        meshes = {
            "Hinge": box(0, 0.34, -0.008, 0.008, 0.052, 0.068),
            "Base": box(-0.18, 0.18, -0.27, 0.27, 0, 0.036),
        }
        relation = [{"objects": ["Hinge", "Base"], "type": "contact", "tol": 0.001}]
        with self.assertRaises(ValueError) as ctx:
            ac.check_relations(2, relation, meshes)
        text = str(ctx.exception)
        self.assertIn("Chapter 2 relations", text)
        self.assertIn("Hinge", text)
        self.assertIn("Base", text)
        self.assertIn("16.00 mm", text)

    def test_nonfinite_input_tolerance_is_rejected(self):
        self.assertFalse(ac.validate_number(float("nan")))
        self.assertFalse(ac.validate_number(math.inf))


    def test_native_replay_bundle_includes_assembly_contract(self):
        sys.path.insert(0, str(ROOT / "engine"))
        from native_replay import SOURCES
        self.assertIn("geometry_math.py", SOURCES)
        self.assertIn("assembly_contract.py", SOURCES)


if __name__ == "__main__":
    unittest.main(verbosity=2)