"""Tests for proof-only hold plan: source coverage and conservative rejection."""
import copy
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
from arachne_capture_hold import make_schedule,verify_schedule


def plan():
    modes=[
        ("focus",True,"chapter entry"),
        ("focus",True,"unclassified operation: preserve"),
        ("growth",False,"verified repeated parameter pattern"),
        ("focus",True,"first primitive shape"),
        ("focus",True,"unclassified operation: preserve"),
        ("visibility-close",True,"occluded neighboring parts: independent view"),
        ("complete",True,"chapter completion"),
    ]
    starts=20
    p={"fps":12,"semanticPolicy":"verified-chapter-semantic-v2","sourceStart":starts,
       "sourceStepCount":len(modes),"prebuiltContextCount":starts-1,
       "visibilityClose":{"steps":[25],"groupSteps":[24,25]},
       "sourceGroup":{"kind":"verified-native-chapter-span","start":starts,"end":starts+len(modes)-1,
                      "repSteps":[23],"repeatedSteps":[22]},
       "frames":[]}
    for step,(mode,rep,why) in enumerate(modes,starts):
        for j in range(2 if mode=="growth" else 12):
            i=len(p["frames"]);yaw=math.radians(i*.003)
            p["frames"].append({"frame":i,"sourceStep":step,"mode":mode,"representative":rep,"why":why,
              "camera":{"projection":"perspective","eye":[5*math.cos(yaw),4.,5*math.sin(yaw)],
                        "target":[0.,0.,0.],"up":[0.,1.,0.],"fov":42.,"orthoHeight":1.}})
    return p


def b(p):
    return json.dumps(p).encode()


class CaptureHold(unittest.TestCase):
    def test_preserves_every_state_and_output_frame(self):
        p=plan();source=b(p);s=make_schedule(source)
        self.assertTrue(verify_schedule(source,s))
        self.assertEqual(s["outputFrames"],len(p["frames"])*2)
        self.assertEqual(s["sourceStates"],7)
        self.assertEqual(s["protectedSteps"],[20,23,24,25,26])
        self.assertEqual(s["plannedNativeCaptures"],60+2+1)
        self.assertEqual(s["heldPlanFrames"],11)
        self.assertFalse(s["publicReleaseEligible"])
        self.assertFalse(s["nativeProof"])
        for i,row in enumerate(s["rows"]):
            self.assertEqual((row["startEncodedFrame"],row["endEncodedFrame"]),(2*i,2*i+2))
            key=s["rows"][row["nativeCapturePlanFrame"]]
            self.assertEqual(row["sourceStep"],key["sourceStep"])
            self.assertEqual(key["disposition"],"native-capture")
            self.assertEqual(row["cameraPlanFrame"],key["planFrame"])
            if row["sourceStep"] in s["protectedSteps"]:
                self.assertEqual(row["disposition"],"native-capture")
        self.assertEqual(source,b(p))

    def test_new_metadata_fail_closed(self):
        p=plan()
        # An editorial/unknown frame anywhere in a state protects the state.
        p["frames"][14]["mode"]="detail-ease"
        s=make_schedule(b(p))
        self.assertTrue(all(r["disposition"]=="native-capture" for r in s["rows"] if r["sourceStep"]==21))
        p=plan()
        p["sourceGroup"]["repeatedSteps"]=[]
        self.assertTrue(all(r["disposition"]=="native-capture" for r in make_schedule(b(p))["rows"] if r["sourceStep"]==22))

    def test_different_camera_never_held(self):
        for key,value in [("target",[.1,0,0]),("fov",43),("orthoHeight",2),("eye",[8.,4.,0.]),("up",[1,0,0]),("projection","orthographic"),("eye",[5.,4.2,0.])]:
            with self.subTest(key=key,value=value):
                p=plan();p["frames"][13]["camera"][key]=value
                self.assertEqual(make_schedule(b(p))["rows"][13]["disposition"],"native-capture")
        p=plan();yaw=math.radians(30);p["frames"][13]["camera"]["eye"]=[5*math.cos(yaw),4.,5*math.sin(yaw)]
        self.assertEqual(make_schedule(b(p))["rows"][13]["disposition"],"native-capture")

    def test_forged_sidecar_refused(self):
        p=plan();source=b(p);original=make_schedule(source)
        for mutation in [
            lambda s:s.update(publicReleaseEligible=True),
            lambda s:s.update(nativeProof=True),
            lambda s:s.update(sourcePlanSha256="0"*64),
            lambda s:s["rows"][13].update(nativeCapturePlanFrame=0,cameraPlanFrame=0),
            lambda s:s["rows"][13].update(disposition="native-capture"),
            lambda s:s["rows"][13].update(endEncodedFrame=35),
        ]:
            x=copy.deepcopy(original);mutation(x)
            with self.assertRaises(ValueError):verify_schedule(source,x)

    def test_invalid_plan_refused_and_explicit_protection(self):
        for mutate in [
            lambda p:p.update(semanticPolicy="legacy"),
            lambda p:p["frames"].pop(12),
            lambda p:p["frames"][12].update(sourceStep=23),
            lambda p:p["frames"][12]["camera"].update(lensShift=.05),
        ]:
            p=plan();mutate(p)
            with self.assertRaises(ValueError):make_schedule(b(p))
        s=make_schedule(b(plan()),protect_steps=[21])
        self.assertTrue(all(r["disposition"]=="native-capture" for r in s["rows"] if r["sourceStep"]==21))

    def test_invalid_protection_container_is_refused(self):
        with self.assertRaisesRegex(ValueError,"protect_steps must be a list or tuple"):
            make_schedule(b(plan()),protect_steps=21.0)

    def test_cli_verifies_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as tmp:
            planpath=Path(tmp)/"camera-plan.json"; sidecar=Path(tmp)/"hold.json"
            planpath.write_bytes(b(plan()))
            cmd=[sys.executable,str(ROOT.parents[1]/"scripts"/"arachne_capture_hold.py"),str(planpath),str(sidecar)]
            subprocess.run(cmd,check=True,capture_output=True)
            subprocess.run(cmd+["--verify-existing"],check=True,capture_output=True)
            self.assertNotEqual(subprocess.run(cmd,capture_output=True).returncode,0)
            self.assertEqual(planpath.read_bytes(),b(plan()))


if __name__=="__main__":unittest.main()
