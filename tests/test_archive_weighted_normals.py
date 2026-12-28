# test-suite: unit
"""Synthetic normal-only archive prefixes, never historical GUI evidence."""
import json
from pathlib import Path
import struct
import sys
import unittest

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'workbench/arachne-course'))
from archive_prefix_plan import verified_weighted_normals


def fixture(*, reindex=False, normal=(0,0,1), split_vertex=False, uv_change=False,
            position_change=False, flip=False, face_group_change=False,
            unrelated_change=False, transform_change=False, material_change=False):
    """Two oriented triangles with one shared logical vertex split by rows.

    The reindexed case renumbers vertex groups and permutes accessor rows,
    triangle rows and cyclic corners while retaining the same authored faces.
    A second node provides a tiny unrelated primitive to detect side effects.
    """
    doc={'asset':{'version':'2.0'},'nodes':[{'mesh':0},{'mesh':1}],
         'meshes':[],'accessors':[],'bufferViews':[],'materials':[{},{}],
         'buffers':[{}]}
    payload=bytearray()
    def add(data,dtype,ctype,kind,extras=None):
        data=np.asarray(data,dtype=dtype)
        while len(payload)%4:payload.append(0)
        v=len(doc['bufferViews']);doc['bufferViews'].append({'buffer':0,'byteOffset':len(payload),'byteLength':data.nbytes})
        payload.extend(data.tobytes());a=len(doc['accessors'])
        doc['accessors'].append({'bufferView':v,'componentType':ctype,'count':len(data),'type':kind})
        if extras is not None:doc['accessors'][-1]['extras']=extras
        return a
    for node in (0,1):
        positions=np.array([[0,0,0],[1,0,0],[1,1,0],[0,1,0],[0,0,0]],dtype='<f4')
        uv=positions[:,:2].copy();groups=[0,1,2,3,0];face_groups=[7,7]
        inds=np.array([[0,1,2],[4,2,3]],dtype='<u2')
        normals=np.tile(normal if node==0 else (0,0,1),(len(positions),1)).astype('<f4')
        if node==0:
            if position_change:positions[1,0]=1.1
            if uv_change:uv[2,0]=.5
            if split_vertex:groups[-1]=4
            if flip:inds[1]=inds[1,::-1]
            if face_group_change:face_groups[-1]=8
            if reindex:
                perm=[2,4,0,3,1];inverse=np.argsort(perm)
                positions=positions[perm];uv=uv[perm];normals=normals[perm]
                groups=[100+groups[i] for i in perm]
                inds=inverse[inds[::-1]][:,[1,2,0]]
        elif unrelated_change:normals[0]=(0,1,0)
        prim={'attributes':{'POSITION':add(positions,'<f4',5126,'VEC3',{'arachneVertexGroups':groups}),
                            'NORMAL':add(normals,'<f4',5126,'VEC3'),
                            'TEXCOORD_0':add(uv,'<f4',5126,'VEC2')},
              'indices':add(inds.ravel(),'<u2',5123,'SCALAR'),
              'material':int(material_change and node==0),'extras':{'arachneFaceGroups':face_groups}}
        doc['meshes'].append({'primitives':[prim]})
    if transform_change:doc['nodes'][0]['translation']=[1,0,0]
    doc['buffers'][0]['byteLength']=len(payload)
    while len(payload)%4:payload.append(0)
    encoded=json.dumps(doc,separators=(',',':')).encode('utf8')
    encoded+=b' '*((-len(encoded))%4)
    total=12+8+len(encoded)+8+len(payload)
    return struct.pack('<4sII',b'glTF',2,total)+struct.pack('<II',len(encoded),0x4e4f534a)+encoded+struct.pack('<II',len(payload),0x004e4942)+payload


class WeightedNormalsTests(unittest.TestCase):
    def setUp(self):
        self.before=fixture()
        self.op={'type':'weightedNormals','node':0,'primitive':0,'uniqueMaterial':False}

    def test_normal_only_reindex_and_group_renumber(self):
        result=verified_weighted_normals(self.op,self.before,fixture(reindex=True,normal=(0,1,0)))
        self.assertEqual((result['beforeTriangles'],result['afterTriangles'],result['logicalVertices'],result['changedNormalCorners']),(2,2,4,6))
        self.assertTrue(result['orientedPositionUVExact'])
        self.assertTrue(result['logicalVertexPartitionExact'])

    def test_reject_geometry_uv_topology_and_unrelated_edits(self):
        for change in ('position_change','uv_change','split_vertex','flip','face_group_change',
                       'unrelated_change','transform_change','material_change'):
            with self.subTest(change=change),self.assertRaises(ValueError):
                verified_weighted_normals(self.op,self.before,fixture(reindex=True,normal=(0,1,0),**{change:True}))

    def test_reject_unchanged_or_nonunit_normals_and_unsupported_request(self):
        for after in (fixture(reindex=True),fixture(reindex=True,normal=(0,2,0))):
            with self.assertRaises(ValueError):
                verified_weighted_normals(self.op,self.before,after)
        valid=fixture(reindex=True,normal=(0,1,0))
        for op in ({**self.op,'primitive':1},{**self.op,'uniqueMaterial':True}):
            with self.assertRaises(ValueError):
                verified_weighted_normals(op,self.before,valid)


if __name__=='__main__':unittest.main()
