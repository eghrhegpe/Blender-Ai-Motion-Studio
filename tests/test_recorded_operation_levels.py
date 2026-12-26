"""Existing formal proof must not silently lose the recorded/equivalent distinction."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / 'tools'), str(root / 'engine')]
from formal_shared_render import operation_evidence


def sha_file(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


class RecordedOperationLevelsTest(unittest.TestCase):
    def test_binding_and_negatives(self):
        with tempfile.TemporaryDirectory() as temp:
            d = Path(temp)
            (d / 'shared').mkdir()
            receipt = d/'programmatic-frames.json'
            text='{"frame":5,"stepIndex":1,"snapshotIndex":1}'
            digest=hashlib.sha256(text.encode()).hexdigest()
            receipt.write_text(json.dumps([{'frame':5,'sha256':digest,'proofText':text}]))
            levels = {'counts': {'steps': {'recorded-programmatic':1, 'equivalent-derived':1},
                                 'frames': {'recorded-programmatic':1, 'equivalent-derived':1}},
                      'steps':[{'step':1,'level':'recorded-programmatic'},{'step':2,'level':'equivalent-derived'}]}
            frames = [
                {'sourceFrame':5,'sourceStep':1,'snapshotIndex':1,'hud':{'level':'recorded-programmatic','hasHistoricalKeys':False,
                 'compiledSequence':[],'popups':[],'recorded':{'compiledCommand':'CUT 1'},'programmaticFrameSha256':digest}},
                {'sourceFrame':6,'sourceStep':2,'hud':{'level':'equivalent-derived','hasHistoricalKeys':False,
                 'compiledSequence':['G','Z','.2','Enter'],'popups':[]}}
            ]
            manifest = d/'shared'/'manifest.json'
            result = d/'result.json'
            def write():
                manifest.write_text(json.dumps({'frames':frames,'evidenceLevels':levels}))
                result.write_text(json.dumps({'sharedManifestSha256':sha_file(manifest),'sourceFrames':[5,6],
                                             'evidenceLevels':levels,'programmaticFrameReceiptsSha256':sha_file(receipt)}))
            write()
            proof = operation_evidence(d)
            self.assertEqual(proof['recorded'],[{'step':1,'compiledCommand':'CUT 1'}])
            self.assertEqual(proof['counts'],levels['counts'])
            self.assertEqual(proof['programmaticFrameReceiptsText'],receipt.read_text())
            frames[0]['hud']['programmaticFrameSha256']='a'*64
            write()
            with self.assertRaisesRegex(ValueError,'receipt bytes differ'):operation_evidence(d)
            frames[0]['hud']['programmaticFrameSha256']=digest
            frames[0]['hud']['compiledSequence']=['G']
            write()
            with self.assertRaisesRegex(ValueError,'claims keys'):operation_evidence(d)
            frames[0]['hud']['compiledSequence']=[]
            frames[0]['hud']['popups']=[{'kind':'keys'}]
            write()
            with self.assertRaisesRegex(ValueError,'claims keys'):operation_evidence(d)
            frames[0]['hud']['popups']=[]
            levels['counts']['steps']['recorded-programmatic']=2
            write()
            with self.assertRaisesRegex(ValueError,'summary differs'):operation_evidence(d)
            levels['counts']['steps']['recorded-programmatic']=1
            receipt.write_text('[{"frame":4}]')
            write()
            with self.assertRaisesRegex(ValueError,'checks incomplete'):operation_evidence(d)


if __name__=='__main__':
    unittest.main()
