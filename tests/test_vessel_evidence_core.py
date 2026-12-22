# test-suite: unit order=45
"""Pure-Python tests for shared vessel evidence rules (no Blender)."""
import unittest

from engine import vessel_evidence_core as vec


def profile(interior_r=0.1402):
    # Matches the formal goblet semantic anchors plus interior control loops.
    semantic = [(0, 0.02, 0.55), (2, 0.13, 0.3701), (3, 0.26, 0.0951),
                (4, 0.41, 0.0851), (5, 0.68, 0.1152), (7, 1.06, 0.4004),
                (9, 1.28, 0.5893), (12, 1.86, 0.5214)]
    loops = [
        {"id": 0, "order_index": 0, "z": 0.02, "r_mean": 0.55},
        {"id": 1, "order_index": 1, "z": 0.07, "r_mean": 0.5197},
        {"id": 2, "order_index": 2, "z": 0.13, "r_mean": 0.3701},
        {"id": 3, "order_index": 3, "z": 0.26, "r_mean": 0.0951},
        {"id": 4, "order_index": 4, "z": 0.41, "r_mean": 0.0851},
        {"id": 5, "order_index": 5, "z": 0.68, "r_mean": 0.1152},
        {"id": 6, "order_index": 6, "z": 0.76, "r_mean": interior_r},
        {"id": 7, "order_index": 7, "z": 1.06, "r_mean": 0.4004},
        {"id": 8, "order_index": 8, "z": 1.18, "r_mean": 0.5206},
        {"id": 9, "order_index": 9, "z": 1.28, "r_mean": 0.5893},
        {"id": 10, "order_index": 10, "z": 1.48, "r_mean": 0.5604},
        {"id": 11, "order_index": 11, "z": 1.78, "r_mean": 0.5032},
        {"id": 12, "order_index": 12, "z": 1.86, "r_mean": 0.5214},
    ]
    return loops, semantic


class VesselEvidenceCoreTests(unittest.TestCase):
    def test_pchip_interpolates_points_monotonically(self):
        xs = [0.0, 1.0, 2.0, 3.0]
        ys = [0.0, 0.0, 1.0, 1.0]
        slopes = vec._pchip_slopes(xs, ys)
        self.assertEqual(len(slopes), 4)
        self.assertTrue(all(s >= 0 for s in slopes))
        self.assertAlmostEqual(vec._pchip_eval(xs, ys, slopes, 0.5), 0.0, places=6)
        self.assertAlmostEqual(vec._pchip_eval(xs, ys, slopes, 2.5), 1.0, places=6)
        self.assertTrue(0.0 < vec._pchip_eval(xs, ys, slopes, 1.5) < 1.0)

    def test_profile_corridor_accepts_baseline_and_rejects_inner_kink(self):
        loops, semantic = profile()
        corridor = {"rel_tol": 0.15}
        self.assertEqual(vec.profile_corridor_problems(loops, semantic, corridor), [])
        kinked, _ = profile(interior_r=0.1152)
        problems = vec.profile_corridor_problems(kinked, semantic, corridor)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("z=0.760", problems[0])
        self.assertIn("profile corridor", problems[0])

    def test_profile_corridor_rejects_out_of_order_anchors(self):
        loops, semantic = profile()
        reversed_z = [(0, 0.02, 0.55), (2, 0.01, 0.37)]
        problems = vec.profile_corridor_problems(loops, reversed_z, {"rel_tol": 0.15})
        self.assertEqual(len(problems), 1)
        self.assertIn("increasing z", problems[0])


if __name__ == "__main__":
    unittest.main()


class ProfileCorridorBoundaryTests(unittest.TestCase):
    def test_non_monotone_profile_and_different_density_pass(self):
        from tests.test_vessel_evidence_core import profile
        loops, semantic = profile()
        # Existing goblet profile is non-monotone near the rim (dip then flare).
        self.assertEqual(vec.profile_corridor_problems(loops, semantic, {"rel_tol": 0.15}), [])
        # Sparse vs dense: drop or duplicate interior rings on the same anchors.
        sparse = [q for q in loops if q["order_index"] in {0, 2, 3, 4, 5, 7, 9, 12, 1, 6}]
        dense = list(loops) + [dict(loops[6], id=99, order_index=6.5, z=0.80, r_mean=0.1700),
                               dict(loops[10], id=98, order_index=10.5, z=1.70, r_mean=0.5120)]
        self.assertEqual(vec.profile_corridor_problems(sparse, semantic, {"rel_tol": 0.15}), [])
        self.assertEqual(vec.profile_corridor_problems(dense, semantic, {"rel_tol": 0.15}), [])

    def test_less_than_two_anchors_is_noop(self):
        loops, semantic = profile()
        self.assertEqual(vec.profile_corridor_problems(loops, semantic[:1], {"rel_tol": 0.15}), [])

    def test_non_finite_inputs_and_invalid_tolerances_are_rejected(self):
        loops, semantic = profile()
        nan_loops = [dict(q) for q in loops]
        nan_loops[6]["r_mean"] = float("nan")
        probs = vec.profile_corridor_problems(nan_loops, semantic, {"rel_tol": 0.15})
        self.assertEqual(len(probs), 1)
        self.assertIn("non-finite control loop", probs[0])
        bad_anchor = list(semantic)
        bad_anchor[2] = (2, float("inf"), 0.37)
        self.assertIn("non-finite semantic anchor",
                      vec.profile_corridor_problems(loops, bad_anchor, {"rel_tol": 0.15})[0])
        self.assertIn("invalid profile corridor tolerance",
                      vec.profile_corridor_problems(loops, semantic, {"rel_tol": 0})[0])
        self.assertIn("invalid profile corridor tolerance",
                      vec.profile_corridor_problems(loops, semantic, {"rel_tol": float("nan")})[0])
        self.assertIn("min_radius_m",
                      vec.profile_corridor_problems(loops, semantic, {"rel_tol": 0.15, "min_radius_m": -1})[0])
