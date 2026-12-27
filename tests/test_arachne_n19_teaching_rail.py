"""N19 teaching rail: bind three complete semantic chapters to original cameras."""
import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_arachne_semantic_chapter_plan import cells_fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from arachne_director_plan import (
    SEMANTIC_POLICY, SEMANTIC_POLICY_V1,
    _registered_chapter_view, chapter_view_step, dense_chapter_view, make_span, verify_teaching_plan,
)


class N19TeachingRailTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Five complete chapters make the three registered spans exact boundaries.
        cells = [([.04, .04, .04], [.2 * (i % 10), .1 * (i // 10), .1],
                  2, 'wood') for i in range(586)]
        cls.spec, cls.glb, cls.proof = cells_fixture(cells, context=1)
        chapter_bounds = ((1, 178), (179, 181), (182, 252),
                          (253, 254), (255, 583), (584, 586))
        cls.spec['chapters'] = [{'index': 0, 'endPartCount': 0, 'partCount': 0}]
        for chapter, (first, last) in enumerate(chapter_bounds, 1):
            cls.spec['chapters'].append({'index': chapter, 'endPartCount': last,
                                         'partCount': last - first + 1})
            for step in cls.spec['steps'][first - 1:last]:
                step['chapter'] = chapter
        cls.proof['scene'] = 'n19'
        cls.chapters = {
            (179, 181): {'start': 179, 'end': 181, 'ranges': [[180, 181]]},
            (253, 254): {'start': 253, 'end': 254, 'ranges': [[254, 254]]},
            (584, 586): {'start': 584, 'end': 586, 'ranges': [[585, 585]],
                         'fullframeTeachingSteps': [584]},
        }
        registration = patch('arachne_director_plan.N19_BOOKSHOP_GLB', cls.proof['glbSha256'])
        registration.start()
        cls.addClassCleanup(registration.stop)

    def build(self, start, end, *, policy=SEMANTIC_POLICY, chapter_view=True):
        return make_span(self.spec, self.glb, self.proof, start, end, fps=2,
                         semantic_policy=policy, chapter_view=chapter_view)

    def test_registration_and_unchanged_cameras_schedule_and_verification(self):
        for (start, end), body in self.chapters.items():
            with self.subTest(chapter=(start, end)):
                original = self.build(start, end, chapter_view=False)
                rail = self.build(start, end)
                view = {'policy': 'n19-dense-teaching-v1', **body}
                self.assertEqual(rail['chapterView'], view)
                self.assertNotIn('chapterView', original)
                self.assertEqual({k: v for k, v in rail.items() if k not in ('chapterView', 'scope')},
                                 {k: v for k, v in original.items() if k != 'scope'})
                self.assertEqual({f['sourceStep'] for f in rail['frames']},
                                 set(range(start, end + 1)))
                for step in range(start, end + 1):
                    self.assertEqual(chapter_view_step(view, step),
                                     step in body['ranges'][0])
                for plan in (rail, original):
                    verify_teaching_plan(self.spec, plan, self.glb, self.proof)

    def test_registration_requires_v2_original_mesh_and_exact_range(self):
        for (start, end) in self.chapters:
            for policy in (SEMANTIC_POLICY_V1, None):
                self.assertNotIn('chapterView', self.build(start, end, policy=policy))
            self.assertNotIn('chapterView', self.build(start, end, chapter_view=False))
            for field, value in (('scene', 'n20'), ('glbSha256', '0' * 64)):
                other = {**self.proof, field: value}
                self.assertIsNone(_registered_chapter_view(other, start, end, None))
            self.assertIsNone(_registered_chapter_view(self.proof, start, end - 1, None))
            with self.assertRaisesRegex(ValueError, 'complete archived chapter'):
                self.build(start, end - 1)

    def test_verifier_rejects_view_mutations_but_accepts_legacy_plan(self):
        start, end = 584, 586
        rail = self.build(start, end)
        mutations = (
            lambda p: p['chapterView'].update(policy='n19-trial-table-v1'),
            lambda p: p['chapterView'].update(start=583),
            lambda p: p['chapterView'].update(end=585),
            lambda p: p['chapterView'].update(ranges=[[584, 586]]),
            lambda p: p['chapterView'].update(ranges=[]),
            lambda p: p['chapterView'].update(fullframeTeachingSteps=[]),
            lambda p: p['chapterView'].update(fullframeTeachingSteps=[585]),
            lambda p: p['chapterView'].update(extra=True),
        )
        for mutate in mutations:
            altered = copy.deepcopy(rail)
            mutate(altered)
            with self.assertRaises(ValueError):
                verify_teaching_plan(self.spec, altered, self.glb, self.proof)


if __name__ == '__main__':
    unittest.main()
