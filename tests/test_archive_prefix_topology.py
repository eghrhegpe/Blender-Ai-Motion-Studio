"""Archive-native topology teaching semantics; no artificial GUI receipt."""
import importlib.util
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('archive_prefix_plan',ROOT/'workbench/arachne-course/archive_prefix_plan.py')
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)


def doc(faces,vertices):
    return {'nodes':[{'mesh':0,'name':'test panel'}],
            'meshes':[{'primitives':[{'attributes':{'POSITION':0},'indices':1,'extras':{'arachneFaceGroups':faces}}]}],
            'accessors':[{'count':len(vertices),'extras':{'arachneVertexGroups':vertices}},{'count':len(faces)*3}]}


class ArchiveTopologyTeachingTests(unittest.TestCase):
    def op(self,typ,**fields):
        return {'type':typ,'node':0,'nodeName':'panel',**fields}

    def test_face_deletion_counts_actual_group_not_triangle_rows(self):
        before=doc([0,0,1,1,2,2],list(range(8)))
        after=doc([0,0,1,1],list(range(8)))
        op=self.op('deleteElements',mode='face',parts=[{'primitive':0,'selected':[0,1]}])
        title,cue,detail,m=mod.topology_operation_semantic(op,before,after)
        self.assertEqual(m['removedLogicalFaces'],1)
        self.assertEqual(m['afterTriangles'],4)
        self.assertIn('1 面',cue)
        for invalid in ({**op,'mode':'edge'}, {**op,'parts':[{'primitive':0,'selected':[6]}]}):
            with self.assertRaises(ValueError):
                mod.topology_operation_semantic(invalid,before,after)
        with self.assertRaises(ValueError):
            mod.topology_operation_semantic(op,before,before)

    def test_subdivision_counts_edge_aliases_and_added_vertices(self):
        before=doc([0,0,1,1],list(range(6))+[0,1])
        after=doc([0,0,0,0,1,1,1,1],list(range(10)))
        op=self.op('subdivideEdges',count=2,parts=[{'primitive':0,'selected':[0,1,2,3]}])
        _,cue,detail,m=mod.topology_operation_semantic(op,before,after)
        self.assertEqual(m['introducedVertices'],4)
        self.assertEqual(m['selectedLogicalEdges'],2)
        self.assertIn('每边 2 刀',cue)
        for invalid in ({**op,'count':3},{**op,'parts':[{'primitive':0,'selected':[0,1,6,7]}]}):
            with self.assertRaises(ValueError):
                mod.topology_operation_semantic(invalid,before,after)

    def test_bridge_and_solidify_use_typed_inputs_and_measured_growth(self):
        before=doc([0,0,1,1],list(range(8)))
        bridge=doc([0,0,1,1,2,2],list(range(8)))
        op=self.op('bridgeEdges',segments=1,twist=0,parts=[{'primitive':0,'selected':[0,1,6,7]}])
        _,cue,detail,m=mod.topology_operation_semantic(op,before,bridge)
        self.assertEqual(m['introducedFaces'],1)
        self.assertIn('2 条选边',cue)
        final=doc([0,0,1,1,2,2,3,3,4,4,5,5],list(range(16)))
        solidify=self.op('solidify',primitive=0,mm=2.4,direction='both',rim=True)
        _,cue,detail,m=mod.topology_operation_semantic(solidify,before,final)
        self.assertIn('输入厚度 2.4 mm',cue)
        self.assertNotIn('实测厚度',cue)
        self.assertEqual(m['afterFaces'],6)
        for invalid in ({**solidify,'mm':0},{**solidify,'direction':'fake'},{**solidify,'rim':None}):
            with self.assertRaises(ValueError):
                mod.topology_operation_semantic(invalid,before,final)

if __name__=='__main__':unittest.main()


class MaterialSurfaceTests(unittest.TestCase):
    def test_split_may_reorder_or_cyclically_rotate_but_not_move_or_flip(self):
        import numpy as np
        faces=np.array([[[0.,0.,0.],[1.,0.,0.],[0.,0.,1.]],[[1.,0.,0.],[2.,0.,0.],[1.,0.,1.]]])
        owners=np.array([0,0])
        shifted=faces[::-1][:,[1,2,0]]
        mod.verify_material_surface(faces,owners,shifted,owners)
        for bad in (faces[:,[1,0,2]],faces+0.01):
            with self.assertRaises(ValueError):mod.verify_material_surface(faces,owners,bad,owners)


class PairedEndRedistributionTests(unittest.TestCase):
    def test_two_ends_with_unchanged_middle_not_rigid_movement(self):
        import numpy as np
        # Ordered triangle corner records of a long strip and a bystander.
        old=np.array([[[0,0,-.04],[.001,0,-.04],[0,0,-.03]],
                      [[0,0,-.01],[.001,0,0],[0,0,.01]],
                      [[0,0,.03],[.001,0,.05],[0,0,.05]],
                      [[1,0,0],[1,.01,0],[1,0,.01]]],float)
        owners=np.array([0,0,0,1])
        new=old.copy()
        new[0,:,2]+=[.01,.01,.005]
        new[2,:,2]+=[.005,.01,.01]
        p=mod.paired_end_redistribution(old,owners,new,owners,{0})
        self.assertEqual(p['kind'],'paired-end-redistribution')
        self.assertAlmostEqual(p['endShiftMm'],10)
        self.assertAlmostEqual(p['axisSpanBeforeMm'],p['axisSpanAfterMm'])
        self.assertIn('no material motion claim',p['basis'])
        bad_cases=[]
        pure=old.copy();pure[:3,:,2]+=.01;bad_cases.append(pure)
        center=new.copy();center[1,1,2]+=.005;bad_cases.append(center)
        unequal=new.copy();unequal[2,1:,2]+=.005;bad_cases.append(unequal)
        width=new.copy();width[0,0,0]+=.001;bad_cases.append(width)
        bystander=new.copy();bystander[3,0,0]+=.01;bad_cases.append(bystander)
        for bad in bad_cases:
            self.assertIsNone(mod.paired_end_redistribution(old,owners,bad,owners,{0}))
        self.assertIsNone(mod.paired_end_redistribution(old,owners,new,owners,{0,1}))
