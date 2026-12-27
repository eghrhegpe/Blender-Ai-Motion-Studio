#!/usr/bin/env python3
"""Production dispatch and receipt boundary; pixel preflight is tested separately.

These tiny fixture files are not native captures or evidence of a render.
Actual frame/cover checks remain in test_arachne_publish_existing.py.
"""
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import arachne_v8_bundle as bundle


class DirectedProductionTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root=Path(self.temp.name)
        src=root/'proof'; src.mkdir()
        self.args=SimpleNamespace(scene='n19',source_commit='a'*40,run_id=123,bundle=src,out=root/'production',input=root/'derived')
        self.manifest=dict(schema=bundle.DIRECTED_MERGED,mode='full',complete=True,publicReleaseEligible=False,
                           scene='n19',layout='landscape',source={'archiveSha256':'b'*64},encodedFrameCount=96)
        self.preflight=dict(status='passed',publicReleaseEligible=False,scene='n19',source=self.manifest['source'],
                            encodedFrames=96,introFrames=72)
        self.env=dict(GITHUB_ACTIONS='true',GITHUB_EVENT_NAME='workflow_dispatch',GITHUB_REF='refs/heads/master',
                      GITHUB_WORKFLOW_REF='eghrhegpe/Blender-Ai-Motion-Studio/.github/workflows/arachne-full-release.yml@refs/heads/master',
                      GITHUB_REPOSITORY='eghrhegpe/Blender-Ai-Motion-Studio',GITHUB_SHA='a'*40,GITHUB_RUN_ID='123')
        self.write(self.manifest)

    def write(self, manifest):
        bundle.save(self.args.bundle/'frame-manifest.json',manifest)
        bundle.save(self.args.bundle/'body-manifest.json',dict(publicReleaseEligible=False))
        bundle.sums(self.args.bundle)

    def promote(self, env=None, preflight=None):
        with patch.dict(os.environ,self.env if env is None else env,clear=True), \
                patch('arachne_publish_existing.preflight_directed_intro',return_value=self.preflight if preflight is None else preflight) as verify:
            bundle.promote_directed(self.args)
            verify.assert_called_once()

    def test_preserve_input_and_bind_receipt(self):
        before=bundle.sha(self.args.bundle/'frame-manifest.json')
        self.promote()
        bundle.check_sums(self.args.bundle);bundle.check_sums(self.args.out)
        self.assertEqual(bundle.sha(self.args.bundle/'frame-manifest.json'),before)
        self.assertFalse(bundle.load(self.args.bundle/'frame-manifest.json')['publicReleaseEligible'])
        actual=bundle.load(self.args.out/'frame-manifest.json')
        self.assertEqual(actual,{**self.manifest,'publicReleaseEligible':True})
        self.assertEqual(bundle.sha(self.args.bundle/'body-manifest.json'),bundle.sha(self.args.out/'body-manifest.json'))
        receipt=bundle.load(self.args.out/'production-proof.json')
        self.assertEqual(receipt,dict(schema='arachne-directed-production-v1',status='passed',scene='n19',
                         layout='landscape',sourceCommit='a'*40,runId=123,source=self.manifest['source'],
                         manifestSHA256=bundle.sha(self.args.out/'frame-manifest.json'),preflight=self.preflight))

    def test_scene_identity_is_explicit_and_cross_scene_proof_is_rejected(self):
        for scene in ('n20','n21'):
            self.args.scene=scene
            with self.assertRaisesRegex(ValueError,'requested complete'):
                self.promote()
            self.write({**self.manifest,'scene':scene})
            with self.assertRaisesRegex(ValueError,'preflight mismatch'):
                self.promote()
            self.promote(preflight={**self.preflight,'scene':scene})
            self.assertEqual(bundle.load(self.args.out/'production-proof.json')['scene'],scene)
            import shutil
            shutil.rmtree(self.args.out)
            self.write(self.manifest)

    def test_no_promotion_from_preview_or_wrong_run(self):
        for k,v in [('GITHUB_ACTIONS','false'),('GITHUB_EVENT_NAME','push'),('GITHUB_REF','refs/heads/feature'),
                    ('GITHUB_WORKFLOW_REF','eghrhegpe/Blender-Ai-Motion-Studio/.github/workflows/arachne-directed-preview.yml@refs/heads/master'),
                    ('GITHUB_RUN_ID','456'),('GITHUB_SHA','c'*40)]:
            with self.subTest(key=k),self.assertRaisesRegex(ValueError,'official manual master'):
                self.promote(env={**self.env,k:v})
            self.assertFalse(self.args.out.exists())

    def test_no_smoke_or_existing_candidate_or_incomplete_preflight(self):
        for k,v in [('complete',False),('publicReleaseEligible',True),('scene','n20'),('mode','smoke')]:
            self.write({**self.manifest,k:v})
            with self.subTest(key=k),self.assertRaisesRegex(ValueError,'requested complete'):
                self.promote()
            self.assertFalse(self.args.out.exists())
        self.write(self.manifest)
        for k,v in [('status','failed'),('encodedFrames',95),('introFrames',0),('publicReleaseEligible',True)]:
            with self.subTest(key=k),self.assertRaisesRegex(ValueError,'preflight mismatch'):
                self.promote(preflight={**self.preflight,k:v})
            self.assertFalse(self.args.out.exists())
        (self.args.bundle/'frame-manifest.json').write_text('{}')
        with self.assertRaisesRegex(ValueError,'asset SHA-256 mismatch'):
            self.promote()
        self.assertFalse(self.args.out.exists())


if __name__=='__main__':unittest.main()
