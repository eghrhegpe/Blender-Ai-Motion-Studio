"""Stored archive rigid frame verification, independent of evaluator trust."""
import importlib.util,json,struct,unittest
import numpy as np
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('archive_prefix_plan',ROOT/'workbench/arachne-course/archive_prefix_plan.py')
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)

def glb(doc,bin=b'abcdefgh'):
    j=json.dumps(doc,separators=(',',':')).encode();j+=b' '*((-len(j))%4)
    return struct.pack('<4sIIII',b'glTF',2,20+len(j)+8+len(bin),len(j),0x4e4f534a)+j+struct.pack('<II',len(bin),0x004e4942)+bin

class ArchiveFrameTests(unittest.TestCase):
    def setUp(self):
        self.m=[0,0,1,0,0,1,0,0,-1,0,0,0,-.073,0,.053,1]
        self.before={'nodes':[{'name':'part','mesh':0},{'name':'fixed','mesh':1}]}
        self.after={'nodes':[{'name':'part','mesh':0,'matrix':self.m},{'name':'fixed','mesh':1}]}
        self.changes=[{'node':0,'matrix':self.m}]
    def test_native_primitive_translation_for_projection_only(self):
        node={'name':'plane','mesh':0,'translation':[.1,0,-.2]}
        m=mod.geometry_matrix(node)
        self.assertEqual(m[:3,3].tolist(),[.1,0,-.2])
        for bad in ({**node,'scale':[2,1,1]},{**node,'children':[]},{**node,'translation':[0,0,float('nan')]},{**node,'matrix':self.m}):
            with self.assertRaises(ValueError):mod.geometry_matrix(bad)
        with self.assertRaises(ValueError):mod.matrix(node)
    def test_corner_delta_rejects_false_location(self):
        old=np.array([[[0.,0.,0.],[1.,0.,0.],[0.,0.,1.]]])
        new=np.array([[[.2,0.,0.],[1.,0.,0.],[0.,0.,1.]],[[.2,0.,0.],[0.,0.,1.],[0.,0.,.2]]])
        good={'node':0,'sourceWorld':[0.,0.,0.],'generatedWorld':[[.2,0.,0.],[0.,0.,.2]]}
        mod.verify_corner_delta(old,np.array([0]),new,np.array([0,0]),good)
        for bad in ({**good,'sourceWorld':[1.,0.,0.]},{**good,'generatedWorld':[[.3,0.,0.],[0.,0.,.2]]}):
            with self.assertRaises(ValueError):
                mod.verify_corner_delta(old,np.array([0]),new,np.array([0,0]),bad)
    def test_exact_matrix_only(self):
        self.assertEqual(mod.verify_matrix_frame(glb(self.before),glb(self.after),self.changes),([0],[90.0],[]))
    def test_reject_binary_or_bystander_changes(self):
        with self.assertRaises(ValueError):mod.verify_matrix_frame(glb(self.before),glb(self.after,b'ijklmnop'),self.changes)
        a={'nodes':[self.after['nodes'][0],{'name':'other','mesh':1}]}
        with self.assertRaises(ValueError):mod.verify_matrix_frame(glb(self.before),glb(a),self.changes)
    def test_reject_duplicate_shear_uv(self):
        with self.assertRaises(ValueError):mod.verify_matrix_frame(glb(self.before),glb(self.after),self.changes*2)
        m=self.m.copy();m[0]=.1
        with self.assertRaises(ValueError):mod.verify_matrix_frame(glb(self.before),glb(self.after),[{'node':0,'matrix':m}])
        with self.assertRaises(ValueError):mod.verify_matrix_frame(glb(self.before),glb(self.after),[{'node':0,'matrix':self.m,'uv':[]}])

if __name__=='__main__':unittest.main()
