# test-suite: unit
"""Public credit metadata: do not invent creator/model; isolate revisions."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import course_attribution as a
import course_impact
from attribution_display import attribution_summary_text,render_attribution_details


class CourseAttributionTest(unittest.TestCase):
    def test_current_registry_has_all_courses_and_gallery_records(self):
        ids=a.ids_for_root(ROOT)
        raw=json.loads((ROOT/a.INDEX).read_text(encoding='utf-8'))
        # Existing registered rows persist even when a learner-facing course is hidden.
        self.assertLessEqual(set(raw['records']),ids)
        for cid in ('cup','skirt','n26-native-boots','n19','l0-pickup-procedural'):
            self.assertIn(cid,raw['records'])
        r=a.load(ROOT,ids)
        self.assertEqual(len(r),len(ids))
        self.assertFalse(r['cup']['creators'], 'do not turn a Git author into a creator')
        self.assertIsNone(r['n26-native-boots']['creators'][0]['model'])
        self.assertIn('GPT', ' '.join(r['skirt']['evidence']))
        self.assertFalse(r['skirt']['creators'])

    def test_unknown_source_registration_does_not_become_creator(self):
        row={'creators':[],'contributors':[{'name':'doubao-agent','model':None,'role':'source_registration','source':'courses/x/x.json','commit':'1'*40}],'evidence':[]}
        data={'schema':1,'records':{'x':row}}
        rows=a.validate(data,{'x','new'})
        self.assertEqual(rows['new'],a.default_record())
        self.assertNotIn('doubao-agent',attribution_summary_text(rows['x']))
        self.assertIn('首次入库（Git 署名）',render_attribution_details(rows['x']))

    def test_gallery_ids_are_read_as_utf8(self):
        with tempfile.TemporaryDirectory() as d:
            gallery=Path(d)/'docs/media/arachne/catalog.json'
            gallery.parent.mkdir(parents=True)
            gallery.write_text(json.dumps({'works':[{'id':'n-中文'}]},ensure_ascii=False),encoding='utf-8')
            self.assertEqual(a.ids_for_root(d),{'n-中文'})

    def test_known_creator_is_not_replaced_by_revision(self):
        first={'name':'Creator','model':'declared model version','source':'author attestation'}
        revised={'name':'Editor','model':'other model','role':'modeling_revision','source':'source edit receipt'}
        data={'schema':1,'records':{'x':{'creators':[first],'contributors':[revised],'evidence':[]}}}
        r=a.validate(data,{'x'})['x']
        self.assertIn('Creator',attribution_summary_text(r)); self.assertNotIn('Editor',attribution_summary_text(r))
        self.assertIn('Editor',render_attribution_details(r))

    def test_invalid_or_duplicate_credit_rejected(self):
        base={'name':'Editor','model':None,'role':'engineering','source':'verified commit'}
        def try_row(row):return a.validate({'schema':1,'records':{'x':{'creators':[],'contributors':row,'evidence':[]}}},{'x'})
        for v in ([{**base,'role':'creator'}],[{**base,'source':''}],[{**base,'commit':'notasha'}], [base,base], [{**base,'source':'/workspace/private'}]):
            with self.subTest(v=v),self.assertRaises(ValueError):try_row(v)
        with self.assertRaisesRegex(ValueError,'unknown course'):
            a.validate({'schema':1,'records':{'removed':a.default_record()}},{'x'})

    def test_credits_change_never_selects_blender_courses(self):
        result=course_impact.classify(ROOT,['courses/attribution.json','scripts/course_attribution.py','scripts/attribution_display.py','scripts/site_build.py'])
        self.assertTrue(result['site_changed']);self.assertFalse(result['shared_production_changed'])
        self.assertEqual(result['visible_production_courses'],[])


if __name__=='__main__': unittest.main()
