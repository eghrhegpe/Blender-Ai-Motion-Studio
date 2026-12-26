import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from arachne_director_verify import (_schedule_transition,_transition_records,
    _fade_errors,_check_context,_check_composited_context,_detail_layout,_expected_crop)

def fixture(holds=(20,18,18)):
    selected=[6,10,14]
    p={'sourceGroup':{'layout':{'repSteps':selected}},'frames':[]}
    m={'frames':[]}
    for st,h in zip(selected,holds):
        for j in range(h):
            i=len(m['frames']);tr=_schedule_transition(j,h)
            tr.update(layoutWideFile=f'layout-wide/{i+1:06d}.png',layoutWideSha256='a'*64)
            f={'detailTransition':tr,'detailPopover':None,'detailSuppressed':'transition-only'}
            p['frames'].append({'sourceStep':st})
            if tr['popupOpacity']:
                f.update(detailPopover={'x':864,'y':272,
                    'popupOpacity':tr['popupOpacity'],'contextTransform':tr['contextTransform'].copy(),
                    'layoutWideFile':tr['layoutWideFile'],'layoutWideSha256':tr['layoutWideSha256']},
                    detailSuppressed=None)
            if tr['popupOpacity']==.5:
                tr['fadeReference']={'baseFile':f'fade-proof/base-{i+1:06d}.png',
                    'opaqueFile':f'fade-proof/opaque-{i+1:06d}.png','baseSha256':'b'*64,'opaqueSha256':'c'*64}
            m['frames'].append(f)
    return p,m,selected

class TransitionVerification(unittest.TestCase):
    def test_schedule_endpoints_and_counts(self):
        p,m,s=fixture();rows=_transition_records(p,m,s,True)
        self.assertEqual(len(rows),56)
        self.assertEqual([sum(t['popupOpacity']==x for t in rows.values()) for x in (0,.5,1)],[24,6,26])
        for h in (12,18,20):
            self.assertEqual(_schedule_transition(0,h)['contextTransform'],{'left':0,'top':0,'width':1280,'height':720})
            self.assertEqual(_schedule_transition(h-1,h)['contextTransform'],_schedule_transition(0,h)['contextTransform'])
            self.assertEqual(_schedule_transition(3,h)['contextTransform'],{'left':12,'top':140,'width':832,'height':468})
            for j in range(h):
                tr=_schedule_transition(j,h);self.assertEqual(tr['contextTransform']['width']*9,tr['contextTransform']['height']*16)
        with self.assertRaises(ValueError):_schedule_transition(0,11)

    def test_auto_adaptive_layout_keeps_legacy_and_area_budget(self):
        p,m,_=fixture((20,18,18));p['sourceGroup']={'kind':'verified-native-chapter-span','repSteps':[6,10,14]}
        p['visibilityClose']={'policy':'first-blocked-pair-v1','steps':[10,11]}
        self.assertEqual(_detail_layout(p),(752,362,204,1.08))
        for f in m['frames'][:20]:
            tr=f['detailTransition']
            expected=_schedule_transition(tr['holdIndex'],tr['holdCount'],settled_width=752)
            tr.update(expected)
            if f['detailPopover']:f['detailPopover']['contextTransform']=expected['contextTransform']
        p['sourceGroup']['repSteps']=[6,10];p['frames']=p['frames'][:20];m['frames']=m['frames'][:20]
        self.assertEqual(len(_transition_records(p,m,[6],True)),20)
        with self.assertRaises(ValueError):
            q=copy.deepcopy(m);q['frames'][4]['detailTransition']['contextTransform']['width']=832;_transition_records(p,q,[6],True)
        self.assertEqual(_detail_layout({}),(832,346,195,1.16))
        self.assertEqual(752*9//16,423)
        self.assertLessEqual(378*246,1280*720*.105)
        self.assertLessEqual(864+378,1280-24)
        self.assertLessEqual(272+246,720-50)
        self.assertGreaterEqual(864-8,12+752)
        rect=[170.39592103311924,256.3829779188183,1005.4965794994805,507.77299906105395]
        self.assertEqual(_expected_crop(rect,1280,720,1.08)[2:], [912,513])
        self.assertEqual(_expected_crop(rect,1280,720)[2:], [976,549])

    def test_backwards_compat_requires_flag(self):
        p,m,s=fixture()
        for f in m['frames']:f.pop('detailTransition')
        self.assertEqual(_transition_records(p,m,s,False),{})
        with self.assertRaisesRegex(ValueError,'required smooth'):_transition_records(p,m,s,True)

    def test_schedule_tamper_controls(self):
        p,m,s=fixture()
        variants=[
          (2,lambda f:f['detailTransition']['contextTransform'].__setitem__('left',4)),
          (2,lambda f:f['detailTransition'].__setitem__('ease',.9)),
          (2,lambda f:f.__setitem__('detailPopover',{'x':864,'y':272})),
          (4,lambda f:f['detailPopover'].__setitem__('x',865)),
          (4,lambda f:f['detailPopover'].__setitem__('popupOpacity',1)),
          (4,lambda f:f['detailTransition'].pop('fadeReference')),
          (5,lambda f:f['detailTransition'].__setitem__('layoutWideFile','wrong.png')),
          (5,lambda f:f.pop('detailTransition')),
          (5,lambda f:f.__setitem__('detailPopover',None)),
        ]
        for i,tamper in variants:
            d=copy.deepcopy(m);tamper(d['frames'][i])
            with self.subTest(i=i):
                with self.assertRaises(ValueError):_transition_records(p,d,s,True)

    def test_half_opacity_pixel_identity_and_controls(self):
        w=h=16;pop={'x':4,'y':4,'width':8,'height':8}
        base=bytes([20,30,40,255])*(w*h);opaque=bytearray(base)
        actual=bytearray(base)
        for y in range(4,12):
            for x in range(4,12):
                i=(y*w+x)*4;opaque[i:i+4]=bytes([100,110,120,255]);actual[i:i+4]=bytes([60,70,80,255])
        r=_fade_errors(base,opaque,actual,w,h,pop)
        self.assertEqual(r,(0,0,80))
        with self.assertRaises(ValueError):_fade_errors(base,opaque,opaque,w,h,pop)
        with self.assertRaises(ValueError):_fade_errors(base,base,base,w,h,pop)

    def test_full_context_and_new_v4_pixel_controls(self):
        w,h=32,18;cw,ch=16,9;ctx={'left':8,'top':4,'width':cw,'height':ch}
        scaled=bytes([80,100,120,255])*(cw*ch)
        layout=bytearray(w*h*4)
        for y in range(ch):
            off=((y+ctx['top'])*w+ctx['left'])*4
            layout[off:off+cw*4]=scaled[y*cw*4:(y+1)*cw*4]
        with patch('arachne_director_verify._raw_image',return_value=scaled):
            self.assertEqual(_check_context(Path('unused'),layout,ctx,w,h),(0,0))
            outside=bytearray(layout);outside[3]=255
            with self.assertRaisesRegex(ValueError,'extends outside'):_check_context(Path('unused'),outside,ctx,w,h)
            altered=bytearray(layout)
            for y in range(ch):
                row=((y+ctx['top'])*w+ctx['left'])*4
                altered[row:row+cw*4]=bytes([190,100,120,255])*cw
            with self.assertRaisesRegex(ValueError,'RGB differs'):_check_context(Path('unused'),altered,ctx,w,h)
        w=h=256;lay=bytes([80,100,120,255])*(w*h)
        self.assertEqual(_check_composited_context(lay,lay,w,h),0)
        with self.assertRaisesRegex(ValueError,'does not show'):_check_composited_context(lay,bytes([0,0,0,255])*(w*h),w,h)

if __name__=='__main__':
    unittest.main()
