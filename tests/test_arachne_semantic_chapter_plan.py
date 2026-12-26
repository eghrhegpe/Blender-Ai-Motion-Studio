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
from arachne_director_plan import (SEMANTIC_POLICY,make_span,verify_teaching_plan,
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
          'chapters':[{'index':0,'endPartCount':0,'partCount':0},{'index':1,'endPartCount':1,'partCount':1},
                      {'index':2,'endPartCount':len(steps),'partCount':len(steps)-1}],
          'renderCamera':{'projection':'perspective','eye':[2,4,-7],'target':[0,0,1],'up':[0,1,0],'fov':37,'orthoHeight':1}}
    return spec,glb,proof


class SemanticChapterTests(unittest.TestCase):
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


if __name__=='__main__':unittest.main()
