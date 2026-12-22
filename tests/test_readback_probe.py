"""Real EGL PBO ownership, crop pixels, cache publication and failure re-entry."""
import sys
from pathlib import Path
import unittest
from unittest.mock import patch
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'engine'));sys.path.insert(0,str(ROOT/'perf'))
import gpu
import perf
from readback_probe import ReadbackProbe, transfer_size

class ReadbackProbeTest(unittest.TestCase):
    def setUp(self):
        gpu.reset_upload_cache();perf.reset()
        self.rows=[np.array([[-1,-1,0,0,0,1,1,1],[1,-1,0,0,0,1,1,1],[0,1,0,0,0,1,1,1]],dtype='d')]
        self.points=np.array([[-.6,0,1],[.6,0,1],[0,.6,1]],dtype='d')
        self.edges=np.array([[0,1],[1,2],[2,0]])
        self.args=(self.rows,(1.,0.,0.),(0.,1.,0.),(0.,0.,1.),(480,405),180,(.3,.4,.5),0,0,1,[])
        self.layer=(self.points,self.edges,[[0,1,2]],[[0],[0],[0]],'FACE')
        self.palette=((.1,.2,.3),(.7,.8,.9))

    def render(self,crop=None,layer=None):
        return gpu.render_terminal(*self.args,palette=self.palette,crop=crop,overlay_args=layer)

    def sequence(self,mode):
        gpu.reset_upload_cache();perf.reset()
        probe=ReadbackProbe(gpu,mode)
        with patch.object(gpu,'_TERMINAL_FRAME_ENABLED',True),probe.installed():
            frames=[]
            for crop,layer in ((None,self.layer),(None,self.layer),((330,270,587,541),self.layer),((331,270,588,541),self.layer),((331,270,588,541),self.layer),(None,None)):
                im=self.render(crop,layer)
                self.assertEqual(im.mode,'RGB')
                self.assertEqual(im.size,gpu.out.size)
                if gpu._last_render is not None:self.assertIsInstance(gpu._last_render[1],bytes)
                self.assertIsNone(probe.pending)
                frames.append(im.tobytes())
            return frames,perf.snapshot(),dict(probe.stats)

    def test_modes_exact_and_existing_cache_admission(self):
        ids=tuple(id(getattr(gpu,k)) for k in ('out','mesh','matmesh','linesbuf','depth'))
        a,counts,_=self.sequence('direct')
        for mode in ('immediate','queued','paired'):
            b,c,stats=self.sequence(mode)
            self.assertEqual(a,b);self.assertEqual(c,counts)
            self.assertEqual(stats['submitted'],3);self.assertEqual(stats['collected'],3)
            self.assertEqual(stats['high_water'],2 if mode=='paired' else 1);self.assertEqual(stats['allocations'],1)
            self.assertEqual(stats.get('overlay_before_collect',0),3 if mode in ('queued','paired') else 0)
            self.assertEqual(stats.get('rgba_submitted',0),3 if mode=='paired' else 0)
            self.assertEqual(stats.get('rgba_collected',0),stats.get('rgba_submitted',0))
        self.assertEqual(ids,tuple(id(getattr(gpu,k)) for k in ('out','mesh','matmesh','linesbuf','depth')))

    def test_failure_after_enqueue_retires_buffer_and_restores(self):
        expected=self.render(layer=self.layer).tobytes();gpu.reset_upload_cache()
        probe=ReadbackProbe(gpu,'queued')
        with probe.installed():
            with patch.object(gpu,'_finish_overlay',side_effect=RuntimeError('injected raster completion')):
                with self.assertRaisesRegex(RuntimeError,'injected'):self.render(layer=self.layer)
            self.assertIsNone(probe.pending);self.assertIsNone(probe.buffer)
            self.assertIsNone(gpu._last_render);self.assertTrue(gpu._terminal_depth_closed)
            self.assertEqual(self.render(layer=self.layer).tobytes(),expected)
            self.assertEqual(probe.stats['allocations'],2)
        self.assertEqual(self.render(layer=self.layer).tobytes(),expected)

    def test_failed_consume_retires_both_pbo_slots(self):
        expected=self.render(layer=self.layer).tobytes();gpu.reset_upload_cache()
        original=gpu.gl.Buffer.read
        probe=ReadbackProbe(gpu,'paired')
        def fail_on_rgb(buffer,*args,**kwargs):
            if buffer is probe.buffer:raise RuntimeError('injected RGB consume')
            return original(buffer,*args,**kwargs)
        with probe.installed():
            with patch.object(gpu.gl.Buffer,'read',fail_on_rgb):
                with self.assertRaisesRegex(RuntimeError,'RGB consume'):self.render(layer=self.layer)
            self.assertIsNone(probe.pending);self.assertIsNone(probe.buffer);self.assertIsNone(probe.rgba_buffer)
            self.assertIsNone(gpu._last_render);self.assertTrue(gpu._terminal_depth_closed)
            self.assertEqual(self.render(layer=self.layer).tobytes(),expected)
            self.assertEqual(probe.stats['allocations'],2)
            self.assertEqual(probe.stats['rgba_allocations'],2)

    def test_transfer_extent_and_actual_storage_bound(self):
        for bad in ((-1,0,2,2),(0,-1,2,2),(0,0,-2,-2),(959,0,2,1),(0,810,1,1)):
            with self.assertRaises(ValueError):transfer_size(gpu.out.size,bad,3)
        self.assertEqual(transfer_size(gpu.out.size,(331,271,301,270),3),301*270*3)
        from types import SimpleNamespace
        probe=ReadbackProbe(gpu,'queued')
        probe.buffer=SimpleNamespace(size=1)
        with patch.object(gpu.gl.Framebuffer,'read_into',side_effect=AssertionError('must not issue transfer')):
            with self.assertRaisesRegex(ValueError,'storage'):
                probe.submit(gpu.out,{'components':3,'alignment':1})

    def test_discard_retires_both_even_if_release_fails(self):
        from unittest.mock import Mock
        probe=ReadbackProbe(gpu,'paired')
        a,b=Mock(),Mock()
        a.release.side_effect=RuntimeError('injected release')
        probe.buffer,probe.rgba_buffer=a,b
        with self.assertRaisesRegex(RuntimeError,'release'):
            probe.discard()
        a.release.assert_called_once();b.release.assert_called_once()
        self.assertIsNone(probe.buffer);self.assertIsNone(probe.rgba_buffer)

    def test_terminal_preserves_original_failure_if_cleanup_errors(self):
        probe=ReadbackProbe(gpu,'queued')
        discard=probe.discard
        def cleanup():
            discard()
            raise RuntimeError('injected cleanup failure')
        with probe.installed():
            with patch.object(gpu,'_finish_overlay',side_effect=ValueError('original overlay failure')),patch.object(probe,'discard',cleanup):
                with self.assertRaisesRegex(ValueError,'original overlay failure'):
                    self.render(layer=self.layer)
            self.assertIsNone(gpu._last_render);self.assertTrue(gpu._terminal_depth_closed)
            self.assertIsNone(probe.pending);self.assertIsNone(probe.buffer)

if __name__=='__main__':unittest.main()
