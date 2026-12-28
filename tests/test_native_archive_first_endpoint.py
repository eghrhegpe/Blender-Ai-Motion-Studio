# test-suite: unit
"""Endpoint-only policy and fresh camera negative controls; no private source fixtures."""
import copy
import math
import unittest
from scripts import prepare_native_archive_first as first
from scripts.prepare_native_archive_release import verify_fitted_camera


def fitted_fixture():
    low, high = [-.1, -.2, -.3], [.1, .2, .3]
    center = [0., 0., 0.]
    norm = math.sqrt(.8**2 + .85**2 + 1.35**2)
    back = [.8/norm, .85/norm, 1.35/norm]
    rn = math.hypot(back[0], back[2])
    right = [back[2]/rn, 0, -back[0]/rn]
    up = [back[1]*right[2]-back[2]*right[1], back[2]*right[0]-back[0]*right[2],
          back[0]*right[1]-back[1]*right[0]]
    corners = [[x,y,z] for x in (low[0],high[0]) for y in (low[1],high[1]) for z in (low[2],high[2])]
    dot = lambda a,b:sum(x*y for x,y in zip(a,b))
    distance = math.dist(low, high)*3
    camera = dict(projection="orthographic", eye=[x*distance for x in back], target=center, up=up,
                  fov=35, orthoHeight=2*max(max(abs(dot(c,up)) for c in corners),
                            max(abs(dot(c,right)) for c in corners)*540/960)/.72)
    plan = dict(camera=camera, basis="common camera fitted to real union of prefix model bounds, eye distance within every native radius control bound",
                smallestRadius=.1, distance=distance, requestedDistance=distance,
                maxDepth=max(dot(c,back) for c in corners), bounds=dict(min=low,max=high))
    return dict(profile="fitted-oblique",cameraPlan=plan,width=960,height=540,
                rows=[dict(camera=copy.deepcopy(camera))]), {"sourceCameraReportSha256":None}


class EndpointFirstTests(unittest.TestCase):
    def test_camera_policy_explicit(self):
        self.assertEqual(first.camera_profile({}), "archive-camera-report")
        self.assertEqual(first.camera_profile({"evidenceKind":first.ENDPOINT_KIND}), "fitted-oblique")
        with self.assertRaises(ValueError):
            first.camera_profile({"evidenceKind":"unknown"})

    def test_fitted_camera_valid_and_fail_closed(self):
        n, rb = fitted_fixture()
        verify_fitted_camera(n,rb)
        for change in (
            lambda a,b:a.update(profile="archive-camera-report"),
            lambda a,b:b.update(sourceCameraReportSha256="0"*64),
            lambda a,b:a["cameraPlan"].update(sourceNativeReportSha256="0"*64),
            lambda a,b:a["cameraPlan"]["camera"].update(orthoHeight=.1),
            lambda a,b:a["cameraPlan"].update(maxDepth=.1),
            lambda a,b:a["rows"][0]["camera"].update(fov=42),
            lambda a,b:a["rows"][0]["camera"].update(eye=[0,0,0]),
        ):
            x,y=copy.deepcopy((n,rb));change(x,y)
            with self.assertRaises(ValueError):verify_fitted_camera(x,y)
