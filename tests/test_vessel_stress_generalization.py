# test-suite: unit geometry order=36
"""R2 generalization tests: asymmetric vessels, extreme cavities, compounds."""
import math
import unittest

from engine import geometry_math as gm
from engine import geometry_structure as gs
from engine import vessel_geometry as vg
from tests.synthetic_vessels import (
    make_stress_vessel, stress_axis, make_cup, cup_axis,
)


def _part(V, F, mode="auto", mouth_dir=(0.0, 0.0, 1.0)):
    return vg.classify_vessel(V, F, mouth_dir=mouth_dir, mode=mode)


def _assert_partition_ok(case, V, F, part, truth):
    info = vg.boundary_loop_info(V, F, sorted(part["inner"]))
    case.assertIsNone(part.get("reason"), truth and case._testMethodName)
    case.assertEqual(info["loop_count"], 1)
    case.assertTrue(info["all_closed"])
    case.assertTrue(vg._partition_ok(V, F, part))


def _assert_exact_truth(case, kind, truth_tol=None):
    V, F, truth = make_stress_vessel(kind)
    part = _part(V, F, "auto")
    _assert_partition_ok(case, V, F, part, truth)
    case.assertEqual(part["inner"], truth["inner"], kind + ": inner")
    case.assertEqual(part["rim"], truth["rim"], kind + ": rim")
    case.assertEqual(part["outer"], truth["outer"], kind + ": outer")
    dot = gm._dot(part["axis"], stress_axis(kind))
    case.assertGreater(dot, 0.9995, f"{kind}: axis dot {dot}")
    return V, F, truth, part


class AsymmetricVesselTests(unittest.TestCase):
    def test_handled_cup_exact_and_handle_is_outer(self):
        V, F, truth, part = _assert_exact_truth(self, "handled_cup")
        self.assertFalse(part["rim"] & truth["outer"])

    def test_tilted_handled_cup_recovers_base_axis_not_pca(self):
        V, F, truth = make_stress_vessel("tilted_handled")
        # PCA of the full vertex cloud is pulled sideways by the handle.
        self.assertLess(gm._dot(vg.principal_axis(V), stress_axis("tilted_handled")), 0.95)
        part = _part(V, F, "auto")
        _assert_partition_ok(self, V, F, part, truth)
        self.assertEqual(part["inner"], truth["inner"])
        self.assertEqual(part["rim"], truth["rim"])
        self.assertEqual(part["outer"], truth["outer"])
        self.assertGreater(gm._dot(part["axis"], stress_axis("tilted_handled")), 0.9995)

    def test_teapot_and_spout_vase_exact_with_taller_protrusions(self):
        for kind in ("teapot", "spout_vase"):
            with self.subTest(kind=kind):
                _assert_exact_truth(self, kind)

    def test_big_handle_shallow_bowl_axis_and_tilt(self):
        for kind in ("big_handle_bowl", "tilted_big_handle_bowl"):
            with self.subTest(kind=kind):
                _assert_exact_truth(self, kind)

    def test_candidate_axis_rejects_handle_pca_bias(self):
        for kind in ("tilted_handled", "teapot", "tilted_big_handle_bowl",
                     "spout_vase", "rolled_wavy_tilted"):
            V, F, _truth = make_stress_vessel(kind)
            cands = vg.candidate_vessel_axes(V, F, mouth_dir=(0.0, 0.0, 1.0))
            best = max(gm._dot(a, stress_axis(kind)) for a in cands)
            self.assertGreater(best, 0.9995, kind)

    def test_wall_thickness_survives_handle_and_spout(self):
        for kind in ("handled_cup", "teapot"):
            V, F, _truth, part = _assert_exact_truth(self, kind)
            wall = vg.wall_metrics(V, F, sorted(part["inner"]), sorted(part["outer"]))
            self.assertGreater(wall["true_min"]["distance"], 0.05, kind)
            self.assertLess(wall["true_min"]["distance"], 0.07, kind)


class ExtremeCavityTests(unittest.TestCase):
    def test_exact_partition_for_deep_narrow_and_constricted(self):
        for kind in ("flask", "narrow_flask", "deep", "deep_narrow_tilt"):
            with self.subTest(kind=kind):
                _assert_exact_truth(self, kind)

    def test_tilted_constricted_and_rolled_deep_use_fallback(self):
        for kind in ("flask_tilt", "narrow_flask_tilt", "deep_tilt",
                     "occluded_rolled_tilt"):
            with self.subTest(kind=kind):
                V, F, truth = make_stress_vessel(kind)
                part = _part(V, F, "auto")
                _assert_partition_ok(self, V, F, part, truth)
                self.assertEqual(part.get("fallback_from"), "band")
                self.assertEqual(part["inner"], truth["inner"])
                self.assertEqual(part["rim"], truth["rim"])
                self.assertEqual(part["outer"], truth["outer"])
                self.assertGreater(gm._dot(part["axis"], stress_axis(kind)), 0.9995)

    def test_visibility_direct_recovers_constricted_cavities(self):
        for kind in ("flask_tilt", "narrow_flask_tilt", "deep_narrow_tilt",
                     "occluded_rolled_tilt"):
            with self.subTest(kind=kind):
                V, F, truth = make_stress_vessel(kind)
                part = _part(V, F, "visibility", mouth_dir=stress_axis(kind))
                self.assertIsNone(part.get("reason"))
                self.assertEqual(part["inner"], truth["inner"])
                self.assertEqual(part["rim"], truth["rim"])
                self.assertEqual(part["outer"], truth["outer"])

    def test_partition_ok_rejects_off_axis_leak_loop(self):
        # The pre-fix world-z band on a tilted handled bowl stops at a small
        # off-axis loop (spout/handle side) instead of the mouth loop.
        V, F, _truth = make_stress_vessel("tilted_big_handle_bowl")
        band = _part(V, F, "band")
        self.assertFalse(vg._partition_ok(V, F, band))

    def test_extreme_cavity_cap_volume_closed(self):
        for kind in ("narrow_flask_tilt", "occluded_rolled_tilt"):
            V, F, truth = make_stress_vessel(kind)
            part = _part(V, F, "auto")
            res = gs.cap_and_measure(V, [list(F[i]) for i in sorted(part["inner"])],
                                     expected_loops=1, min_loop_edges=32,
                                     force_positive=True)
            self.assertTrue(res["post_cap"]["closed"] if "post_cap" in res else
                            gs.surface_topology(len(V), res["faces"])["closed"])
            lo, hi = (0.15, 0.40) if kind == "narrow_flask_tilt" else (0.50, 0.90)
            self.assertGreater(res["volume_m3"], lo)
            self.assertLess(res["volume_m3"], hi)


class CompoundGeometryTests(unittest.TestCase):
    def test_oval_tilted_exact(self):
        _assert_exact_truth(self, "oval_tilted")

    def test_rolled_wavy_tilted_inner_exact_and_outer_safe(self):
        for kind in ("rolled_wavy_tilted", "compound_extreme", "wave_roll_handle"):
            with self.subTest(kind=kind):
                V, F, truth = make_stress_vessel(kind)
                part = _part(V, F, "auto")
                _assert_partition_ok(self, V, F, part, truth)
                self.assertEqual(part["inner"], truth["inner"])
                # Any face classified rim must really belong to the lip band.
                self.assertTrue(part["rim"] <= truth["rim"], kind)
                self.assertGreaterEqual(len(part["rim"]) / len(truth["rim"]), 0.75, kind)
                # True outer (including handle/spout) is never pulled into inner/rim.
                self.assertTrue(truth["outer"] <= part["outer"], kind)
                self.assertFalse(part["rim"] & truth["outer"], kind)
                self.assertGreater(gm._dot(part["axis"], stress_axis(kind)), 0.9995)

    def test_compound_has_no_inner_outer_edge_contact(self):
        for kind in ("oval_tilted", "rolled_wavy_tilted", "compound_extreme",
                     "wave_roll_handle"):
            V, F, _truth = make_stress_vessel(kind)
            part = _part(V, F, "auto")
            inner_edges = set()
            for fi in part["inner"]:
                f = F[fi]
                for k in range(len(f)):
                    a, b = f[k], f[(k + 1) % len(f)]
                    inner_edges.add((a, b) if a < b else (b, a))
            for fi in part["outer"]:
                f = F[fi]
                for k in range(len(f)):
                    a, b = f[k], f[(k + 1) % len(f)]
                    self.assertNotIn((a, b) if a < b else (b, a), inner_edges, kind)

    def test_legacy_cups_regression_counts_unchanged(self):
        for kind, counts in (("straight", (96, 48, 96)),
                             ("tilted", (96, 48, 96)),
                             ("rolled", (96, 96, 240)),
                             ("wavy", (96, 48, 96))):
            V, F = make_cup(kind)
            part = _part(V, F, "auto")
            got = (len(part["inner"]), len(part["rim"]), len(part["outer"]))
            self.assertEqual(got, counts, kind)
            self.assertGreater(gm._dot(part["axis"], cup_axis(kind)), 0.9995)


if __name__ == "__main__":
    unittest.main()
