import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tests'))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_arachne_visibility_proof import fixture,box,PrefixRaycast
import rescue_camera as rescue


def add_future_box(raycast,bounds):
    bounds=np.asarray(bounds,dtype=np.float64)
    v,tri=box(*bounds)
    return PrefixRaycast(raycast.triangles+[tri],raycast.vertices+[v],
                         np.concatenate([raycast.bounds,bounds[None]]))


def context_only(bounds,camera,**kwargs):
    if len(bounds)==1:return []
    return rescue._close_candidates(bounds,camera,**kwargs)


class TestRescue(unittest.TestCase):
    def test_close_repeat_and_future_geometry_safety(self):
        plan,ray=fixture();camera=plan['sourceCamera']
        self.assertEqual(ray.center_hit(camera,3),2)
        first=rescue.rescue_camera(ray,camera,3)
        self.assertIsNotNone(first)
        self.assertEqual(first,rescue.rescue_camera(ray,camera,3))
        self.assertEqual(first['strategy'],'close-target')
        self.assertTrue(first['proof']['eyeOutsideAllGeometry'])

        # This future part is close to the eye but does not enclose it.
        # It must not change the visible-prefix candidate, but must enter
        # the independently reported whole-scene clearance.
        future=np.array([[.035,.437,-.375],[.039,.447,-.355]])
        extended=add_future_box(ray,future)
        second=rescue.rescue_camera(extended,camera,3)
        self.assertIsNotNone(second)
        for key in ('camera','strategy','contextSteps','selectedIndex','candidateCount'):
            self.assertEqual(first[key],second[key])
        for key in ('step','targetRect','safeGridHits','anchorCandidates'):
            self.assertEqual(first['proof'][key],second['proof'][key])
        eye=np.asarray(first['camera']['eye'])
        nearest=np.maximum(np.maximum(future[0]-eye,eye-future[1]),0)
        self.assertAlmostEqual(second['proof']['allGeometryClearanceM'],np.linalg.norm(nearest))
        self.assertEqual(second['proof']['nearestAllGeometryStep'],5)

    def test_eye_inside_future_geometry_is_rejected(self):
        plan,ray=fixture();first=rescue.rescue_camera(ray,plan['sourceCamera'],3)
        eye=np.asarray(first['camera']['eye'])
        enclosing=np.array([eye-.01,eye+.01])
        extended=add_future_box(ray,enclosing)
        self.assertIsNone(rescue._all_geometry_proof(extended,first['camera'],3))

    def test_coincident_future_box_remains_an_occluder(self):
        plan,ray=fixture();first=rescue.rescue_camera(ray,plan['sourceCamera'],3)
        # Exclude only the current target, not future objects whose bounds
        # happen to equal it. This synthetic duplicate has no triangles that
        # affect the historical prefix; it exists solely for clearance proof.
        duplicate=np.array([ray.bounds[2],ray.bounds[2]])
        extended=PrefixRaycast(ray.triangles+[np.empty((0,3,3))],
                               ray.vertices+[np.empty((0,3))],
                               np.concatenate([ray.bounds,duplicate]))
        safety=rescue._all_geometry_proof(extended,first['camera'],3)
        self.assertIsNotNone(safety)
        future_step=len(ray.bounds)+1
        self.assertIn(str(future_step),safety['allClearanceByStep'])
        eye=np.asarray(first['camera']['eye'])
        target=np.asarray(ray.bounds[2])
        expected=np.linalg.norm(np.maximum(np.maximum(target[0]-eye,eye-target[1]),0))
        self.assertAlmostEqual(safety['allClearanceByStep'][str(future_step)],expected)

    def test_context_repeat_and_farther_fallback_search(self):
        plan,ray=fixture();camera=plan['sourceCamera']
        with patch.object(rescue,'close_candidates',context_only):
            first=rescue.rescue_camera(ray,camera,3)
            self.assertIsNotNone(first)
            self.assertEqual(first['strategy'],'context')
            self.assertEqual(first,rescue.rescue_camera(ray,camera,3))
            self.assertGreaterEqual(first['proof']['minimumIncidenceCos'],.4)
            self.assertGreaterEqual(first['proof']['allGeometryClearanceM'],.002)

            # Every configured offset is considered. The synthetic proof
            # isolates the deterministic choice rule from real scene data.
            def synthetic_proof(raycast,moved,n):
                eye=np.asarray(moved['eye']);target=np.asarray(moved['target'])
                ratio=np.linalg.norm(eye-target)/np.linalg.norm(
                    np.asarray(first['camera']['eye'])-target)
                return {'allGeometryClearanceM':2-ratio,
                        'contextClearanceM':2.5-ratio,
                        'minimumIncidenceCos':.3,
                        'safeGridHits':5,
                        'targetRect':[500,200,700,450],
                        'targetHeightPx':250,
                        'incidenceThreshold':.2}
            with patch.object(rescue,'_farther_fallback_proof',synthetic_proof):
                second=rescue.rescue_camera(ray,camera,3)
                self.assertEqual(second,rescue.rescue_camera(ray,camera,3))
            self.assertIn('fartherFallback',second)
            self.assertNotIn('conservative',second)
            self.assertNotIn('conservativeSearch',second)
            self.assertEqual(second['camera'],first['camera'])
            fallback=second['fartherFallback']
            self.assertEqual(fallback['searchStrategy'],'farther-fallback')
            self.assertIsInstance(fallback['baseIndex'],int)
            self.assertTrue(fallback['baseContextSteps'])
            self.assertEqual(fallback['offsetFactor'],1.25)
            self.assertEqual(fallback['incidenceThreshold'],.2)
            self.assertEqual(fallback['proof']['incidenceThreshold'],.2)
            self.assertGreaterEqual(second['fartherFallbackSearch']['baseCandidateCount'],1)
            self.assertEqual({k:v for k,v in second['fartherFallbackSearch'].items()
                              if k!='baseCandidateCount'},{
                'offsetFactors':[1.25,1.5,1.75],
                'incidenceThreshold':.2,'minimumSafeGridHits':5,
                'minimumTargetHeightPx':200})
            comparison=fallback['versusPrimary']
            self.assertLess(comparison['allGeometryClearanceDeltaM'],0)
            self.assertFalse(comparison['allGeometryClearanceNotWorse'])
            self.assertEqual(comparison['contextClearanceDeltaM'],
                             fallback['proof']['contextClearanceM']-
                             first['proof']['contextClearanceM'])
            self.assertEqual(comparison['contextClearanceNotWorse'],
                             comparison['contextClearanceDeltaM']>=0)
            self.assertLess(comparison['minimumIncidenceCosDelta'],0)
            self.assertFalse(comparison['saferThanPrimary'])
            for key in ('target','projection','fov','up','orthoHeight'):
                self.assertEqual(fallback['camera'][key],first['camera'][key])
            self.assertNotEqual(fallback['camera']['eye'],first['camera']['eye'])
            moved=rescue._farther_fallback(first['camera'],1.25)
            self.assertEqual(set(first['camera']),set(moved))
            for key in ('target','projection','fov','up','orthoHeight'):
                self.assertEqual(moved[key],first['camera'][key])

    def test_farther_fallback_search_keeps_subprimary_base(self):
        plan,ray=fixture();camera=plan['sourceCamera']
        low_camera={**camera,'eye':[camera['eye'][0]+.04,camera['eye'][1],camera['eye'][2]]}
        high_camera={**camera,'eye':[camera['eye'][0]-.04,camera['eye'][1],camera['eye'][2]]}
        candidates=[{'camera':low_camera,'selectedIndex':0},
                    {'camera':high_camera,'selectedIndex':1}]
        proof={'allGeometryClearanceM':1.,'contextClearanceM':1.,
               'minimumIncidenceCos':.4,'safeGridHits':5,
               'targetHeightPx':250}
        low_proof={**proof,'minimumIncidenceCos':.25}
        moved_camera=rescue._farther_fallback(low_camera,1.25)
        moved_proof={**proof,'minimumIncidenceCos':.22,'contextClearanceM':2.}

        def candidate_set(bounds,camera,**kwargs):
            return [] if len(bounds)==1 else candidates

        def context_proof(raycast,moved,n,*,minimum_incidence=None):
            return None if moved==low_camera else proof

        def farther_fallback_proof(raycast,moved,n):
            if moved==low_camera:return low_proof
            if moved==moved_camera:return moved_proof
            return None

        with patch.object(rescue,'close_candidates',candidate_set),\
             patch.object(rescue,'projected_grid_hits',return_value=None),\
             patch.object(rescue,'_context_proof',side_effect=context_proof),\
             patch.object(rescue,'_farther_fallback_proof',side_effect=farther_fallback_proof):
            result=rescue.rescue_camera(ray,camera,3)
        self.assertEqual(result['proof']['minimumIncidenceCos'],.4)
        self.assertEqual(result['fartherFallbackSearch']['baseCandidateCount'],2)
        self.assertEqual(result['selectedIndex'],1)
        self.assertEqual(result['fartherFallback']['baseIndex'],0)
        self.assertEqual(result['fartherFallback']['offsetFactor'],1.25)
        self.assertEqual(result['fartherFallback']['proof']['minimumIncidenceCos'],.22)
        self.assertEqual(result['camera'],high_camera)

    def test_backface_and_low_incidence_rejected(self):
        v,tri=box([-1,-1,-1],[1,1,1])
        ray=PrefixRaycast([tri],[v],np.array([[[-1,-1,-1],[1,1,1]]]))
        front=rescue._target_triangle_hit(ray,[0,0,2],[0,0,-1],1)
        self.assertIsNotNone(front)
        self.assertGreater(front['incidenceCos'],.99)
        self.assertIsNone(rescue._target_triangle_hit(ray,[0,0,3],[0,0,1],1))
        plan,scene=fixture();camera=rescue.rescue_camera(scene,plan['sourceCamera'],3)['camera']
        low={'minimumIncidenceCos':.199,'samples':[]}
        with patch.object(rescue,'_face_proof',return_value=low):
            self.assertIsNone(rescue._context_proof(scene,camera,3,minimum_incidence=.2))

    def test_enclosed_and_coincident(self):
        plan,_=fixture();camera=plan['sourceCamera']
        for bounds in [np.array([[[-2,-2,-2],[2,2,2]],[[-.1,-.1,-.1],[.1,.1,.1]]]),
                       np.array([[[-.1,-.1,-.1],[.1,.1,.1]],[[-.1,-.1,-.1],[.1,.1,.1]]])]:
            parts=[box(*b) for b in bounds]
            ray=PrefixRaycast([x[1] for x in parts],[x[0] for x in parts],bounds)
            self.assertIsNone(rescue.rescue_camera(ray,camera,2))


if __name__=='__main__':
    unittest.main()
