# test-suite: audit strict_perf module order=4
"""A closed scene may skip GL only if every output dependency is exact."""
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'engine'))
import gpu
import perf

class TerminalRenderTest(unittest.TestCase):
    def setUp(self):
        gpu.reset_upload_cache(); perf.reset()
        self.rows=[np.array([[-1,-1,0,0,0,1,1,1],[1,-1,0,0,0,1,1,1],[0,1,0,0,0,1,1,1]],dtype='d')]
        self.points=np.array([[-.7,0,1],[.7,0,1]],dtype='d')
        self.edges=np.array([[0,1]])
        self.args=(self.rows,(1.,0.,0.),(0.,1.,0.),(0.,0.,1.),(480,405),180,(.3,.4,.5),0,0,1,[])
        self.layer=(self.points,self.edges,[],[[],[0],[]],'EDGE')
        self.palette=((.1,.2,.3),(.7,.8,.9))

    def generic(self,layer=None,crop=None):
        im=gpu.render(*self.args,palette=self.palette,crop=crop,reuse_live=True)
        if layer is not None: gpu.overlay(im,*layer,crop=crop)
        return im

    def terminal(self,layer=None,crop=None):
        return gpu.render_terminal(*self.args,palette=self.palette,crop=crop,overlay_args=layer)

    def test_exact_joint_no_draw_and_following_generation(self):
        expected=self.generic(self.layer).tobytes()
        with patch.object(gpu,'_TERMINAL_FRAME_ENABLED',True):
            # RGB and overlay already exist, so no draw or readback is needed.
            perf.reset()
            got=self.terminal(self.layer)
            self.assertEqual(got.tobytes(),expected)
            self.assertEqual(perf.get('gpu.terminal_frame_hit'),1)
            for key in ('gpu.scene_depth_build','gpu.material_pass','gpu.overlay_raster','gpu.readback','gpu.overlay_readback'):
                self.assertEqual(perf.get(key),0,key)
            with self.assertRaisesRegex(RuntimeError,'no live depth'):
                gpu.overlay(got,*self.layer)
            gpu.reset_upload_cache()
            with self.assertRaisesRegex(RuntimeError,'no live depth'):
                gpu.overlay(got,*self.layer)
            self.assertEqual(self.generic(self.layer).tobytes(),expected)
            # A public eager scene continues to permit multiple ordered overlays.
            self.generic()
            im=self.generic(self.layer)
            back=(self.points-np.array([0,0,1]),*self.layer[1:])
            gpu.overlay(im,*back)
            self.assertEqual(perf.get('gpu.overlay_raster'),3)

    def test_eager_reset_and_partial_overlay_failure_close_depth(self):
        expected=self.generic(self.layer).tobytes()
        im=self.generic()
        gpu.reset_upload_cache()
        with self.assertRaisesRegex(RuntimeError,'no live depth'):
            gpu.overlay(im,*self.layer)
        # Fail after all actual raster operations have run, but before paste.
        # This can leave shared depth modified even when no final image exists.
        im=self.generic()
        with patch.object(gpu,'_finish_overlay',side_effect=RuntimeError('partial overlay')):
            with self.assertRaisesRegex(RuntimeError,'partial overlay'):
                gpu.overlay(im,*self.layer)
        with self.assertRaisesRegex(RuntimeError,'no live depth'):
            gpu.overlay(im,*self.layer)
        self.assertEqual(self.generic(self.layer).tobytes(),expected)

    def test_crop_mutation_and_cache_switches(self):
        a=(390,350,520,450); b=(400,350,530,450)
        expected=self.generic(self.layer,a).tobytes()
        with patch.object(gpu,'_TERMINAL_FRAME_ENABLED',True):
            self.assertEqual(self.terminal(self.layer,a).tobytes(),expected)
            self.assertEqual(perf.get('gpu.terminal_frame_hit'),1)
            self.assertNotEqual(self.terminal(self.layer,b).tobytes(),expected)
            self.assertEqual(perf.get('gpu.terminal_frame_hit'),1)
            self.points[:,1]+=.1
            changed=self.terminal(self.layer,b).tobytes()
            self.assertEqual(changed,self.generic(self.layer,b).tobytes())
            self.assertEqual(perf.get('gpu.terminal_frame_hit'),1)
            for attr,value in (('_COLOR_CACHE_ENABLED',False),('_OVERLAY_CACHE_ENABLED',False),('_OVERLAY_SCENE_LIMIT',0),('_OVERLAY_KEY_LIMIT',0)):
                with patch.object(gpu,attr,value):
                    self.assertEqual(self.terminal(self.layer,b).tobytes(),changed)
                    self.assertEqual(perf.get('gpu.terminal_frame_hit'),1)

    def test_replaced_resource_identity_cannot_hit(self):
        class Proxy:
            def __init__(self,source):self.source=source
            def __getitem__(self,key):return self.source[key]
            def __getattr__(self,key):return getattr(self.source,key)
        expected=self.generic(self.layer).tobytes()
        with patch.object(gpu,'_TERMINAL_FRAME_ENABLED',True):
            for resource in ('pmat','depth','shader','linesbuf'):
                self.generic(self.layer)
                with patch.object(gpu,resource,Proxy(getattr(gpu,resource))):
                    perf.reset()
                    self.assertEqual(self.terminal(self.layer).tobytes(),expected)
                    self.assertEqual(perf.get('gpu.terminal_frame_hit'),0,resource)
                    self.assertEqual(perf.get('gpu.scene_depth_build'),1,resource)

    def test_scope_vertices_match_known_triangle_and_overlay(self):
        from types import SimpleNamespace
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'perf'))
        from render_scope_probe import ScopeRecorder, instrument_render, validate_scope_record
        import render_plan
        r=ScopeRecorder()
        ids=tuple(id(getattr(gpu,k)) for k in ('mesh','matmesh','lines','vao','out','linesbuf'))
        with patch.object(gpu,'_TERMINAL_FRAME_ENABLED',True):
            with instrument_render(SimpleNamespace(gpu=gpu,render_plan=render_plan),r):
                with r.scope('movie_frame'):
                    first=self.terminal(self.layer).tobytes()
                    second=self.terminal(self.layer).tobytes()
        self.assertEqual(first,second)
        self.assertEqual(ids,tuple(id(getattr(gpu,k)) for k in ('mesh','matmesh','lines','vao','out','linesbuf')))
        validate_scope_record(r.summary(),perf.snapshot(),r.work)
        # Exactly one real triangle in each pass, one 2-vertex base and one 2-vertex selected edge.
        for label,vertices in (('gl.mesh.submit',3),('gl.material.submit',3),('gl.overlay_draw.submit',4),('gl.fullscreen.submit',3)):
            self.assertEqual(r.work[label+'.vertices'],vertices,label)
        self.assertEqual(perf.get('gpu.terminal_frame_hit'),1)

    def test_none_overlay_and_failure_invalidate(self):
        expected=self.generic().tobytes()
        with patch.object(gpu,'_TERMINAL_FRAME_ENABLED',True):
            self.assertEqual(self.terminal().tobytes(),expected)
            self.assertEqual(perf.get('gpu.terminal_frame_hit'),1)
            with self.assertRaises(ValueError):self.terminal(crop=(-1,0,30,50))
            self.assertEqual(self.terminal().tobytes(),expected)
            self.assertEqual(perf.get('gpu.terminal_frame_hit'),1)
            self.generic(self.layer)
            with patch.object(gpu,'_paste_cached_overlay',side_effect=RuntimeError('injected')):
                with self.assertRaisesRegex(RuntimeError,'injected'):self.terminal(self.layer)
            self.terminal(self.layer)
            self.assertEqual(perf.get('gpu.terminal_frame_hit'),1)

    def test_prepare_scene_clamps_tints_beyond_eight_slots(self):
        # Scenes with more than 8 objects (for example 12 louver slats) must not overrun tint[8].
        tints=[(.1*i,.05,.9) for i in range(12)]
        out=gpu._prepare_scene(self.rows,(1.,0.,0.),(0.,1.,0.),(0.,0.,1.),(480,405),180,
                               (.3,.4,.5),0,0,1,[],tints=tints)
        tt=np.frombuffer(out[4],dtype='f').reshape(8,3)
        self.assertTrue(np.allclose(tt[7],tints[7]))

if __name__=='__main__':unittest.main()
