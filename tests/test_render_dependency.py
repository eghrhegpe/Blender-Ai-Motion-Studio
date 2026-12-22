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

    def test_overlay_census_requires_fresh_scene_dependencies(self):
        import numpy as np
        from types import SimpleNamespace
        from bench_render_dependency import OverlayCensus
        gpu=SimpleNamespace(wh=(1920,1620),p={},_OVERLAY_SCENE_LIMIT=4<<20,
                            _overlay_payload_key=lambda im,points,*args: points.tobytes(),
                            _overlay_window=lambda im,points: None,
                            _overlay_read_window=lambda crop:(0,0,100,100))
        for name in ("f","matf","pmat","mesh","matmesh","depth"):
            setattr(gpu,name,object())
        c=OverlayCensus(gpu)
        im=SimpleNamespace(size=(960,810))
        xyz=np.array([[0.,0.,0.],[1.,0.,0.]])
        edges=np.array([[0,1]])
        camera=(1,0,0,0,1,0,0,0,1,480,405,1)
        def render(key):
            c.start(key,"lesson",1,np.zeros((1,7),dtype="f").tobytes(),camera,True,True)
        def overlay():
            c.overlay(im,xyz,edges,[],[[],[0],[]],"EDGE")
        c.begin_frame()
        render(b"A");overlay()
        render(b"A");overlay()
        overlay() # same inputs, but earlier overlay altered current depth
        render(b"B");overlay()
        render(b"B");xyz[:,0]+=.1;overlay()
        render(b"B") # same RGB identity, but no consumer before end of trace
        c.end_frame()
        report=c.summary()
        self.assertEqual(report["overlay_calls_per_render"],{0:1,1:3,2:1})
        self.assertEqual(report["overlay_by_role"]["all"]["calls"],5)
        self.assertEqual(report["overlay_by_role"]["all"]["payload_previous"],3)
        self.assertEqual(report["overlay_by_role"]["all"]["complete_previous"],1)
        self.assertEqual(report["overlay_by_role"]["all"]["runtime_admitted_previous"],1)
        self.assertEqual(report["lazy_depth_opportunities"],{
            "exact_lazy_candidates":3,"would_materialize_before_overlay":2,
            "scene_depth_builds_avoidable":1,"scene_geometry_draws_avoidable":1,
            "material_draws_avoidable":1})
        self.assertEqual(report,c.summary())

    def test_reject_stale_course_module(self):
        from bench_render_dependency import run
        with patch.dict(sys.modules,{'cut':object()}):
            with self.assertRaisesRegex(RuntimeError,'separate Python process'):
                run(Path('other-course.json'))
