"""A missing locator is only defensible when the source geometry proves it."""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from arachne_director_verify import _enclosed_step, _verify_enclosure


class EnclosedChapterTest(unittest.TestCase):
    def setUp(self):
        self.cut = dict(policy='n19-reading-corner-v1', start=587, end=653,
                        ranges=[[587, 641], [643, 653]], enclosed=dict(step=642, container=640))
        self.frame = dict(step=642, screenAnchor=None, hudFit=dict(displayAnchor=None),
                          hud=dict(popups=[dict(kind='dimensions', anchor=None, rect=[1052, 180, 1248, 347],
                                                compact=dict(titleLines=['咖啡液面', '杯内遮挡', '尺寸']))]))
        self.camera = dict(eye=[2, 1, 1])
        vertices = np.array([[0., 0., 0.], [1., 0., 0.], [0., 1., 0.], [0., 0., 1.]])
        shell = vertices[[[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]]]
        inside = [[[.1, .1, .1], [.2, .1, .1], [.1, .2, .1]]]
        self.tri = np.concatenate((shell, inside))
        self.steps = np.array([640, 640, 640, 640, 642])
        self.opaque = np.ones(5, dtype=bool)

    def verify(self):
        return _verify_enclosure((self.tri, self.steps, self.opaque, None), self.cut, self.camera, self.frame)

    def rug(self):
        from copy import deepcopy
        from arachne_director_plan import RUG_VIEW
        self.cut = deepcopy(RUG_VIEW)
        self.frame['step'] = 746
        self.frame['hud']['popups'][0]['compact']['titleLines'] = ['地毯内纹', '底布齐平', '尺寸']
        # Unit cube with outward oriented triangles and a small top-flush box.
        corners = np.array([[x, y, z] for x in (0., 1.) for y in (0., 1.) for z in (0., 1.)])
        quads = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1],
                 [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]]
        faces = [t for a, b, c, d in quads for t in ([a, b, c], [a, c, d])]
        stripe = corners * [.5, .1, .2] + [.25, .9, .4]
        self.tri = np.concatenate((corners[faces], stripe[faces]))
        self.steps = np.repeat([743, 746], 12)
        self.opaque = np.ones(24, dtype=bool)

    def test_registered_top_contact_keeps_the_dimension_but_no_locator(self):
        self.rug()
        self.assertEqual(self.verify(), dict(step=746, container=743, vertices=8, contact='flush',
                                             kernelMarginMeters=0, touchingVertices=4))
        self.frame['screenAnchor'] = [.25, .75]
        with self.assertRaisesRegex(ValueError, 'visible locator'):
            self.verify()

    def test_top_contact_cannot_hide_wrong_geometry_or_card(self):
        for offset in [.001, -.001]:
            self.rug()
            self.tri[12:, :, 1] += offset
            with self.subTest(offset=offset), self.assertRaisesRegex(ValueError, 'flush contact'):
                self.verify()
        self.rug()
        self.tri = self.tri[:, :, [1, 2, 0]]
        with self.assertRaisesRegex(ValueError, 'flush contact'):
            self.verify()
        self.rug()
        self.opaque[0] = False
        with self.assertRaisesRegex(ValueError, 'transparent'):
            self.verify()
        self.rug()
        self.frame['hud']['popups'][0]['compact']['titleLines'][1] = '内藏'
        with self.assertRaisesRegex(ValueError, 'hidden target'):
            self.verify()
        self.rug()
        self.cut['enclosedParts'][0]['step'] = 747
        with self.assertRaisesRegex(ValueError, 'unregistered'):
            self.verify()
        self.rug()
        self.camera['eye'] = [.5, .5, .5]
        with self.assertRaisesRegex(ValueError, 'camera inside'):
            self.verify()

    def checkout(self, step, name):
        from copy import deepcopy
        from arachne_director_plan import CHECKOUT_VIEW
        self.cut = deepcopy(CHECKOUT_VIEW)
        self.steps[:4] = 658
        self.frame['step'] = self.steps[-1] = step
        self.frame['hud']['popups'][0]['compact']['titleLines'] = [name, '台面内藏', '尺寸']

    def test_checkout_edges_must_be_strictly_inside_and_named_individually(self):
        for step, name in ((659, '黄铜前缘'), (660, '黄铜侧缘')):
            self.checkout(step, name)
            self.assertEqual(self.verify(), dict(step=step, container=658, vertices=3, contact='interior',
                                                 kernelMarginMeters=.1, touchingVertices=0))
        self.checkout(660, '黄铜前缘')
        with self.assertRaisesRegex(ValueError, 'hidden target'):
            self.verify()
        self.checkout(659, '黄铜前缘')
        self.cut['enclosedParts'][0]['contact'] = 'flush'
        with self.assertRaisesRegex(ValueError, 'unregistered'):
            self.verify()

    def test_clock_case_floating_cards_require_both_identity_and_clearance(self):
        from copy import deepcopy
        from arachne_director_plan import CLOCK_CASE_VIEW
        self.cut = deepcopy(CLOCK_CASE_VIEW)
        self.steps[:4] = 962
        card = self.frame['hud']['popups'][0]
        del card['compact']
        card.update(mode='floating-card', rect=[24, 616, 374, 666])
        for step, side in ((964, '左'), (966, '右')):
            self.frame['step'] = self.steps[-1] = step
            card['enclosedTitle'] = f'新增{side}黄铜冠托 · 圆顶内藏 · 程序化操作'
            self.assertEqual(self.verify(), dict(step=step, container=962, vertices=3, contact='interior',
                                                 kernelMarginMeters=.1, touchingVertices=0))
        card['enclosedTitle'] = card['enclosedTitle'].replace('右', '左')
        with self.assertRaisesRegex(ValueError, 'hidden target'):
            self.verify()
        card['enclosedTitle'] = card['enclosedTitle'].replace('左', '右')
        self.tri[-1, 0, 0] = 0.
        with self.assertRaisesRegex(ValueError, 'strictly inside'):
            self.verify()
        self.cut['enclosedParts'][1]['container'] = 961
        with self.assertRaisesRegex(ValueError, 'unregistered'):
            self.verify()

    def test_checkout_rejects_surface_contact_and_unresolved_clearance(self):
        self.checkout(659, '黄铜前缘')
        for clearance in (0., 1e-7, -.01):
            self.tri[-1, 0, 0] = clearance
            with self.subTest(clearance=clearance), self.assertRaisesRegex(ValueError, 'strictly inside'):
                self.verify()

    def test_inside_opaque_outward_tetrahedron(self):
        self.assertEqual(self.verify(), dict(step=642, container=640, vertices=3, minClearanceMeters=.1))

    def test_only_proven_registered_step_is_eligible(self):
        self.assertIsNone(_enclosed_step(None))
        self.assertIsNone(_enclosed_step(dict(policy='n19-trial-table-v1')))
        for drift in [dict(policy='n19-window-rail-v1'), dict(start=588), dict(ranges=[[587, 653]]),
                      dict(enclosed=dict(step=643, container=640)), dict(enclosed=dict(step=642, container=641))]:
            with self.subTest(drift=drift), self.assertRaisesRegex(ValueError, 'unregistered'):
                _enclosed_step({**self.cut, **drift})

    def test_opaque_watertight_outward_shell_required(self):
        self.opaque[1] = False
        with self.assertRaisesRegex(ValueError, 'transparent'):
            self.verify()
        self.opaque[1] = True
        self.steps[1] = 641
        with self.assertRaisesRegex(ValueError, 'open'):
            self.verify()
        self.steps[1] = 640
        self.tri[1] = self.tri[1, ::-1]
        with self.assertRaisesRegex(ValueError, 'misoriented'):
            self.verify()
        self.tri[1] = self.tri[1, ::-1]
        self.tri[:4] = self.tri[:4, ::-1]
        with self.assertRaisesRegex(ValueError, 'outward convex'):
            self.verify()

    def test_intersecting_missing_and_exposed_targets_rejected(self):
        for coordinate in [0., .0000001, -.1, 1.]:
            self.tri[-1, 0, 0] = coordinate
            with self.subTest(coordinate=coordinate), self.assertRaisesRegex(ValueError, 'strictly inside'):
                self.verify()
        self.steps[-1] = 641
        with self.assertRaisesRegex(ValueError, 'missing'):
            self.verify()

    def test_camera_cannot_be_inside_or_on_surface(self):
        for eye in [[.1, .1, .1], [0., .1, .1]]:
            self.camera['eye'] = eye
            with self.subTest(eye=eye), self.assertRaisesRegex(ValueError, 'camera inside'):
                self.verify()

    def test_no_false_locator_or_unidentified_dimension_card(self):
        for drift in [dict(step=641), dict(screenAnchor=[.5, .5]), dict(hudFit=dict(displayAnchor=[640, 360]))]:
            with self.subTest(drift=drift), self.assertRaisesRegex(ValueError, 'visible locator'):
                _verify_enclosure(None, self.cut, self.camera, {**self.frame, **drift})
        original = self.frame['hud']['popups'][0]
        for drift in [dict(anchor=[1, 2]), dict(rect=None), dict(compact=dict(titleLines=['尺寸']))]:
            self.frame['hud']['popups'] = [{**original, **drift}]
            with self.subTest(drift=drift), self.assertRaisesRegex(ValueError, 'hidden target'):
                self.verify()


if __name__ == '__main__':
    unittest.main()
