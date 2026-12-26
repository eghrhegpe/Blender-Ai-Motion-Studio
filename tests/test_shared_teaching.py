import copy,hashlib,json,os,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"engine"))
import shared_teaching,viewer_split
class SharedTeaching(unittest.TestCase):
    def test_grade_projection(self):
        steps=[{"op":"G","args":["X","0.2"],"keys":"G → X → 0.2","hints":["移动"],"narration":"n"},
               {"op":"CUT","args":["1"],"keys":"Ctrl+R","hints":["切割"],"narration":"用按键"}]
        evidence={"steps":[{"step":1,"level":"equivalent-derived"},{"step":2,"level":"recorded-programmatic"}],
                  "counts":{"steps":{"equivalent-derived":1,"recorded-programmatic":1}},
                  "recorded":[{"step":2,"compiledCommand":"CUT 1","args":["1"]}]}
        result=shared_teaching.operation_steps(steps,evidence)
        self.assertEqual(result[0]["keys"],steps[0]["keys"])
        self.assertEqual(result[1]["keys"],"")
        self.assertEqual(result[1]["hints"],[])
        self.assertEqual(result[1]["recordedCommand"],"CUT 1")
        self.assertEqual(steps[1]["keys"],"Ctrl+R")
        for mutate in (lambda e:e["steps"].pop(),lambda e:e["recorded"][0].update(compiledCommand="CUT 99"),lambda e:e["recorded"].clear()):
            wrong=copy.deepcopy(evidence);mutate(wrong)
            with self.assertRaises(ValueError):shared_teaching.operation_steps(steps,wrong)

    def test_formal_proof_hash_and_complete_timeline(self):
        # Small synthetic contract negative control, not a rendered film.
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);course=base/"unit.json";course.write_text("{}")
            out=base/"output/unit";out.mkdir(parents=True)
            film=out/"lesson.mp4";film.write_bytes(b"test payload")
            timeline={"fps":30,"introEnd":1,"outroStart":3,"totalFrames":4}
            steps=[{"op":"CUT","args":["1"],"keys":"Ctrl+R","hints":[],"narration":""}]
            evidence={"steps":[{"step":1,"level":"recorded-programmatic"}],
                      "counts":{"steps":{"recorded-programmatic":1},"frames":{"recorded-programmatic":2}},
                      "recorded":[{"step":1,"compiledCommand":"CUT 1","args":["1"]}],"sharedManifestSha256":"a"*64}
            proof={"schema":"bams.formal.shared.v1","verifiedGui":False,
                   "export":{"source":{"courses/unit/unit.json":hashlib.sha256(course.read_bytes()).hexdigest()}},
                   "timeline":timeline,"operationEvidence":evidence,"operationManifestSha256":"a"*64,
                   "records":[{"sourceFrame":0,"kind":"intro"},{"sourceFrame":1,"kind":"operation","step":1},
                             {"sourceFrame":2,"kind":"operation","step":1},{"sourceFrame":3,"kind":"outro"}],
                   "lessonSha256":hashlib.sha256(film.read_bytes()).hexdigest()}
            p=base/"proof.json"
            p.write_text(json.dumps(proof))
            self.assertEqual(shared_teaching.formal_steps(p,course,steps,timeline)[0]["keys"],"")
            for mutate in (lambda q:q.pop("lessonSha256"),lambda q:q.update(lessonSha256="f"*64),
                           lambda q:q["records"].reverse(),lambda q:q["records"].pop(),
                           lambda q:q.update(operationManifestSha256="b"*64)):
                q=copy.deepcopy(proof);mutate(q);p.write_text(json.dumps(q))
                with self.assertRaises(ValueError):shared_teaching.formal_steps(p,course,steps,timeline)

    @unittest.skipUnless(os.environ.get("BAMS_CHAIR_HELD_PROOF"),"actual chair held proof required")
    def test_real_html_and_split(self):
        root=Path(os.environ["BAMS_CHAIR_HELD_PROOF"])
        h=(root/"held-local-player.html").read_text()
        course=Path(__file__).resolve().parents[1]/"courses/study-chair/study-chair.json"
        source=course.read_bytes()
        data=viewer_split.derive_split("study-chair",h,source)["data"]
        eq=[v for v in data["steps"] if v["evidenceLevel"]=="equivalent-derived"]
        rec=[v for v in data["steps"] if v["evidenceLevel"]=="recorded-programmatic"]
        self.assertEqual(len(eq),76)
        self.assertEqual([v["index"]+1 for v in rec],[9,17,22,43,68,82])
        self.assertTrue(all(not v["keys"] and not v["hints"] and v["recordedCommand"] for v in rec))
        # The actual official source command must survive the online split.
        with self.assertRaises(ValueError):
            viewer_split.derive_split("study-chair",h.replace('data-recorded-command="CUT 1"','data-recorded-command="CUT 99"'),source)
        with self.assertRaises(ValueError):
            shared_teaching.formal_steps(root/"formal-held-operation-evidence.json",course,[],{})
