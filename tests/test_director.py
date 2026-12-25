# test-suite: unit
"""镜头要跟着真实选区走：底面看得见，整体步骤回得来。

改前一个 `FACE` 选底面，文字写着「单击朝下的底面」，画面却仍从斜上方拍——底
面被物体本身挡住，只在下沿露出一条线。取景应当由这份选区本身推出来：把相机放
到能看见这块面的那一侧，并在这一步不再针对局部之后回到课程视角。

这里只测纯几何与决策：不跑 Blender，不建整门课。
"""
import math
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'engine'))

import director  # noqa: E402


def box(size=0.1, z0=0.0):
    """一个立方体的顶点、面环（外法线朝外）和三角面。"""
    s = size
    verts = np.array([[0, 0, z0], [s, 0, z0], [s, s, z0], [0, s, z0],
                      [0, 0, z0 + s], [s, 0, z0 + s], [s, s, z0 + s], [0, s, z0 + s]], float)
    faces = [[0, 3, 2, 1],      # 底面（法线 -Z）
             [4, 5, 6, 7],      # 顶面（法线 +Z）
             [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]]
    tris = []
    for f in faces:
        tris.append([f[0], f[1], f[2]])
        tris.append([f[0], f[2], f[3]])
    return verts, faces, np.array(tris, dtype=int)


def world(verts, tris):
    return verts[np.asarray(tris, dtype=int)]


class OcclusionTest(unittest.TestCase):
    def test_bottom_face_centre_is_visible_only_from_below(self):
        verts, faces, tris = box()
        centre = verts[faces[0]].mean(axis=0)
        points = np.vstack([centre])
        from_below = np.array([0.05, 0.05, -3.0])
        from_above = np.array([0.05, 0.05, 3.0])
        top = verts[faces[1]].mean(axis=0)
        self.assertAlmostEqual(director.visible(from_below, points, world(verts, tris)), 1.0)
        self.assertAlmostEqual(director.visible(from_above, points, world(verts, tris)), 0.0)
        self.assertAlmostEqual(director.visible(from_above, np.vstack([top]), world(verts, tris)), 1.0)


class ChooseViewTest(unittest.TestCase):
    def test_bottom_face_pulls_the_camera_below_the_object(self):
        verts, faces, tris = box()
        ring = verts[faces[0]]
        normal = director.face_normal(ring)
        points = director.sample_points([ring])
        az, el, why = director.choose_view(normal, points, world(verts, tris),
                                           ring.mean(axis=0), 0.5, [30.0, 22.0])
        self.assertLess(el, 0.0, why)
        # 相机必须落在目标面的外法线一侧，否则看到的是背面。
        self.assertGreater(float(np.dot(normal, director.eye_vector(az, el))), 0.3, why)

    def test_visible_top_face_keeps_the_camera_still(self):
        verts, faces, tris = box()
        ring = verts[faces[1]]
        normal = director.face_normal(ring)
        points = director.sample_points([ring])
        az, el, why = director.choose_view(normal, points, world(verts, tris),
                                           ring.mean(axis=0), 0.5, [30.0, 22.0])
        self.assertEqual(why, 'kept')
        self.assertEqual((az, el), (30.0, 22.0))


class BlendTest(unittest.TestCase):
    def test_turn_length_grows_with_the_angle_and_stays_bounded(self):
        self.assertEqual(director.blend_for(0), 0.38)
        self.assertGreater(director.blend_for(70), director.blend_for(20))
        self.assertLessEqual(director.blend_for(360), 1.4)
        self.assertGreaterEqual(director.blend_for(0), 0.38)


class PlanTest(unittest.TestCase):
    def fixture(self):
        verts, faces, tris = box()
        key = 'obj'
        piece = [verts.tolist(), [], tris.tolist()]
        row = [[key, [0, 0, 0], [0, 0, 0], 1.0, 'obj']]
        snaps = [row] * 5
        return key, piece, row, snaps, verts, faces

    def steps(self):
        return [
            {'op': 'ADD', 'cmd': 'ADD', 'title': 'seed'},
            {'op': 'TAB', 'cmd': 'TAB', 'title': 'edit'},
            {'op': 'FACE', 'cmd': 'FACE', 'title': 'bottom', 'normal': '-Z'},
            {'op': 'ALL', 'cmd': 'ALL', 'title': 'select all'},
            {'op': 'EXIT', 'cmd': 'EXIT', 'title': 'leave'},
        ]

    def topo(self, verts, faces, bottom=True):
        rec = {'f': faces, 'v': verts.tolist(), 'sel': [None, None, [0 if bottom else 1]]}
        return [{}, {}, rec, {'f': faces, 'v': verts.tolist(), 'sel': [None, None, list(range(6))]},
                {'f': faces, 'v': verts.tolist(), 'sel': [None, None, []]}]

    def test_bottom_step_moves_up_and_all_step_restores(self):
        key, piece, row, snaps, verts, faces = self.fixture()
        steps = self.steps()
        moved = director.plan(steps, self.topo(verts, faces), snaps, {key: piece},
                              [30.0, 22.0], 0.5)
        self.assertIn(3, moved, moved)
        self.assertLess(steps[2]['view'][1], 0.0, steps[2])
        self.assertGreater(steps[2]['view_dur'], 0.38)
        self.assertIn(4, moved, moved)
        self.assertEqual(moved[4], 'restore')
        self.assertEqual(steps[3]['view'], [30.0, 22.0])
        self.assertNotIn(5, moved)

    def test_top_face_on_a_global_view_is_left_alone(self):
        key, piece, row, snaps, verts, faces = self.fixture()
        steps = self.steps()
        moved = director.plan(steps, self.topo(verts, faces, bottom=False), snaps, {key: piece},
                              [30.0, 22.0], 0.5)
        self.assertEqual(moved, {}, moved)
        self.assertNotIn('view', steps[2])

    def test_explicit_view_in_the_course_wins(self):
        key, piece, row, snaps, verts, faces = self.fixture()
        steps = self.steps()
        steps[2]['view'] = [90.0, 5.0]
        moved = director.plan(steps, self.topo(verts, faces), snaps, {key: piece},
                              [30.0, 22.0], 0.5)
        self.assertEqual(steps[2]['view'], [90.0, 5.0])
        self.assertNotIn(2, moved)


if __name__ == '__main__':
    unittest.main()