# test-suite: unit
"""Synthetic pixel contract controls; not a native rendering claim."""
import copy,sys,tempfile,unittest
from pathlib import Path
from PIL import Image,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from arachne_anchor_probe import verify_chapter_pixels,verify_dimension_popup,verify_grid_pixel
from arachne_director_verify import _verify_chapter_rasters
from arachne_v8_bundle import sha

class GridPixelProof(unittest.TestCase):
    def test_opaque_foreground_is_not_a_recovered_target(self):
        import numpy as np
        frame={'step':2,'anchorMethod':'projected-grid-native-first-hit-v1',
               'screenAnchor':[64.5/128,36.5/72],
               'actualCamera':{'projection':'perspective','eye':[0,0,2],
                               'target':[0,0,0],'up':[0,1,0],'fov':42}}
        im=Image.new('RGBA',(128,72))
        im.putpixel((64,36),(255,255,255,255))
        triangles=np.array([[[-1,-1,z],[1,-1,z],[0,1,z]] for z in (1,0)],float)
        def geometry(front):
            return triangles,np.array([front,2]),np.ones(2,bool),np.zeros(2,bool)
        with self.assertRaisesRegex(ValueError,'blocked'):
            verify_grid_pixel(frame,im,geometry(1),set())
        # A future blocker is outside the current prefix. Raster evidence is
        # still required on every call, even when the ray result is cached.
        checked=set()
        verify_grid_pixel(frame,im,geometry(3),checked)
        im.putpixel((64,36),(255,255,255,0))
        with self.assertRaisesRegex(ValueError,'native raster'):
            verify_grid_pixel(frame,im,geometry(3),checked)

class DenseDimensionProof(unittest.TestCase):
    def setUp(self):
        self.step={'params':{'size':[.133,.278,.2119],'bevel':.001}}
        values=['Y-up m','X0.133','Y0.278','Z0.2119','圆角0.001'];title=['新增','程序化操作']
        self.r=[24,457,146,624];self.r[3]=self.r[1]+20+21*(len(title)+len(values))
        self.f={'hud':{'nativePopupRegion':{'region':[24,80,1256,666]},'popups':[{
            'kind':'dimensions','mode':'floating-card','rect':self.r,'layout':'compact-native-dimension-rail',
            'sourceValue':'尺寸 0.133 × 0.278 × 0.2119 m · 圆角 0.001 m','value':'尺寸 0.133 × 0.278 × 0.2119 m · 圆角 0.001 m',
            'compact':{'titleLines':title,'valueLines':values,'sourceScale':1,'minFontPx':15,'guardPaddingPx':12,'axisBasis':'native Y-up'}}]}}
        self.im=Image.new('RGBA',(1280,720));self.cm=Image.new('RGB',(1280,720),'#12222a')
        draw=ImageDraw.Draw(self.cm)
        for i in range(len(title)+len(values)):draw.rectangle((40,self.r[1]+10+i*21,48,self.r[1]+17+i*21),fill='#8fe1cf')
    def test_positive_contract_and_no_claim_for_absence(self):
        self.assertTrue(verify_dimension_popup(self.f,self.step,self.im,self.cm))
        self.f['hud']['popups'][0].update(rect=None,mode='suppressed-no-safe-space')
        self.assertFalse(verify_dimension_popup(self.f,self.step,self.im,self.cm))
    def test_ring_inner_radius_and_historical_label_share_verified_numeric_rows(self):
        self.step['params'].update(shape='ring',bevel=0,radius=.033)
        d=self.f['hud']['popups'][0]
        for label in ('内半径','轮廓半径'):
            v='尺寸 0.133 × 0.278 × 0.2119 m · '+label+' 0.033 m'
            d.update(sourceValue=v,value=v)
            d['compact']['valueLines']=['Y-up m','X0.133','Y0.278','Z0.2119',label,'0.033']
            d['rect'][1]=420;d['rect'][3]=420+20+21*(len(d['compact']['titleLines'])+len(d['compact']['valueLines']))
            draw=ImageDraw.Draw(self.cm)
            for i in range(8):draw.rectangle((40,430+i*21,48,437+i*21),fill='#8fe1cf')
            self.assertTrue(verify_dimension_popup(self.f,self.step,self.im,self.cm))
        d['sourceValue']=d['value']=d['value'].replace('轮廓半径','内半径')
        d['compact']['valueLines'][4]='内半径';self.step['params']['shape']='cube'
        with self.assertRaisesRegex(ValueError,'inner radius requires source ring'):
            verify_dimension_popup(self.f,self.step,self.im,self.cm)

    def test_reported_region_cannot_extend_card_past_frame(self):
        self.f['hud']['nativePopupRegion']['region'][2]=1500
        self.r[0],self.r[2]=1190,1312
        self.cm.paste(self.cm.crop((24,457,146,624)),(1190,457))
        with self.assertRaisesRegex(ValueError,'outside native frame'):
            verify_dimension_popup(self.f,self.step,self.im,self.cm)

    def test_hidden_rgb_cannot_prove_visible_glyphs(self):
        self.cm.putalpha(255)
        self.assertTrue(verify_dimension_popup(self.f,self.step,self.im,self.cm))
        # Preserve the original RGB values while hiding just the first row.
        self.cm.paste((143,225,207,0),(40,467,49,475))
        with self.assertRaisesRegex(ValueError,'no visible rendered glyph'):
            verify_dimension_popup(self.f,self.step,self.im,self.cm)

    def test_each_row_requires_five_interior_pixels(self):
        draw=ImageDraw.Draw(self.cm)
        draw.rectangle((24,457,145,481),fill='black')
        draw.line((40,467,43,467),fill='white')
        with self.assertRaisesRegex(ValueError,'no visible rendered glyph'):
            verify_dimension_popup(self.f,self.step,self.im,self.cm)
        self.cm.putpixel((44,467),(70,115,100))
        self.assertTrue(verify_dimension_popup(self.f,self.step,self.im,self.cm))

    def test_negative_wrong_values_hidden_text_and_model_overlap(self):
        t=copy.deepcopy(self.f);t['hud']['popups'][0]['compact']['valueLines'][1]='X0.333'
        with self.assertRaises(ValueError):verify_dimension_popup(t,self.step,self.im,self.cm)
        black=Image.new('RGB',self.cm.size)
        with self.assertRaises(ValueError):verify_dimension_popup(self.f,self.step,self.im,black)
        self.im.putpixel((151,500),(0,0,0,255))
        with self.assertRaises(ValueError):verify_dimension_popup(self.f,self.step,self.im,self.cm)

    def test_chapter_requires_raw_opacity_and_native_dimensions(self):
        pixel=(600,520)
        self.im.putpixel(pixel,(20,30,40,249))
        with self.assertRaisesRegex(ValueError,'opaque native raster'):
            verify_chapter_pixels(self.f,self.step,self.im,self.cm,pixel)
        self.im.putpixel(pixel,(20,30,40,250))
        self.assertTrue(verify_chapter_pixels(self.f,self.step,self.im,self.cm,pixel))
        popup=self.f['hud']['popups'][0]
        popup['compact'].pop('axisBasis')
        with self.assertRaisesRegex(ValueError,'requires native dimensions'):
            verify_chapter_pixels(self.f,self.step,self.im,self.cm,pixel)
        self.f['hud']['popups'].clear()
        with self.assertRaisesRegex(ValueError,'dimensions missing'):
            verify_chapter_pixels(self.f,self.step,self.im,self.cm,pixel)

    def test_chapter_uses_raw_for_hit_and_transformed_layout_for_clearance(self):
        pixel=(600,520)
        layout=self.im.copy()
        card=tuple(self.f['hud']['popups'][0]['rect'][:2])
        self.im.putpixel(card,(20,30,40,255))
        self.im.putpixel(pixel,(20,30,40,255))
        args=(self.f,self.step,self.im,self.cm,pixel)
        self.assertTrue(verify_chapter_pixels(*args,layout=layout))
        layout.putpixel(card,(20,30,40,255))
        with self.assertRaisesRegex(ValueError,'overlaps'):
            verify_chapter_pixels(*args,layout=layout)
        self.im.putpixel(pixel,(0,0,0,0))
        layout.putpixel(pixel,(20,30,40,255))
        with self.assertRaisesRegex(ValueError,'opaque native raster'):
            verify_chapter_pixels(*args,layout=layout)

    def test_chapter_rejects_suppressed_or_relabelled_dimensions(self):
        pixel=(600,520)
        self.im.putpixel(pixel,(20,30,40,255))
        for changes,reason in [
            (dict(value='X0.333'),'display differs'),
            (dict(layout=None),'layout mismatch'),
            (dict(mode='suppressed-no-safe-space',rect=None),'dimensions missing'),
        ]:
            with self.subTest(reason=reason):
                f=copy.deepcopy(self.f)
                f['hud']['popups'][0].update(changes)
                with self.assertRaisesRegex(ValueError,reason):
                    verify_chapter_pixels(f,self.step,self.im,self.cm,pixel)

    def test_chapter_short_card_requires_source_values_and_visible_parameters_without_hud_fit(self):
        p=self.f['hud']['popups'][0]
        del p['layout'],p['compact']
        p['rect'][3]=p['rect'][1]+55
        self.assertTrue(verify_dimension_popup(self.f,self.step,self.im,self.cm,chapter_view=True))
        blank=Image.new('RGB',self.cm.size)
        hidden=self.cm.copy()
        hidden.putalpha(0)
        for image in (blank,hidden):
            with self.assertRaisesRegex(ValueError,'lacks actual parameter glyphs'):
                verify_dimension_popup(self.f,self.step,self.im,image,chapter_view=True)
        p['sourceValue']=p['value']=p['value'].replace('0.133','0.333')
        with self.assertRaisesRegex(ValueError,'dimensions differ from source'):
            verify_dimension_popup(self.f,self.step,self.im,self.cm,chapter_view=True)

    def test_enclosed_card_cannot_hide_the_name_while_retaining_the_dimensions(self):
        p=self.f['hud']['popups'][0]
        del p['layout'],p['compact']
        p['enclosedTitle']='新增左黄铜冠托 · 圆顶内藏 · 程序化操作'
        l,t,r,_=p['rect']
        p['rect'][3]=t+55
        draw=ImageDraw.Draw(self.cm)
        draw.line((l+10,t+12,r-10,t+12),fill='#8fe1cf')
        self.assertTrue(verify_dimension_popup(self.f,self.step,self.im,self.cm,chapter_view=True))
        self.cm.putalpha(255)
        self.cm.paste((143,225,207,0),(l+9,t+5,l+9+(r-l-18)//3,t+24))
        with self.assertRaisesRegex(ValueError,'lacks visible title glyphs'):
            verify_dimension_popup(self.f,self.step,self.im,self.cm,chapter_view=True)

    def chapter_pair(self,held=False):
        directory=tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        render=Path(directory.name)
        raw=render/('native-hold' if held else 'native-chapter')/'000001.png'
        raw.parent.mkdir()
        pixel=(600,520)
        self.im.putpixel(pixel,(20,30,40,255))
        self.im.save(raw)
        digest=sha(raw)
        frames=[]
        for i in range(2):
            file=f'{i+1:06d}.png'
            self.cm.save(render/file)
            frames.append(dict(self.f,step=1,file=file,nativeCaptureSha256=digest,
                               chapterNativeFile=raw.relative_to(render).as_posix()))
        return (render,dict(width=1280,height=720,frames=frames),dict(steps=[self.step]),
                [(0,pixel),(1,pixel)],[raw] if held else [])

    def test_chapter_raster_reuse_binds_first_file_and_content(self):
        args=self.chapter_pair()
        render,manifest,_,targets,_=args
        raw=render/'native-chapter/000001.png'
        self.assertEqual(_verify_chapter_rasters(*args),[raw])
        targets[1]=(1,(601,520))
        with self.assertRaisesRegex(ValueError,'opaque native raster'):
            _verify_chapter_rasters(*args)
        targets[1]=(1,(600,520))
        manifest['frames'][1]['chapterNativeFile']='native-chapter/000002.png'
        with self.assertRaisesRegex(ValueError,'reference mismatch'):
            _verify_chapter_rasters(*args)
        manifest['frames'][1]['chapterNativeFile']='native-chapter/000001.png'
        self.cm.save(raw)
        with self.assertRaisesRegex(ValueError,'digest mismatch'):
            _verify_chapter_rasters(*args)

    def test_chapter_hold_checks_its_own_glyphs_and_only_reuses_verified_keys(self):
        args=self.chapter_pair(held=True)
        render,_,_,_,keys=args
        self.assertEqual(_verify_chapter_rasters(*args),keys)
        with self.assertRaisesRegex(ValueError,'reference mismatch'):
            _verify_chapter_rasters(*args[:-1],[])
        Image.new('RGB',self.cm.size).save(render/'000002.png')
        with self.assertRaisesRegex(ValueError,'no visible rendered glyph'):
            _verify_chapter_rasters(*args)

    def test_ordinary_exact_alpha_does_not_claim_dimension_card_or_accept_near_opaque(self):
        args=self.chapter_pair()
        render,manifest,_,targets,_=args
        raw=render/'native-chapter/000001.png'
        for f in manifest['frames']:f['hud']={'popups':[]}
        self.assertEqual(_verify_chapter_rasters(*args,ordinary_indices={0,1}),[raw])
        with self.assertRaises(ValueError):_verify_chapter_rasters(*args)
        for alpha in (249,250):
            self.im.putpixel(targets[0][1],(20,30,40,alpha));self.im.save(raw)
            for f in manifest['frames']:f['nativeCaptureSha256']=sha(raw)
            if alpha<250:
                with self.assertRaisesRegex(ValueError,'ordinary exact anchor lacks opaque native raster'):
                    _verify_chapter_rasters(*args,ordinary_indices={0,1})
            else:self.assertEqual(_verify_chapter_rasters(*args,ordinary_indices={0,1}),[raw])

    def test_matching_digest_does_not_excuse_wrong_native_format_mode_or_size(self):
        args=self.chapter_pair()
        render,manifest,_,_,_=args
        raw=render/'native-chapter/000001.png'
        for image,fmt in [(self.im,'TIFF'),(self.im.convert('RGB'),'PNG'),(self.im.crop((0,0,1279,720)),'PNG')]:
            with self.subTest(fmt=fmt,mode=image.mode,size=image.size):
                image.save(raw,format=fmt)
                for f in manifest['frames']:
                    f['nativeCaptureSha256']=sha(raw)
                with self.assertRaisesRegex(ValueError,'invalid chapter native raster'):
                    _verify_chapter_rasters(*args)
if __name__=='__main__':unittest.main()
