# test-suite: unit geometry order=49
"""R10: R-line (VRoid 99-bone) knee baseline and the shared self-intersection predicate."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "docs" / "media" / "evidence" / "body-gt"
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evidence_index import body_gt_path  # noqa: E402

WB = ROOT / "workbench" / "body-gt"
sys.path[:0] = [str(WB)]


class TriIntersectTest(unittest.TestCase):
    """The predicate every probe shares must catch folds and reject non-folds."""

    def setUp(self):
        import tri_intersect
        self.ti = tri_intersect
        self.tris = np.array([[0, 1, 2], [3, 4, 5]])
        self.a = np.array([[-1.0, -1, 0], [1, -1, 0], [0, 1, 0]])

    def test_crossing_sheet_is_detected(self):
        b = np.array([[0.0, -0.5, -1], [0, -0.5, 1], [0, 0.5, 1]])
        self.assertEqual(self.ti.count(np.vstack([self.a, b]), self.tris), 1)
        # order of the two triangles must not matter (the old voxel test was directional)
        self.assertEqual(self.ti.count(np.vstack([b, self.a]), self.tris), 1)

    def test_separated_and_touching_are_not_folds(self):
        b = np.array([[0.0, -0.5, -1], [0, -0.5, 1], [0, 0.5, 1]])
        self.assertEqual(self.ti.count(np.vstack([self.a, b + np.array([0, 0, 3.0])]), self.tris), 0)
        self.assertEqual(self.ti.count(np.vstack([self.a, b + np.array([0, 0, 1.0])]), self.tris), 0)

    def test_shared_vertex_is_never_counted(self):
        v = np.array([[0.0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]])
        tris = np.array([[0, 1, 2], [0, 2, 3], [0, 1, 3], [1, 2, 3]])
        self.assertEqual(self.ti.count(v, tris), 0)

    def test_probes_delegate_to_the_same_implementation(self):
        """e5 and e3 must not keep private copies (drift risk)."""
        for rel in ("e5_independent_sock.py", "e3_foot_quality.py"):
            text = (WB / rel).read_text(encoding="utf-8")
            self.assertIn("tri_intersect", text, rel)
            body = text.split("def self_intersections", 1)[1][:400]
            self.assertIn("tri_intersect", body, rel)


class R10KneeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = json.loads(body_gt_path("" + str("r10_knee_report.json")).read_text(encoding="utf-8"))
        cls.p = cls.r["poses"]

    def test_hinge_and_pose_reset(self):
        self.assertEqual(self.r["schema"], "r10-knee-baseline/v1")
        axis = np.array(self.r["hinge"]["axis"])
        self.assertGreater(abs(float(axis @ np.array([1.0, 0, 0]))), 0.999)
        self.assertEqual(self.r["hinge"]["flex_sign"], 1.0)
        self.assertLess(self.r["pose_reset"]["max_bone_drift_mm"], 0.01)
        sig = self.r["sign_test"]["+1"]
        self.assertGreater(sig["posterior_m"], 0.0)   # ankle goes backwards
        self.assertGreater(sig["dz_m"], 0.0)          # and up -> anatomical flexion

    def test_identity_at_zero(self):
        z = self.p["0"]
        self.assertEqual(z["s1_max"], 1.0)
        self.assertEqual(z["s2_min"], 1.0)
        self.assertEqual(z["knee_band_self_intersections"], 0)

    def test_stretch_grows_with_flexion(self):
        vals = [self.p[a]["s1_max"] for a in ("0", "30", "60", "90", "120")]
        self.assertEqual(vals, sorted(vals))
        self.assertGreater(self.p["120"]["s1_max"], 1.5)

    def test_fold_appears_only_at_deep_flexion(self):
        for a in ("0", "30", "60"):
            self.assertEqual(self.p[a]["knee_band_self_intersections"], 0, a)
        self.assertGreater(self.p["90"]["knee_band_self_intersections"], 10)
        self.assertGreater(self.p["120"]["knee_band_self_intersections"], 10)

    def test_sixty_degrees_is_the_worst_collapse(self):
        # documented non-monotonicity: the crease concentrates at 60 deg, then spreads
        self.assertLess(self.p["60"]["s2_p05"], self.p["120"]["s2_p05"])
        self.assertGreater(self.p["60"]["s2_lt03"], self.p["120"]["s2_lt03"])

    def test_less_stretched_than_anny_but_still_folding(self):
        anny = json.loads(body_gt_path("" + str("e8_target_eval_report.json")).read_text(encoding="utf-8"))["variants"]["base"]
        self.assertLess(self.p["120"]["s1_max"], anny["120"]["s1_max"])
        self.assertGreater(self.p["90"]["knee_band_self_intersections"], 0)

    def test_evidence_files(self):
        for name in ("r10_knee_panel.jpg", "r10_vs_anny.png"):
            path = body_gt_path(name)
            self.assertTrue(path.exists(), name)
            self.assertGreater(path.stat().st_size, 50_000, name)
        self.assertGreater(body_gt_path("" + str("r10_knee_report.json")).stat().st_size, 1000)


if __name__ == "__main__":
    unittest.main()
