"""Independent synthetic guard tests; retained native recompose is external evidence."""
import copy, hashlib, json, math, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from arachne_director_verify import STATIC_SCRIM,_static_header_assets,_verify_static_header_pixels,_verify_empty_static_header

class StaticHeaderTest(unittest.TestCase):
    def test_exact_glyph_derived_mask_and_pixel_tampering(self):
        # Synthetic unit fixtures use Pillow's lossless decoder. The actual
        # renderer/verifier still uses independently installed FFmpeg.
        def fixture_rgba(path, expected, w, h):
            payload=path.read_bytes()
            if hashlib.sha256(payload).hexdigest()!=expected: raise ValueError('fixture digest mismatch')
            with Image.open(path) as im:
                if im.format!='PNG' or im.mode!='RGBA' or im.size!=(w,h): raise ValueError('fixture RGBA extent mismatch')
                return im.tobytes()
        with patch('arachne_director_verify._raw_evidence',side_effect=fixture_rgba), patch('arachne_director_verify.subprocess.check_output',side_effect=FileNotFoundError('ffmpeg intentionally unavailable in pure unit test')):
            self._exercise_synthetic_mask()

    def test_semantic_measured_band_does_not_ignore_actual_header_overlap(self):
        # Geometry may occupy rows 168/169 outside the actual compact mask.
        # The original 170px legacy test remains unchanged; the semantic band
        # still checks its exact pixels both inside and outside the mask.
        w,h=200,180
        glyph=np.zeros((h,w,4),np.uint8);glyph[5:10,10:50]=[215,183,124,255]
        mask=np.zeros_like(glyph);mask[:20,5:55]=[16,29,36,237]
        raw=np.zeros_like(glyph);raw[168:170,0:100]=[244,225,194,255]
        bg=np.zeros((20,w,4),np.uint8);bg[:]=[40,50,60,255]
        a=mask[:20,:,3:4]/255;surface=bg[:,:,:3]*(1-a)+mask[:20,:,:3]*a
        ga=glyph[:20,:,3:4]/255
        actual=np.zeros_like(raw);actual[:20,:,:3]=np.floor(surface*(1-ga)+glyph[:20,:,:3]*ga+.5).astype(np.uint8)
        actual[:20,:,3]=255
        frame={"detailTransition":{}}
        assets=(glyph,mask)
        with patch("arachne_director_verify._pinned_background_band",return_value=bg.tobytes()):
            e,n,gn=_verify_empty_static_header(raw.tobytes(),actual.tobytes(),w,h,assets,frame,Path("."),None,measured_band_only=True)
            self.assertLess(e/n,1);self.assertGreaterEqual(gn,300)
            with self.assertRaisesRegex(ValueError,"native top band"):
                _verify_empty_static_header(raw.tobytes(),actual.tobytes(),w,h,assets,frame,Path("."),None)
            broken=raw.copy();broken[8,20]=[255,255,255,255]
            with self.assertRaisesRegex(ValueError,"native top band"):
                _verify_empty_static_header(broken.tobytes(),actual.tobytes(),w,h,assets,frame,Path("."),None,measured_band_only=True)
            damaged=actual.copy();damaged[2,1,:3]=[1,1,1]
            with self.assertRaisesRegex(ValueError,"outside measured mask"):
                _verify_empty_static_header(raw.tobytes(),damaged.tobytes(),w,h,assets,frame,Path("."),None,measured_band_only=True)

    def _exercise_synthetic_mask(self):
        w,h=1280,720
        glyph=np.zeros((h,w,4),np.uint8);glyph[12:43,18:100]=[215,183,124,255];glyph[18:36,120:200]=[141,162,166,255];glyph[18:36,1040:1250]=[141,162,166,255]
        boxes=[[18,12,199,42],[1040,18,1249,35]]
        yy,xx=np.ogrid[:h,:w];expected=np.zeros((h,w),np.uint8)
        for l,t,r,b in boxes:
            dx=np.maximum(0,np.maximum(l-4-xx,xx-r-4));dy=np.maximum(0,np.maximum(t-4-yy,yy-b-4))
            u=np.maximum(0,1-np.hypot(dx,dy)/18);expected=np.maximum(expected,np.floor(237*u*u*(3-2*u)+.5).astype(np.uint8))
        mask=np.zeros_like(glyph);mask[:,:,3]=expected;mask[:,:,:3][expected>0]=[16,29,36]
        header={'title':'Weather','credit':'Dot','theme':'Chapter 7','operation':'','status':'','keys':[],'detail':'','cue':'','value':''}
        sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)
            (out/'static-header.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg"><text>Weather</text><text>Dot</text><text>Chapter 7</text></svg>')
            Image.fromarray(glyph).save(out/'static-header.png');Image.fromarray(mask).save(out/'static-header-mask.png')
            evidence={'policy':STATIC_SCRIM['policy'],'boxes':boxes,'glyphPixels':int((glyph[:,:,3]>0).sum()),'glyphMaxY':42,'minGlyphAlpha':237,'affectedPixels':int((expected>0).sum()),'maxY':int(np.where(expected>0)[0].max()),'margin':4,'halo':18,'layout':{'policy':'pinned-raster-credit-gap-v1','gap':12,'titleBounds':[18,12,99,42],'creditBounds':[120,18,199,35],'themeBounds':[1040,18,1249,35],'titleCreditGap':20,'creditThemeGap':840},'header':header,'svgSha256':sha(out/'static-header.svg'),'rasterSha256':sha(out/'static-header.png'),'maskSha256':sha(out/'static-header-mask.png')}
            m={'hudBackdrop':STATIC_SCRIM,'hudPresentation':'static-floating-hud-v1','staticHeader':evidence,'frames':[{'hud':{'header':header}}]}
            assets=_static_header_assets(m,out,w,h)
            raw=np.empty((h,w,4),np.uint8);raw[:]=[244,225,194,255]
            a=expected[:,:,None]/255;surface=raw[:,:,:3]*(1-a)+mask[:,:,:3]*a
            ga=glyph[:,:,3:4]/255;image=raw.copy();image[:,:,:3]=np.floor(surface*(1-ga)+glyph[:,:,:3]*ga+.5).astype(np.uint8)
            e,n,c=_verify_static_header_pixels(raw.tobytes(),image.tobytes(),w,h,assets)
            self.assertLess(e/n,.5);self.assertGreater(c,100)
            wrong=image.copy();wrong[65:160,200:1000,:3]=[1,1,1]
            ee,nn,_=_verify_static_header_pixels(raw.tobytes(),wrong.tobytes(),w,h,assets)
            self.assertGreater(ee/nn,3)
            q=copy.deepcopy(m);q['frames'][0]['hud']['header']['operation']='fabricated'
            with self.assertRaises(ValueError):_static_header_assets(q,out,w,h)
            mask[80:120,500:900,3]=1;Image.fromarray(mask).save(out/'static-header-mask.png');evidence['maskSha256']=sha(out/'static-header-mask.png')
            with self.assertRaisesRegex(ValueError,'glyph-derived mask'):_static_header_assets(m,out,w,h)

if __name__=='__main__':unittest.main()
