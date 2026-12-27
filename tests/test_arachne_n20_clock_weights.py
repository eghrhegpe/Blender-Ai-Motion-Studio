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
                'policy': 'n20-clock-dial-weights-v1', 'start': 1011, 'end': 1051,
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
            for plan in (cut, original):
                verify_teaching_plan(self.spec, plan, self.glb, self.proof)
            for mutate in (
                lambda p: p['chapterView'].update(start=1018),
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


if __name__ == '__main__':
    unittest.main()
