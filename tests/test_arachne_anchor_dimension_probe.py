# test-suite: unit
"""Synthetic pixel contract controls; not a native rendering claim."""
import copy,sys,unittest
from pathlib import Path
from PIL import Image,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from arachne_anchor_probe import verify_dimension_popup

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
    def test_reported_region_cannot_extend_card_past_frame(self):
        self.f['hud']['nativePopupRegion']['region'][2]=1500
        self.r[0],self.r[2]=1190,1312
        self.cm.paste(self.cm.crop((24,457,146,624)),(1190,457))
        with self.assertRaisesRegex(ValueError,'outside native frame'):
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
if __name__=='__main__':unittest.main()
