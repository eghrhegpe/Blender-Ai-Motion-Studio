# test-suite: manual
# Maintained by the dedicated Body SDF CPU workflow.
"""Unit gates for the SDF leg experiment: primitives, smooth union, silhouette metrics."""
import os
import sys
import unittest
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from body_sdf import metrics  # noqa: E402
from body_sdf.sdf import (LegSDF, PRIOR, PARAM_NAMES, sd_ellipsoid,  # noqa: E402
                          sd_round_cone, sd_sphere, smin)


class TestPrimitives(unittest.TestCase):
    def test_sphere_sign_and_radius(self):
        c = torch.tensor([[0.0, 0.0, 0.0]])
        self.assertAlmostEqual(sd_sphere(torch.tensor([[0.0, 0.0, 0.0]]), c, 0.5).item(), -0.5, places=5)
        self.assertAlmostEqual(sd_sphere(torch.tensor([[2.0, 0.0, 0.0]]), c, 0.5).item(), 1.5, places=5)

    def test_round_cone_matches_sphere_at_caps(self):
        a = torch.tensor([0.0, 0.0, 0.0])
        b = torch.tensor([1.0, 0.0, 0.0])
        p_mid = torch.tensor([[0.5, 2.0, 0.0]])
        # uniform radius => capsule: distance to segment minus r
        d = sd_round_cone(p_mid, a, b, 0.1, 0.1).item()
        self.assertAlmostEqual(d, np.hypot(0.0, 2.0) - 0.1, places=4)
        d0 = sd_round_cone(torch.tensor([[0.0, 0.0, 0.0]]), a, b, 0.1, 0.2).item()
        self.assertAlmostEqual(d0, -0.1, places=4)

    def test_ellipsoid_zero_on_surface(self):
        c = torch.tensor([0.0, 0.0, 0.0])
        r = torch.tensor([0.3, 0.2, 0.1])
        d = sd_ellipsoid(torch.tensor([[0.3, 0.0, 0.0], [0.0, 0.0, 0.0]]), c, r)
        self.assertAlmostEqual(d[0].item(), 0.0, places=4)
        self.assertLess(d[1].item(), 0.0)

    def test_smin_is_smooth_and_below_min(self):
        a = torch.tensor([0.5, 1.0])
        b = torch.tensor([0.5, 0.0])
        self.assertLess(smin(a, b, 0.5)[0].item(), 0.5)  # overlapping surfaces pull inward
        self.assertTrue(torch.all(smin(a, b, 0.5) <= torch.minimum(a, b) + 1e-6))
        self.assertTrue(torch.allclose(smin(a, b, 0.0), torch.minimum(a, b)))

    def test_leg_sdf_prior_inside_and_axis(self):
        m = LegSDF().clamp_()
        p = torch.tensor([PRIOR["hip_x"], PRIOR["hip_y"], PRIOR["hip_z"]])
        self.assertLess(m.sdf(p[None]).item(), 0.0)
        self.assertGreater(m.sdf(torch.tensor([[0.8, 0.0, -0.5]])).item(), 0.0)
        self.assertEqual(len(m.vector()), len(PARAM_NAMES))

    def test_leg_sdf_is_differentiable_in_params(self):
        vec = torch.tensor([PRIOR[k] for k in PARAM_NAMES], requires_grad=True)
        model = LegSDF({k: vec[i] for i, k in enumerate(PARAM_NAMES)})
        out = model.sdf(torch.tensor([[PRIOR["hip_x"], PRIOR["hip_y"], PRIOR["hip_z"]]]))
        out.sum().backward()
        self.assertTrue(torch.isfinite(vec.grad).all())
        self.assertGreater(float(vec.grad.abs().sum()), 0.0)


class TestMetrics(unittest.TestCase):
    @staticmethod
    def _box(x0, x1, y0, y1, z0, z1):
        import trimesh
        m = trimesh.creation.box(extents=[x1 - x0, y1 - y0, z1 - z0])
        v = np.asarray(m.vertices) + np.array([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2])
        return v, np.asarray(m.faces)

    def test_iou_identity_and_disjoint(self):
        v, f = self._box(0.0, 0.2, 0.0, 0.1, 0.0, 0.4)
        b = (-0.05, 0.3, -0.05, 0.5)
        m = metrics.silhouette_mask(v, f, "front", b, 0.002)
        self.assertEqual(metrics.iou(m, m), 1.0)
        v2, f2 = self._box(1.0, 1.2, 0.0, 0.1, 0.0, 0.4)
        self.assertEqual(metrics.iou(m, metrics.silhouette_mask(v2, f2, "front", b, 0.002)), 0.0)

    def test_silhouette_extent_matches_box(self):
        v, f = self._box(0.0, 0.2, 0.0, 0.1, 0.0, 0.4)
        b = (-0.05, 0.3, -0.05, 0.5)
        m = metrics.silhouette_mask(v, f, "front", b, 0.002)
        prof = metrics.section_profile(m, b, 0.002, [0.2])
        w, c = prof[0.2]
        self.assertAlmostEqual(w, 0.2, delta=0.004)
        self.assertAlmostEqual(c, 0.1, delta=0.004)

    def test_chamfer_identity_zero_and_offset_positive(self):
        v, f = self._box(0.0, 0.2, 0.0, 0.1, 0.0, 0.4)
        same = metrics.chamfer(v, f, v, f, n=20000)
        self.assertLess(same["chamfer_mean_mm"], 4.0)  # sampling noise floor only
        v2 = v + np.array([0.01, 0.0, 0.0])
        shifted = metrics.chamfer(v, f, v2, f, n=4000)
        self.assertGreater(shifted["chamfer_mean_mm"], 5.0)
        self.assertLess(shifted["chamfer_mean_mm"], 15.0)


if __name__ == "__main__":
    unittest.main()