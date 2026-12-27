"""N19 trial-table local camera cut and its exact representative ranges."""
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


class N19TrialTableTests(unittest.TestCase):
    def setUp(self):
        cells = [
            ([.02, .02, .02],
             [(i % 20 - 10) * .03, .2 + ((i // 20) % 10) * .03,
              ((i // 200) - 1) * .03],
             1 if i < 544 else 2, 'wood')
            for i in range(583)
        ]
        self.spec, self.glb, self.proof = cells_fixture(cells, context=544)
        self.spec['scene'] = self.proof['scene'] = 'n19'

    def build(self, **kwargs):
        return make_span(self.spec, self.glb, self.proof, kwargs.pop('start', 545),
                         kwargs.pop('end', 583), fps=2,
                         semantic_policy=kwargs.pop('policy', SEMANTIC_POLICY), **kwargs)

    def test_local_ranges_pose_projection_and_schedule(self):
        original = self.build()
        self.assertNotIn('chapterView', original)
        with patch('arachne_director_plan.N19_BOOKSHOP_GLB', self.proof['glbSha256']):
            cut = self.build()
            self.assertEqual(cut['chapterView'], {
                'policy': 'n19-trial-table-v1', 'start': 545, 'end': 583,
                'ranges': [[545, 561], [583, 583]],
            })
            self.assertEqual(original['sourceGroup'], cut['sourceGroup'])
            eye = [-2.57, .226, -3.57]
            target = original['frames'][0]['camera']['target']
            selected, intervening = [], []
            for old, new in zip(original['frames'], cut['frames'], strict=True):
                for key in ('frame', 'sourceStep', 'mode', 'representative', 'why'):
                    self.assertEqual(new[key], old[key])
                if 545 <= new['sourceStep'] <= 561 or new['sourceStep'] == 583:
                    selected.append(new)
                    self.assertEqual(new['camera']['eye'], eye)
                    self.assertEqual(new['camera']['target'], target)
                    self.assertNotEqual(new['camera'], old['camera'])
                else:
                    intervening.append(new['sourceStep'])
                    self.assertEqual(new, old)
            self.assertEqual(set(intervening), set(range(562, 583)))
            self.assertEqual({r['sourceStep'] for r in selected},
                             set(range(545, 562)) | {583})
            self.assertTrue(all(r['distance'] == selected[0]['distance'] for r in selected))
            self.assertTrue(all(r['yawDegrees'] == selected[0]['yawDegrees'] for r in selected))
            for p in (cut, original):
                verify_teaching_plan(self.spec, p, self.glb, self.proof)

            mutations = (
                lambda p: p['chapterView'].update(start=544),
                lambda p: p['chapterView'].update(end=584),
                lambda p: p['chapterView'].update(ranges=[[545, 583]]),
                lambda p: p['chapterView'].update(ranges=[[545, 561]]),
                lambda p: p['chapterView'].update(policy='n19-side-bookcase-v1'),
                lambda p: p.pop('chapterView'),
                lambda p: p['frames'][-1]['camera']['eye'].__setitem__(0, 3),
                lambda p: p['frames'][-1].update(distance=p['frames'][-1]['distance'] + 1),
                lambda p: p['frames'][-1].update(yawDegrees=p['frames'][-1]['yawDegrees'] + 1),
                lambda p: p['frames'][-1]['screenCenterCandidate'].__setitem__(0, 2),
            )
            for mutate in mutations[:-3]:
                altered = copy.deepcopy(cut)
                mutate(altered)
                with self.assertRaises(ValueError):
                    verify_teaching_plan(self.spec, altered, self.glb, self.proof)
            altered = copy.deepcopy(cut)
            altered['scope'] += '; altered'
            with self.assertRaises(ValueError):
                verify_teaching_plan(self.spec, altered, self.glb, self.proof)
            for mutate in mutations[-3:]:
                altered = copy.deepcopy(cut)
                mutate(altered)
                with self.assertRaises(ValueError):
                    verify_teaching_plan(self.spec, altered, self.glb, self.proof)
        with self.assertRaises(ValueError):
            verify_teaching_plan(self.spec, cut, self.glb, self.proof)

    def test_cut_is_bound_to_verified_context_and_policy(self):
        with patch('arachne_director_plan.N19_BOOKSHOP_GLB', self.proof['glbSha256']):
            for kwargs in ({'chapter_view': False}, {'policy': SEMANTIC_POLICY_V1},
                           ):
                self.assertNotIn('chapterView', self.build(**kwargs))
            with self.assertRaises(ValueError):
                self.build(policy=None)
            wrong_proof = copy.deepcopy(self.proof)
            wrong_proof['scene'] = 'other'
            self.assertNotIn('chapterView', make_span(
                self.spec, self.glb, wrong_proof, 545, 583, fps=2,
                semantic_policy=SEMANTIC_POLICY))
        with patch('arachne_director_plan.N19_BOOKSHOP_GLB', '0' * 64):
            self.assertNotIn('chapterView', self.build())


if __name__ == '__main__':
    unittest.main()
