# test-suite: unit order=64
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'perf'))
from render_scope_probe import ScopeRecorder, validate_scope_record

class ScopeRecorderTest(unittest.TestCase):
    def test_nested_exclusive_totals_are_additive(self):
        wall,cpu=iter([0,3,8,10]),iter([0,2,6,9])
        r=ScopeRecorder(lambda:next(wall),lambda:next(cpu))
        with r.scope('parent'):
            with r.scope('child'):pass
            with self.assertRaisesRegex(RuntimeError,'Outstanding'):r.summary()
        result=r.summary()
        self.assertEqual(result['parent']['wall_inclusive_ns'],10)
        self.assertEqual(result['parent']['wall_exclusive_ns'],5)
        self.assertEqual(result['child']['wall_exclusive_ns'],5)
        self.assertEqual(result['parent']['cpu_exclusive_ns'],5)
        self.assertEqual(result['child']['cpu_exclusive_ns'],4)

    def test_exception_records_failure_and_unwinds(self):
        t=iter(range(10))
        r=ScopeRecorder(lambda:next(t),lambda:next(t))
        with self.assertRaises(ValueError):
            with r.scope('parent'):
                with r.scope('child'):raise ValueError('injected')
        self.assertEqual(r.summary()['parent']['errors'],1)
        self.assertEqual(r.summary()['child']['errors'],1)

    def test_counter_cross_check_rejects_missed_interception(self):
        metric={'calls':1,'errors':0,'wall_inclusive_ns':4,'cpu_inclusive_ns':4,
                'wall_exclusive_ns':4,'cpu_exclusive_ns':4}
        scopes={'movie_frame':dict(metric,wall_inclusive_ns=8,cpu_inclusive_ns=8),
                'gl.scene_clear.submit':metric}
        validate_scope_record(scopes,{'gpu.scene_depth_build':1},{})
        with self.assertRaisesRegex(RuntimeError,'scene_clear'):
            validate_scope_record(scopes,{'gpu.scene_depth_build':2},{})

    def test_unknown_or_missing_vertex_count_cannot_pass(self):
        metric={'calls':1,'errors':0,'wall_inclusive_ns':4,'cpu_inclusive_ns':4,
                'wall_exclusive_ns':4,'cpu_exclusive_ns':4}
        scopes={'movie_frame':dict(metric,wall_inclusive_ns=8,cpu_inclusive_ns=8),
                'gl.mesh.submit':metric}
        good={'gl.mesh.submit.known_vertices_calls':1,'gl.mesh.submit.vertices':3}
        validate_scope_record(scopes,{},good)
        for bad in ({}, {'gl.mesh.submit.unknown_vertices':1}):
            with self.assertRaisesRegex(RuntimeError,'vertices'):
                validate_scope_record(scopes,{},bad)

if __name__=='__main__':unittest.main()
