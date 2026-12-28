"""A clock camera cut is bound to one mesh, chapter and semantic schedule."""
import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_arachne_semantic_chapter_plan import cells_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from arachne_director_plan import (
    SEMANTIC_POLICY, SEMANTIC_POLICY_V1, make_span, verify_teaching_plan,
)


class ClockWeightsTests(unittest.TestCase):
    @staticmethod
    def fixture(unsafe_step=None):
        cells = [
            ([.02, .02, .02],
             [5.5 if i == unsafe_step else 2.2 + .03 * (i % 10),
              (2.3 if i < 1019 else 1.25) + .02 * ((i // 10) % 10), 1.7],
             1 if i < 972 else 2, 'brass')
            for i in range(1, 1052)
        ]
        spec, glb, proof = cells_fixture(cells, context=971)
        spec['scene'] = proof['scene'] = 'n20'
        return spec, glb, proof

    def setUp(self):
        self.spec, self.glb, self.proof = self.fixture()

    def plan(self, policy=SEMANTIC_POLICY, **kwargs):
        return make_span(self.spec, self.glb, self.proof, 972, 1051, fps=2,
                         semantic_policy=policy, **kwargs)

    def test_dial_and_counterweights_share_schedule_and_reconstruct_exactly(self):
        original = self.plan()
        self.assertNotIn('chapterView', original)
        with patch('arachne_director_plan.N20_CLOCKSHOP_GLB', self.proof['glbSha256']):
            cut = self.plan()
            self.assertEqual(cut['chapterView'], {
                'policy': 'n20-clock-dial-weights-v2', 'start': 972, 'cameraStart': 1011, 'end': 1051,
            })
            self.assertEqual(original['sourceGroup'], cut['sourceGroup'])
            changed = set()
            for a, b in zip(original['frames'], cut['frames'], strict=True):
                if a['sourceStep'] < 1011:
                    self.assertEqual(a, b)
                    continue
                changed.add(a['sourceStep'])
                if a['sourceStep'] < 1019:
                    self.assertEqual(b['camera']['eye'], [2.5, 2.6, -1.5])
                    self.assertEqual(b['camera']['target'], [2.55, 2.407, 1.38])
                else:
                    self.assertEqual(b['camera']['eye'], [2.5, 2.05, -2.55])
                    self.assertEqual(b['camera']['target'], [2.35, 1.41, 1.7])
                self.assertNotEqual(a['camera'], b['camera'])
                for key in ('frame', 'sourceStep', 'mode', 'representative', 'why'):
                    self.assertEqual(a[key], b[key])
            self.assertEqual(changed, set(range(1011, 1052)))
            archived = copy.deepcopy(cut)
            archived['chapterView'] = {
                'policy': 'n20-clock-dial-weights-v1', 'start': 1011, 'end': 1051,
            }
            for plan in (cut, original, archived):
                verify_teaching_plan(self.spec, plan, self.glb, self.proof)
            for mutate in (
                lambda p: p['chapterView'].update(start=1018),
                lambda p: p['chapterView'].update(cameraStart=1005),
                lambda p: p['chapterView'].update(policy='n20-clock-dial-weights-v1'),
                lambda p: p['chapterView'].update(policy='n19-side-bookcase-v1'),
                lambda p: p['frames'][0]['camera']['eye'].__setitem__(0, 7),
                lambda p: next(f for f in p['frames'] if f['sourceStep'] == 1011)['camera'].update(eye=[0, 0, 1]),
                lambda p: p['frames'][-1]['screenCenterCandidate'].__setitem__(0, 1),
                lambda p: p.pop('chapterView'),
            ):
                bad = copy.deepcopy(cut)
                mutate(bad)
                with self.assertRaises(ValueError):
                    verify_teaching_plan(self.spec, bad, self.glb, self.proof)
        with self.assertRaises(ValueError):
            verify_teaching_plan(self.spec, cut, self.glb, self.proof)

    def test_legacy_policy_other_scene_and_opt_out_keep_original_camera(self):
        with patch('arachne_director_plan.N20_CLOCKSHOP_GLB', self.proof['glbSha256']):
            self.assertNotIn('chapterView', self.plan(policy=SEMANTIC_POLICY_V1))
            self.assertNotIn('chapterView', self.plan(chapter_view=False))
            self.proof['scene'] = 'n19'
            self.assertNotIn('chapterView', self.plan())

    def test_rejects_geometry_outside_safe_frame(self):
        for step in (1011, 1051):
            spec, glb, proof = self.fixture(unsafe_step=step)
            with self.subTest(step=step), patch('arachne_director_plan.N20_CLOCKSHOP_GLB', proof['glbSha256']):
                with self.assertRaisesRegex(ValueError, 'outside fitted safe frame'):
                    make_span(spec, glb, proof, 972, 1051, fps=2, semantic_policy=SEMANTIC_POLICY)


class LampUndersideTests(unittest.TestCase):
    @staticmethod
    def fixture(unsafe_step=None):
        cells = [
            ([.02, .02, .02],
             [2.3 if i == unsafe_step else .08 + .02 * (i % 10),
              1.22 + .02 * ((i // 10) % 10), 1.0 + .025 * (i % 10)],
             1 if i < 397 else 2, 'brass')
            for i in range(1, 418)
        ]
        spec, glb, proof = cells_fixture(cells, context=396)
        spec['scene'] = proof['scene'] = 'n20'
        return spec, glb, proof

    def setUp(self):
        self.spec, self.glb, self.proof = self.fixture()

    def plan(self, start=397, end=417, **kwargs):
        kwargs.setdefault('semantic_policy', SEMANTIC_POLICY)
        return make_span(self.spec, self.glb, self.proof, start, end, fps=2,
                         **kwargs)

    def test_only_terminal_pair_gets_underside_camera(self):
        original = self.plan()
        self.assertNotIn('chapterView', original)
        with patch('arachne_director_plan.N20_CLOCKSHOP_GLB', self.proof['glbSha256']):
            cut = self.plan()
            self.assertEqual(cut['chapterView'], {
                'policy': 'n20-lamp-underside-v1', 'start': 397, 'end': 417,
                'ranges': [[416, 417]],
            })
            self.assertEqual(cut['sourceGroup'], original['sourceGroup'])
            self.assertEqual(cut['durationSeconds'], original['durationSeconds'])
            changed = set()
            for a, b in zip(original['frames'], cut['frames'], strict=True):
                for key in ('frame', 'sourceStep', 'mode', 'representative', 'why'):
                    self.assertEqual(a[key], b[key])
                if a['sourceStep'] < 416:
                    self.assertEqual(a, b)
                    continue
                changed.add(a['sourceStep'])
                self.assertEqual(b['camera']['eye'], [.4, 1.01, -.23])
                self.assertEqual(b['camera']['target'], [.13, 1.26, 1.06])
                self.assertNotEqual(a['camera'], b['camera'])
            self.assertEqual(changed, {416, 417})
            for plan in (original, cut):
                verify_teaching_plan(self.spec, plan, self.glb, self.proof)
            for mutate in (
                lambda p: p['chapterView'].update(start=398),
                lambda p: p['chapterView'].update(end=418),
                lambda p: p['chapterView'].update(ranges=[[415, 417]]),
                lambda p: p['chapterView'].update(policy='n20-clock-dial-weights-v1'),
                lambda p: p.pop('chapterView'),
                lambda p: next(f for f in p['frames'] if f['sourceStep'] == 416)['camera'].update(eye=[0, 0, 1]),
                lambda p: p['frames'][-1]['screenCenterCandidate'].__setitem__(0, 1),
            ):
                bad = copy.deepcopy(cut)
                mutate(bad)
                with self.assertRaises(ValueError):
                    verify_teaching_plan(self.spec, bad, self.glb, self.proof)
        with self.assertRaises(ValueError):
            verify_teaching_plan(self.spec, cut, self.glb, self.proof)

    def test_disabled_legacy_missing_wrong_digest_or_incomplete_span(self):
        with patch('arachne_director_plan.N20_CLOCKSHOP_GLB', self.proof['glbSha256']):
            self.assertNotIn('chapterView', self.plan(chapter_view=False))
            self.assertNotIn('chapterView', self.plan(semantic_policy=SEMANTIC_POLICY_V1))
            self.proof['scene'] = 'n19'
            self.assertNotIn('chapterView', self.plan())
            self.proof['scene'] = 'n20'
            for proof in ({'scene': 'n20'},
                          {**self.proof, 'glbSha256': '0' * 64}):
                with self.assertRaises(ValueError):
                    make_span(self.spec, self.glb, proof, 397, 417, fps=2,
                              semantic_policy=SEMANTIC_POLICY)
            spec = copy.deepcopy(self.spec)
            spec['chapters'].pop()
            with self.assertRaisesRegex(ValueError, 'complete archived chapter boundary'):
                make_span(spec, self.glb, self.proof, 397, 417, fps=2,
                          semantic_policy=SEMANTIC_POLICY)

    def test_rejects_lamp_outside_safe_frame(self):
        for step in (416, 417):
            spec, glb, proof = self.fixture(unsafe_step=step)
            with self.subTest(step=step), patch('arachne_director_plan.N20_CLOCKSHOP_GLB', proof['glbSha256']):
                with self.assertRaisesRegex(ValueError, 'outside fitted safe frame'):
                    make_span(spec, glb, proof, 397, 417, fps=2,
                              semantic_policy=SEMANTIC_POLICY)


if __name__ == '__main__':
    unittest.main()
