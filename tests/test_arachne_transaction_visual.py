# test-suite: unit
"""Presentation data regressions: exact visual timing, no invented anchors/keys."""
import sys
from pathlib import Path
import unittest
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import arachne_transaction_visual as v


class TransactionVisualTests(unittest.TestCase):
    def setUp(self):
        self.alpha = np.zeros((120, 160), dtype=np.uint8)
        self.alpha[20:110, 20:140] = 255
        self.front = [[40, 40, 1], [60, 95, 1], [105, 45, 1]]
        self.back = [[40, 40, 0], [60, 95, 0], [105, 45, 0]]

    def anchor(self, triangles, owners, opacity, target):
        return v.visible_anchor(np.array(triangles, dtype=float), np.array(owners),
                                np.array(opacity), np.array([True]*len(owners)),
                                set(target), self.alpha)

    def test_visible_target_only(self):
        self.assertIsNotNone(self.anchor([self.front], [0], [True], [0]))
        self.assertIsNone(self.anchor([self.front], [0], [True], [1]))

    def test_opaque_occlusion_and_ties_fail_closed(self):
        self.assertIsNone(self.anchor([self.back, self.front], [0,1], [True,True], [0]))
        self.assertIsNone(self.anchor([self.front, self.front], [0,1], [True,True], [0]))
        self.assertIsNotNone(self.anchor([self.back, self.front], [0,1], [True,True], [1]))

    def test_transparent_or_missing_alpha_fail_closed(self):
        self.assertIsNone(self.anchor([self.front], [0], [False], [0]))
        self.alpha[:] = 0
        self.assertIsNone(self.anchor([self.front], [0], [True], [0]))

    def test_camera_axes_foreshortened(self):
        camera={"projection":"orthographic","eye":[0,0,4],"target":[0,0,0],"up":[0,1,0],"orthoHeight":2}
        proj,right,up=v.projection(camera,160,120)
        np.testing.assert_allclose(proj([[0,0,0],[1,1,0]]),[[80,60,0],[140,0,0]])
        np.testing.assert_allclose(right,[1,0,0]);np.testing.assert_allclose(up,[0,1,0])
        with self.assertRaises(ValueError): v.projection({**camera,"projection":"perspective"},160,120)

    def test_semantics_real_parameters_never_keycaps(self):
        state={"operation":{"type":"loft","sections":[[0],[1]],"segments":32,"cap":True}}
        s=v.semantic({"name":"截面放样 · 鞋垫"},state)
        self.assertEqual(s["keys"],[])
        self.assertEqual(s["cue"],"2 截面 · 32 分段 · 封盖")
        self.assertIn("GUI 未核验",s["status"])

    def test_duplicate_source_distinct_from_target(self):
        state={"operation":{"type":"duplicateObjects","nodes":[1]},"visibleDifference":{"added":[2]},
               "geometry":{"nodes":[{"node":1},{"node":2}]}}
        self.assertEqual(v.target_nodes(state),({2},{1}))
        state["visibleDifference"]["added"]=[3]
        with self.assertRaises(ValueError):v.target_nodes(state)


if __name__=="__main__":
    unittest.main()
