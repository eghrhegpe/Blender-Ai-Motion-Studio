# test-suite: manual
"""Independent N24 checkpoint evidence controls; optional actual replay directory."""
import copy,json,os,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'workbench'/'arachne-course'))
import archive_prefix_plan as p

@unittest.skipUnless(os.environ.get('BAMS_NATIVE_N24_REPLAY'),'actual N24 native replay directory not supplied')
class NativeDuplicateBevel(unittest.TestCase):
    def test_all_actual_states_and_negative_geometry(self):
        r=Path(os.environ['BAMS_NATIVE_N24_REPLAY'])
        proof=json.loads((r/'replay.json').read_bytes())
        self.assertTrue(proof['finalByteExact'])
        self.assertEqual(p.v.sha(r/'states'/proof['rows'][-1]['file']),p.v.sha(r/'final.glb'))
        doc,_=p.glb_document((r/'final.glb').read_bytes());ops=doc['asset']['extras']['arachneHardSurface']['steps']
        passed={'duplicateObjects':0,'autoBevel':0}
        def geometry(b):
            d,_=p.glb_document(b);nodes=[];count=0
            for n,nd in enumerate(d['nodes']):
                m=p.geometry_matrix(nd);ps=[]
                for pr in d['meshes'][nd['mesh']]['primitives']:
                    t=d['accessors'][pr['indices']]['count']//3;count+=t;ps.append({'triangleCount':t})
                nodes.append({'node':n,'mesh':nd['mesh'],'worldMatrix':m.ravel(order='F').tolist(),'primitives':ps})
            return p.v.geometry(b,{'axis':'glTF right-handed Y up','nodes':nodes,'triangleCount':count})
        for i,op in enumerate(ops,1):
            if op['type'] not in passed:continue
            a=(r/'states'/f'state-{i-1:03d}.glb').read_bytes();b=(r/'states'/f'state-{i:03d}.glb').read_bytes()
            if op['type']=='duplicateObjects':
                p.verified_duplicate(op,a,b)
                bad=copy.deepcopy(op);bad['offset'][0]+=.01
                with self.assertRaises(ValueError):p.verified_duplicate(bad,a,b)
                with self.assertRaises(ValueError):p.verified_duplicate(op,a,a)
            else:
                f0,o0,*_=geometry(a);f1,o1,*_=geometry(b)
                p.verified_auto_bevel(op,a,b,f0,o0,f1,o1)
                with self.assertRaises(ValueError):p.verified_auto_bevel(dict(op,mm=0),a,b,f0,o0,f1,o1)
                with self.assertRaises(ValueError):p.verified_auto_bevel(op,a,a,f0,o0,f0,o0)
            passed[op['type']]+=1
        self.assertEqual(passed,{'duplicateObjects':11,'autoBevel':8})

if __name__=='__main__':unittest.main()
