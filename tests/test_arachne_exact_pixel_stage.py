"""Source-bound exact locator tests; no native rendering or invented GUI input."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from arachne_full import derive
from arachne_glb_bounds import verified_document
from arachne_director_verify import _opaque_stage_nodes,_reveal_geometry,_reveal_ray_hit,_chapter_pixel_hit
from arachne_v8_bundle import glass_material_matches,verify_glass_frame,verify_exact_anchor_receipt,preview_manifest_digest,verify_retained_anchor_summary


class ExactReceiptTests(unittest.TestCase):
    def test_new_receipt_must_bind_all_claimed_and_missing_steps(self):
        plan={'anchorPolicy':'exact-pixel-v1','frames':[{'sourceStep':1,'representative':True},{'sourceStep':2,'representative':True}]}
        raw={'anchorPolicy':'exact-pixel-v1','frames':[{'step':1,'screenAnchor':[.5,.5],'nativeCaptureSha256':'a'*64},{'step':2,'screenAnchor':None}]}
        check=dict(policy='exact-pixel-v1',canonicalPreviewManifestSha256=preview_manifest_digest(raw),logicalFrames=1,actualCaptureFrames=1,distinctNativeRasters=1,independentRayQueries=1,
                   pixelFirstHitSteps=[1],missingRepresentativeSteps=[2],exactDetailCaptures=0)
        receipt={'exactAnchorProof':check}
        verify_exact_anchor_receipt(plan,raw,receipt)
        for key,value in [('missingRepresentativeSteps',[]),('logicalFrames',0),('independentRayQueries',0),('exactDetailCaptures',1)]:
            bad={'exactAnchorProof':dict(check,**{key:value})}
            with self.subTest(key=key),self.assertRaises(ValueError):
                verify_exact_anchor_receipt(plan,raw,bad)
        for change in (dict(screenAnchor=[.501,.5]),dict(anchorMethod='legacy-first-hit'),dict(chapterNativeFile='other.png')):
            altered=copy.deepcopy(raw);altered['frames'][0].update(change)
            with self.subTest(change=change),self.assertRaisesRegex(ValueError,'not bound to verified preview'):
                verify_exact_anchor_receipt(plan,altered,receipt)
        with self.assertRaises(ValueError):verify_exact_anchor_receipt(plan,raw,{})
        with self.assertRaises(ValueError):verify_exact_anchor_receipt({},raw,receipt)
        verify_exact_anchor_receipt({}, {}, {})


    def test_retained_summary_is_source_plan_bound_without_releasing_native_pngs(self):
        plan={'anchorPolicy':'exact-pixel-v1','sourceGroup':{'kind':'verified-native-chapter-span','repSteps':[1]},
              'frames':[{'sourceStep':1,'representative':True},{'sourceStep':2,'representative':True},
                        {'sourceStep':3,'representative':False}]}
        check=dict(policy='exact-pixel-v1',canonicalPreviewManifestSha256='a'*64,logicalFrames=1,actualCaptureFrames=1,distinctNativeRasters=1,
                   independentRayQueries=1,pixelFirstHitSteps=[1],missingRepresentativeSteps=[2],exactDetailCaptures=1)
        verify_retained_anchor_summary({}, {'exactAnchorProof':check},plan)
        for changes in (dict(pixelFirstHitSteps=[1,3]),dict(missingRepresentativeSteps=[]),dict(logicalFrames=0),dict(exactDetailCaptures=0)):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                verify_retained_anchor_summary({}, {'exactAnchorProof':{**check,**changes}},plan)
        with self.assertRaises(ValueError):verify_retained_anchor_summary({}, {},plan)
        with self.assertRaises(ValueError):verify_retained_anchor_summary({}, {'exactAnchorProof':check},None)
        verify_retained_anchor_summary({}, {},None)


class HistoricalGlassTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp=tempfile.TemporaryDirectory();cls.addClassCleanup(tmp.cleanup)
        path=Path(tmp.name)/'n21';cls.proof=derive(ROOT,'n21',path)
        cls.spec=json.loads((path/'steps.json').read_text())
        cls.doc,cls.binary=verified_document((path/'model.glb').read_bytes(),cls.proof)
        cls.nodes=_opaque_stage_nodes(cls.spec,cls.doc,cls.binary,cls.proof['glbSha256'])

    def test_glazing_is_actual_archived_stage_not_final_alpha(self):
        self.assertEqual(len(self.nodes),192)
        geo=_reveal_geometry(self.doc,self.binary,self.spec['steps'],1504,opaque_nodes=self.nodes)
        final=_reveal_geometry(self.doc,self.binary,self.spec['steps'],1504)
        self.assertTrue((geo[2][geo[1]==1313]).all())
        self.assertFalse((final[2][final[1]==1313]).any())
        # Actual source-plan cameras and pixel centers. The final glass
        # transmission cannot erase a historical opaque hit, and a later
        # glass pane cannot block an earlier flower in the historical prefix.
        camera=lambda eye,target:dict(projection='perspective',eye=eye,target=target,up=[0,1,0],fov=43)
        glass_camera=camera([5.83392512706709,11.795342813498154,-13.743381308956128],[0,2.4658275925076243,0])
        self.assertEqual(_reveal_ray_hit(geo,glass_camera,[860.5,410.5],1313,1280,720),1313)
        self.assertIsNone(_reveal_ray_hit(final,glass_camera,[860.5,410.5],1313,1280,720))
        later_glass=camera([3.0155122766854183,2.626157932042463,-1.7169631885184182],[2.071804700192309,.8077393796876368,1.0358480948938567])
        self.assertEqual(_reveal_ray_hit(geo,later_glass,[692.5,258.5],1215,1280,720),1215)
        self.assertEqual(_reveal_ray_hit(geo,later_glass,[692.5,258.5],1504,1280,720),1352)
        with self.assertRaisesRegex(ValueError,'not a safe pixel center'):
            _chapter_pixel_hit(geo,later_glass,[692.4/1280,258.5/720],1215,1280,720,set())

        # No new part exists at the material-only final annex.
        with self.assertRaisesRegex(ValueError,'not an archived geometry prefix'):
            _reveal_geometry(self.doc,self.binary,self.spec['steps'],1505,opaque_nodes=self.nodes)
        for field,value in [('nodeIndices',list(self.nodes)[:-1]),('materialIndex',0)]:
            bad={**self.spec,'glassAnnex':{**self.spec['glassAnnex'],field:value}}
            with self.subTest(field=field),self.assertRaises(ValueError):
                _opaque_stage_nodes(bad,self.doc,self.binary,self.proof['glbSha256'])

    def test_glass_receipt_rejects_final_transmission_or_wrong_alpha(self):
        annex=self.spec['glassAnnex'];p=annex['opaqueMaterialPbrLinear']
        m={'transmission':0,'roughness':p['roughnessFactor'],'metalness':p['metallicFactor'],
           'opacity':1,'color':p['baseColorFactor'][:3],'transparent':False}
        f={'step':1313,'glassObjects':192,'glassApplied':False,'glassMaterial':[m]}
        verify_glass_frame(self.spec,f)
        for k,v in [('transmission',.94),('opacity',.998),('transparent',True),('roughness',.09)]:
            self.assertFalse(glass_material_matches(annex,{**m,k:v},True))
            with self.assertRaises(ValueError):
                verify_glass_frame(self.spec,{**f,'glassMaterial':[{**m,k:v}]})
        with self.assertRaises(ValueError):verify_glass_frame(self.spec,{**f,'step':1505})

if __name__=='__main__':unittest.main()
