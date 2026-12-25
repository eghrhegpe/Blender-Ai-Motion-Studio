import copy
import hashlib
import json
import math
import struct
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from arachne_glb_bounds import verified_document,step_world_bounds
from arachne_director_verify import _planned_range,_verify_detail_bounds,_prefix_triangles

def fixture():
    # Diamond-shaped ring ends, not a solid local bounding-box corner set.
    pts=[(x,y,z) for y in (-1,1) for x,z in ((1,0),(0,1),(-1,0),(0,-1))]
    pos=b''.join(struct.pack('<Ifff',123,*p) for p in pts)
    idx=struct.pack('<3H',0,1,2);payload=pos+idx+b'\x00\x00'
    name='tilted cylinder';source={'id':hashlib.sha256(name.encode()).hexdigest(),'shape':'cylinder',
        'size':[2,2,2],'bevel':None,'radius':None}
    step={'node':0,'name':name,'params':{'name':name,'shape':'cylinder','size':[2,2,2],'position':[2,3,4],
          'rotation':[0,45,0]},'teaching':{'geometry':{'mesh':0,'sourcePart':source,'triangles':1}}}
    doc={'asset':{'version':'2.0'},'scene':0,'scenes':[{'nodes':[0]}],'nodes':[{'name':name,'mesh':0,
          'translation':[2,3,4],'rotation':[0,math.sin(math.pi/8),0,math.cos(math.pi/8)],
          'scale':[1,1,1],'extras':{'arachnePart':source}}],
          'meshes':[{'primitives':[{'attributes':{'POSITION':0},'indices':1}]}],
          'buffers':[{'byteLength':len(payload)}],'bufferViews':[{'buffer':0,'byteOffset':0,'byteLength':len(pos),'byteStride':16},
                          {'buffer':0,'byteOffset':len(pos),'byteLength':len(idx)}],
          'accessors':[{'bufferView':0,'byteOffset':4,'componentType':5126,'type':'VEC3','count':len(pts),
          'min':[-1,-1,-1],'max':[1,1,1]},{'bufferView':1,'componentType':5123,'type':'SCALAR','count':3}]}
    return doc,payload,step

def encode(doc,payload):
    j=json.dumps(doc,separators=(',',':')).encode();j+=b' '*((-len(j))%4)
    return struct.pack('<4sIIII',b'glTF',2,20+len(j)+8+len(payload),len(j),0x4E4F534A)+j+struct.pack('<II',len(payload),0x004E4942)+payload

def bound(doc,payload):
    g=encode(doc,payload);proof={'glbSha256':hashlib.sha256(g).hexdigest(),'allOriginalNodeMappingsVerified':True}
    return g,proof

class NativeGLBWorldBounds(unittest.TestCase):
    def test_rotated_actual_vertices_not_box_corners(self):
        d,p,s=fixture();g,proof=bound(d,p);geo=verified_document(g,proof)
        actual=step_world_bounds(*geo,s);q=math.sqrt(.5)
        expect=[[2-q,2,4-q],[2+q,4,4+q]]
        for a,b in zip(sum(actual,[]),sum(expect,[])):self.assertAlmostEqual(a,b,places=7)
        self.assertEqual(_verify_detail_bounds(s,expect,geo),expect)
        # Both authored axis-sized cube and conservative transformed local box
        # are incorrect for this rotated noncube vertex shape.
        for fabricated in ([[1,2,3],[3,4,5]],[[2-2*q,2,4-2*q],[2+2*q,4,4+2*q]]):
            with self.assertRaisesRegex(ValueError,'bbox disagrees'):_verify_detail_bounds(s,fabricated,geo)
        self.assertEqual(_prefix_triangles(geo[0],[s],1),[0,1])

    def test_digest_and_bound_negative_controls(self):
        d,p,s=fixture();g,proof=bound(d,p)
        altered=g[:-1]+bytes([g[-1]^1])
        with self.assertRaisesRegex(ValueError,'GLB bytes') : verified_document(altered,proof)
        unverified=dict(proof,allOriginalNodeMappingsVerified=False)
        with self.assertRaisesRegex(ValueError,'GLB bytes'):verified_document(g,unverified)
        geo=verified_document(g,proof)
        wrong=copy.deepcopy(s);wrong['name']='different part'
        with self.assertRaisesRegex(ValueError,'verified source name'):step_world_bounds(*geo,wrong)
        wrong=copy.deepcopy(s);wrong['teaching']['geometry']['triangles']=9
        with self.assertRaisesRegex(ValueError,'triangle count'):_prefix_triangles(geo[0],[wrong],1)

    def test_position_payload_negative_controls(self):
        d,p,s=fixture()
        for key,bad in [('count',999),('min',[-9,-1,-1]),('componentType',5123)]:
            altered=copy.deepcopy(d);altered['accessors'][0][key]=bad
            geo=verified_document(*bound(altered,p))
            with self.subTest(key=key):
                with self.assertRaises(ValueError):step_world_bounds(*geo,s)

    def test_span_counts_and_context_are_exact(self):
        data={'steps':[{'chapter':x} for x in (1,1,7,7,8)]};digests={'glbSha256':'verified'}
        plan={'sourceGroup':{'kind':'verified-native-chapter-span','start':3,'end':4,'chapter':7,'repSteps':[3]},
              'sourceStart':3,'sourceStepCount':2,'prebuiltContextCount':2,'glbSha256':'verified'}
        self.assertEqual(_planned_range(plan,data,digests),(3,4,2))
        for key,value in [('sourceStart',1),('sourceStepCount',4),('prebuiltContextCount',0),('glbSha256','wrong')]:
            with self.subTest(key=key):
                with self.assertRaises(ValueError):_planned_range(dict(plan,**{key:value}),data,digests)
        bad=copy.deepcopy(plan);bad['sourceGroup']['chapter']=1
        with self.assertRaisesRegex(ValueError,'original source chapter'):_planned_range(bad,data,digests)

if __name__=='__main__':unittest.main()
