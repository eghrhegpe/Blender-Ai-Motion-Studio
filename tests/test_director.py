# test-suite: unit
"""镜头与鼠标都要跟着真实选区走，并且和渲染器用同一套投影。

改前一个 `FACE` 选底面，文字写着「单击朝下的底面」，画面却仍从斜上方拍——底
面被物体本身挡住，只在下沿露出一条线。取景应当由这份选区本身推出来：把相机放
到能看见这块面的那一侧，并在这一步不再针对局部之后回到课程视角。

这里只测纯几何与决策：不跑 Blender，不建整门课。渲染器是正交投影
（`film.layout()` 用 `origin + zoom * (p·right, -p·up)`），所以遮挡判断也按
平行视线来做，而不是另造一个透视眼点。
"""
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


def flatten(faces):
    return [i for f in faces for i in f]


def world(verts, tris):
    return verts[np.asarray(tris, dtype=int)]


def record(verts, faces, selection, triangulated=False):
    rec = {'v': np.asarray(verts, dtype=float).tolist(), 'f': faces,
           'sel': [None, None, list(selection)]}
    if triangulated:
        rec['triangles'] = flatten(faces)
    return rec


class OcclusionTest(unittest.TestCase):
    def test_bottom_face_is_seen_only_from_below(self):
        verts, faces, tris = box()
        centre = verts[faces[0]].mean(axis=0)
        tris_world = world(verts, tris)
        below = director.eye_vector(0, -60)
        above = director.eye_vector(0, 60)
        self.assertAlmostEqual(director.visible([centre], tris_world, below, 1e-6), 1.0)
        self.assertAlmostEqual(director.visible([centre], tris_world, above, 1e-6), 0.0)
        top = verts[faces[1]].mean(axis=0)
        self.assertAlmostEqual(director.visible([top], tris_world, above, 1e-6), 1.0)

    def test_a_pane_in_front_hides_what_is_behind_it(self):
        verts, faces, tris = box()
        pane = np.array([[[-1, -1, 0.2], [1, -1, 0.2], [1, 1, 0.2]],
                         [[-1, -1, 0.2], [1, 1, 0.2], [-1, 1, 0.2]]], float)
        target = verts[faces[1]].mean(axis=0)
        eye = director.eye_vector(0, 60)
        self.assertAlmostEqual(director.visible([target], world(verts, tris), eye, 1e-6), 1.0)
        self.assertAlmostEqual(director.visible([target], pane, eye, 1e-6), 0.0)


class SamplingTest(unittest.TestCase):
    def test_samples_of_a_concave_face_stay_inside_it(self):
        # L 形凹多边形：把面环合并后向内缩会落到空白处，三角面内采样不会。
        verts = np.array([[0, 0, 0], [2, 0, 0], [2, 1, 0], [1, 1, 0], [1, 2, 0], [0, 2, 0]], float)
        rec = {'v': verts.tolist(), 'f': [[0, 1, 2, 3, 4, 5]]}
        points = director.samples(rec, [0], budget=12)
        self.assertGreaterEqual(len(points), 4)
        poly = verts[:, :2]
        for p in points:
            self.assertTrue(director._inside_polygon(poly, np.asarray(p)[:2]), p)

    def test_disjoint_faces_are_sampled_separately(self):
        verts = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0],
                          [5, 5, 0], [6, 5, 0], [6, 6, 0], [5, 6, 0]], float)
        faces = [[0, 1, 2, 3], [4, 5, 6, 7]]
        rec = record(verts, faces, [0, 1], triangulated=True)
        points = np.array(director.samples(rec, [0, 1], budget=6))
        near = points[points[:, 0] < 2]
        far = points[points[:, 0] > 2]
        self.assertTrue(len(near) and len(far), points)
        self.assertTrue(np.all(near[:, 0] <= 1.0 + 1e-9))
        self.assertTrue(np.all(far[:, 0] >= 5.0 - 1e-9))


class TurnTest(unittest.TestCase):
    def test_azimuth_wrap_is_two_degrees_not_three_hundred_and_fifty_eight(self):
        self.assertAlmostEqual(director.turn_between((179, 0), (-179, 0)), 2.0, places=6)

    def test_turn_is_the_spherical_angle_of_the_eye_directions(self):
        self.assertAlmostEqual(director.turn_between((30, 22), (30, 22)), 0.0, places=9)
        self.assertAlmostEqual(director.turn_between((0, 0), (90, 0)), 90.0, places=6)

    def test_blend_grows_with_the_turn_and_stays_bounded(self):
        self.assertEqual(director.blend_for(0), 0.38)
        self.assertGreater(director.blend_for(70), director.blend_for(20))
        self.assertLessEqual(director.blend_for(360), 1.4)


class ChooseViewTest(unittest.TestCase):
    def test_bottom_face_pulls_the_camera_below_the_object(self):
        verts, faces, tris = box()
        normal = director.face_normal(verts[faces[0]])
        points = director.samples(record(verts, faces, [0]), [0])
        az, el, why = director.choose_view(normal, points, world(verts, tris),
                                          [30.0, 22.0], 1e-6)
        self.assertLess(el, 0.0, why)
        # 相机必须落在目标面的外法线一侧，否则看到的是背面。
        self.assertGreater(float(np.dot(normal, director.eye_vector(az, el))), 0.3, why)

    def test_visible_top_face_keeps_the_camera_still_without_searching(self):
        verts, faces, tris = box()
        normal = director.face_normal(verts[faces[1]])
        points = director.samples(record(verts, faces, [1]), [1])
        calls = []
        original = director.score_view

        def counting(*args, **kwargs):
            calls.append(args[3:5])
            return original(*args, **kwargs)

        director.score_view = counting
        try:
            az, el, why = director.choose_view(normal, points, world(verts, tris),
                                               [30.0, 22.0], 1e-6)
        finally:
            director.score_view = original
        self.assertEqual(why, 'kept')
        self.assertEqual((az, el), (30.0, 22.0))
        self.assertEqual(len(calls), 1, calls)


class PlanTest(unittest.TestCase):
    def fixture(self, selection_face=0):
        verts, faces, tris = box()
        key = 'obj'
        piece = [verts.tolist(), [], tris.tolist()]
        row = [[key, [0, 0, 0], [0, 0, 0], 1.0, 'obj']]
        snaps = [row] * 5
        topo = [{}, {}, record(verts, faces, [selection_face], triangulated=True),
                record(verts, faces, list(range(6)), triangulated=True),
                record(verts, faces, [], triangulated=True)]
        steps = [
            {'op': 'ADD', 'cmd': 'ADD', 'title': 'seed'},
            {'op': 'TAB', 'cmd': 'TAB', 'title': 'edit'},
            {'op': 'FACE', 'cmd': 'FACE', 'title': 'target', 'normal': '-Z'},
            {'op': 'ALL', 'cmd': 'ALL', 'title': 'select all'},
            {'op': 'EXIT', 'cmd': 'EXIT', 'title': 'leave'},
        ]
        return steps, topo, snaps, {key: piece}

    def test_bottom_step_moves_up_and_all_step_restores(self):
        steps, topo, snaps, pieces = self.fixture()
        moved = director.plan(steps, topo, snaps, pieces, [30.0, 22.0], 0.3)
        self.assertIn(3, moved, moved)
        self.assertLess(steps[2]['view'][1], 0.0, steps[2])
        self.assertGreater(steps[2]['view_dur'], 0.38)
        self.assertEqual(moved[4], 'restore')
        self.assertEqual(steps[3]['view'], [30.0, 22.0])
        self.assertNotIn(5, moved)

    def test_visible_face_is_left_alone(self):
        steps, topo, snaps, pieces = self.fixture(selection_face=1)
        moved = director.plan(steps, topo, snaps, pieces, [30.0, 22.0], 0.3)
        self.assertEqual(moved, {}, moved)
        self.assertNotIn('view', steps[2])

    def test_explicit_view_in_the_course_wins(self):
        steps, topo, snaps, pieces = self.fixture()
        steps[2]['view'] = [90.0, 5.0]
        moved = director.plan(steps, topo, snaps, pieces, [30.0, 22.0], 0.3)
        self.assertEqual(steps[2]['view'], [90.0, 5.0])
        self.assertNotIn(2, moved)


class SafePointTest(unittest.TestCase):
    def test_click_point_sits_inside_the_visible_face_not_on_its_edge(self):
        verts, faces, tris = box()
        rec = record(verts, faces, [1], triangulated=True)
        point = director.safe_point(rec, director.eye_vector(30, 40), world(verts, tris), 1e-6)
        self.assertIsNotNone(point)
        self.assertAlmostEqual(point[2], verts[faces[1]][0][2], places=9)
        margin = min(point[0], 0.1 - point[0], point[1], 0.1 - point[1])
        self.assertGreater(margin, 0.01, point)

    def test_no_point_is_returned_when_the_face_is_not_visible(self):
        verts, faces, tris = box()
        rec = record(verts, faces, [0], triangulated=True)
        self.assertIsNone(director.safe_point(rec, director.eye_vector(0, 60),
                                             world(verts, tris), 1e-6))


if __name__ == '__main__':
    unittest.main()