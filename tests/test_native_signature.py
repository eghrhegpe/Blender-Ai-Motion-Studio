# test-suite: unit order=21
"""Unit coverage for tolerant replay signatures (no Blender subprocess needed).

Blender's `bmesh.ops.subdivide_edges(use_grid_fill=True)` can jitter float32 coordinates
by one ULP between runs (different process memory layout). When such a value lands on a
decimal rounding boundary, the old `round(x, 5)` signature flipped bins and failed
`('skirt same-version', 59)` intermittently. These tests pin the tolerant matcher that
replaced exact rounded equality.
"""
from collections import Counter
from pathlib import Path
import sys
import tempfile
import unittest
import json

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tests import test_native_replay as nr

# Real values captured from two exports of `courses/skirt/skirt.json` (snapshot 58):
# the y coordinate sits on the -0.068755 rounding tie.
FLIP_A = (-0.19612309336662292, -0.06875499337911606, -0.24846120178699493)
FLIP_B = (-0.19612309336662292, -0.06875500082969666, -0.24846120178699493)


def topology(verts):
    points = [nr.point(v) for v in verts]
    edges = [tuple(sorted((points[0], points[1])))]
    faces = [tuple(sorted(points))]
    selections = (Counter([points[0]]), Counter(), Counter())
    return "VERT", Counter(points), Counter(edges), Counter(faces), selections


class TolerantSignatureTests(unittest.TestCase):
    def test_success_with_incomplete_marker_is_not_valid_replay_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            marker = root / ".incomplete"
            nr.assert_complete(root)
            marker.touch()
            with self.assertRaisesRegex(AssertionError, "incomplete"):
                nr.assert_complete(root)

    def test_rounding_boundary_flip_matches(self):
        self.assertTrue(nr.same(Counter([nr.point(FLIP_A)]), Counter([nr.point(FLIP_B)])))

    def test_nested_topology_and_mesh_steps_tolerate_ulp_drift(self):
        a = topology([FLIP_A, (0.0, 0.0, 0.0), (1.0, 0.0, 0.0)])
        b = topology([FLIP_B, (0.0, 0.0, 0.0), (1.0, 0.0, 0.0)])
        self.assertTrue(nr.same(a, b))
        nr.assert_match(([a],), ([b],), "skirt same-version")

        materials = Counter({0: 3})
        steps_a = [[("Skirt", (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (1.0, 1.0, 1.0), "Skirt_Main")]]
        self.assertTrue(nr.same(steps_a, steps_a))
        self.assertTrue(nr.same((a, materials), (b, materials)))

    def test_real_geometry_drift_still_fails(self):
        moved = list(FLIP_A)
        moved[1] += 1e-4
        a = topology([FLIP_A, (0.0, 0.0, 0.0), (1.0, 0.0, 0.0)])
        b = topology([tuple(moved), (0.0, 0.0, 0.0), (1.0, 0.0, 0.0)])
        self.assertFalse(nr.same(a, b))
        with self.assertRaises(AssertionError) as caught:
            nr.assert_match(([a],), ([b],), "skirt same-version")
        self.assertEqual(caught.exception.args[0], ("skirt same-version", 1))

    def test_multiplicity_and_materials_remain_exact(self):
        one = Counter([nr.point(FLIP_A)])
        two = Counter([nr.point(FLIP_B), nr.point(FLIP_B)])
        self.assertFalse(nr.same(one, two))
        self.assertFalse(nr.same(Counter({0: 2}), Counter({0: 1})))
        self.assertTrue(nr.same(Counter({0: 2}), Counter({0: 2})))

    def test_mixed_size_faces_and_reassignment_after_exact_match(self):
        tol = nr.TOLERANCE
        points = lambda x: (x * tol, 0.0, 0.0)
        # The common point cannot be paired with itself in a complete solution.
        a, b = Counter(map(points, (0, .75))), Counter(map(points, (.75, 1.5)))
        self.assertTrue(nr.same(a, b))
        face_a = [((0., 0., 0.), (1., 0., 0.), (0., 1., 0.)),
                  ((2., 0., 0.), (3., 0., 0.), (3., 1., 0.), (2., 1., 0.))]
        def shifted(amount):
            return [tuple((x, y, z + amount) for x, y, z in face) for face in face_a]
        self.assertTrue(nr.same(Counter(face_a), Counter(shifted(.5 * tol))))
        self.assertFalse(nr.same(Counter(face_a), Counter(shifted(2 * tol))))
        self.assertFalse(nr.same(Counter(face_a), Counter([face_a[0], face_a[0]])))

    def test_large_face_uses_bounded_vertex_matching(self):
        from unittest.mock import patch

        n = 24
        old = nr._close
        checks = 0

        def counted(a, b):
            nonlocal checks
            checks += 1
            self.assertLess(checks, n * n, "large face falling back to permutation search")
            return old(a, b)

        left = tuple((float(j), 0., 0.) for j in range(n))
        right = tuple(reversed(left))
        with patch.object(nr, "_close", counted):
            self.assertTrue(nr._facet_close(left, right))
            bad = right[:-1] + ((0., nr.TOLERANCE * 2, 0.),)
            self.assertFalse(nr._facet_close(left, bad))

    def test_facet_vertex_order_may_swap_with_jitter(self):
        p1, p2 = nr.point(FLIP_A), nr.point((0.1, 0.2, 0.3))
        q1, q2 = nr.point(FLIP_B), nr.point((0.1, 0.2, 0.3))
        self.assertTrue(nr.same(Counter([(p1, p2)]), Counter([(q2, q1)])))
        self.assertFalse(nr.same(Counter([(p1, p2)]), Counter([(q1, nr.point((0.1, 0.3, 0.3)))])))

class NativeContractTests(unittest.TestCase):
    def test_tolerance_is_calibrated_from_repeated_runs_not_export_rounding(self):
        # Observed max repeated-run jitter: 3.332e-8 m over 10,848 matched
        # coordinates (cup: 0, skirt: p99 3.332e-8).  Keep a wide safety margin
        # while staying well below the old 5e-6 export-rounding workaround.
        observed_max = 3.332000937312528e-08
        self.assertGreaterEqual(nr.TOLERANCE, observed_max * 10)
        self.assertLessEqual(nr.TOLERANCE, 1e-6)
        self.assertTrue(nr.same(Counter([nr.point((0.0, 0.0, 0.0))]),
                                Counter([nr.point((0.0, 0.0, 4 * observed_max))])))

    def test_discrete_topology_is_exact_and_only_coordinates_tolerate_jitter(self):
        import copy
        base = {
            "mode": "FACE", "target": [0.0, 0.0, 1.0],
            "v": [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]],
            "e": [[0, 1], [1, 2], [2, 0]], "f": [[0, 1, 2]],
            "sel": [[0], [], [0]],
        }
        a = nr.topology_record(base)
        self.assertIsInstance(a, dict)
        self.assertIn("discrete", a)
        self.assertIn("continuous", a)
        # 1e-8 coordinate/target jitter is inside the calibrated tolerance.
        jittered = copy.deepcopy(base)
        jittered["v"][1][2] = 1e-8
        jittered["target"] = [0.0, 0.0, 1.0 + 2e-8]
        self.assertTrue(nr.same(a, nr.topology_record(jittered)))
        # Selection multiplicity is discrete: a second selected vertex cannot ride on tolerance.
        selected = copy.deepcopy(base); selected["sel"] = [[0, 1], [], []]
        self.assertFalse(nr.same(a, nr.topology_record(selected)))
        # Edge/face connectivity and counts are exact even when vertices match.
        broken = copy.deepcopy(base); broken["e"] = [[0, 1], [1, 2]]
        self.assertFalse(nr.same(a, nr.topology_record(broken)))
        reordered = copy.deepcopy(base); reordered["f"] = [[0, 1, 2, 0]]
        self.assertFalse(nr.same(a, nr.topology_record(reordered)))
        # Drift above the calibrated tolerance still fails.
        drifted = copy.deepcopy(base); drifted["v"][1][2] = 2 * nr.TOLERANCE
        self.assertFalse(nr.same(a, nr.topology_record(drifted)))
        # Modifier stacks compare exactly (order and types).
        left = {"discrete": ["SUBSURF", "SOLIDIFY"], "continuous": ()}
        right = {"discrete": ["SOLIDIFY", "SUBSURF"], "continuous": ()}
        self.assertFalse(nr.same(left, right))
        self.assertTrue(nr.same(left, {"discrete": ["SUBSURF", "SOLIDIFY"], "continuous": ()}))

    def test_signature_compares_modifier_stacks_exactly(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "mesh.json").write_text(json.dumps([{}, []]), encoding="utf-8")
            (root / "wire.json").write_text(json.dumps({}), encoding="utf-8")
            (root / "topology.json").write_text(json.dumps([]), encoding="utf-8")
            (root / "stacks.json").write_text(json.dumps([[["灯罩", ["SUBSURF", "SOLIDIFY", "BEVEL"]]]]),
                                              encoding="utf-8")
            left = nr.signature(root)
            self.assertEqual(len(left), 3)
            right = nr.signature(root)
            self.assertTrue(nr.same(left, right))
            (root / "stacks.json").write_text(json.dumps([[["灯罩", ["SOLIDIFY", "SUBSURF", "BEVEL"]]]]),
                                              encoding="utf-8")
            self.assertFalse(nr.same(left, nr.signature(root)))


if __name__ == "__main__":
    unittest.main()