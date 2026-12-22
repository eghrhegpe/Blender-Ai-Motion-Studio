# test-suite: unit order=80
"""Unit checks for the fifth-round Semantic Detail Inset counterfactual helpers."""
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import semantic_inset_counterfactual as cf  # noqa: E402


class SemanticInsetCounterfactualTests(unittest.TestCase):
    def test_window_point_visibility_square_circle_and_whole(self):
        xs = np.array([10.0, 50.0, 90.0])
        ys = np.array([10.0, 50.0, 90.0])
        square = {"kind": "square", "x": 0.0, "y": 0.0, "side": 60.0}
        self.assertEqual(cf._point_visible(xs, ys, square).tolist(), [True, True, False])
        circle = {"kind": "circle", "cx": 10.0, "cy": 10.0, "r": 32.0}
        self.assertEqual(cf._point_visible(xs, ys, circle).tolist(), [True, False, False])
        whole = {"kind": "whole"}
        self.assertEqual(cf._point_visible(xs, ys, whole).tolist(), [True, True, True])

    def test_window_metrics_counts_points_and_partial_edges(self):
        sel_xy = (np.array([10.0, 30.0]), np.array([10.0, 10.0]))
        ring_xy = (np.array([50.0]), np.array([20.0]))
        segments = [((10.0, 10.0), (30.0, 10.0)), ((10.0, 10.0), (200.0, 10.0))]
        window = {"kind": "square", "x": 0.0, "y": 0.0, "side": 100.0}
        metrics = cf._window_metrics(sel_xy, ring_xy, segments, window)
        self.assertEqual(metrics["selected_visible"], 2)
        self.assertEqual(metrics["ring_visible"], 1)
        self.assertEqual(metrics["adjacency_visible"], 3)
        self.assertEqual(metrics["adjacency_visible_ratio"], 1.0)
        # First edge fully visible; second has 5 of 11 samples inside x<=100.
        self.assertAlmostEqual(metrics["incident_edge_visible_ratio"], (1.0 + 5.0 / 11.0) / 2.0, places=4)

    def test_high_mag_crop_centres_on_single_point_and_clamps_to_master(self):
        crop = cf._high_mag_crop((333.2, 650.8, 0.0, 0.0), (323.7, 631.5, 65.1, 19.3))
        self.assertEqual(crop, [309.2, 626.8, 48.0])
        self.assertEqual(cf._high_mag_crop((2.0, 2.0, 0.0, 0.0), None), [0.0, 0.0, 48.0])
        self.assertEqual(cf._high_mag_crop((959.0, 809.0, 0.0, 0.0), None), [912.0, 762.0, 48.0])

    def test_case_trigger_guard_fails_closed(self):
        case = cf.CASES[1]
        cf._trigger_guard(None, {"triggered": True, "recommended_action": "replace_builtin_detail"}, case)
        with self.assertRaises(RuntimeError):
            cf._trigger_guard(None, {"triggered": False, "recommended_action": "replace_builtin_detail"}, case)
        with self.assertRaises(RuntimeError):
            cf._trigger_guard(None, {"triggered": True, "recommended_action": "add_inset"}, case)

    def test_cases_stay_inside_the_three_verification_courses(self):
        self.assertEqual([c["course"] for c in cf.CASES], ["goblet", "tshirt-d", "skirt"])
        self.assertEqual([c["step"] for c in cf.CASES], [12, 29, 73])
        self.assertEqual({c["category"] for c in cf.CASES}, {"新增细节", "替换标注", "连续拓扑"})


if __name__ == "__main__":
    unittest.main()