# test-suite: unit
"""Actual CLI no-fallback controls, and read-only full-plan matrix contract."""
from pathlib import Path
import hashlib,json,os,shutil,subprocess,sys,tempfile,textwrap,unittest

ROOT=Path(__file__).resolve().parents[1]
NODE=shutil.which("node")
WORKFLOW=ROOT/".github/workflows/arachne-directed-preview.yml"

@unittest.skipUnless(NODE,"Node is required to exercise native render CLI")
class NativeRenderEntry(unittest.TestCase):
    def check_rejected(self,args,reason):
        result=subprocess.run([NODE,str(ROOT/"scripts/arachne_native_render.mjs"),*args],cwd=ROOT,
                              stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=20)
        self.assertNotEqual(result.returncode,0)
        self.assertIn(reason,result.stderr)
    def test_cost_probe_rejects_normal_render(self):
        self.check_rejected(["--mode","directed-proof","--camera-plan","missing","--capture-cost-probe","1"],"Capture cost probe requires explicit isolated hold A/B")
    def test_without_mode_or_plan_never_selects_fixed(self):
        self.check_rejected(["--input","missing"],"Explicit --mode legacy-fixed or directed-proof required")
        self.check_rejected(["--mode","directed-proof","--input","missing"],"Directed proof requires --camera-plan")
    def test_incompatible_legacy_and_director_flags_reject_before_source_io(self):
        self.check_rejected(["--mode","directed-proof","--camera-plan","missing","--material-annex-proof","1"],"Material annex proof requires explicit singleton")
        self.check_rejected(["--mode","legacy-fixed","--start","1","--end","2","--seconds-per-part","1","--material-annex-proof","1"],"Material annex proof requires explicit singleton")
        self.check_rejected(["--mode","legacy-fixed","--camera-plan","missing"],"Legacy fixed rendering does not accept directed arguments")
        self.check_rejected(["--mode","directed-proof","--camera-plan","missing","--seconds-per-part","1"],"never uses a fixed seconds-per-part override")
        self.check_rejected(["--mode","directed-proof","--mode","legacy-fixed"],"Unknown, duplicate or empty argument")
        self.check_rejected(["--mode","legacy-fixed","--mod","unknown"],"Unknown, duplicate or empty argument")
        self.check_rejected(["--mode","legacy-fixed","--capture-hold","1"],"Capture hold requires explicit isolated directed proof")
        self.check_rejected(["--mode","directed-proof","--camera-plan","missing","--capture-hold","1","--anchor-probe","1"],"Capture hold requires explicit isolated directed proof")

class DirectedPlanMatrix(unittest.TestCase):
    def run_matrix(self,source,render=False,annex=False,mutate=None,chapter_start=0,intro=False,anchor_probe="",hold_ab=False,glass=False,capture_hold=False,capture_cost=False,capture_scale=False,production=False):
        text=WORKFLOW.read_text(encoding='utf-8')
        code=textwrap.dedent(text.split("          python - <<'PYPLAN'\n",1)[1].split("\n          PYPLAN",1)[0])
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);d=root/"v8-inputs"/source/"chapter-plans";d.mkdir(parents=True)
            rows=[]
            (d.parent/"steps.json").write_text(json.dumps({"glassAnnex":{} if not glass else {"material":1}}))
            for start,end,chapter in [(1,2,1),(3,4,2)]:
                name=f"chapter-{start:06d}-{end:06d}.json"
                raw=json.dumps({"sourceStart":start,"sourceStepCount":end-start+1,"frames":[{"sourceStep":n,"representative":n==start,"mode":"focus" if n==start else "growth"} for n in range(start,end+1)]}).encode()
                (d/name).write_bytes(raw)
                rows.append({"start":start,"end":end,"chapter":chapter,"kind":"director","planFile":name,"planSha256":hashlib.sha256(raw).hexdigest()})
            if annex:rows.append({"start":5,"end":5,"kind":"fixed-native-material-annex","planFile":None,"planSha256":None,"encodedFrameCount":24})
            idx={"schema":"arachne-native-chapter-index-v1","complete":False,"sourceTotalSteps":5 if annex else 4,"entries":rows}
            if mutate:mutate(idx)
            (d/"chapter-index.json").write_text(json.dumps(idx))
            out=root/"outputs"
            result=subprocess.run([sys.executable,"-c",code],env={**os.environ,"SCENE":source+"-all-chapters",
                                  "PRODUCTION":str(production).lower(),"RENDER_ALL":str(render).lower(),"CHAPTER_START":str(chapter_start),"INTRO_ONLY":str(intro).lower(),"ANCHOR_PROBE":anchor_probe,"HOLD_AB_PROBE":str(hold_ab).lower(),"CAPTURE_HOLD":str(capture_hold).lower(),"CAPTURE_COST_PROBE":str(capture_cost).lower(),"CAPTURE_SCALE_PROBE":str(capture_scale).lower(),"RUNNER_TEMP":td,"GITHUB_OUTPUT":str(out)},capture_output=True,text=True)
            return result,dict(line.split("=",1) for line in out.read_text(encoding='utf-8').splitlines()) if out.exists() else {}
    def test_plan_only_has_all_director_ranges_no_release(self):
        ret,values=self.run_matrix("n20")
        self.assertEqual(ret.returncode,0,ret.stderr)
        self.assertEqual(values["render"],"false")
        self.assertEqual(values["combine"],"false")
        self.assertEqual([(r["start"],r["end"]) for r in json.loads(values["matrix"])["include"]],[(1,2),(3,4)])
    def test_full_render_requests_combine_only_after_all_chapters(self):
        ret,values=self.run_matrix("n20",render=True)
        self.assertEqual(ret.returncode,0,ret.stderr)
        self.assertEqual(values["render"],"true")
        self.assertEqual(values["combine"],"true")
        self.assertEqual(values["scene"],"n20")
    def test_production_explicitly_selects_all_native_chapters_and_one_title(self):
        from unittest.mock import patch
        # The official job's inherited environment must not affect fixtures.
        with patch.dict(os.environ, {"PRODUCTION":"true","SCENE":"n19-all-chapters","RENDER_ALL":"true"}):
            ret,values=self.run_matrix("n20")
            self.assertEqual(ret.returncode,0,ret.stderr)
            self.assertEqual((values["render"],values["combine"]),("false","false"))
            self.assertFalse(any(row.get("intro") for row in json.loads(values["matrix"])["include"]))
            ret,values=self.run_matrix("n19",render=True,production=True)
            self.assertEqual(ret.returncode,0,ret.stderr)
            self.assertEqual((values["render"],values["combine"]),("true","true"))
            rows=json.loads(values["matrix"])["include"]
            self.assertEqual([(row["start"],row["end"]) for row in rows],[(1,2),(3,4),(0,0)])
            self.assertEqual(rows[-1],{"scene":"n19","start":0,"end":0,"id":"n19-intro","intro":True})
            for source,annex in (("n20",False),("n21",True)):
                ret,values=self.run_matrix(source,render=True,production=True,annex=annex)
                self.assertEqual(ret.returncode,0,ret.stderr)
                rows=json.loads(values["matrix"])["include"]
                self.assertEqual(rows[-1],{"scene":source,"start":0,"end":0,"id":source+"-intro","intro":True})
                self.assertEqual(len(rows),4 if annex else 3)
                if annex:
                    self.assertTrue(rows[-2]["annex"])
                    self.assertEqual((rows[-2]["start"],rows[-2]["end"]),(5,5))
            for source,kwargs in (("n18",{"render":True}),("n21",{"render":True}),("n20",{"render":True,"annex":True}),
                                  ("n19",{}),("n19",{"chapter_start":3}),
                                  ("n19",{"intro":True}),("n19",{"hold_ab":True,"chapter_start":3}),
                                  ("n19",{"capture_hold":True,"chapter_start":3})):
                ret,values=self.run_matrix(source,production=True,**kwargs)
                self.assertNotEqual(ret.returncode,0)
                self.assertEqual(values,{})

    def test_one_chapter_renders_without_combining_or_registering_full_scene(self):
        ret,values=self.run_matrix("n20",chapter_start=3)
        self.assertEqual(ret.returncode,0,ret.stderr)
        self.assertEqual((values["render"],values["combine"]),("true","false"))
        self.assertEqual([(r["start"],r["end"]) for r in json.loads(values["matrix"])["include"]],[(3,4)])
        for start,all_chapters in ((2,False),(99,False),(-1,False),(3,True)):
            ret,values=self.run_matrix("n20",render=all_chapters,chapter_start=start)
            self.assertNotEqual(ret.returncode,0)
            self.assertEqual(values,{})

    def test_anchor_probe_never_combines_or_selects_unproven_steps(self):
        ret,values=self.run_matrix("n19",chapter_start=3,anchor_probe="3")
        self.assertEqual(ret.returncode,0,ret.stderr)
        self.assertEqual((values["render"],values["combine"]),("true","false"))
        row=json.loads(values["matrix"])["include"][0]
        self.assertEqual((row["start"],row["end"],row["anchor_probe"]),(3,4,"3"))
        for options in ({"anchor_probe":"3"},{"chapter_start":3,"anchor_probe":"4"},
                        {"chapter_start":3,"anchor_probe":"3,3"},{"chapter_start":3,"anchor_probe":"1,3"},
                        {"chapter_start":3,"anchor_probe":"3","render":True},{"chapter_start":3,"anchor_probe":"3","intro":True}):
            ret,values=self.run_matrix("n19",**options)
            self.assertNotEqual(ret.returncode,0)
            self.assertEqual(values,{})
    def test_hold_ab_selects_one_opaque_chapter_and_never_combines(self):
        ret,values=self.run_matrix("n19",chapter_start=3,hold_ab=True)
        self.assertEqual(ret.returncode,0,ret.stderr)
        self.assertEqual((values["render"],values["combine"]),("true","false"))
        row=json.loads(values["matrix"])["include"][0]
        self.assertEqual((row["start"],row["end"],row["hold_ab_probe"]),(3,4,True))
        for options in ({"hold_ab":True},{"chapter_start":3,"hold_ab":True,"render":True},
                        {"chapter_start":3,"hold_ab":True,"intro":True},
                        {"chapter_start":3,"hold_ab":True,"anchor_probe":"3"},
                        {"chapter_start":3,"hold_ab":True,"glass":True},
                        {"chapter_start":5,"hold_ab":True,"annex":True},
                        {"chapter_start":2,"hold_ab":True}):
            ret,values=self.run_matrix("n19",**options)
            self.assertNotEqual(ret.returncode,0)
            self.assertEqual(values,{})
        text=WORKFLOW.read_text(encoding='utf-8')
        self.assertIn("matrix.intro != true && !matrix.anchor_probe && !matrix.hold_ab_probe",text)
        self.assertIn("native-hold-ab-",text)

    def test_capture_cost_requires_hold_ab_only(self):
        ret,values=self.run_matrix("n19",chapter_start=3,hold_ab=True,capture_cost=True)
        self.assertEqual(ret.returncode,0,ret.stderr)
        self.assertEqual(values["combine"],"false")
        self.assertTrue(json.loads(values["matrix"])["include"][0]["capture_cost_probe"])
        ret,values=self.run_matrix("n19",chapter_start=3,capture_cost=True)
        self.assertNotEqual(ret.returncode,0); self.assertEqual(values,{})
    def test_scale_probe_requires_cost_and_hold(self):
        ret,values=self.run_matrix("n19",chapter_start=3,hold_ab=True,capture_cost=True,capture_scale=True)
        self.assertEqual(ret.returncode,0,ret.stderr)
        self.assertEqual(values["combine"],"false")
        self.assertTrue(json.loads(values["matrix"])["include"][0]["capture_scale_probe"])
        for kw in ({"capture_scale":True},{"capture_scale":True,"capture_cost":True},{"capture_scale":True,"hold_ab":True}):
            ret,values=self.run_matrix("n19",chapter_start=3,**kw)
            self.assertNotEqual(ret.returncode,0); self.assertEqual(values,{})
    def test_capture_hold_is_never_a_release_matrix(self):
        ret,values=self.run_matrix("n19",chapter_start=3,capture_hold=True)
        self.assertEqual(ret.returncode,0,ret.stderr)
        self.assertEqual(values["combine"],"false")
        self.assertTrue(json.loads(values["matrix"])["include"][0]["capture_hold"])
        for kw in ({"chapter_start":0},{"chapter_start":3,"render":True},
                   {"chapter_start":3,"glass":True},{"chapter_start":3,"hold_ab":True},
                   {"chapter_start":3,"anchor_probe":"3"},{"chapter_start":3,"intro":True}):
            ret,values=self.run_matrix("n19",capture_hold=True,**kw)
            self.assertNotEqual(ret.returncode,0)
            self.assertEqual(values,{})

    def test_intro_only_selects_single_title_job_and_never_combines(self):
        ret,values=self.run_matrix("n21",intro=True,annex=True)
        self.assertEqual(ret.returncode,0,ret.stderr)
        self.assertEqual((values["render"],values["combine"]),("true","false"))
        self.assertEqual(json.loads(values["matrix"])["include"],[{"scene":"n21","start":0,"end":0,"id":"n21-intro","intro":True}])
        for options in ({"render":True},{"chapter_start":1}):
            ret,values=self.run_matrix("n21",intro=True,**options)
            self.assertNotEqual(ret.returncode,0)
            self.assertEqual(values,{})
    def test_annex_is_never_silently_dropped_from_requested_full_render(self):
        ret,values=self.run_matrix("n21",annex=True)
        self.assertEqual(ret.returncode,0,ret.stderr)
        self.assertEqual(values["render"],"false")
        self.assertTrue(json.loads(values["matrix"])["include"][-1]["annex"])
        ret,values=self.run_matrix("n21",annex=True,render=True)
        self.assertEqual(ret.returncode,0,ret.stderr)
        self.assertEqual(values["combine"],"true")
        tail=json.loads(values["matrix"])["include"][-1]
        self.assertEqual((tail["start"],tail["end"],tail["annex"]),(5,5,True))
        for change in (lambda idx:idx["entries"][-1].update(encodedFrameCount=23),
                       lambda idx:idx["entries"][-1].update(planFile="fake.json"),
                       lambda idx:idx["entries"][-1].update(kind="unverified-state")):
            ret,values=self.run_matrix("n21",render=True,annex=True,mutate=change)
            self.assertNotEqual(ret.returncode,0)
            self.assertEqual(values,{})
    def test_exact_matrix_rejects_gap_and_wrong_plan_hash(self):
        for change in (lambda idx:idx["entries"][1].update(start=4),lambda idx:idx["entries"][1].update(planSha256="0"*64)):
            ret,values=self.run_matrix("n20",render=True,mutate=change)
            self.assertNotEqual(ret.returncode,0)
            self.assertEqual(values,{})
    def test_plan_jobs_install_fixture_dependencies_before_tests(self):
        legacy=(ROOT/".github/workflows/arachne-full-release.yml").read_text(encoding='utf-8').split("\n  render:",1)[0]
        proof=WORKFLOW.read_text(encoding='utf-8').split("\n  render:",1)[0]
        req=(ROOT/"scripts/arachne-proof-requirements.txt").read_text(encoding='utf-8')
        for name in ("Pillow==", "numpy=="):
            self.assertIn(name,req)
        for job in (legacy,proof):
            install=job.index("python -m pip install -r scripts/arachne-proof-requirements.txt")
            ffmpeg=job.index("ffmpeg -version")
            tests=job.index("python tests/test_arachne_full.py")
            self.assertLess(job.index("actions/setup-node@v4"),tests)
            self.assertLess(install,tests)
            self.assertLess(ffmpeg,tests)
            self.assertIn("node --version",job)
        self.assertIn("scripts/arachne-proof-requirements.txt",legacy.split("  workflow_dispatch:",1)[0])
        self.assertIn("python tests/test_arachne_v8_bundle_small.py",legacy)
        self.assertIn("python tests/test_arachne_directed_timing.py",proof)
    def test_proof_workflow_has_no_publisher_and_legacy_full_is_explicit(self):
        wf=WORKFLOW.read_text(encoding='utf-8')
        self.assertIn("contents: read",wf)
        self.assertNotIn("contents: write",wf)
        self.assertNotIn("gh release",wf)
        self.assertNotIn("publish:",wf)
        self.assertIn("--mode directed-proof",wf)
        self.assertIn("director-proof-shard-",wf)
        self.assertIn("--plan \"$INPUT/chapter-plans/chapter-index.json\"",wf)
        self.assertIn("needs: [plan, render]",wf)
        legacy=(ROOT/".github/workflows/arachne-full-release.yml").read_text(encoding='utf-8')
        self.assertIn("--mode legacy-fixed",legacy)
        self.assertIn("Direct publication retired",legacy)
        self.assertNotIn("contents: write",legacy)
        self.assertNotIn("gh release create",legacy)
if __name__=="__main__":unittest.main()
