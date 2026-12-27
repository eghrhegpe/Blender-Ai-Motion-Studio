"""Synthetic PNG/receipt tests of independent hold A/B verification; not native capture."""
import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
from arachne_capture_hold import make_schedule
from arachne_capture_hold_ab import select, verify_report, sha
from test_arachne_capture_hold import plan, b

ROOT=Path(__file__).resolve().parents[2]


class HoldAB(unittest.TestCase):
    def setUp(self):
        self.plan=plan();self.raw=b(self.plan)
        self.side=b(make_schedule(self.raw))
        self.selection=select(self.raw,self.side)

    def test_select_bounded_groups_exact_keys(self):
        s=self.selection
        self.assertEqual((s["expectedA"],s["expectedB"],s["expectedHeld"]),(10,4,6))
        self.assertEqual(s["controlPlanFrames"],[0,1])
        self.assertEqual(s["fullOutputFrames"],len(self.plan["frames"])*2)
        self.assertEqual({g["mode"] for g in s["sampledGroups"]},{"focus","growth"})
        self.assertEqual(s["sourceHoldSha256"],sha(self.side))
        self.assertFalse(s["nativeProof"]);self.assertFalse(s["publicReleaseEligible"])
        for r in s["selectedRows"]:
            key=next(x for x in s["selectedRows"] if x["planFrame"]==r["nativeCapturePlanFrame"])
            self.assertEqual(key["sourceStep"],r["sourceStep"])
            self.assertEqual(key["disposition"],"native-capture")
        bad=json.loads(self.side);bad["rows"][13]["nativeCapturePlanFrame"]=0
        with self.assertRaises(ValueError):select(self.raw,b(bad))

    def fixture(self,d):
        d=Path(d);(d/"frames").mkdir()
        s=self.selection;rows=s["selectedRows"]
        spec={"steps":[{"name":f"part-{i:02d}"} for i in range(1,27)]}
        source={"stepsSha256":"1"*64,"glbSha256":"2"*64,"archiveSha256":"3"*64,
                "v8GitBlob":"590ad52aaef95db5e66cc5150ce9d190803174a6"}
        names=[x["name"] for x in spec["steps"]];tris={i:12*i for i in range(1,27)}
        records=[]
        for side,r in [("A",r) for r in rows]+[("B",r) for r in rows if r["disposition"]=="native-capture"]:
            i,step=r["planFrame"],r["sourceStep"]
            file=f"frames/hold-{side.lower()}-{i:06d}.png"
            Image.new("RGBA",(1280,720),(60,90,120,255)).save(d/file)
            records.append({"pass":side,"planFrame":i,"step":step,"file":file,"disposition":"native-capture",
                            "sha256":sha((d/file).read_bytes()),"visibleNames":names[:step],
                            "triangles":tris[step],"actualCamera":self.plan["frames"][i]["camera"],
                            "screenAnchor":[640.,360.],"nativeMs":20.,"captureMs":10.})
        report={"schema":"arachne-native-hold-ab-probe-v1","status":"passed","complete":False,
                "publicReleaseEligible":False,"nativeProof":False,"encodedFrameCount":0,
                "holdABSelection":s,"cameraPlanSHA256":s["sourcePlanSha256"],"source":source,
                "width":1280,"height":720,"frames":records,"frameCount":len(records),
                "range":{"start":20,"end":26},"totalSteps":len(names),
                "renderedDistinctStates":len({r["sourceStep"] for r in rows}),
                "provenance":{"projectOpen":{"opened":True},
                    "holdABRuntime":{"version":"0.4.0","sourceDirty":False,"platform":"win32",
                       "sourceCommit":"9b5084f59ce06e45e129710192a976996c4f2f61",
                       "cliSha256":"9005106c7e91d6506f4c9f87a3594907fca5bb7971872ec8ad10e15b60963b4f",
                       "archiveSha256":"a9ff0df6effb02dc69975e332644b166ce869364c379c1bd087f1a75eff395a2",
                       "manifestSha256":"dec295dd2e670ed8a66b25d4c3c794be03949f6a932b4ab809494a0d75c03106"},
                    "native":{"holdABPasses":[{"pass":k,"warmupCaptures":1,"warmupMs":30.,"wallMs":300.} for k in ("A","B")],
                              "holdABOutputs":[{"planFrame":r["planFrame"],"step":r["sourceStep"],
                               "disposition":r["disposition"],"nativeCapturePlanFrame":r["nativeCapturePlanFrame"]} for r in rows]}}}
        p=d/"hold-ab-report.json";p.write_bytes(b(report))
        return report,p,spec,tris,source

    def test_independent_synthetic_pixels_and_timing(self):
        with tempfile.TemporaryDirectory() as d:
            report,p,spec,tris,source=self.fixture(d)
            result=verify_report(self.raw,self.side,spec,tris,source,d)
            self.assertEqual(result["status"],"passed")
            self.assertEqual(result["timing"]["A"]["actualCaptures"],10)
            self.assertEqual(result["timing"]["B"]["actualCaptures"],4)
            self.assertEqual(result["failedFrames"],[])

    def test_tampered_capture_ref_camera_prefix_and_source_fail(self):
        with tempfile.TemporaryDirectory() as d:
            report,p,spec,tris,source=self.fixture(d)
            for mutation in [
                lambda x:x.update(publicReleaseEligible=True),
                lambda x:x["frames"][0]["actualCamera"].update(eye=[0,0,1]),
                lambda x:x["frames"][0].update(visibleNames=["wrong"]*20),
                lambda x:x["frames"][0].update(triangles=0),
                lambda x:x["frames"][0].update(sha256="0"*64),
                lambda x:x["source"].update(archiveSha256="9"*64),
                lambda x:x["provenance"]["native"]["holdABOutputs"][3].update(nativeCapturePlanFrame=0),
                lambda x:x["provenance"]["holdABRuntime"].update(cliSha256="0"*64),
                lambda x:x["provenance"]["projectOpen"].update(opened=False),
                lambda x:x["frames"].append(copy.deepcopy(x["frames"][0])),
            ]:
                tmp=copy.deepcopy(report);mutation(tmp);p.write_bytes(b(tmp))
                with self.assertRaises(ValueError):verify_report(self.raw,self.side,spec,tris,source,d)

    def test_rehashed_wrong_pixels_are_still_rejected_by_quality_budget(self):
        with tempfile.TemporaryDirectory() as d:
            report,p,spec,tris,source=self.fixture(d)
            row=next(x for x in report["frames"] if x["pass"]=="B")
            target=Path(d)/row["file"];Image.new("RGBA",(1280,720),(250,0,20,255)).save(target)
            row["sha256"]=sha(target.read_bytes());p.write_bytes(b(report))
            result=verify_report(self.raw,self.side,spec,tris,source,d)
            self.assertEqual(result["status"],"failed-quality-budget")
            self.assertIn(row["planFrame"],result["failedFrames"])

    @unittest.skipUnless(shutil.which("node"),"Node required")
    def test_renderer_experiment_rejects_incompatible_modes_before_io(self):
        render=[shutil.which("node"),str(ROOT/"scripts/arachne_native_render.mjs")]
        for args in (["--mode","legacy-fixed","--hold-ab-probe","missing"],
                     ["--mode","directed-proof","--camera-plan","missing","--hold-ab-probe","missing","--chapter-index","missing"],
                     ["--mode","directed-proof","--camera-plan","missing","--hold-ab-probe","missing","--anchor-probe","20"],
                     ["--mode","directed-proof","--camera-plan","missing","--hold-ab-probe","missing","--detail-steps","auto"]):
            ret=subprocess.run(render+args,text=True,capture_output=True)
            self.assertNotEqual(ret.returncode,0)
            self.assertIn("Hold A/B is isolated directed probe only",ret.stderr)


if __name__=="__main__":
    unittest.main()
