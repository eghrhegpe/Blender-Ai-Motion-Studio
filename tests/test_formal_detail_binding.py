# test-suite: unit
"""Fail closed before formal composition when independent detail proof is missing or inconsistent."""
from pathlib import Path
import hashlib
import json
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'tools'),str(ROOT/'engine'),str(ROOT/'scripts')]
from formal_shared_render import detail_evidence
from presentation_identity import declaration


class FormalDetailBindingTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.source={k:'a'*64 for k in ('courseSha256','meshSha256','topologySha256','rendererSha256',
                     'sceneSha256','lessonIrSha256','detailModuleSha256','directorSha256','detailVerifierSha256')}
        self.track='b'*64
        self.source.update(detailVisibilityMode='selected-edge-v1',cameraTrackSha256=self.track)
        self.source['compiledSha256']=self.write('compiled_steps.json',
                    [{'op':'BEVEL'},{'op':'CLEAR'},{'op':'G'}])
        self.frames=[];self.entries=[]
        for n,step,op,status in ((5,1,'BEVEL','visible'),(6,2,'CLEAR','suppressed'),(7,3,'G',None)):
            row=dict(sourceFrame=n,sourceStep=step,snapshotIndex=step,rawSha256='c'*64,
                     factsSha256='d'*64,geometry=dict(realDetailRect=[1,2,3,4] if status=='visible' else None))
            if status:
                outcome=dict(status=status,candidateCount=2,testedEdges=1)
                if status=='suppressed':outcome['reason']='no-verified-visible-selected-edge'
                proof=dict(schema='bams-selected-detail-source-proof-v1',frame=n,stepIndex=step,op=op,
                           snapshotIndex=step,rawSha256=row['rawSha256'],factsSha256=row['factsSha256'],
                           outcome=outcome,source=self.source)
                name=f'frame-{n:06d}.detail-proof.json'
                digest=self.write('detail-verification/'+name,proof)
                row['geometry']['detailVisibility']={**outcome,'reason':outcome.get('reason'),'proofSha256':digest}
                self.entries.append(dict(frame=n,file=name,sha256=digest))
            self.frames.append(row)
        self.write_manifests()

    def write(self,name,value):
        path=self.root/name;path.parent.mkdir(parents=True,exist_ok=True)
        raw=(json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
        path.write_bytes(raw);return hashlib.sha256(raw).hexdigest()

    def read(self,name):
        return json.loads((self.root/name).read_bytes())

    def write_manifests(self):
        manifest=self.write('detail-verification/manifest.json',dict(schema='bams-selected-detail-host-manifest-v1',
                            source=self.source,receipts=self.entries))
        shared=self.write('shared/manifest.json',dict(frames=self.frames))
        self.write('result.json',dict(source=self.source,sourceFrames=[5,6,7],
                   sharedManifestSha256=shared,detailVerificationManifestSha256=manifest))

    def test_verified_detail_dependency_and_receipt_bytes_preserved(self):
        self.assertIn('tools/verify_blender_detail_visibility.py',declaration(ROOT)[0])
        out=detail_evidence(self.root,self.track)
        self.assertEqual(out['counts'],dict(visible=1,suppressed=1))
        self.assertEqual(out['cameraTrackSha256'],self.track)
        self.assertEqual(out['manifestText'].encode(),(self.root/'detail-verification/manifest.json').read_bytes())
        for row,entry in zip(out['receipts'],self.entries):
            self.assertEqual(row['proofText'].encode(),(self.root/'detail-verification'/entry['file']).read_bytes())
            self.assertEqual(row['sha256'],entry['sha256'])

    def test_wrong_checked_track_and_compile_bytes_refused(self):
        with self.assertRaisesRegex(ValueError,'camera track differs'):
            detail_evidence(self.root,'0'*64)
        self.write('compiled_steps.json',[{'op':'G'}])
        with self.assertRaisesRegex(ValueError,'compiler source differs'):
            detail_evidence(self.root,self.track)

    def test_missing_receipt_even_with_new_manifest_hash_refused(self):
        self.entries.pop();self.write_manifests()
        with self.assertRaisesRegex(ValueError,'receipts incomplete'):
            detail_evidence(self.root,self.track)

    def test_rehashed_receipt_cannot_claim_another_track(self):
        entry=self.entries[0];path='detail-verification/'+entry['file'];proof=self.read(path)
        proof['source']['cameraTrackSha256']='0'*64
        entry['sha256']=self.write(path,proof)
        self.frames[0]['geometry']['detailVisibility']['proofSha256']=entry['sha256']
        self.write_manifests()
        with self.assertRaisesRegex(ValueError,'different frame or source'):
            detail_evidence(self.root,self.track)

    def test_rehashed_shared_manifest_cannot_hide_positive_detail(self):
        self.frames[0]['geometry']['realDetailRect']=None;self.write_manifests()
        with self.assertRaisesRegex(ValueError,'composition differs from receipt'):
            detail_evidence(self.root,self.track)

if __name__=='__main__':
    unittest.main()
