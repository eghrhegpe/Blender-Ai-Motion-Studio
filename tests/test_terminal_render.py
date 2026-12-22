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

if __name__=='__main__':unittest.main()
