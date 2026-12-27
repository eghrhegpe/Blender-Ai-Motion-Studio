import copy
import sys
import unittest
from pathlib import Path

import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from arachne_director_plan import SEMANTIC_POLICY
from arachne_director_verify import (_fullframe_records,_fullframe_projection,
    _fullframe_ray,_fullframe_pixels,_project_box,_transition_records)

def camera(z):
    return {'eye':[0,0,z],'target':[0,0,0],'up':[0,1,0],
            'fov':45,'projection':'perspective'}

def fixture():
    rows=[];frames=[]
    cap={'step':1,'mode':'full-frame','nativeSha256':'b'*64}
    for j in range(12):
        phase='close' if 4<=j<8 else 'wide'
        rows.append({'sourceStep':1})
        frames.append({'nativeCaptureSha256':'a'*64,'detailFullFrame':
                      {'holdIndex':j,'holdCount':12,'phase':phase,
                       'nativeSha256':cap['nativeSha256'] if phase=='close' else 'a'*64}})
    plan={'sourceGroup':{'kind':'verified-native-chapter-span','repSteps':[1]},
          'semanticPolicy':SEMANTIC_POLICY,'frames':rows}
    manifest={'frames':frames,'detailCaptures':[cap]}
    return plan,manifest,[cap]

class FullFrameVerification(unittest.TestCase):
    def test_fullframe_timing_and_binding_negative_controls(self):
        p,m,c=fixture()
        self.assertEqual([v[3] for v in _fullframe_records(p,m,[1],c).values()],
                         ['wide']*4+['close']*4+['wide']*4)
        self.assertEqual(_transition_records(p,m,[],False),{})
        for i,change in [(0,lambda f:f['detailFullFrame'].update(phase='close')),
                         (4,lambda f:f['detailFullFrame'].update(nativeSha256='a'*64)),
                         (8,lambda f:f['detailFullFrame'].update(holdCount=13)),
                         (6,lambda f:f.update(detailTransition={})),
                         (5,lambda f:f.update(detailPopover={})),
                         (3,lambda f:f.update(hudFit={})),
                         (11,lambda f:f.pop('detailFullFrame'))]:
            d=copy.deepcopy(m);change(d['frames'][i])
            with self.subTest(i=i),self.assertRaises(ValueError):
                _fullframe_records(p,d,[1],c)
        with self.assertRaises(ValueError):_fullframe_records(p,m,[],c)
        p['frames'][5]['sourceStep']=2
        with self.assertRaises(ValueError):_fullframe_records(p,m,[1],c)

    def test_no_artificial_projection_gain(self):
        bounds=[[-1,-.7,-.05],[1,.7,.05]]
        wide=camera(6);close=camera(4)
        c={'actualCamera':close,'rect':_project_box(bounds,close,1280,720)}
        self.assertGreater(_fullframe_projection(bounds,c,wide,1280,720),1.25)
        d={**c,'rect':[0,0,1280,720]}
        with self.assertRaisesRegex(ValueError,'rectangle differs'):_fullframe_projection(bounds,d,wide,1280,720)
        d={**c,'actualCamera':camera(5.5)}
        d['rect']=_project_box(bounds,d['actualCamera'],1280,720)
        with self.assertRaisesRegex(ValueError,'insufficient'):_fullframe_projection(bounds,d,wide,1280,720)
        d={**c,'actualCamera':camera(1)}
        d['rect']=_project_box(bounds,d['actualCamera'],1280,720)
        with self.assertRaisesRegex(ValueError,'outside safe'):_fullframe_projection(bounds,d,wide,1280,720)

    def test_fullframe_prefix_ray_rejects_occlusion_and_transparent_pixel(self):
        w,h=1280,720
        raw=bytes([100,100,100,255])*(w*h)
        c={'actualCamera':camera(4),'anchor':[640.5,360.5],'rect':[500,300,800,420],'anchorAlpha':255}
        target=np.array([[-2,-2,0],[2,-2,0],[0,2,0]])
        geo=(np.array([target]),np.array([2]),np.array([True]),np.array([False]))
        _fullframe_ray(c,raw,geo,2,w,h)
        # Another actual earlier part occludes the exact same displayed pixel.
        geo=(np.array([target+np.array([0,0,1]),target]),np.array([1,2]),
             np.array([True,True]),np.array([False,False]))
        with self.assertRaisesRegex(ValueError,'first-hit differs'):_fullframe_ray(c,raw,geo,2,w,h)
        geo=(np.array([target]),np.array([2]),np.array([True]),np.array([False]))
        opaque=bytearray(raw);opaque[(360*w+640)*4+3]=0
        with self.assertRaisesRegex(ValueError,'opaque source pixel'):_fullframe_ray(c,opaque,geo,2,w,h)

    def test_real_pixels_and_local_target_negative_controls(self):
        w,h=1280,720
        raw=np.empty((h,w,4),np.uint8);raw[:]=[100,120,140,255]
        rect=[500,300,540,340];a=[510,310]
        self.assertEqual(_fullframe_pixels(raw.tobytes(),raw.tobytes(),rect,w,h,a),(0.,0.))
        bad=raw.copy();bad[300:340,500:540,:3]=[0,0,0]
        with self.assertRaisesRegex(ValueError,'masks or replaces'):_fullframe_pixels(raw.tobytes(),bad.tobytes(),rect,w,h,a)
        bad=raw.copy();bad[:,:,0]=0
        with self.assertRaisesRegex(ValueError,'unscaled native'):_fullframe_pixels(raw.tobytes(),bad.tobytes(),rect,w,h,a)

if __name__=='__main__':unittest.main()
