"""Exact dependency census keeps depth-independent color keys distinct."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'perf'))
from bench_render_dependency import Census
from unittest.mock import patch

class CensusTest(unittest.TestCase):
    def test_exact_only_recent_and_unknown(self):
        c=Census()
        for key in (b'A',b'A',b'B',b'A',None,b'A'):
            c.begin_frame()
            c.record(key,'lesson')
            c.end_frame()
        r=c.summary()
        self.assertEqual(r['requests'],6)
        self.assertEqual(r['exact_previous'],1)
        self.assertEqual(r['exact_recent_two'],2)
        self.assertEqual(r['unkeyed'],1)
        self.assertEqual(r['all_requests_exact_previous_frames'],1)

    def test_multiple_passes_and_no_draw(self):
        c=Census()
        c.begin_frame();c.end_frame()
        c.begin_frame();c.record(b'P','lesson');c.record(b'M','magnifier');c.end_frame()
        c.begin_frame();c.record(b'P','lesson');c.record(b'M','magnifier');c.end_frame()
        r=c.summary()
        self.assertEqual(r['frames_without_render_request'],1)
        self.assertEqual(r['roles']['magnifier']['exact_recent_two'],1)
        self.assertEqual(r['exact_previous'],0)

    def test_reject_stale_course_module(self):
        from bench_render_dependency import run
        with patch.dict(sys.modules,{'cut':object()}):
            with self.assertRaisesRegex(RuntimeError,'separate Python process'):
                run(Path('other-course.json'))
