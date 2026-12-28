import copy
import sys
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from arachne_director_plan import SEMANTIC_POLICY,N20_CLOCKSHOP_GLB,_registered_chapter_view,dense_chapter_view
from arachne_director_verify import (_fullframe_records,_fullframe_projection,
    _fullframe_ray,_fullframe_pixels,_project_box,_transition_records,
    _fullframe_teaching_layout,_verify_fullframe_teaching_hud,_representative_hud_receipts,_verify_readable_part_alias,_verify_narrow_part,
    DENSE_HUD_CONTEXT,DENSE_HUD_RAIL,FULLFRAME_TEACHING_POLICY)
from arachne_v8_bundle import sha
from PIL import Image,ImageDraw

def camera(z):
    return {'eye':[0,0,z],'target':[0,0,0],'up':[0,1,0],
            'fov':45,'projection':'perspective'}

def fixture():
    rows=[];frames=[]
    cap={'step':1,'mode':'full-frame','nativeSha256':'b'*64,
         'normalAttempts':0,'fullframeAttempts':1,'fallbackReason':'inset-projection-infeasible'}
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
    def test_clockshop_rail_requires_exact_archive_and_complete_span(self):
        proof={'scene':'n20','glbSha256':N20_CLOCKSHOP_GLB}
        for start,end in [(332,396),(718,844),(1154,1195)]:
            cut,shots,_=_registered_chapter_view(proof,start,end,None)
            self.assertTrue(dense_chapter_view(cut))
            self.assertEqual(cut['ranges'],[[386,386],[end,end]] if start==332 else [[end,end]])
            self.assertEqual(shots,[])
            self.assertIsNone(_registered_chapter_view(proof,start,end-1,None))
            self.assertIsNone(_registered_chapter_view(dict(proof,glbSha256='0'*64),start,end,None))

    def test_continuous_rail_preserves_close_source_and_covers_both_endpoints(self):
        self.check_rail(584,586,'n19-dense-teaching-v1','n19-sofa-continuous-rail-v1')
        for start,end in [(332,396),(718,844),(1154,1195)]:
            with self.subTest(start=start):
                self.check_rail(start,end,'n20-dense-teaching-v1','n20-continuous-rail-v1')

    def check_rail(self,start,end,policy,rail):
        p,m,c=fixture()
        p['sourceGroup']['repSteps']=[start]
        p['chapterView']={'policy':policy,'start':start,'end':end}
        c[0]['step']=start
        m['detailFullFrameTeachingPolicy']=rail
        phases=['wide']+['teaching']*6+['close']*10+['wide']
        p['frames']=[{'sourceStep':start} for _ in phases]
        m['frames']=[{'nativeCaptureSha256':'a'*64,'detailFullFrame':{
            'holdIndex':j,'holdCount':18,'phase':phase,'teachingFit':{},
            'nativeSha256':('b' if phase=='close' else 'a')*64}}
            for j,phase in enumerate(phases)]
        self.assertEqual([v[3] for v in _fullframe_records(p,m,[start],c).values()],phases)
        for i in range(18):
            bad=copy.deepcopy(m)
            del bad['frames'][i]['detailFullFrame']['teachingFit']
            with self.subTest(i=i),self.assertRaises(ValueError):
                _fullframe_records(p,bad,[start],c)
        bad=copy.deepcopy(m)
        bad['frames'][7]['detailFullFrame']['nativeSha256']='a'*64
        with self.assertRaises(ValueError):_fullframe_records(p,bad,[start],c)
        p['chapterView']['end']=end+1
        with self.assertRaises(ValueError):_fullframe_records(p,m,[start],c)

    def test_sofa_grid_clips_before_fitting(self):
        from arachne_director_verify import _fitted_grid
        self.assertEqual(_fitted_grid([[-10,0,1290,0],[0,-1,10,-1],[0,0,0,720]],1280,720),
                         [[12,72,1036,72],[12,72,12,648]])

    def test_attempt_limits_are_independent_and_include_inset_retries(self):
        p,m,c=fixture()
        c[0].update(normalAttempts=48,fullframeAttempts=48,fallbackReason='native-inset-first-hit-unavailable')
        self.assertEqual(len(_fullframe_records(p,m,[1],c)),12)
        for normal,full in [(49,1),(1,49),(1,0),(0,1),(-1,1),(True,1),(1,True)]:
            c[0].update(normalAttempts=normal,fullframeAttempts=full)
            with self.subTest(normal=normal,full=full),self.assertRaisesRegex(ValueError,'fallback receipt'):
                _fullframe_records(p,m,[1],c)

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

    def test_teaching_phase_keeps_six_contiguous_beats_and_original_endpoints(self):
        p,m,c=fixture();m['detailFullFrameTeachingPolicy']=FULLFRAME_TEACHING_POLICY
        for j,f in enumerate(m['frames']):
            q=f['detailFullFrame'];phase='wide' if j in (0,11) else 'teaching' if j<=6 else 'close'
            q['phase']=phase;q['nativeSha256']='b'*64 if phase=='close' else 'a'*64
            if phase=='teaching':q['teachingFit']={}
        expected=['wide']+['teaching']*6+['close']*4+['wide']
        self.assertEqual([v[3] for v in _fullframe_records(p,m,[1],c).values()],expected)
        for i,change in [(0,lambda q:q.update(teachingFit={})),(1,lambda q:q.pop('teachingFit')),
                         (2,lambda q:q.update(nativeSha256='b'*64)),(6,lambda q:q.update(phase='close')),
                         (7,lambda q:q.update(teachingFit={})),(11,lambda q:q.update(phase='teaching'))]:
            d=copy.deepcopy(m);change(d['frames'][i]['detailFullFrame'])
            with self.subTest(i=i),self.assertRaises(ValueError):_fullframe_records(p,d,[1],c)
        d=copy.deepcopy(m);d.pop('detailFullFrameTeachingPolicy')
        with self.assertRaises(ValueError):_fullframe_records(p,d,[1],c)

    @patch('arachne_director_verify._raw_image')
    def test_teaching_fit_binds_whole_source_rgba_and_exact_affine(self,decode):
        # The pure-Python gate has no ffmpeg. Decode the actual fixture for
        # every call so a re-hashed crop still reaches the pixel comparison.
        def read_rgba(path,width,height,filters=None):
            with Image.open(path) as image:
                if filters:
                    self.assertEqual(filters,f'format=rgba,scale={width}:{height}:flags=lanczos')
                    return image.resize((width,height),Image.Resampling.LANCZOS).tobytes()
                self.assertEqual(image.size,(width,height))
                return image.tobytes()
        decode.side_effect=read_rgba
        w,h=1280,720;raw=Image.new('RGBA',(w,h),(100,120,140,255));rect=[200,300,700,500];anchor=[400,350]
        with tempfile.TemporaryDirectory() as root:
            p=Path(root);original=p/'raw.png';raw.save(original)
            layout=Image.new('RGBA',(w,h));layout.paste(raw.resize((1024,576)),(12,72));lp=p/'layout-wide/000002.png';lp.parent.mkdir();layout.save(lp)
            fit={'contextTransform':DENSE_HUD_CONTEXT,'railRegion':DENSE_HUD_RAIL,'layoutWideFile':'layout-wide/000002.png',
                 'layoutWideSha256':sha(lp),'displayAnchor':[332,352],'displayTargetRect':[172,312,572,472]}
            f={'detailFullFrame':{'teachingFit':fit,'anchor':anchor,'rect':rect}}
            _,path,ae,re=_fullframe_teaching_layout(f,1,p,original,raw.tobytes(),w,h)
            self.assertEqual(path,lp);self.assertLessEqual(ae,5);self.assertLessEqual(re,5)
            for key,value in [('displayAnchor',[0,0]),('displayTargetRect',[12,72,100,100]),
                              ('railRegion',[1000,180,1256,666]),('layoutWideSha256','f'*64)]:
                d=copy.deepcopy(f);d['detailFullFrame']['teachingFit'][key]=value
                with self.subTest(key=key),self.assertRaises(ValueError):_fullframe_teaching_layout(d,1,p,original,raw.tobytes(),w,h)
            # Recompute SHA after a masked or cropped source; independent whole-source comparison still rejects.
            layout.paste((0,0,0,0),(12,72,500,648));layout.save(lp);fit['layoutWideSha256']=sha(lp)
            with self.assertRaisesRegex(ValueError,'resize alpha mismatch'):_fullframe_teaching_layout(f,1,p,original,raw.tobytes(),w,h)

    def test_teaching_card_checks_original_dimensions_operation_scope_and_pixels(self):
        w,h=1280,720;rail=Image.new('RGBA',(w,h));rail.paste((100,120,140,255),(12,72,1036,648))
        comp=rail.copy();draw=ImageDraw.Draw(comp)
        title=['新增 圆角立方体','程序化操作'];values=['Y-up m','X1','Y0.2','Z0.5','圆角0.02']
        rect=[1052,180,1248,180+20+21*(len(title)+len(values))]
        for j in range(len(title)+len(values)):
            draw.rectangle((1061,185+j*21,1072,195+j*21),fill=(120,200,190,255))
        operation={'title':'新增 圆角立方体','label':'程序化操作'}
        dims={'kind':'dimensions','rect':rect,'mode':'floating-card',
              'basis':'archived native params.size (m), optional bevel/radius',
              'value':'尺寸 1 × 0.2 × 0.5 m · 圆角 0.02 m','sourceValue':'尺寸 1 × 0.2 × 0.5 m · 圆角 0.02 m',
              'operation':operation,'layout':'compact-native-dimension-rail',
              'compact':{'titleLines':title,'valueLines':values,'axisBasis':'native Y-up','maxCodepoints':11,
                         'minFontPx':15,'sourceScale':1,'guardPaddingPx':12}}
        f={'hasHistoricalKeys':False,'hud':{'level':'procedural','label':'程序化操作','verificationSha256':None,
            'original':{'title':operation['title']},'operation':operation,'nativePopupRegion':{'region':[24,80,1256,666]},
            'popups':[dims]}}
        step={'params':{'size':[1,.2,.5],'bevel':.02,'shape':'cube'}}
        self.assertTrue(_verify_fullframe_teaching_hud(f,step,rail,comp))
        for change in [lambda d:d['hud']['popups'][0].update(rect=None,mode='suppressed-no-safe-space'),
                       lambda d:d['hud']['popups'][0].update(value='尺寸 2 × 0.2 × 0.5 m'),
                       lambda d:d['hud']['popups'][0]['compact'].update(titleLines=['伪造操作','程序化操作']),
                       lambda d:d['hud'].update(level='gui-tested'),lambda d:d.update(hasHistoricalKeys=True),
                       lambda d:d['hud']['popups'].append({'kind':'keys','rect':None,'mode':'suppressed-no-safe-space'}),
                       lambda d:d['hud'].update(scopedRoute={'route':'menu'})]:
            d=copy.deepcopy(f);change(d)
            with self.assertRaises(ValueError):_verify_fullframe_teaching_hud(d,step,rail,comp)
        self.assertRaises(ValueError,_verify_fullframe_teaching_hud,f,step,rail,rail)
        blocked=rail.copy();blocked.putpixel((1051,190),(0,0,0,1))
        with self.assertRaisesRegex(ValueError,'12px guard'):_verify_fullframe_teaching_hud(f,step,blocked,comp)

    def test_narrow_part_names_preserve_operation_and_book_number(self):
        for name,noun in [('Bookshop | Reading woven rug foundation','地毯底布'),
                          ('雨夜书店 | 后左书柜 / 格1 层3 册2 · 书脊','册2·书脊'),
                          ('雨夜书店 | 左侧双格书柜 / 格2 层2 平放书 1 · 横书脊','平放1·横书脊')]:
            step={'name':name}
            compact={'narrowPart':noun,'titleLines':['新增','圆角立方体',noun,'程序化操作']}
            card={'kind':'dimensions','layout':'compact-native-dimension-rail','rect':[24,457,146,666],
                  'operation':{'title':'新增 圆角立方体 · '+name.split(' | ')[1],'label':'程序化操作'},'compact':compact}
            frame={'name':name,'hud':{'original':{'title':'新增 圆角立方体'},'level':'procedural',
                                      'label':'程序化操作','popups':[card]}}
            _verify_narrow_part(frame,step)
            with self.assertRaises(ValueError):_verify_narrow_part(frame,{'name':name+' copy'})
            for change in [{'narrowPart':'书脊'},{'maxCodepoints':11},
                           {'titleLines':['新增','圆角立方体','Read','程序化操作']},
                           {'titleLines':['新增','圆角立方体',noun,'已实测']}]:
                card['compact']={**compact,**change}
                with self.assertRaises(ValueError):_verify_narrow_part(frame,step)
            card['compact']={'titleLines':['新增','圆角立方体','Read','程序化操作']}
            _verify_narrow_part(frame,step)  # historical capture without a short caption

    def test_readable_part_alias_is_bound_to_original_name_and_compact_card(self):
        for suffix,alias in [('Checkout walnut structural cabinet','收银柜体'),
                             ('Reading loveseat wooden plinth','双人沙发木底座'),
                             ('Reading loveseat lower rail','双人沙发下横档'),
                             ('Reading loveseat solid foot 1.2','双人沙发实心脚 1.2')]:
            step={'name':'Reading | '+suffix}
            f={'name':step['name'],'hudFit':True,'hud':{'sourcePart':alias,'label':'程序化操作',
                'original':{'title':'新增 圆角立方体'},'partAlias':{
                    'policy':'native-readable-part-v1','sourceName':step['name'],'displayName':alias},
                'popups':[{'kind':'dimensions','rect':[1,2,3,4],'operation':{'title':'新增 圆角立方体'},
                    'compact':{'maxCodepoints':11,'titleLines':['新增 圆角立方体',alias,'程序化操作']}}]}}
            self.assertTrue(_verify_readable_part_alias(f,step))
            for change in [
                lambda d:d['hud']['partAlias'].update(sourceName='Other | '+suffix),
                lambda d:d['hud']['partAlias'].update(displayName='沙发'),
                lambda d:d['hud'].update(sourcePart='其它'),
                lambda d:d.update(name='wrong original'),
                lambda d:d['hud']['popups'][0]['compact'].update(titleLines=['新增 圆角立方体','程序化操作']),
            ]:
                d=copy.deepcopy(f);change(d)
                with self.assertRaises(ValueError):_verify_readable_part_alias(d,step)
            with self.assertRaises(ValueError):_verify_readable_part_alias(f,{'name':'unknown'})
            d=copy.deepcopy(f);d['hud'].pop('partAlias')
            self.assertFalse(_verify_readable_part_alias(d,step))

    def test_general_representative_hud_coverage_is_receipt_only(self):
        rows=[{'sourceStep':i,'representative':rep} for i,rep in [(1,True),(1,True),(2,True),(3,True),(4,False)]]
        frames=[{'hud':{'popups':[{'kind':'dimensions','rect':[1,2,3,4]}]}},
                {'hud':{'popups':[{'kind':'dimensions','rect':None}]}},
                {'hud':{'popups':[{'kind':'dimensions','rect':None}]}},{},{}]
        out=_representative_hud_receipts(rows,frames)
        self.assertEqual((out['dimensionVisibleSteps'],out['dimensionVisibleFrames'],out['dimensionSuppressedFrames'],out['dimensionMissingReceiptFrames']),(1,1,2,1))
        self.assertEqual(out['dimensionCompletelyAbsentSteps'],[2,3]);self.assertIn('receipt coverage only',out['scope'])

if __name__=='__main__':unittest.main()
