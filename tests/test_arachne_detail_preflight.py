"""CPU detail preflight regression for the real N19 native diagnostic."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from arachne_detail_preflight import candidate_cameras, hold_requests, score_request, fullframe_score


def camera(eye,target):
    return dict(eye=eye,target=target,up=[0,1,0],fov=42,orthoHeight=1,projection='perspective')


# These exact observed source bounds and planned cameras are from official
# run 52137711921, step 106 (failed native magnification), and step 584's
# independently regenerated chapter plan. No native proof is asserted here.
SLENDER=[[-.9,.92,2.36],[-.82,2.72,2.54]]
FIRST=camera([1.447547421889435,3.9915865740506504,-.8556232969125315],[.2,1.82,2.388])
WORST=camera([1.428855699335084,3.9915865740506504,-.8627507336534399],[.2,1.82,2.388])
BIG=[[-.77,.225,1.34],[.81,.345,2.04]]
BIG_FIRST=camera([.7085678072787874,1.4047497689800885,-.10027629892484735],
                 [.02,.20617039686654398,1.69])
BIG_WIDE=camera([.6037599030963927,1.4047497689800885,-.13713962992696782],
                [.02,.20617039686654398,1.69])


def plan(steps,bounds,first,wide):
    rows=[]
    for st in steps:
        rows.extend(dict(sourceStep=st,representative=True,camera=first if j==0 else wide)
                    for j in range(18))
    p=dict(semanticPolicy='verified-chapter-semantic-v2',
           sourceGroup=dict(kind='verified-native-chapter-span',repSteps=steps),frames=rows)
    return p,hold_requests(p,lambda _: bounds)


class DetailPreflightTests(unittest.TestCase):
    def test_exact_auto_hold_popup_frames(self):
        p,req=plan([1,2,3,4],SLENDER,FIRST,WORST)
        self.assertEqual([r['step'] for r in req],[1,2,3])
        self.assertEqual(req[0]['frames'],list(range(4,14)))
        self.assertEqual(req[0]['fullframeFrames'],list(range(7,17)))
        self.assertEqual(req[1]['fullframeFrames'],list(range(25,35)))
        self.assertEqual(len(req[0]['fullframeWideCameras']),10)
        self.assertEqual(req[0]['camera'],FIRST)
        p['frames'][5]['representative']=False
        with self.assertRaisesRegex(ValueError,'representative hold'):
            hold_requests(p,lambda _: SLENDER)

    def test_native_failure_reproduced_by_independent_math(self):
        p,req=plan([106],SLENDER,FIRST,WORST)
        old=candidate_cameras(req,baseline=True)
        h=score_request(p,req[0],old[0])
        self.assertEqual(h['status'],'predicted-fail')
        self.assertAlmostEqual(h['selectedPrediction']['ratio'],.67099232146279,places=8)
        self.assertTrue(h['panelExtentCanFitRequiredPixels'])
        self.assertTrue(h['selectedPrediction']['distancePass'])

    def test_new_fitter_can_correct_slender_target(self):
        p,req=plan([106],SLENDER,FIRST,WORST)
        newer=candidate_cameras(req)
        h=score_request(p,req[0],newer[0])
        self.assertEqual(h['status'],'predicted-pass')
        self.assertGreaterEqual(h['selectedPrediction']['ratio'],1.25)
        self.assertGreater(h['geometryPassingCandidates'],0)
        self.assertEqual(h['popupFrames'],10)

    def test_impossible_panel_uses_temporal_fullframe_and_preserves_other_holds(self):
        p,big=plan([584],BIG,BIG_FIRST,BIG_WIDE)
        p2,slender=plan([106],SLENDER,FIRST,WORST)
        output=candidate_cameras(big+slender)
        impossible=score_request(p,big[0],output[0])
        feasible=score_request(p2,slender[0],output[1])
        self.assertFalse(impossible['panelExtentCanFitRequiredPixels'])
        self.assertGreater(impossible['requiredDetailPixels'][0],370)
        self.assertEqual(impossible['status'],'predicted-pass')
        self.assertEqual(impossible['selectedMode'],'fullframe')
        self.assertTrue(impossible['candidateErrors'])
        self.assertGreater(impossible['fullframeGeometryPassingCandidates'],0)
        self.assertGreaterEqual(impossible['selectedPrediction']['ratio'],1.25)
        self.assertTrue(impossible['selectedPrediction']['distancePass'])
        self.assertEqual(impossible['selectedPrediction']['panelPixels'],[1280,720])
        self.assertEqual(feasible['status'],'predicted-pass')
        self.assertEqual(feasible['selectedMode'],'inset')
        self.assertEqual(feasible['fullframeCandidateCount'],0)

    def test_fullframe_negative_controls_are_independent_of_candidate_fitter(self):
        import copy
        p,req=plan([584],BIG,BIG_FIRST,BIG_WIDE)
        r=req[0];good=candidate_cameras(req)[0]['fullframeCameras'][0]
        self.assertGreaterEqual(fullframe_score(r,good)['ratio'],1.25)
        controls=[]
        # Recede beyond the allowed 0.8x distance; image remains unclipped,
        # but the verifier must not improve the ratio by shrinking context.
        distant=copy.deepcopy(good)
        distant['eye']=[b+(a-b)*2 for a,b in zip(good['eye'],good['target'])]
        controls.append(distant)
        # Changing FOV could improve apparent size but not move the camera.
        fov=copy.deepcopy(good); fov['fov']=60
        controls.append(fov)
        # Move far too close: cannot cut off hidden target edges.
        clipped=copy.deepcopy(good)
        clipped['eye']=[b+(a-b)*.5 for a,b in zip(good['eye'],good['target'])]
        controls.append(clipped)
        # Uncentered target violates the actual source bounds contract.
        offcenter=copy.deepcopy(good); offcenter['target'][0]+=.1
        controls.append(offcenter)
        for bad in controls:
            with self.subTest(camera=bad):
                result=score_request(p,r,{'cameras':[],'fitError':'inset unavailable',
                                          'fullframeCameras':[bad]})
                self.assertEqual(result['status'],'predicted-fail')
                self.assertEqual(result['fullframeGeometryPassingCandidates'],0)

    def test_fullframe_denominator_includes_later_wide_camera(self):
        import copy
        p,req=plan([584],BIG,BIG_FIRST,BIG_WIDE)
        r=req[0];good=candidate_cameras(req)[0]['fullframeCameras'][0]
        self.assertTrue(fullframe_score(r,good)['distancePass'])
        # A later camera enters the revised fullframe phase (j=15), but
        # never enters the inset phase. Its closer view independently
        # invalidates the otherwise-valid original fullframe candidate.
        later=copy.deepcopy(good)
        later['eye']=[b+(a-b)*1.04 for a,b in zip(good['eye'],good['target'])]
        p['frames'][15]['camera']=later
        changed=hold_requests(p,lambda _: BIG)[0]
        self.assertEqual(changed['wideCameras'],r['wideCameras'])
        self.assertNotEqual(changed['fullframeWideCameras'],r['fullframeWideCameras'])
        score=fullframe_score(changed,good)
        self.assertLess(score['ratio'],1.25)
        self.assertFalse(score['distancePass'])
        self.assertEqual(score['planFrame'],15)
        failed=score_request(p,changed,{'cameras':[],'fitError':'inset unavailable',
                                         'fullframeCameras':[good]})
        self.assertEqual(failed['status'],'predicted-fail')

    def test_legacy_layout_still_uses_single_original_camera(self):
        p,req=plan([106],SLENDER,FIRST,WORST)
        req[0]['auto']=False
        self.assertEqual(candidate_cameras(req),candidate_cameras(req,baseline=True))
        self.assertEqual(len(candidate_cameras(req)[0]['cameras']),1)
        self.assertNotIn('fullframeCameras',candidate_cameras(req)[0])
        p,big=plan([584],BIG,BIG_FIRST,BIG_WIDE)
        baseline=candidate_cameras(big,baseline=True)[0]
        self.assertEqual(score_request(p,big[0],baseline)['status'],'predicted-fail')
        self.assertNotIn('fullframeCameras',baseline)


if __name__=='__main__':
    unittest.main()
