# test-suite: unit order=42
"""Keep browser benchmark comparisons honest (no timing or pixel claims on mismatched inputs)."""
import unittest
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "perf"))
from bench_viewer import compare_reports, percentile

def report():
    return {'identity': {'geometry_sha256': 'abc', 'renderer': 'renderer', 'canvas': [10, 10]},
            'frames': [1, 2], 'pixels': ['a', 'b'], 'stats': {'uploads': 4},
            'calls': {'drawArrays': 2}}

class ViewerBenchmarkTest(unittest.TestCase):
    def test_percentiles(self):
        self.assertEqual(percentile([3, 1, 2, 4], .5), 2.5)
        self.assertEqual(percentile([7], .99), 7)
        self.assertIsNone(percentile([], .5))

    def test_compare_frozen(self):
        old, new = report(), report()
        new['stats']['uploads'] = 1
        res = compare_reports(old, new)
        self.assertTrue(res['pixel_equal'])
        self.assertEqual(res['stats_delta']['uploads'], -3)
        for key, value in [('identity', {}), ('frames', [1, 3])]:
            bad = report()
            bad[key] = value
            with self.assertRaises(ValueError):
                compare_reports(old, bad)

    def test_pixel_diff_and_unmeasured(self):
        old, new = report(), report()
        new['pixels'] = ['a', 'c']
        res = compare_reports(old, new)
        self.assertFalse(res['pixel_equal'])
        self.assertEqual(res['pixel_mismatch_frames'], [2])
        old['pixels'] = None
        self.assertIsNone(compare_reports(old, new)['pixel_equal'])
        new['pixels'] = ['a']
        old['pixels'] = ['a','b']
        with self.assertRaises(ValueError):
            compare_reports(old, new)

    def test_framebuffer_is_independent_from_compositor(self):
        old, new = report(), report()
        old['framebuffer'] = ['same-a','same-b']
        new['framebuffer'] = ['same-a','same-b']
        new['pixels'] = ['a','different']
        result = compare_reports(old,new)
        self.assertTrue(result['framebuffer_equal'])
        self.assertFalse(result['pixel_equal'])
        new['framebuffer'] = ['same-a','different']
        self.assertEqual(compare_reports(old,new)['framebuffer_mismatch_frames'],[2])

    def test_equal_transparent_buffers_are_not_success(self):
        from bench_viewer import report_failed
        old,new=report(),report()
        for r in (old,new):
            r['framebuffer']=['a','b']
            r['framebuffer_blank_frames']=[1]
        comparison=compare_reports(old,new)
        self.assertTrue(comparison['framebuffer_equal'])
        self.assertFalse(comparison['framebuffer_nonblank'])
        self.assertTrue(report_failed({'baseline':old,'candidate':new,'comparison':comparison}))
        self.assertTrue(report_failed({'candidate':new}))
        for r in (old,new):
            r['framebuffer_blank_frames']=[]
        comparison=compare_reports(old,new)
        self.assertTrue(comparison['framebuffer_nonblank'])
        self.assertFalse(report_failed({'baseline':old,'candidate':new,'comparison':comparison}))
        new.pop('framebuffer_blank_frames')
        self.assertTrue(report_failed({'candidate':new}))
