"""L0 performance contracts + fault-injection TDD for the performance microscope.

    python tests/test_perf_contract.py        # ~5 s, no Blender, no browser

Part 1 verifies that the deterministic operation-count ceilings in perf/contracts.json
hold on the real render pipeline (synthetic fixture, no Blender needed).

Part 2 proves the sentinel actually catches architecture regressions: we inject five
deliberate performance faults and require check_l0() to report the affected scenario:

  1. dropped viewport cache     -> a static frame re-renders and re-uploads the mesh
  2. duplicated full-screen pass -> every frame pays an extra scene render
  3. per-frame history rescan   -> every frame re-scans data()/camera() over all steps
  4. font cache cleared per draw -> fonts are reloaded over and over
  5. snapshot re-parsed per frame-> mesh.json is read and json.loads()'d every frame

Part 3 keeps the budget envelope honest: L0 + L1 hard budgets must stay inside 60 s.
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "perf"))
sys.path.insert(0, str(ROOT / "engine"))

import perf_probe as pp  # noqa: E402


class PerfContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="perf-contract-")
        cls.fixture = Path(cls._tmp.name)
        pp.write_fixture(cls.fixture)
        cls.cut, cls.perf = pp.load_cut(cls.fixture)
        import gpu
        import film
        cls.gpu = gpu
        cls.film = film
        cls.contracts = pp.load_contracts()
        cls.baseline = None

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def baseline_results(self):
        if type(self).baseline is None:
            type(self).baseline = pp.run_l0(str(self.fixture))
        return type(self).baseline

    def violations(self, scenario, measured):
        results = {k: v for k, v in self.baseline_results().items() if k != scenario}
        results[scenario] = measured
        return pp.check_l0(results, self.contracts)

    # ---- Part 1: baseline contracts -------------------------------------------------

    def test_baseline_contracts_hold(self):
        self.assertIsNotNone(self.contracts, "perf/contracts.json is missing; run perf_probe --init-contracts")
        results = self.baseline_results()
        violations = pp.check_l0(results, self.contracts)
        self.assertEqual(violations, [], "baseline violates its own op-count ceilings")
        # the fixture must actually exercise the paths we think it does
        self.assertEqual(results["_import"]["snapshot.file_parse"], 1)
        self.assertGreater(results["distinct_frames"]["counters"]["history.scan_steps"], 0)
        self.assertEqual(results["magnifier_frame"]["counters"]["film.magnifier"], 1)

    def test_contracts_cover_all_scenarios_with_targets(self):
        names = set(self.contracts["scenarios"])
        self.assertTrue({"static_shot", "camera_only", "distinct_frames", "hero_frame",
                         "magnifier_frame", "font_warm", "snapshot_frames"} <= names)
        for name, spec in self.contracts["scenarios"].items():
            self.assertIn("targets", spec, name)
            self.assertIn("ceilings", spec, name)

    def test_camera_motion_does_not_repack_material_geometry(self):
        gpu = self.gpu
        gpu.reset_upload_cache()
        self.perf.reset()
        rows = pp._cube_rows_for_film(self.fixture)
        for n in range(5):
            right, up, eye = pp.camera_basis(n)
            gpu.render(rows, right, up, eye, (480,405), 180, (.3,.4,.5), 0, 0, 1, [],
                       palette=[(.1,.1,.1), (.8,.2,.3)])
        self.assertEqual(self.perf.get("gpu.render"), 5)
        self.assertEqual(self.perf.get("gpu.material_pack"), 1)

    def test_owned_frozen_geometry_reuses_packing_not_pixels(self):
        import numpy as np
        gpu=self.gpu
        rows=pp._cube_rows_for_film(self.fixture)
        palette=((.1,.2,.3),(.7,.8,.9))
        def pictures(source):
            return [gpu.render(source, *pp.camera_basis(k), (480,405), 180,
                               (.3,.4,.5), 0,0,1,[],palette=palette).tobytes()
                    for k in range(3)]
        gpu.reset_upload_cache()
        expected=pictures(rows)
        for row in rows:row.setflags(write=False)
        frozen=gpu._certify_rows(rows)
        try:
            gpu.reset_upload_cache();self.perf.reset()
            self.assertEqual(pictures(frozen),expected)
            self.assertEqual(self.perf.get("gpu.mesh_pack"),1)
            self.assertEqual(self.perf.get("gpu.mesh_pack_hit"),2)
            self.assertEqual(self.perf.get("gpu.render"),3)
            self.assertEqual(self.perf.get("gpu.material_pack"),1)
            # Reset must invalidate the packing identity as well as GL upload state.
            gpu.reset_upload_cache();self.perf.reset()
            pictures(frozen)
            self.assertEqual(self.perf.get("gpu.mesh_pack"),1)
        finally:
            gpu.reset_upload_cache()

    def test_certified_rows_are_immutable_snapshots(self):
        import numpy as np
        gpu=self.gpu
        for dtype in ('f','d'):
            for order in ('C','F'):
                source=np.array([[0,1,2,3,4,5,6,7],[8,9,10,11,12,13,14,15]],dtype=dtype,order=order)
                source.setflags(write=False)
                frozen=gpu._certify_rows([source])
                gpu.reset_upload_cache()
                original=gpu._pack_rows(frozen,True)
                with self.assertRaises(ValueError):
                    frozen[0].setflags(write=True)
                with self.assertRaises(ValueError):
                    frozen[0].base.setflags(write=True)
                source.setflags(write=True)
                source[0,0]=123
                source[0,7]=2
                source.setflags(write=False)
                self.assertIs(gpu._pack_rows(frozen,True),original)
                self.assertEqual(float(frozen[0][0,0]),0)
                recertified=gpu._certify_rows([source])
                self.assertEqual(gpu._pack_rows(recertified,True),gpu._pack_rows([source],True))
                self.assertNotEqual(gpu._pack_rows(recertified,True),original)
        gpu.reset_upload_cache()

    def test_immutable_backing_does_not_freeze_numpy_metadata(self):
        import numpy as np
        gpu=self.gpu
        source=np.arange(16,dtype='d').reshape(2,8).copy()
        source.setflags(write=False)
        frozen=gpu._certify_rows([source])
        try:
            gpu.reset_upload_cache()
            old=gpu._pack_rows(frozen,True)
            frozen[0].shape=(1,16)
            updated=gpu._pack_rows(frozen,True)
            self.assertEqual(updated,gpu._pack_rows(list(frozen),True))
            self.assertNotEqual(old,updated)
        finally:
            gpu.reset_upload_cache()

    def test_readonly_alias_is_not_a_frozen_geometry_owner(self):
        import numpy as np
        gpu=self.gpu
        base=pp._cube_rows_for_film(self.fixture)[0].copy()
        view=base.view()
        view.setflags(write=False)
        source=gpu._certify_rows([view])
        gpu.reset_upload_cache();self.perf.reset()
        try:
            old=pp.render_call(gpu,source).tobytes()
            base[:,0]+=2
            new=pp.render_call(gpu,source).tobytes()
            self.assertNotEqual(old,new)
            self.assertEqual(self.perf.get("gpu.mesh_pack"),2)
            self.assertEqual(self.perf.get("gpu.mesh_pack_hit"),0)
        finally:
            gpu.reset_upload_cache()

    def test_lazy_depth_skips_unconsumed_exact_hits_only(self):
        gpu=self.gpu
        rows=pp._cube_rows_for_film(self.fixture)
        def draw(**kwargs):
            return gpu.render(rows,*pp.camera_basis(0),(480,405),180,
                              (.3,.4,.5),0,0,1,[],**kwargs)
        try:
            with patch.object(gpu,"_LAZY_DEPTH_ENABLED",True),patch.object(gpu.mesh,"render",wraps=gpu.mesh.render) as raster:
                gpu.reset_upload_cache();self.perf.reset()
                original=draw(reuse_live=True,defer_depth=True)
                for _ in range(3):
                    self.assertEqual(draw(reuse_live=True,defer_depth=True).tobytes(),original.tobytes())
                self.assertEqual(raster.call_count,1)
                self.assertEqual(self.perf.get("gpu.scene_depth_build"),1)
                self.assertEqual(self.perf.get("gpu.lazy_depth_deferred"),3)
                self.assertEqual(self.perf.get("gpu.lazy_depth_discarded"),2)
                # No explicit internal authorization -> old eager behavior.
                self.assertEqual(draw(reuse_live=True).tobytes(),original.tobytes())
                self.assertEqual(raster.call_count,2)
                self.assertIsNone(gpu._pending_depth)
                self.assertEqual(draw(defer_depth=True).tobytes(),original.tobytes())
                self.assertEqual(raster.call_count,3)
        finally:
            gpu.reset_upload_cache()

    def test_lazy_depth_restores_both_passes_from_frozen_inputs_and_crop(self):
        import numpy as np
        gpu=self.gpu
        rows=pp._cube_rows_for_film(self.fixture)
        palette=((.1,.2,.3),(.7,.8,.9))
        origin=np.array([480.,405.])
        basis=tuple(np.asarray(v,dtype='d') for v in pp.camera_basis(0))
        crop=(350,280,610,540)
        points=np.array([[-.7,0,0],[.7,0,0],[-.7,0,1],[.7,0,1]],dtype='d')
        edges=np.array([[0,1],[2,3]])
        def draw(reuse=True,defer=True,crop_arg=crop):
            return gpu.render(rows,*basis,origin,180,(.3,.4,.5),0,0,1,[],
                              palette=palette,crop=crop_arg,reuse_live=reuse,defer_depth=defer)
        def overlay(im,selected=1):
            gpu.overlay(im,points,edges,[],[[],[selected],[]],"EDGE",crop=crop)
            return im.tobytes()
        try:
            gpu.reset_upload_cache()
            oracle=draw(False,False);raw=oracle.tobytes()
            first=overlay(oracle);second=overlay(oracle,0)
            gpu.reset_upload_cache();self.perf.reset()
            with patch.object(gpu,"_LAZY_DEPTH_ENABLED",True):
                draw()
                cached=draw()
                self.assertEqual(cached.tobytes(),raw)
                self.assertEqual(self.perf.get("gpu.material_pass"),1)
                self.assertEqual(self.perf.get("gpu.scene_depth_build"),1)
                origin[0]+=67;basis[0][0]+=1;rows[0][:,0]+=3
                self.assertEqual(overlay(cached),first)
                self.assertEqual(self.perf.get("gpu.material_pass"),2)
                self.assertEqual(self.perf.get("gpu.lazy_depth_materialized"),1)
                self.assertIsNone(gpu._pending_depth)
                self.assertEqual(overlay(cached,0),second)
                self.assertEqual(self.perf.get("gpu.material_pass"),2)
                self.assertEqual(self.perf.get("gpu.scene_depth_build"),2)
        finally:
            gpu.reset_upload_cache()

    def test_lazy_depth_still_preserves_first_overlay_depth_writes(self):
        import numpy as np
        from PIL import Image
        gpu=self.gpu
        basis=((1.,0.,0.),(0.,1.,0.),(0.,0.,1.))
        near=np.array([[-.7,0,1],[.7,0,1]],dtype='d')
        far=near.copy();far[:,2]=0
        edges=np.array([[0,1]])
        def draw(reuse=False,defer=False):
            return gpu.render([], *basis,(480,405),180,(.3,.4,.5),0,0,1,[],reuse_live=reuse,defer_depth=defer)
        def paint(points):
            im=Image.new('RGB',gpu.out.size,(100,100,100))
            gpu.overlay(im,points,edges,[],[[],[0],[]],'EDGE')
            return im.tobytes()
        try:
            gpu.reset_upload_cache();draw();expected=paint(near);hidden=paint(far)
            draw();visible=paint(far);self.assertNotEqual(hidden,visible)
            with patch.object(gpu,"_LAZY_DEPTH_ENABLED",True):
                gpu.reset_upload_cache();self.perf.reset()
                draw(True,True);self.assertEqual(paint(near),expected)
                draw(True,True)
                self.assertEqual(self.perf.get("gpu.scene_depth_build"),1)
                self.assertEqual(paint(near),expected)
                self.assertEqual(self.perf.get("gpu.overlay_cache_hit"),1)
                self.assertEqual(paint(far),hidden)
                self.assertEqual(self.perf.get("gpu.scene_depth_build"),2)
                self.assertEqual(self.perf.get("gpu.lazy_depth_materialized"),1)
        finally:
            gpu.reset_upload_cache()

    def test_lazy_depth_reset_failure_and_resource_replacement_fail_closed(self):
        import numpy as np
        gpu=self.gpu
        rows=pp._cube_rows_for_film(self.fixture)
        points=np.array([[-.7,0,0],[.7,0,0]],dtype='d')
        edges=np.array([[0,1]])
        def draw(reuse=True,crop=None):
            return gpu.render(rows,*pp.camera_basis(0),(480,405),180,
                              (.3,.4,.5),0,0,1,[],palette=((.1,.2,.3),(.7,.8,.9)),
                              crop=crop,reuse_live=reuse,defer_depth=True)
        def paint(im):gpu.overlay(im,points,edges,[],[[],[0],[]],"EDGE")
        try:
            with patch.object(gpu,"_LAZY_DEPTH_ENABLED",True):
                gpu.reset_upload_cache();oracle=draw(False);paint(oracle)
                draw();cached=draw();self.assertIsNotNone(gpu._pending_depth)
                gpu.reset_upload_cache()
                with self.assertRaisesRegex(RuntimeError,"invalid"):paint(cached)
                self.assertIsNone(gpu._pending_depth)
                draw();cached=draw()
                with patch.object(gpu.matmesh,"render",side_effect=RuntimeError("material fault")):
                    with self.assertRaisesRegex(RuntimeError,"material fault"):paint(cached)
                self.assertIsNone(gpu._pending_depth)
                self.assertIsNone(gpu._last_render)
                with self.assertRaisesRegex(RuntimeError,"invalid"):paint(cached)
                recovered=draw();paint(recovered)
                self.assertEqual(oracle.tobytes(),recovered.tobytes())
                draw();cached=draw()
                with patch.object(gpu,"_depth_resources",return_value=(object(),)*len(gpu._depth_resources())):
                    with self.assertRaisesRegex(RuntimeError,"resources changed"):paint(cached)
                self.assertIsNone(gpu._pending_depth)
                draw();cached=draw(crop=(350,280,610,540))
                self.assertIsNone(gpu._pending_depth) # different crop is an exact color miss
                paint(cached)
        finally:
            gpu.reset_upload_cache()

    def test_live_color_reuse_preserves_image_ownership_and_overlay_depth(self):
        import numpy as np
        gpu=self.gpu
        rows=pp._cube_rows_for_film(self.fixture)
        points=np.array([[-.7,0,0],[.7,0,0],[-.7,0,1],[.7,0,1]],dtype='d')
        edges=np.array([[0,1],[2,3]])
        def draw(reuse):
            return gpu.render(rows,*pp.camera_basis(0),(480,405),180,
                              (.3,.4,.5),0,0,1,[],reuse_live=reuse)
        def overlay(im):
            gpu.overlay(im,points,edges,[],[[],[1],[]],'EDGE')
        try:
            gpu.reset_upload_cache()
            expected=draw(False)
            pristine=expected.tobytes()
            overlay(expected)
            shown=expected.tobytes()
            self.assertNotEqual(pristine,shown)
            gpu.reset_upload_cache();self.perf.reset()
            first=draw(True)
            first.putpixel((0,0),(1,2,3))
            second=draw(True)
            self.assertEqual(second.tobytes(),pristine)
            overlay(second)
            self.assertEqual(second.tobytes(),shown)
            third=draw(True)
            self.assertEqual(third.tobytes(),pristine)
            overlay(third)
            self.assertEqual(third.tobytes(),shown)
            self.assertEqual(self.perf.get("gpu.render"),3)
            self.assertEqual(self.perf.get("gpu.fullscreen_cache_hit"),2)
            self.assertEqual(self.perf.get("gpu.fullscreen_draw"),1)
            self.assertEqual(self.perf.get("gpu.readback"),1)
        finally:
            gpu.reset_upload_cache()

    def test_exact_overlay_layer_reuse_keeps_depth_and_base_ownership(self):
        import numpy as np
        from PIL import Image
        gpu=self.gpu
        basis=((1.,0.,0.),(0.,1.,0.),(0.,0.,1.))
        def draw(reuse=True):
            gpu.render([], *basis, (480,405),180,(.3,.4,.5),0,0,1,[],reuse_live=reuse)
        points=np.array([[-.7,0,1],[.7,0,1]],dtype='d')
        back=points.copy();back[:,2]=0
        edges=np.array([[0,1]])
        def overlay(im,p=points,crop=None):
            gpu.overlay(im,p,edges,[],[[],[0],[]],'EDGE',crop=crop)
            return im.tobytes()
        def base(color=(100,100,100)):
            return Image.new('RGB',gpu.out.size,color)
        try:
            # Oracle: two uncached prior depth states. The near overlay writes depth.
            gpu.reset_upload_cache()
            draw(False);expected=overlay(base())
            hidden=overlay(base(),back)
            draw(False);visible=overlay(base(),back)
            self.assertNotEqual(hidden,visible)
            draw(False);other=overlay(base((20,40,60)))
            # Exact same independently regenerated scene and overlay, different base.
            gpu.reset_upload_cache();self.perf.reset()
            draw();first=overlay(base())
            draw();second=overlay(base((20,40,60)))
            self.assertEqual(first,expected)
            self.assertEqual(second,other)
            self.assertEqual(self.perf.get("gpu.overlay_cache_hit"),1)
            self.assertEqual(self.perf.get("gpu.overlay_readback"),1)
            self.assertEqual(self.perf.get("gpu.overlay"),2)
            # A second overlay on same depth generation is not eligible; hit must
            # still perform original depth writes for this following operation.
            self.assertEqual(overlay(base(),back),hidden)
            self.assertEqual(self.perf.get("gpu.overlay_readback"),2)
            # Changing source array in-place cannot reuse old RGBA.
            draw();overlay(base())
            points[:,0]+=.1
            draw();got=overlay(base())
            draw(False);self.assertEqual(overlay(base()),got)
            self.assertEqual(self.perf.get("gpu.overlay_cache_hit"),1)
        finally:
            gpu.reset_upload_cache()

    def test_overlay_cache_exact_crop_and_failure_boundaries(self):
        import numpy as np
        from PIL import Image
        gpu=self.gpu
        basis=((1.,0.,0.),(0.,1.,0.),(0.,0.,1.))
        points=np.array([[.0,0,0],[.6,0,0]],dtype='d')
        edges=np.array([[0,1]])
        def render():
            return gpu.render([], *basis,(480,405),180,(.3,.4,.5),0,0,1,[],reuse_live=True)
        def overlay(crop,sel=None):
            im=render()
            gpu.overlay(im,points,edges,[],[[],[0] if sel is None else sel,[]],"EDGE",crop=crop)
            return im.tobytes()
        try:
            gpu.reset_upload_cache();self.perf.reset()
            a=(390,350,520,450);b=(400,350,530,450)
            first=overlay(a)
            self.assertEqual(first,overlay(a))
            self.assertEqual(self.perf.get("gpu.overlay_cache_hit"),1)
            self.assertNotEqual(first,overlay(b))
            self.assertEqual(self.perf.get("gpu.overlay_cache_hit"),1)
            self.assertEqual(self.perf.get("gpu.overlay_readback"),2)
            # Selection mutates exact content, even within same object.
            sel=[0]
            previous=overlay(b,sel)
            sel.clear()
            self.assertNotEqual(previous,overlay(b,sel))
            count=self.perf.get("gpu.overlay_cache_hit")
            # An invalid/failed overlay must clear eligibility, even if next
            # successful render and overlay would otherwise be identical.
            with self.assertRaises(ValueError):
                overlay((-1,0,20,20),sel)
            overlay(b,sel)
            self.assertEqual(self.perf.get("gpu.overlay_cache_hit"),count)
            gpu.reset_upload_cache()
            overlay(b,sel)
            self.assertEqual(self.perf.get("gpu.overlay_cache_hit"),count)
        finally:
            gpu.reset_upload_cache()

    def test_overlay_float32_draw_equivalence_is_not_a_crop_identity(self):
        import numpy as np
        gpu=self.gpu
        basis=((1.,0.,0.),(0.,1.,0.),(0.,0.,1.))
        a=np.array([[100-1e-8,0,0],[110-1e-8,1,0]],dtype='d')
        b=np.array([[100+1e-8,0,0],[110+1e-8,1,0]],dtype='d')
        edges=np.array([[0,1]])
        self.assertEqual(a.astype('f').tobytes(),b.astype('f').tobytes())
        def draw(points):
            im=gpu.render([], *basis,(400,300),1,(.3,.4,.5),0,0,1,[],reuse_live=True)
            window=gpu._overlay_window(im,points)
            gpu.overlay(im,points,edges,[],[[],[0],[]],"EDGE")
            return window
        try:
            gpu.reset_upload_cache();self.perf.reset()
            first=draw(a)
            second=draw(b)
            self.assertNotEqual(first,second)
            self.assertEqual(self.perf.get("gpu.overlay_cache_hit"),0)
            self.assertEqual(self.perf.get("gpu.overlay_readback"),2)
        finally:
            gpu.reset_upload_cache()

    def test_overlay_cache_independent_of_color_and_disabled_by_budget(self):
        import numpy as np
        gpu=self.gpu
        points=np.array([[-.5,0,0],[.5,0,0]],dtype='d')
        edges=np.array([[0,1]])
        def draw():
            im=gpu.render([], *pp.camera_basis(0),(480,405),180,(.3,.4,.5),0,0,1,[],reuse_live=True)
            gpu.overlay(im,points,edges,[],[[],[0],[]],"EDGE")
            return im.tobytes()
        try:
            with patch.object(gpu,"_COLOR_CACHE_ENABLED",False):
                gpu.reset_upload_cache();self.perf.reset()
                oracle=draw()
                self.assertEqual(oracle,draw())
                self.assertEqual(self.perf.get("gpu.fullscreen_draw"),2)
                self.assertEqual(self.perf.get("gpu.overlay_cache_hit"),1)
                self.assertEqual(self.perf.get("gpu.overlay_readback"),1)
            for attr,value in (("_OVERLAY_CACHE_ENABLED",False),("_OVERLAY_KEY_LIMIT",0),("_OVERLAY_SCENE_LIMIT",-1)):
                with patch.object(gpu,attr,value):
                    gpu.reset_upload_cache();self.perf.reset()
                    self.assertEqual(oracle,draw())
                    self.assertEqual(oracle,draw())
                    self.assertEqual(self.perf.get("gpu.overlay_cache_hit"),0)
                    self.assertEqual(self.perf.get("gpu.overlay_readback"),2)
        finally:
            gpu.reset_upload_cache()

    def test_live_render_key_rejects_changed_inputs_and_failed_overlay(self):
        import numpy as np
        gpu=self.gpu
        rows=pp._cube_rows_for_film(self.fixture)
        def draw(k=0,*,palette=(),crop=None,reuse=True):
            return gpu.render(rows,*pp.camera_basis(k),(480,405),180,
                              (.3,.4,.5),0,0,1,[],palette=palette,crop=crop,
                              reuse_live=reuse)
        try:
            gpu.reset_upload_cache();self.perf.reset()
            a=draw().tobytes()
            draw(1);self.assertEqual(draw().tobytes(),a)
            draw(palette=((.1,.2,.3),(.7,.8,.9)))
            draw(crop=(350,280,610,540));self.assertEqual(draw().tobytes(),a)
            self.assertEqual(self.perf.get("gpu.fullscreen_cache_hit"),0)
            points=np.array([[-.7,0,0],[.7,0,0]],dtype='d')
            with patch.object(gpu,"_paste_overlay",side_effect=RuntimeError("injected")):
                with self.assertRaises(RuntimeError):
                    gpu.overlay(draw(),points,np.array([[0,1]]),[],[[],[0],[]],'EDGE')
            hits=self.perf.get("gpu.fullscreen_cache_hit")
            self.assertEqual(draw().tobytes(),a)
            self.assertEqual(self.perf.get("gpu.fullscreen_cache_hit"),hits)
            # A failed render must also discard the old immutable pixels.
            with patch.object(gpu,"_image_from_pixels",side_effect=RuntimeError("read failed")):
                with self.assertRaises(RuntimeError):draw(1)
            self.assertEqual(draw().tobytes(),a)
            self.assertEqual(self.perf.get("gpu.fullscreen_cache_hit"),hits)
            draw(reuse=False)
            draw()
            self.assertEqual(self.perf.get("gpu.fullscreen_cache_hit"),hits)
            with patch.object(gpu,"_COLOR_CACHE_ENABLED",False):
                self.assertEqual(draw().tobytes(),a)
                self.assertEqual(draw().tobytes(),a)
            self.assertEqual(self.perf.get("gpu.fullscreen_cache_hit"),hits)
        finally:
            gpu.reset_upload_cache()

    def test_color_key_matches_gl_uniform_bytes_and_material_channels(self):
        import numpy as np
        gpu=self.gpu
        a=pp._cube_rows_for_film(self.fixture)[0].copy()
        palette=((.1,.2,.3),(.7,.8,.9))
        def key(rows,right=(1.,0.,0.),origin=(480.,405.),pal=palette):
            return gpu._prepare_scene(rows,right,(0.,1.,0.),(0.,0.,1.),origin,180.,
                                      (.3,.4,.5),0,0,1,[],palette=pal,reuse_live=True)[-1]
        initial=key([a])
        self.assertIsNotNone(initial)
        # Distinct doubles are identical values to the float uniform.
        self.assertEqual(initial,key([a],origin=(np.nextafter(480.,np.inf),405.)))
        self.assertNotEqual(initial,key([a],right=(1.,-0.,0.)))
        b=a.copy();b[:,7]=1.
        self.assertNotEqual(initial,key([b]))
        self.assertEqual(key([a],pal=()),key([b],pal=()))
        b[0,0]=np.nan
        self.assertIsNone(key([b]))
        gpu.reset_upload_cache()

    def test_equal_crop_hits_but_shifted_same_size_crop_misses(self):
        gpu=self.gpu
        rows=pp._cube_rows_for_film(self.fixture)
        first=(330,270,630,540)
        shifted=(345,270,645,540)
        palette=((.1,.2,.3),(.7,.8,.9))
        def draw(crop,reuse):
            return gpu.render(rows,*pp.camera_basis(0),(480,405),180,
                              (.3,.4,.5),0,0,1,[],palette=palette,
                              crop=crop,reuse_live=reuse)
        try:
            expected=[draw(c,False).tobytes() for c in (first,shifted)]
            self.assertNotEqual(*expected)
            gpu.reset_upload_cache();self.perf.reset()
            self.assertEqual(draw(first,True).tobytes(),expected[0])
            self.assertEqual(draw(first,True).tobytes(),expected[0])
            self.assertEqual(draw(shifted,True).tobytes(),expected[1])
            self.assertEqual(self.perf.get("gpu.fullscreen_cache_hit"),1)
            self.assertEqual(self.perf.get("gpu.fullscreen_draw"),2)
            self.assertEqual(self.perf.get("gpu.render"),3)
        finally:
            gpu.reset_upload_cache()

    def test_live_color_hit_rebuilds_depth_written_by_previous_overlay(self):
        import numpy as np
        gpu=self.gpu
        args=([],(1.,0.,0.),(0.,1.,0.),(0.,0.,1.),(480.,405.),60.,
              (.7,.7,.7),0,0,0,[])
        def mark(im,z):
            gpu.overlay(im,np.array([[0.,0.,z]],np.float64),
                        np.empty((0,2),int),[],[[0],[],[]],'VERT')
        try:
            gpu.reset_upload_cache()
            expected=gpu.render(*args)
            pristine=expected.tobytes()
            mark(expected,0.)
            self.assertNotEqual(expected.tobytes(),pristine)
            gpu.reset_upload_cache();self.perf.reset()
            first=gpu.render(*args,reuse_live=True)
            mark(first,1.)
            next_image=gpu.render(*args,reuse_live=True)
            self.assertEqual(next_image.tobytes(),pristine)
            mark(next_image,0.)
            self.assertEqual(next_image.tobytes(),expected.tobytes())
            self.assertEqual(self.perf.get("gpu.fullscreen_cache_hit"),1)
            self.assertEqual(self.perf.get("gpu.render"),2)
            self.assertEqual(self.perf.get("gpu.fullscreen_draw"),1)
        finally:
            gpu.reset_upload_cache()

    def test_geometry_buffers_grow_without_changing_pixels(self):
        import numpy as np

        gpu = self.gpu
        # A single visible triangle and enough clipped triangles to exceed the
        # real initial material-buffer capacity. Clipped geometry adds no pixels.
        triangle = np.array([[-.5,-.5,0,0,0,1,1,1],
                             [.5,-.5,0,0,0,1,1,1],
                             [0,.5,0,0,0,1,1,1]], dtype="f")
        clipped = triangle.copy()
        clipped[:, :2] += 100
        mat_limit = gpu.matbuf.size
        copies = mat_limit // (3 * 4 * 4) + 1
        dense = np.vstack((triangle, np.tile(clipped, (copies, 1))))
        buffers = [gpu.buf, gpu.matbuf, gpu.vbo]
        limits = [buffer.size for buffer in buffers]
        palette = ((.1,.1,.1), (.9,.1,.1))
        points = np.asarray(triangle[:, :3], dtype="d")
        edges = np.array([[0,1], [1,2], [0,2]])
        crop = (380,305,580,505)

        def paint(a):
            image = gpu.render([a], (1,0,0), (0,1,0), (0,0,1),
                               (480,405), 170, (.3,.4,.5), 0, 0, 1, [],
                               palette=palette, crop=crop)
            raster = image.tobytes()
            gpu.overlay(image, points, edges, [], [[],[0],[]], "EDGE", crop=crop)
            self.assertNotEqual(raster, image.tobytes(), "overlay was not visible")
            return image.tobytes()

        class InterruptedGrowth:
            @property
            def size(self):
                return buffers[1].size

            def orphan(self, size):
                buffers[1].orphan(size)

            def write(self, payload):
                self_test.assertGreater(self.size, mat_limit)
                self_test.assertGreater(len(payload), mat_limit)
                raise RuntimeError("material write interrupted after growth")

        self_test = self
        gpu.reset_upload_cache()
        try:
            expected = paint(triangle)
            gpu.matbuf = InterruptedGrowth()
            try:
                with self.assertRaisesRegex(RuntimeError, "interrupted after growth"):
                    paint(dense)
            finally:
                gpu.matbuf = buffers[1]
            # The old small payload is no longer in the orphaned store.
            self.assertEqual(paint(triangle), expected)
            self.assertEqual(paint(dense), expected)
            # Force both other VAO-backed buffers to exercise the growth path
            # without rasterizing millions of vertices or drawing a giant overlay.
            gpu.buf.orphan(64)
            gpu.vbo.orphan(16)
            gpu.reset_upload_cache()
            self.assertEqual(paint(dense), expected)
            grown = [buffer.size for buffer in buffers]
            self.assertGreater(grown[1], mat_limit)
            self.assertGreaterEqual(grown[0], len(dense) * 7 * 4)
            self.assertGreaterEqual(grown[2], edges.size * 3 * 4)
            self.assertEqual(paint(dense), expected)
            self.assertEqual([buffer.size for buffer in buffers], grown)
            self.assertEqual(paint(triangle), expected)
            self.assertEqual([buffer.size for buffer in buffers], grown)
        finally:
            for buffer, limit in zip(buffers, limits):
                buffer.orphan(limit)
            gpu.reset_upload_cache()

    def test_background_prunes_outline_without_changing_finished_or_edit_pixels(self):
        gpu = self.gpu
        # Restore the pre-pruning flow in a second GL program without maintaining
        # a separate copy of the entire shader.
        pruned = """  // Tag zero cannot be selected and never receives a mesh outline.
  return color;
 }else{
  // These buffers are nearest-filtered at level zero, including across silhouettes.
  float mid=nmats>1?textureLod(mtex,uv,0.).x:0.;
  vec3 P=plane+eye*data.w;"""
        original_material = "float mid=nmats>1?texture(mtex,uv).x:0.;"
        reference_source = gpu._SCENE_FRAGMENT
        for before, after in (
            (pruned, " }else{\n  vec3 P=plane+eye*data.w;"),
            ("float tag=floor(data.z);", "float tag=floor(data.z);\n " + original_material),
            ("textureLod(tex,uv+off*1.45/vec2(960,810),0.)",
             "texture(tex,uv+off*1.45/vec2(960,810))"),
        ):
            self.assertEqual(reference_source.count(before), 1)
            reference_source = reference_source.replace(before, after, 1)
        reference = gpu.ctx.program(vertex_shader=gpu._SCENE_VERTEX, fragment_shader=reference_source)
        reference_vao = gpu.ctx.vertex_array(reference, [])
        rows = [row.copy() for row in pp._cube_rows_for_film(self.fixture)]
        for row in rows:
            row[:, 7] = 1
        try:
            for angle, finish, selected in ((0,0.,1), (2,2.,0), (3,3.,0)):
                args = (rows, *pp.camera_basis(angle), (482.7,412.9), 170., (.3,.4,.5),
                        finish, selected, 1.,[(0.,0.,.5,.5)])
                palette = [(.1,.1,.1), (.9,.1,.1)]
                with patch.object(gpu,"prog",reference), patch.object(gpu,"vao",reference_vao):
                    gpu.reset_upload_cache()
                    ref = gpu.render(*args,palette=palette)
                gpu.reset_upload_cache()
                actual = gpu.render(*args,palette=palette)
                self.assertEqual(actual.tobytes(), ref.tobytes())
        finally:
            gpu.reset_upload_cache()
            reference_vao.release()
            reference.release()

    def test_magnifier_fragment_window_matches_full_and_restores_next_render(self):
        gpu = self.gpu
        rows = pp._cube_rows_for_film(self.fixture)
        clip = (330,270,630,540)
        args = (rows, *pp.camera_basis(2), (473.8,409.1), 170.,
                (.7,.45,.2), 0., 0., 1., [])
        expected = gpu.render(*args)
        self.perf.reset()
        detail = gpu.render(*args,crop=clip)
        self.assertTrue(expected.crop(clip).tobytes() == detail.crop(clip).tobytes())
        self.assertEqual(self.perf.get("gpu.fullscreen_pixels"),300*270)
        self.assertEqual(self.perf.get("gpu.readback_bytes"),300*270*3)
        self.assertTrue(expected.tobytes() == gpu.render(*args).tobytes())

        class FailedDraw:
            def render(self, **kwargs):
                raise RuntimeError("injected shader failure")

        gpu.out.use()
        gpu.out.clear(1.,0.,1.,1.)
        with patch.object(gpu,"vao",FailedDraw()):
            with self.assertRaisesRegex(RuntimeError, "injected shader failure"):
                gpu.render(*args,crop=clip)
        self.assertTrue(expected.tobytes() == gpu.render(*args).tobytes())

    def test_no_selectable_palette_skips_second_draw_without_losing_depth(self):
        import numpy as np

        gpu = self.gpu
        # Front triangle hides a line behind it. Palette entry zero is only a
        # placeholder; even nonzero per-face slots must not leak into the image.
        a = np.array([[-1., -1., .2, 0, 0, 1, 1, 1],
                      [1., -1., .2, 0, 0, 1, 1, 1],
                      [0., 1., .2, 0, 0, 1, 1, 1]], dtype="f")
        points = np.array([[-.2, 0., -.2], [.2, 0., -.2],
                           [-.2, -.12, .3], [.2, -.12, .3]])
        edges = np.array([[0,1],[2,3]])

        def draw(palette, lines=(0,1)):
            im=gpu.render([a],(1,0,0),(0,1,0),(0,0,1),(480,405),150,
                          (.3,.4,.5),1.,0,1,[],palette=palette)
            if lines:
                shown = edges[list(lines)]
                gpu.overlay(im,points,shown,[],[[],list(range(len(shown))),[]],"EDGE")
            return im.tobytes()

        color = [(.1,.1,.1), (.9,.1,.1)]
        for empty in ([], [(.1,.99,.1)]):
            with self.subTest(palette=empty):
                with patch.object(gpu,"_needs_material_pass",return_value=True):
                    gpu.reset_upload_cache()
                    old = draw(empty)
                gpu.reset_upload_cache()
                actual_color = draw(color)  # Poison the previous material texture.
                self.assertNotEqual(old, actual_color)
                self.perf.reset()
                self.assertTrue(old == draw(empty))
                self.assertEqual(self.perf.get("gpu.material_pass"),0)
                self.assertEqual(self.perf.get("gpu.material_pack"),0)
                self.assertEqual(self.perf.get("gpu.fullscreen_draw"),1)
                self.assertTrue(actual_color == draw(color))
                self.assertEqual(self.perf.get("gpu.material_pass"),1)
                blank = draw(empty,())
                self.assertTrue(draw(empty,(0,)) == blank, "rear edge should be occluded")
                self.assertTrue(draw(empty,(1,)) != blank, "front edge must be visible")

    def test_failed_material_write_does_not_leave_a_stale_cache_hit(self):
        import numpy as np

        gpu = self.gpu
        a = np.array([[-1, -1, 0, 0, 0, 1, 1, 0],
                      [1, -1, 0, 0, 0, 1, 1, 0],
                      [0, 1, 0, 0, 0, 1, 1, 0]], dtype="f")
        b = a.copy()
        b[:, 7] = 1

        def draw(rows):
            return gpu.render([rows], (1, 0, 0), (0, 1, 0), (0, 0, 1),
                              (480, 405), 140, (.3, .3, .3), 1., 0, 0, [],
                              palette=[(.6, .1, .1), (.1, .1, .7)]).tobytes()

        buf = gpu.matbuf

        class InterruptedUpload:
            @property
            def size(self):
                return buf.size

            def orphan(self, size):
                buf.orphan(size)

            def write(self, payload):
                buf.write(payload)
                raise RuntimeError("injected failure after material write")

        gpu.reset_upload_cache()
        try:
            original = draw(a)
            self.assertNotEqual(draw(b), original, "fixture must show a material change")
            self.assertEqual(draw(a), original)
            with patch.object(gpu, "matbuf", InterruptedUpload()):
                with self.assertRaisesRegex(RuntimeError, "injected failure"):
                    draw(b)
            self.assertTrue(draw(a) == original, "material A must be uploaded after interrupted B")
        finally:
            gpu.reset_upload_cache()

    def test_small_overlay_reads_less_without_changing_any_pixel(self):
        import numpy as np
        from PIL import Image

        gpu = self.gpu
        points = np.array([[-.5, -.2, 0], [.52, -.18, 0], [-.06, .64, .05]])
        edges = np.array([[0, 1], [1, 2], [0, 2]])
        faces = [[0, 1, 2]]
        for mode, zoom, origin in (("WIRE", 200., (480., 405.)),
                                   ("VERT", 175., (1.33, 1.7)),
                                   ("FACE", 180., (481.37, 405.69)),
                                   ("EDGE", 160., (956.41, 804.35)),
                                   ("EDGE", 800., (480., 405.))):
            with self.subTest(mode=mode, origin=origin, zoom=zoom):
                gpu.render([], (1,0,0), (0,1,0), (0,0,1), origin, zoom,
                           (.4,.4,.4), 0, 0, 1, [])
                old = Image.new("RGB", (960, 810), (31, 66, 192))
                new = old.copy()
                with patch.object(gpu, "_overlay_window", return_value=None):
                    gpu.overlay(old, points, edges, faces, [[0], [0], [0]], mode)
                gpu.render([], (1,0,0), (0,1,0), (0,0,1), origin, zoom,
                           (.4,.4,.4), 0, 0, 1, [])
                self.perf.reset()
                gpu.overlay(new, points, edges, faces, [[0], [0], [0]], mode)
                self.assertTrue(old.tobytes() == new.tobytes())
                self.assertEqual(self.perf.get("gpu.overlay_readback"), 1)
                size = self.perf.get("gpu.overlay_readback_bytes")
                if zoom < 800:
                    self.assertGreater(size, 0)
                    self.assertLess(size, 1920 * 1620 * 2)
                else:
                    self.assertEqual(size, 1920 * 1620 * 4)

    def test_overlay_crop_preserves_extreme_alpha_and_transparent_rgb(self):
        import numpy as np
        from PIL import Image

        gpu = self.gpu
        gpu.render([], (1,0,0), (0,1,0), (0,0,1), (5.5, 6.25), 10.,
                   (.4,.4,.4), 0, 0, 1, [])
        points = np.array([[-.2,-.3,0], [.5,.5,0]])
        rgba = np.empty((1620,1920,4), dtype=np.uint8)
        rgba[:] = [240,70,160,0]  # transparent pixels intentionally have RGB
        for y in range(0, 24):
            for x in range(0, 20):
                rgba[y,x] = [((x * 37) % 256), ((y * 53) % 256), 189,
                              (0,1,127,254,255)[(x+y)%5]]
        # Test the readback and resampling directly, independent of raster depth.
        gpu.overlay_tex.write(rgba.tobytes(), alignment=1)
        old = Image.new("RGB", (960,810), (13,93,130))
        new = old.copy()
        with patch.object(gpu,"_overlay_window",return_value=None):
            gpu._paste_overlay(old,points)
        self.perf.reset()
        gpu._paste_overlay(new,points)
        self.assertTrue(new.tobytes()==old.tobytes())
        size = self.perf.get("gpu.overlay_readback_bytes")
        self.assertGreater(size,0)
        self.assertLess(size,1920*1620*2)

    def test_magnifier_overlay_reads_bounded_consumer_window(self):
        import numpy as np
        from PIL import Image

        gpu = self.gpu
        points = np.array([[-.7,-.7,0], [.7,-.7,0], [.7,.7,0], [-.7,.7,0]])
        edges = np.array([[0,1], [1,2], [2,3], [3,0], [0,2]])
        faces = [[0,1,2,3]]
        sel = [[0,1], [4], [0]]
        for crop in ((330,270,630,540), (0,0,33,29), (927,783,960,810)):
            for mode in ("WIRE", "FACE", "VERT"):
                with self.subTest(crop=crop, mode=mode):
                    old = Image.new("RGB", (960,810), (31,66,192))
                    new = old.copy()
                    origin = ((crop[0]+crop[2])/2, (crop[1]+crop[3])/2)
                    gpu.render([], (1,0,0), (0,1,0), (0,0,1), origin, 800.,
                               (.4,.4,.4), 0, 0, 1, [])
                    gpu.overlay(old, points, edges, faces, sel, mode)
                    gpu.render([], (1,0,0), (0,1,0), (0,0,1), origin, 800.,
                               (.4,.4,.4), 0, 0, 1, [])
                    self.perf.reset()
                    gpu.overlay(new, points, edges, faces, sel, mode, crop=crop)
                    self.assertNotEqual(old.crop(crop).tobytes(),
                                        Image.new("RGB", old.crop(crop).size, (31,66,192)).tobytes())
                    self.assertEqual(old.crop(crop).tobytes(), new.crop(crop).tobytes())
                    self.assertEqual(self.perf.get("gpu.overlay_readback"), 1)
                    w, h = crop[2]-crop[0], crop[3]-crop[1]
                    self.assertLessEqual(self.perf.get("gpu.overlay_readback_bytes"),
                                         (2*w+8)*(2*h+8)*4)
                    self.assertEqual(new.getpixel((900,700)), (31,66,192))

    def test_overlay_crop_declines_unproven_projection_inputs(self):
        import numpy as np
        from PIL import Image

        gpu = self.gpu
        im = Image.new("RGB", (960, 810))
        for points in (np.array([[float("nan"), 0., 0.]]),
                       np.array([[10001., 0., 0.]]),
                       np.array([[0., 0., 0.]], dtype=np.float32),
                       np.zeros((0, 3))):
            self.assertIsNone(gpu._overlay_window(im, points))
        self.assertIsNone(gpu._overlay_window(Image.new("RGB", (959, 810)), np.zeros((1, 3))))

    def test_dense_camera_history_has_no_per_frame_full_scan(self):
        from camera_track import ViewHistory

        film = self.film
        frame_count = 600
        for count in (12, 48):
            # Deliberately place events on every-several frames to exercise overlap.
            events = [((20. + j, 25. - j / 4), j * .19) for j in range(count)]
            history = ViewHistory((30., 22.), events, film.ease)
            self.perf.reset()
            with patch.object(film, "view_history", history):
                for i in range(frame_count):
                    film.camera(i / 30)
            # Only a small active window may contribute; not 48 visited events per frame.
            visits = self.perf.snapshot()["history.scan_steps"]
            self.assertGreaterEqual(visits, frame_count)
            self.assertLessEqual(visits, frame_count * 3)

    def test_hero_mask_and_sidebar_measurements_are_reused_without_pixel_changes(self):
        cut, gpu = self.cut, self.gpu
        grad, widths = cut._hero_gradient, cut._text_width
        times = [i / 30 for i in range(8)] + [cut.intro + i / 30 for i in range(8)]

        def pictures():
            cut.viewport.cache_clear()
            gpu.reset_upload_cache()
            return [hashlib.sha256(cut.shot(t).tobytes()).digest() for t in times]

        try:
            with patch.object(cut, "_hero_gradient", grad.__wrapped__), \
                 patch.object(cut, "_text_width", widths.__wrapped__):
                cold = pictures()
            grad.cache_clear()
            widths.cache_clear()
            self.assertEqual(pictures(), cold)
            self.assertEqual((grad.cache_info().misses, grad.cache_info().hits), (1, 7))
            self.assertGreater(widths.cache_info().misses, 0)
            self.assertGreater(widths.cache_info().hits, widths.cache_info().misses)
        finally:
            grad.cache_clear()
            widths.cache_clear()
            cut.viewport.cache_clear()
            gpu.reset_upload_cache()

    def test_lessons_reuse_sidebar_without_freezing_progress_or_key_bounce(self):
        from PIL import Image

        cut = self.cut
        i = next(i for i, beats in enumerate(cut.events)
                 if len(beats) > 1 and beats[1].frame - beats[0].frame > 7)
        tick = cut.events[i][0].frame
        frames = [round(cut.at[i] * cut.FPS) + tick + j for j in range(8)]
        canvas = Image.new("RGB", (1440, 810), "#303033")
        cache = cut._lesson_panel
        try:
            def pictures():
                return [cut.shot(n / cut.FPS) for n in frames]

            with patch.object(cut, "viewport", return_value=canvas):
                with patch.object(cut, "_CUSTOM_FONT", True):
                    expected = [im.tobytes() for im in pictures()]
                cache.cache_clear()
                with patch.object(cut, "_CUSTOM_FONT", False):
                    actual = pictures()
            self.assertEqual([im.tobytes() for im in actual], expected)
            self.assertEqual((cache.cache_info().misses, cache.cache_info().hits), (6, 2))
            self.assertNotEqual(actual[0].crop((960, 260, 1440, 810)).tobytes(),
                                actual[5].crop((960, 260, 1440, 810)).tobytes())
            self.assertEqual(actual[5].crop((960, 260, 1440, 810)).tobytes(),
                             actual[7].crop((960, 260, 1440, 810)).tobytes())
            self.assertNotEqual(actual[5].crop((1002, 119, 1397, 123)).tobytes(),
                                actual[7].crop((1002, 119, 1397, 123)).tobytes())
        finally:
            cache.cache_clear()

    def test_movie_transitions_reuse_only_two_exact_anchors(self):
        cut, gpu = self.cut, self.gpu
        frames = sorted({n for anchor in (round(cut.intro * 30), round(cut.last * 30))
                         for n in range(anchor - 9, anchor + 2)})

        def render_frames():
            cut.viewport.cache_clear()
            gpu.reset_upload_cache()
            self.perf.reset()
            pixels = [hashlib.sha256(cut.movie_frame(n).tobytes()).digest() for n in frames]
            return pixels, self.perf.snapshot()

        anchor = cut._transition_anchor
        try:
            # This oracle isolates the transition-anchor cache. Disable the
            # independent exact raw-color cache in both arms, preserving the
            # original six-readbacks assertion.
            original_render=gpu.render
            def no_color_reuse(*args,**kwargs):
                kwargs['reuse_live']=False
                return original_render(*args,**kwargs)
            with patch.object(gpu,"render",no_color_reuse):
                with patch.object(cut, "_transition_anchor", cut.shot):
                    expected, old = render_frames()
                anchor.cache_clear()
                actual, new = render_frames()
            self.assertEqual(actual, expected)
            self.assertEqual(old["cut.shot"], len(frames) + 11)
            self.assertEqual(new["cut.shot"], len(frames) + 2)
            self.assertEqual(old["gpu.readback"] - new["gpu.readback"], 6)
            self.assertEqual(anchor.cache_info().currsize, 2)
            original = anchor(cut.last).tobytes()
            blend = cut.movie_frame(round(cut.last * 30) - 1)
            blend.putpixel((0, 0), (1, 2, 3))
            self.assertEqual(anchor(cut.last).tobytes(), original)
            anchor.cache_clear()
            cut.movie_frame(frames[0])
            cut.movie_frame(frames[-1])
            self.assertEqual(anchor.cache_info().currsize, 0)
        finally:
            anchor.cache_clear()
            cut.viewport.cache_clear()
            gpu.reset_upload_cache()

    # ---- Part 2: fault injection ----------------------------------------------------

    def test_fault_reupload_static_mesh_caught(self):
        """Without viewport reuse and without upload reuse, a static frame re-renders + re-uploads."""
        cut = self.cut
        original_viewport = cut.viewport
        original_render = self.gpu.render

        def uncached_render(*args, **kwargs):
            self.gpu.reset_upload_cache()  # injected regression: no geometry reuse either
            return original_render(*args, **kwargs)

        cut.viewport = original_viewport.__wrapped__  # bypass lru_cache: the injected regression
        self.gpu.render = uncached_render
        try:
            measured = pp.scenario_static_shot(cut, self.perf, frames=5)
        finally:
            cut.viewport = original_viewport
            self.gpu.render = original_render
            self.gpu.reset_upload_cache()
        violations = self.violations("static_shot", measured)
        self.assertTrue(any(v.startswith("static_shot") and "gpu.render" in v for v in violations),
                        violations)
        self.assertTrue(any(v.startswith("static_shot") and "gpu.mesh_upload" in v for v in violations),
                        violations)

    def test_fault_extra_fullscreen_draw_caught(self):
        """Drawing the scene twice per frame (extra full-screen shading pass) must trip the gate."""
        gpu = self.gpu
        original = gpu.render

        def doubled(*args, **kwargs):
            original(*args, **kwargs)
            return original(*args, **kwargs)

        gpu.render = doubled
        try:
            measured = pp.scenario_camera_only(self.perf, gpu, self.fixture, frames=5)
        finally:
            gpu.render = original
        violations = self.violations("camera_only", measured)
        self.assertTrue(any(v.startswith("camera_only") and "gpu.fullscreen_draw" in v
                            for v in violations), violations)

    def test_fault_history_rescan_caught(self):
        """Re-scanning all history steps on every frame must trip the gate."""
        cut, film = self.cut, self.film
        original = cut.frame

        def rescanning_frame(t, view=None):
            film.data(t)       # extra full-history scan
            film.camera(t)     # extra full-history scan
            return original(t, view)

        cut.frame = rescanning_frame
        try:
            measured = pp.scenario_distinct_frames(cut, self.perf, frames=5)
        finally:
            cut.frame = original
        violations = self.violations("distinct_frames", measured)
        self.assertTrue(any(v.startswith("distinct_frames") and "history.scan_steps" in v
                            for v in violations), violations)

    def test_fault_font_reload_caught(self):
        """Clearing the font cache on every text draw must be caught on warm frames."""
        cut, film = self.cut, self.film
        import typeface
        original_cut, original_film = cut.font, film.font

        def reloading_font(size, bold=True):
            # Theme lookup introduced a second cache before the actual factory.
            # Evict both levels to inject the same real reload, not a no-op.
            typeface._resolved_font.cache_clear()
            typeface.font.cache_clear()  # injected regression: reload typeface every draw
            return original_film(size, bold)

        cut.font = reloading_font
        film.font = reloading_font
        try:
            measured = pp.scenario_static_shot(cut, self.perf, frames=5)
        finally:
            cut.font, film.font = original_cut, original_film
        violations = self.violations("static_shot", measured)
        self.assertTrue(any(v.startswith("static_shot") and "font.load" in v for v in violations),
                        violations)

    def test_fault_snapshot_reparse_caught(self):
        """Re-reading and parsing mesh.json on every frame must trip the gate."""
        cut, film = self.cut, self.film
        original = cut.frame
        mesh_path = Path(film.out) / "mesh.json"

        def reparsing_frame(t, view=None):
            json.loads(mesh_path.read_text(encoding="utf8"))  # injected regression
            self.perf.inc("snapshot.file_parse")
            return original(t, view)

        cut.frame = reparsing_frame
        try:
            measured = pp.scenario_distinct_frames(cut, self.perf, frames=5)
        finally:
            cut.frame = original
        violations = self.violations("distinct_frames", measured)
        self.assertTrue(any(v.startswith("distinct_frames") and "snapshot.file_parse" in v
                            for v in violations), violations)

    # ---- Part 3: page stage must not re-render every step just to assert image size ----

    @staticmethod
    def _run_page(fixture, extra_env=None):
        work = Path(tempfile.mkdtemp(prefix="perf-page-"))
        shutil.copytree(fixture, work, dirs_exist_ok=True)
        course = work / "courses" / pp.FIXTURE_COURSE / (pp.FIXTURE_COURSE + ".json")
        code = (
            "import json,runpy,sys;"
            f"sys.path.insert(0,{str(ROOT / 'engine')!r});"
            f"sys.argv=['page.py',{str(course)!r}];"
            "import perf;"
            f"runpy.run_path({str(ROOT / 'engine' / 'page.py')!r},run_name='__main__');"
            "print('PERF='+json.dumps(perf.snapshot(),sort_keys=True))"
        )
        env = {k: v for k, v in os.environ.items()
               if k not in ("PYTHONHOME", "PYTHONPATH", "MOTION_STUDIO_RUN_TRACK",
                            "MOTION_STUDIO_VERIFY_SHOTS")}
        env.update(extra_env or {})
        proc = subprocess.run([sys.executable, "-c", code], cwd=work, env=env,
                              capture_output=True, text=True, timeout=60)
        if proc.returncode != 0:
            raise AssertionError((proc.stderr or proc.stdout)[-2000:])
        line = [x for x in proc.stdout.splitlines() if x.startswith("PERF=")]
        snap = json.loads(line[-1][len("PERF="):])
        return snap, (work / "courses" / pp.FIXTURE_COURSE / "output" / pp.FIXTURE_COURSE)

    def test_page_stage_skips_verify_renders(self):
        """page.py must not re-render every step for a size assert; the debug switch still works."""
        snap, out = self._run_page(self.fixture)
        self.assertEqual(snap.get("page.verify_shot", 0), 0)
        self.assertEqual(snap.get("gpu.render", 0), 1, "only the cover hero should draw")
        self.assertTrue((out / "index.html").is_file())
        debug, _ = self._run_page(self.fixture, {"MOTION_STUDIO_VERIFY_SHOTS": "1"})
        self.assertEqual(debug.get("page.verify_shot", 0), 5)
        self.assertGreaterEqual(debug.get("gpu.render", 0), 6)

    # ---- Part 4: budget envelope ----------------------------------------------------

    def test_budget_envelope_within_60s(self):
        total = pp.L0_BUDGET_S + sum(pp.PROBE_BUDGET.values())
        self.assertLessEqual(total, 60.0, f"L0 + L1 hard budgets = {total}s > 60s")
        self.assertEqual(len(pp.L1_PROBES), 8)


if __name__ == "__main__":
    unittest.main(verbosity=2)
