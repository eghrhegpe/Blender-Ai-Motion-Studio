"""Conservative chapter scheduling and source-bound full plan index."""
import copy
import hashlib
import json
import struct
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from arachne_director_plan import (SEMANTIC_POLICY,SEMANTIC_POLICY_V1,SEMANTIC_POLICY_V2,EXACT_PIXEL_POLICY,make_span,verify_teaching_plan,
                                   write_or_verify_chapters)


def grid_fixture(*, bad=False, two=False):
    # Real binary GLB POSITION data. Numeric repeated grids also bind actual
    # source metadata, so a false footprint can be tested without a bogus hash.
    groups=[([1,.1,1],8,5,0)]
    if two:groups.append(([.6,.1,.6],3,4,20))
    cells=[([1,.1,1],[-3,0,-3],1,'context')]
    for size,nx,nz,shift in groups:
        for x in range(nx):
            for z in range(nz):
                pos=[shift+x*(size[0]+.01),0,z*(size[2]+.01)]
                cells.append((size,pos,2,'palette A' if (x+z)%2 else 'palette B'))
    return cells_fixture(cells,bad=bad)


def cells_fixture(cells, *, bad=False, context=1):
    raw=bytearray(); nodes=[]; meshes=[];accessors=[];views=[];steps=[]
    for i,(size,pos,chapter,mat) in enumerate(cells):
        name=f'cell {i}';half=[s/2 for s in size]
        if bad and chapter==2: half[0]*=.8
        points=[[x,y,z] for x in (-half[0],half[0]) for y in (-half[1],half[1]) for z in (-half[2],half[2])]
        packed=b''.join(struct.pack('<3f',*v) for v in points);offset=len(raw);raw.extend(packed)
        actual=list(struct.iter_unpack('<3f',packed));views.append({'buffer':0,'byteOffset':offset,'byteLength':len(packed)})
        accessors.append({'bufferView':i,'componentType':5126,'count':len(points),'type':'VEC3',
                          'min':[min(v[k] for v in actual) for k in range(3)],'max':[max(v[k] for v in actual) for k in range(3)]})
        meshes.append({'primitives':[{'attributes':{'POSITION':i}}]})
        source={'id':hashlib.sha256(name.encode()).hexdigest(),'shape':'cube','size':size}
        nodes.append({'name':name,'mesh':i,'translation':pos,'rotation':[0,0,0,1],'scale':[1,1,1],
                      'extras':{'arachnePart':source}})
        steps.append({'node':i,'chapter':chapter,'name':name,
                      'params':{'name':name,'shape':'cube','size':size,'position':pos,'rotation':[0,0,0],
                                'material':{'name':mat}},
                      'teaching':{'geometry':{'mesh':i,'sourcePart':source,'vertexCount':8,'triangles':12,'attributes':['POSITION']}},
                      'provenance':{'batch':chapter}})
    doc={'asset':{'version':'2.0'},'scene':0,'scenes':[{'nodes':list(range(len(nodes)))}],'nodes':nodes,
         'meshes':meshes,'accessors':accessors,'bufferViews':views,'buffers':[{'byteLength':len(raw)}]}
    j=json.dumps(doc,separators=(',',':')).encode();j+=b' '*((-len(j))%4)
    b=bytes(raw)+b'\x00'*((-len(raw))%4)
    glb=struct.pack('<4sII',b'glTF',2,12+8+len(j)+8+len(b))+struct.pack('<II',len(j),0x4E4F534A)+j+struct.pack('<II',len(b),0x004E4942)+b
    proof={'glbSha256':hashlib.sha256(glb).hexdigest(),'allOriginalNodeMappingsVerified':True}
    spec={'schema':'arachne-full-derived-v1','scene':'synthetic-grid','steps':steps,
          'chapters':[{'index':0,'endPartCount':0,'partCount':0},{'index':1,'endPartCount':context,'partCount':context},
                      {'index':2,'endPartCount':len(steps),'partCount':len(steps)-context}],
          'renderCamera':{'projection':'perspective','eye':[2,4,-7],'target':[0,0,1],'up':[0,1,0],'fov':37,'orthoHeight':1}}
    return spec,glb,proof


class SemanticChapterTests(unittest.TestCase):
    def test_clock_case_preserves_original_cameras_and_excludes_only_the_two_supports(self):
        from arachne_director_plan import chapter_view_step,dense_chapter_view
        cells=[([.02,.02,.02],[0,.1,0],1,'wood') for _ in range(938)]
        cells+=[([.02,.02,.02],[.15,.2,0],2,'wood') for _ in range(33)]
        spec,glb,proof=cells_fixture(cells,context=938)
        spec['scene']=proof['scene']='n20'
        def build():
            return make_span(spec,glb,proof,939,971,fps=2,semantic_policy=SEMANTIC_POLICY)
        original=build()
        self.assertNotIn('chapterView',original)
        with patch('arachne_director_plan.N20_CLOCKSHOP_GLB',proof['glbSha256']):
            plan=build()
            verify_teaching_plan(spec,plan,glb,proof)
            verify_teaching_plan(spec,original,glb,proof)
            cut=plan['chapterView']
            self.assertEqual(cut['policy'],'n20-clock-case-v1')
            self.assertFalse(dense_chapter_view(cut))
            self.assertEqual([s for s in range(939,972) if not chapter_view_step(cut,s)],[964,966])
            self.assertEqual(plan['frames'],original['frames'])
            cut['enclosedParts'][0]['step']=965
            with self.assertRaises(ValueError):verify_teaching_plan(spec,plan,glb,proof)

    def test_checkout_shots_and_hidden_brass_are_bound_to_the_registered_source(self):
        from arachne_director_plan import chapter_view_step
        targets=((686,[1.88,.64,-1.18]),(696,[1.78,.54,-1.16]),(699,[2.06,1.19,-1.08]),
                 (702,[2.06,1.29,-.98]),(737,[1.66,1.16,-1.22]),(742,[2.35,1.29,-1.31]))
        def target(i):
            return next(t for last,t in targets if i<=last)
        cells=[([.02,.02,.02],[0,.1,0],1,'wood') for _ in range(653)]
        cells+=[([.02,.02,.02],target(i),2,'wood') for i in range(654,743)]
        spec,glb,proof=cells_fixture(cells,context=653)
        spec['scene']=proof['scene']='n19'
        def build(end=742):
            return make_span(spec,glb,proof,654,end,fps=2,semantic_policy=SEMANTIC_POLICY)
        original=build()
        self.assertNotIn('chapterView',original)
        with patch('arachne_director_plan.N19_BOOKSHOP_GLB',proof['glbSha256']):
            plan=build()
            verify_teaching_plan(spec,plan,glb,proof)
            with self.assertRaisesRegex(ValueError,'complete archived chapter'):build(741)
            cut=plan['chapterView']
            self.assertEqual(cut['policy'],'n19-checkout-v2')
            self.assertEqual(cut['fullframeTeachingSteps'],[654])
            self.assertEqual([i for i in range(654,743) if not chapter_view_step(cut,i)],[659,660])
            self.assertEqual(plan['sourceGroup'],original['sourceGroup'])
            for r in plan['frames']:
                self.assertEqual(r['camera']['target'],target(r['sourceStep']))
            from arachne_director_plan import CHECKOUT_V1
            verify_teaching_plan(spec,{**plan,'chapterView':CHECKOUT_V1},glb,proof)
            self.assertEqual(cut['fullframeClose']['step'],654)
            for change in ('enclosed','teaching','camera','close'):
                altered=copy.deepcopy(plan)
                if change=='close':altered['chapterView']['fullframeClose']['eye'][0]+=.01
                if change=='enclosed':altered['chapterView']['enclosedParts'][1]['container']=657
                if change=='teaching':altered['chapterView']['fullframeTeachingSteps'].append(655)
                if change=='camera':altered['frames'][-1]['camera']['eye'][0]+=.01
                with self.subTest(change=change),self.assertRaises(ValueError):
                    verify_teaching_plan(spec,altered,glb,proof)

    def test_final_chapter_preserves_opening_detail_then_frames_rug_plant_and_stool(self):
        from arachne_director_plan import chapter_view_step
        targets=((778,[.02,.015,1.05]),(822,[2.47,.7,.18]),(829,[1.78,.3,-.42]))
        cells=[([.02,.02,.02],[0,.1,0],1,'wood') for _ in range(742)]
        cells+=[([.02,.02,.02],next(t for last,t in targets if i<=last),2,'wood') for i in range(743,830)]
        spec,glb,proof=cells_fixture(cells,context=742)
        spec['scene']=proof['scene']='n19'
        def build(end=829):
            return make_span(spec,glb,proof,743,end,fps=2,semantic_policy=SEMANTIC_POLICY)
        original=build()
        self.assertNotIn('chapterView',original)
        with patch('arachne_director_plan.N19_BOOKSHOP_GLB',proof['glbSha256']):
            plan=build()
            verify_teaching_plan(spec,plan,glb,proof)
            with self.assertRaisesRegex(ValueError,'complete archived chapter'):build(828)
            cut=plan['chapterView']
            self.assertEqual(cut['policy'],'n19-rug-plant-stool-v1')
            self.assertEqual([i for i in range(743,830) if not chapter_view_step(cut,i)],[746])
            self.assertEqual(plan['sourceGroup'],original['sourceGroup'])
            self.assertEqual([r['camera'] for r in plan['frames'] if r['sourceStep']==743],
                             [r['camera'] for r in original['frames'] if r['sourceStep']==743])
            for r in plan['frames']:
                s=r['sourceStep']
                if s>=744:self.assertEqual(r['camera']['target'],next(t for last,t in targets if s<=last))
            for drift in (dict(step=747),dict(container=744),dict(contact='interior'),dict(label='地毯')):
                altered=copy.deepcopy(plan)
                altered['chapterView']['enclosedParts'][0].update(drift)
                with self.assertRaises(ValueError):verify_teaching_plan(spec,altered,glb,proof)

    def test_reading_corner_is_complete_geometry_bound_and_642_enclosed(self):
        shots=((593,[.02,.18,1.69]),(598,[.02,.51,1.625]),
               (613,[.02,.55,1.69]),(619,[1.04,.33,1]),
               (643,[1.05,.65,1]),(651,[1.12,1,1.5]),(653,[1.04,1.8,1.51]))
        def target(step):
            return next(t for last,t in shots if step<=last)
        cells=[([.02,.02,.02],[0,.1,0],1,'wood') for _ in range(586)]
        cells += [([.02,.02,.02],target(i),2,'wood') for i in range(587,654)]
        spec,glb,proof=cells_fixture(cells,context=586)
        spec['scene']=proof['scene']='n19'
        def build(start=587,end=653):
            return make_span(spec,glb,proof,start,end,fps=2,semantic_policy=SEMANTIC_POLICY)
        original=build()
        self.assertNotIn('chapterView',original)
        with patch('arachne_director_plan.N19_BOOKSHOP_GLB',proof['glbSha256']):
            plan=build()
            self.assertEqual(plan['chapterView'],{
                'policy':'n19-reading-corner-v1','start':587,'end':653,
                'ranges':[[587,641],[643,653]],
                'enclosed':{'step':642,'container':640},
            })
            self.assertEqual(original['sourceGroup'],plan['sourceGroup'])
            verify_teaching_plan(spec,plan,glb,proof)
            self.assertTrue(all(f['sourceStep'] in range(587,654) for f in plan['frames']))
            self.assertEqual({f['sourceStep'] for f in plan['frames']},set(range(587,654)))

            # Every source step keeps one camera within each authored range,
            # and the enclosed step 642 explicitly inherits the cup camera.
            cameras={f['sourceStep']:f['camera'] for f in plan['frames']}
            for lo,hi in ((587,593),(594,598),(599,613),(614,619),
                          (620,643),(644,651),(652,653)):
                self.assertEqual(len({json.dumps(cameras[i],sort_keys=True) for i in range(lo,hi+1)}),1)
            self.assertEqual(cameras[642],cameras[640])
            self.assertEqual(cameras[642],cameras[643])
            self.assertNotEqual(cameras[643],cameras[644])

            # 642 is intentionally outside the pixel-centred ranges. The
            # renderer/probe must still reuse the cup camera without claiming
            # a pixel anchor for the enclosed state.
            from arachne_director_plan import chapter_view_step
            self.assertFalse(chapter_view_step(plan['chapterView'],642))
            self.assertTrue(chapter_view_step(plan['chapterView'],641))
            self.assertTrue(chapter_view_step(plan['chapterView'],643))

            mutations=(
                lambda p:p['chapterView'].update(start=586),
                lambda p:p['chapterView'].update(end=654),
                lambda p:p['chapterView'].update(ranges=[[587,642],[643,653]]),
                lambda p:p['chapterView'].update(ranges=[[587,641]]),
                lambda p:p['chapterView'].update(enclosed={'step':641,'container':640}),
                lambda p:p['chapterView'].update(enclosed={'step':642,'container':641}),
                lambda p:p['chapterView'].update(policy='n19-window-rail-v1'),
                lambda p:p.pop('chapterView'),
                lambda p:next(f for f in p['frames'] if f['sourceStep']==642)['camera'].update(eye=[0,0,0]),
            )
            for mutate in mutations:
                altered=copy.deepcopy(plan);mutate(altered)
                with self.assertRaises(ValueError):verify_teaching_plan(spec,altered,glb,proof)

            # The registered cut is bound to the complete semantic chapter and
            # original mesh, not to a reusable step interval or another scene.
            for field,value in (('start',588),('end',641),('end',652)):
                altered=copy.deepcopy(plan);altered['chapterView'][field]=value
                with self.assertRaises(ValueError):verify_teaching_plan(spec,altered,glb,proof)
            isolated=[([.02,.02,.02],[0,.1,0],1,'wood') for _ in range(544)]
            isolated += [([.02,.02,.02],[0,.1,0],2,'wood') for _ in range(545,584)]
            isolated += [([.02,.02,.02],target(i),3,'wood') for i in range(587,654)]
            isolated_spec,isolated_glb,isolated_proof=cells_fixture(isolated,context=544)
            isolated_spec['scene']=isolated_proof['scene']='n19'
            isolated_spec['chapters']=[
                {'index':0,'endPartCount':0,'partCount':0},
                {'index':1,'endPartCount':544,'partCount':544},
                {'index':2,'endPartCount':583,'partCount':39},
                {'index':3,'endPartCount':653,'partCount':67},
            ]
            other=make_span(isolated_spec,isolated_glb,isolated_proof,545,583,fps=2,
                            semantic_policy=SEMANTIC_POLICY)
            self.assertNotIn('chapterView',other)
            verify_teaching_plan(isolated_spec,other,isolated_glb,isolated_proof)
            other_scene={**proof,'scene':'n20'}
            self.assertNotIn('chapterView',make_span(
                spec,glb,other_scene,587,653,fps=2,semantic_policy=SEMANTIC_POLICY))
            with self.assertRaises(ValueError):
                make_span(spec,glb,{**proof,'glbSha256':'0'*64},587,653,fps=2,
                          semantic_policy=SEMANTIC_POLICY)
            self.assertNotIn('chapterView',make_span(
                spec,glb,proof,587,653,fps=2,semantic_policy=SEMANTIC_POLICY_V1))

        # Without the registered mesh digest the same interval stays ordinary
        # semantic planning and cannot claim the reading-corner strategy.
        with patch('arachne_director_plan.N19_BOOKSHOP_GLB','0'*64):
            self.assertNotIn('chapterView',build())

    def test_window_rail_keeps_full_orbit_and_requires_registered_mesh(self):
        cells=[([.02,.02,.02],[.03*(i%10),.3+.02*(i//10%10),.08],1 if i<105 else 2,'wood')
               for i in range(178)]
        spec,glb,proof=cells_fixture(cells,context=105)
        spec['scene']=proof['scene']='n19'
        def build():
            return make_span(spec,glb,proof,106,178,fps=2,semantic_policy=SEMANTIC_POLICY)
        original=build()
        self.assertNotIn('chapterView',original)
        with patch('arachne_director_plan.N19_BOOKSHOP_GLB',proof['glbSha256']):
            plan=build()
            self.assertEqual(plan['chapterView'],{'policy':'n19-window-rail-v1','start':106,'end':178})
            self.assertEqual(original['frames'],plan['frames'])
            verify_teaching_plan(spec,plan,glb,proof)
            plan['chapterView']['end']=177
            with self.assertRaises(ValueError):
                verify_teaching_plan(spec,plan,glb,proof)

    def test_table_keeps_middle_camera_and_schedule(self):
        cells=[([.02,.02,.02],[.03*(i%10),.3+.02*(i//10%10),.08],1 if i<544 else 2,'wood')
               for i in range(583)]
        spec,glb,proof=cells_fixture(cells,context=544)
        spec['scene']=proof['scene']='n19'
        def build():
            return make_span(spec,glb,proof,545,583,fps=2,semantic_policy=SEMANTIC_POLICY)
        original=build()
        self.assertNotIn('chapterView',original)
        with patch('arachne_director_plan.N19_BOOKSHOP_GLB',proof['glbSha256']):
            cut=build()
            self.assertEqual(cut['chapterView'],{'policy':'n19-trial-table-v1','start':545,'end':583,
                                                 'ranges':[[545,561],[583,583]]})
            self.assertEqual(original['sourceGroup'],cut['sourceGroup'])
            changed=set()
            for old,new in zip(original['frames'],cut['frames'],strict=True):
                step=old['sourceStep']
                if 562<=step<=582:
                    self.assertEqual(old,new)
                    continue
                self.assertEqual(new['camera']['eye'],[-2.57,.226,-3.57])
                self.assertNotEqual(new['camera'],old['camera'])
                changed.add(step)
                for key in ('sourceStep','frame','mode','representative','why'):
                    self.assertEqual(new[key],old[key])
            self.assertEqual(changed,{*range(545,562),583})
            for plan in (original,cut):
                verify_teaching_plan(spec,plan,glb,proof)
            cut['chapterView']['ranges'][0][1]=562
            with self.assertRaises(ValueError):
                verify_teaching_plan(spec,cut,glb,proof)

    def test_pixel_only_chapters_preserve_every_camera_and_frame(self):
        for start,end in ((8,105),(182,252)):
            cells=[([.02,.02,.02],[(i%20)*.03,1+(i//20)*.03,.2],
                    1 if i<start else 2,'wood') for i in range(1,end+1)]
            spec,glb,proof=cells_fixture(cells,context=start-1)
            spec['scene']=proof['scene']='n19'
            def build():
                return make_span(spec,glb,proof,start,end,fps=2,semantic_policy=SEMANTIC_POLICY)
            original=build()
            self.assertNotIn('chapterView',original)
            with patch('arachne_director_plan.N19_BOOKSHOP_GLB',proof['glbSha256']):
                cut=build()
                self.assertEqual(cut['chapterView'],{'policy':'n19-original-pixels-v1','start':start,'end':end})
                self.assertEqual(cut['frames'],original['frames'])
                self.assertEqual(cut['sourceGroup'],original['sourceGroup'])
                for p in (cut,original):verify_teaching_plan(spec,p,glb,proof)
                for mutate in (lambda p:p['chapterView'].update(start=start+1),
                               lambda p:p['chapterView'].update(cameraStart=start),
                               lambda p:p['chapterView'].update(policy='n19-side-bookcase-v1'),
                               lambda p:p.pop('chapterView')):
                    altered=copy.deepcopy(cut)
                    mutate(altered)
                    with self.assertRaises(ValueError):verify_teaching_plan(spec,altered,glb,proof)

    def test_side_bookcase_is_geometry_bound_and_preserves_schedule(self):
        cells=[([.02,.02,.02],[-2.5+(i%20)*.03,1+(i//20)*.03,.2],1 if i<254 else 2,'wood')
               for i in range(544)]
        spec,glb,proof=cells_fixture(cells,context=254)
        spec['scene']=proof['scene']='n19'
        def build():
            return make_span(spec,glb,proof,255,544,fps=2,semantic_policy=SEMANTIC_POLICY)
        original=build()
        self.assertNotIn('chapterView',original)
        with patch('arachne_director_plan.N19_BOOKSHOP_GLB',proof['glbSha256']):
            cut=build()
            self.assertEqual(cut['chapterView'],{'policy':'n19-side-bookcase-v2','start':255,'cameraStart':421,'end':544})
            archived=copy.deepcopy(cut)
            archived['chapterView']={'policy':'n19-side-bookcase-v1','start':421,'end':544}
            verify_teaching_plan(spec,archived,glb,proof)
            archived['chapterView']['start']=255
            with self.assertRaises(ValueError):verify_teaching_plan(spec,archived,glb,proof)
            self.assertEqual(original['sourceGroup'],cut['sourceGroup'])
            for old,new in zip(original['frames'],cut['frames'],strict=True):
                if old['sourceStep']<421:self.assertEqual(old,new)
                else:
                    self.assertEqual(new['camera'],cut['frames'][-1]['camera'])
                    self.assertNotEqual(new['camera'],old['camera'])
                    for key in ('sourceStep','frame','mode','representative','why'):
                        self.assertEqual(new[key],old[key])
            for p in (cut,original):verify_teaching_plan(spec,p,glb,proof)
            for mutate in (lambda p:p['chapterView'].update(start=422),lambda p:p.pop('chapterView'),
                           lambda p:p['chapterView'].update(cameraStart=420),
                           lambda p:p['frames'][-1]['camera']['eye'].__setitem__(0,3)):
                altered=copy.deepcopy(cut);mutate(altered)
                with self.assertRaises(ValueError):verify_teaching_plan(spec,altered,glb,proof)
        with self.assertRaises(ValueError):verify_teaching_plan(spec,cut,glb,proof)

    def test_large_two_actual_grid_chapter_and_tamper(self):
        spec,glb,proof=grid_fixture(two=True);end=len(spec['steps'])
        with self.assertRaisesRegex(ValueError,'at most 32'):
            make_span(spec,glb,proof,2,end)
        plan=make_span(spec,glb,proof,2,end,semantic_policy=SEMANTIC_POLICY)
        self.assertEqual(len(plan['sourceGroup']['exactGrids']),2)
        self.assertTrue(plan['sourceGroup']['repeatedSteps'])
        counts=Counter(f['sourceStep'] for f in plan['frames'])
        self.assertEqual(set(counts),set(range(2,end+1)))
        fast={i for i,n in counts.items() if n<plan['fps']}
        self.assertEqual(fast,set(plan['sourceGroup']['repeatedSteps']))
        self.assertGreaterEqual(counts[2],plan['fps']);self.assertGreaterEqual(counts[end],plan['fps'])
        verify_teaching_plan(spec,plan,glb,proof)
        for mutation in (lambda p:p['sourceGroup']['repeatedSteps'].append(2),
                         lambda p:p['frames'][0].update(mode='growth'),
                         lambda p:p['frames'].pop(0),
                         lambda p:p.update(semanticPolicy='untrusted')):
            x=copy.deepcopy(plan);mutation(x)
            with self.assertRaises(ValueError):verify_teaching_plan(spec,x,glb,proof)

    def test_failed_actual_footprint_vetoes_weak_batch_rates(self):
        spec,glb,proof=grid_fixture(bad=True)
        # Simulate the pre-existing weaker batch-rate policy upgrading a
        # candidate; the actual footprint proof must retain every such state.
        with patch('arachne_native_batch_nav.observation_rates',return_value=[4]*len(spec['steps'])):
            plan=make_span(spec,glb,proof,2,len(spec['steps']),semantic_policy=SEMANTIC_POLICY)
        self.assertFalse(plan['sourceGroup']['repeatedSteps'])
        self.assertFalse(plan['sourceGroup']['exactGrids'])
        self.assertTrue(plan['sourceGroup']['rejectedLayouts'])
        self.assertTrue(all(n>=plan['fps'] for n in Counter(f['sourceStep'] for f in plan['frames']).values()))

    def test_source_bound_index_and_tamper(self):
        spec,glb,proof=grid_fixture()
        sha=hashlib.sha256(json.dumps(spec,sort_keys=True).encode()).hexdigest()
        proof['stepsSha256']=sha
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)/'plans'
            with self.assertRaisesRegex(ValueError,'source steps digest'):
                write_or_verify_chapters(spec,glb,proof,'0'*64,d)
            index=write_or_verify_chapters(spec,glb,proof,sha,d)
            self.assertEqual([(x['start'],x['end']) for x in index['entries']],[(1,1),(2,len(spec['steps']))])
            self.assertFalse(index['complete'])
            self.assertEqual(index,write_or_verify_chapters(spec,glb,proof,sha,d,verify=True))
            p=d/'chapter-index.json';x=json.loads(p.read_text())
            x['entries'][1]['start']+=1;p.write_text(json.dumps(x))
            with self.assertRaisesRegex(ValueError,'index tampered'):
                write_or_verify_chapters(spec,glb,proof,sha,d,verify=True)

    def test_glass_annex_is_explicit_fixed_route_not_geometry_add(self):
        spec,glb,proof=grid_fixture()
        spec['glassAnnex']={'kind':'material-transform-not-native-part-add','chapter':3}
        sha=hashlib.sha256(json.dumps(spec,sort_keys=True).encode()).hexdigest()
        proof.update(stepsSha256=sha,glassAnnex=True)
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)/'plans';index=write_or_verify_chapters(spec,glb,proof,sha,d)
            last=index['entries'][-1]
            self.assertEqual(last['kind'],'fixed-native-material-annex')
            self.assertEqual(last['start'],len(spec['steps'])+1);self.assertEqual(last['end'],last['start'])
            self.assertIsNone(last['planFile']);self.assertEqual(index['sourceTotalSteps'],last['end'])


def template_fixture(*, forged_member=None, forged_index=None, split_receipts=False):
    """Repeated rotated/size-varying indexed cubes, not a spatial grid."""
    import math
    spec,glb,proof=grid_fixture()
    from arachne_full import parse_glb
    doc,b=parse_glb(glb)
    payload=bytearray(b[8:8+doc['buffers'][0]['byteLength']])
    steps=spec['steps'][:17];doc['nodes']=doc['nodes'][:17];doc['meshes']=doc['meshes'][:17]
    doc['scenes'][0]['nodes']=list(range(17));spec['steps']=steps
    spec['chapters'][-1].update(endPartCount=17,partCount=16)
    triangles=(0,1,3,0,3,2,4,6,7,4,7,5,0,4,5,0,5,1,2,3,7,2,7,6,0,2,6,0,6,4,1,5,7,1,7,3)
    for i in range(1,17):
        st=steps[i];node=doc['nodes'][i];params=st['params']
        size=[1+((i*3)%5)*.05,.1,1];angle=(i%5)*12
        params.update(size=size,rotation=[0,angle,0],position=[i*.29,0,i*.31])
        node.update(scale=[size[0],1,size[2]],rotation=[0,math.sin(math.radians(angle)/2),0,math.cos(math.radians(angle)/2)],translation=params['position'])
        node['extras']['arachnePart']['size']=size
        st['teaching']['geometry']['sourcePart']['size']=size
        st['provenance'].update(batch=2 if not split_receipts else 2+(i-1)//4,historicalRevision=2 if not split_receipts else 2+(i-1)//4,row=i-1)
        prim=doc['meshes'][i]['primitives'][0]
        if i==forged_member:
            # Preserve all metadata and extrema; one changed real triangle
            # vertex defeats the geometry method, while name/count do not.
            a=doc['accessors'][prim['attributes']['POSITION']]
            off=doc['bufferViews'][a['bufferView']]['byteOffset']
            struct.pack_into('<f',payload,off,-.2)
        changed=(triangles[1],triangles[0],*triangles[2:]) if i==forged_index else triangles
        data=struct.pack('<36H',*changed)
        off=len(payload);payload.extend(data)
        doc['bufferViews'].append({'buffer':0,'byteOffset':off,'byteLength':len(data)})
        doc['accessors'].append({'bufferView':len(doc['bufferViews'])-1,'componentType':5123,'count':36,'type':'SCALAR'})
        prim['indices']=len(doc['accessors'])-1
    spec['batches']=[{'chapter':0,'ordinal':0,'argv':['--json','project','create'],'receipt':{'revision':0,'partCount':0}}]
    spec['chapters'][0]['revision']=0
    ranges=[(1,0,1),(2,1,17)] if not split_receipts else [(1,0,1)]+[(2,k,k+4) for k in range(1,17,4)]
    for ordinal,(chapter,start,end) in enumerate(ranges):
        revision=ordinal+1;chapter_ordinal=0 if chapter==1 else ordinal-1
        source=f'fixture-{revision}.json'
        spec['batches'].append({'chapter':chapter,'ordinal':chapter_ordinal,'partCount':end-start,'payload':source,
            'payloadSha256':'0'*64,'argv':['--json','part','add','--file','room.json','--from',source],
            'receipt':{'revision':revision,'partCount':end}})
        spec['chapters'][chapter]['revision']=revision
        for j,st in enumerate(steps[start:end]):
            st['provenance'].update(batch=revision,historicalRevision=revision,row=j,source=source)
            st['teaching']['commandIndices']=[chapter_ordinal]
    doc['buffers'][0]['byteLength']=len(payload)
    j=json.dumps(doc,separators=(',',':')).encode();j+=b' '*((-len(j))%4)
    b=bytes(payload)+b'\x00'*((-len(payload))%4)
    glb=struct.pack('<4sII',b'glTF',2,12+8+len(j)+8+len(b))+struct.pack('<II',len(j),0x4E4F534A)+j+struct.pack('<II',len(b),0x004E4942)+b
    proof['glbSha256']=hashlib.sha256(glb).hexdigest()
    return spec,glb,proof

def ring_fixture(mutation=None):
    """Actual indexed annuli with changes in inner radius and wall depth."""
    import math
    from arachne_full import parse_glb
    spec,glb,proof=template_fixture()
    doc,b=parse_glb(glb)
    payload=bytearray(b[8:8+doc['buffers'][0]['byteLength']])
    for i in range(1,17):
        st=spec['steps'][i];node=doc['nodes'][i];p=st['params']
        outer=.3+(i%4)*.02;inner=outer-(.04+(i%3)*.01);h=.06+(i%2)*.02
        size=[2*outer,h,2*outer]
        p.update(shape='ring',radius=inner,size=size,rotation=[0,0,0])
        node.update(scale=[1,1,1],rotation=[0,0,0,1])
        src=node['extras']['arachnePart'];src.update(shape='ring',size=size,radius=inner)
        geo=st['teaching']['geometry'];geo['sourcePart'].update(shape='ring',size=size,radius=inner)
        points=[(r*math.cos(j*math.pi/2),y,r*math.sin(j*math.pi/2))
                for y in (-h/2,h/2) for r in (inner,outer) for j in range(4)]
        indices=[]
        for a,c in ((0,4),(4,12),(12,8),(8,0)):
            for j in range(4):
                k=(j+1)%4;indices.extend((a+j,c+j,c+k,a+j,c+k,a+k))
        if i==9:
            if mutation=='radius-point':points[0]=(inner*.8,-h/2,0)
            if mutation=='angle-point':points[0]=(inner*math.cos(.1),-h/2,inner*math.sin(.1))
            if mutation=='declared-radius':
                p['radius']=src['radius']=geo['sourcePart']['radius']=inner*.8
            if mutation=='index':indices[0],indices[1]=indices[1],indices[0]
        packed=b''.join(struct.pack('<3f',*x) for x in points)
        actual=list(struct.iter_unpack('<3f',packed))
        pview=len(doc['bufferViews']);off=len(payload);payload.extend(packed)
        doc['bufferViews'].append(dict(buffer=0,byteOffset=off,byteLength=len(packed)))
        pa=len(doc['accessors']);doc['accessors'].append(dict(bufferView=pview,componentType=5126,count=len(points),type='VEC3',
            min=[min(v[k] for v in actual) for k in range(3)],max=[max(v[k] for v in actual) for k in range(3)]))
        packed=struct.pack('<'+'H'*len(indices),*indices)
        iview=len(doc['bufferViews']);off=len(payload);payload.extend(packed)
        doc['bufferViews'].append(dict(buffer=0,byteOffset=off,byteLength=len(packed)))
        ia=len(doc['accessors']);doc['accessors'].append(dict(bufferView=iview,componentType=5123,count=len(indices),type='SCALAR'))
        doc['meshes'][i]['primitives']=[dict(attributes={'POSITION':pa},indices=ia)]
        geo.update(vertexCount=len(points),triangles=len(indices)//3)
    doc['buffers'][0]['byteLength']=len(payload)
    j=json.dumps(doc,separators=(',',':')).encode();j+=b' '*((-len(j))%4)
    b=bytes(payload)+b'\x00'*((-len(payload))%4)
    glb=struct.pack('<4sII',b'glTF',2,12+8+len(j)+8+len(b))+struct.pack('<II',len(j),0x4E4F534A)+j+struct.pack('<II',len(b),0x004E4942)+b
    proof['glbSha256']=hashlib.sha256(glb).hexdigest()
    return spec,glb,proof


class ExactAnchorPlanTests(unittest.TestCase):
    def test_explicit_current_policy_preserves_schedule_and_historical_plan(self):
        spec,glb,proof=template_fixture()
        legacy=make_span(spec,glb,proof,2,17,semantic_policy=SEMANTIC_POLICY)
        exact=make_span(spec,glb,proof,2,17,semantic_policy=SEMANTIC_POLICY,anchor_policy=EXACT_PIXEL_POLICY)
        self.assertEqual(exact.pop('anchorPolicy'),EXACT_PIXEL_POLICY)
        self.assertEqual(exact,legacy)
        exact['anchorPolicy']=EXACT_PIXEL_POLICY
        verify_teaching_plan(spec,legacy,glb,proof)
        verify_teaching_plan(spec,exact,glb,proof)
        for bad in (None,'unsupported',True):
            mutated={**exact,'anchorPolicy':bad}
            with self.subTest(bad=bad),self.assertRaisesRegex(ValueError,'anchor policy'):
                verify_teaching_plan(spec,mutated,glb,proof)
        for old in (None,SEMANTIC_POLICY_V1,SEMANTIC_POLICY_V2):
            with self.assertRaisesRegex(ValueError,'requires current semantic chapter'):
                make_span(spec,glb,proof,2,17,semantic_policy=old,anchor_policy=EXACT_PIXEL_POLICY)
        for key in ('visibility_close','visibility_auto'):
            with self.assertRaisesRegex(ValueError,'visibility-close'):
                make_span(spec,glb,proof,2,17,semantic_policy=SEMANTIC_POLICY,anchor_policy=EXACT_PIXEL_POLICY,**{key:True})

    def test_current_chapter_index_declares_policy_without_upgrading_old_plans(self):
        spec,glb,proof=template_fixture()
        digest=hashlib.sha256(json.dumps(spec,sort_keys=True).encode()).hexdigest()
        proof['stepsSha256']=digest
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'plans'
            index=write_or_verify_chapters(spec,glb,proof,digest,out)
            for row in index['entries']:
                plan=json.loads((out/row['planFile']).read_text())
                self.assertEqual(plan.get('anchorPolicy'),EXACT_PIXEL_POLICY)
            self.assertEqual(write_or_verify_chapters(spec,glb,proof,digest,out,verify=True),index)


class RingTemplateTests(unittest.TestCase):
    def test_v3_ring_geometry_and_parameter_extrema(self):
        spec,glb,proof=ring_fixture()
        old=make_span(spec,glb,proof,2,17,semantic_policy=SEMANTIC_POLICY_V2)
        new=make_span(spec,glb,proof,2,17,semantic_policy=SEMANTIC_POLICY)
        self.assertEqual(old['sourceGroup']['primitiveTemplates'],[])
        family,=new['sourceGroup']['primitiveTemplates']
        self.assertEqual(family['geometryMode'],'annular-radial-positions')
        self.assertEqual(family['steps'],list(range(2,18)))
        self.assertTrue(new['sourceGroup']['repeatedSteps'])
        self.assertLess(len(new['frames']),len(old['frames']))
        self.assertEqual({f['sourceStep'] for f in old['frames']},{f['sourceStep'] for f in new['frames']})
        for metric in (lambda p:p['radius'],lambda p:p['size'][0]/2-p['radius']):
            for fn in (min,max):
                self.assertIn(fn(range(2,18),key=lambda i:metric(spec['steps'][i-1]['params'])),family['protectedSteps'])
        verify_teaching_plan(spec,old,glb,proof)
        verify_teaching_plan(spec,new,glb,proof)

    def test_wrong_geometry_index_or_claimed_radius_stays_slow(self):
        for mutation in ('radius-point','angle-point','declared-radius','index'):
            spec,glb,proof=ring_fixture(mutation)
            plan=make_span(spec,glb,proof,2,17,semantic_policy=SEMANTIC_POLICY)
            with self.subTest(mutation=mutation):
                self.assertNotIn(10,plan['sourceGroup']['repeatedSteps'])
                self.assertNotIn(10,[i for g in plan['sourceGroup']['primitiveTemplates'] for i in g['steps']])
                self.assertTrue(plan['sourceGroup']['repeatedSteps'])


class TemplateChapterTests(unittest.TestCase):
    def test_real_indexed_geometry_family_and_extrema(self):
        spec,glb,proof=template_fixture()
        plan=make_span(spec,glb,proof,2,17,semantic_policy=SEMANTIC_POLICY)
        group=plan['sourceGroup'];families=group['primitiveTemplates']
        self.assertEqual(len(families),1);self.assertEqual(families[0]['steps'],list(range(2,18)))
        self.assertTrue(group['repeatedSteps']);counts=Counter(f['sourceStep'] for f in plan['frames'])
        self.assertEqual(set(counts),set(range(2,18)))
        for i in families[0]['protectedSteps']:self.assertGreaterEqual(counts[i],plan['fps'])
        for i in group['repeatedSteps']:self.assertEqual(counts[i],2)
        for field in ('size','rotation'):
            for axis in range(3):
                for fn in (min,max):
                    self.assertIn(fn(range(2,18),key=lambda i:spec['steps'][i-1]['params'][field][axis]),families[0]['protectedSteps'])
        verify_teaching_plan(spec,plan,glb,proof)
        mutated=copy.deepcopy(plan)
        mutated['sourceGroup']['primitiveTemplates'][0]['topologySha256']='0'*64
        with self.assertRaisesRegex(ValueError,'evidence mismatch'):verify_teaching_plan(spec,mutated,glb,proof)
        old=make_span(spec,glb,proof,2,17,semantic_policy=SEMANTIC_POLICY_V1)
        self.assertNotIn('primitiveTemplates',old['sourceGroup'])
        verify_teaching_plan(spec,old,glb,proof)
        # A historical whole chapter index remains independently verifiable.
        with tempfile.TemporaryDirectory() as tmp:
            sha=hashlib.sha256(json.dumps(spec,sort_keys=True).encode()).hexdigest()
            proof['stepsSha256']=sha
            d=Path(tmp)/'plans'
            idx=write_or_verify_chapters(spec,glb,proof,sha,d)
            for e in idx['entries']:
                historical=make_span(spec,glb,proof,e['start'],e['end'],semantic_policy=SEMANTIC_POLICY_V1)
                historical['stepsSha256']=sha
                f=d/e['planFile'];f.write_text(json.dumps(historical))
                e.update(planSha256=hashlib.sha256(f.read_bytes()).hexdigest(),
                         encodedFrameCount=len(historical['frames'])*24//historical['fps'],
                         policy=SEMANTIC_POLICY_V1)
            (d/'chapter-index.json').write_text(json.dumps(idx))
            self.assertEqual(write_or_verify_chapters(spec,glb,proof,sha,d,verify=True),idx)

    def test_changed_actual_vertex_or_receipt_not_fast_even_if_legacy_name_rate(self):
        for options in ({'forged_member':9},{'forged_index':9},{'split_receipts':True}):
            spec,glb,proof=template_fixture(**options)
            with patch('arachne_native_batch_nav.observation_rates',return_value=[4]*17):
                plan=make_span(spec,glb,proof,2,17,semantic_policy=SEMANTIC_POLICY)
            if options.get('forged_member') or options.get('forged_index'):
                self.assertNotIn(10,plan['sourceGroup']['repeatedSteps'])
                self.assertNotIn(10,[i for g in plan['sourceGroup']['primitiveTemplates'] for i in g['steps']])
            else:self.assertEqual(plan['sourceGroup']['primitiveTemplates'],[])
        spec,glb,proof=template_fixture();del spec['batches']
        no_receipts=make_span(spec,glb,proof,2,17,semantic_policy=SEMANTIC_POLICY)
        self.assertEqual(no_receipts['sourceGroup']['primitiveTemplates'],[])

if __name__=='__main__':unittest.main()
